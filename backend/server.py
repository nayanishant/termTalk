import logging
import os
import re
from typing import ClassVar
from uuid import uuid4

import chromadb
import psycopg2
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request
from flask_apscheduler import APScheduler
from flask_cors import CORS
from langchain_community.document_loaders import PyPDFLoader
from langchain_google_genai import ChatGoogleGenerativeAI
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

import rag
from database import db_cursor, init_db, ping

load_dotenv()

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class Config:
    SCHEDULER_API_ENABLED = False
    UPLOAD_FOLDER = os.getenv('UPLOAD_FOLDER', 'uploads')
    CHROMA_PATH = os.getenv('CHROMA_PATH', 'chroma_db')
    ALLOWED_EXTENSIONS: ClassVar[set[str]] = {'pdf'}
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
    GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')
    CORS_ORIGINS: ClassVar[list[str]] = [
        o.strip() for o in os.getenv('CORS_ORIGINS', 'http://localhost:3000').split(',') if o.strip()
    ]
    N_RESULTS = int(os.getenv('RAG_N_RESULTS', '6'))
    STALE_PROCESSING_MINUTES = int(os.getenv('STALE_PROCESSING_MINUTES', '15'))
    MAX_FILES_PER_RUN = int(os.getenv('MAX_FILES_PER_RUN', '10'))


app = Flask(__name__)
app.config.from_object(Config())
CORS(app, origins=app.config['CORS_ORIGINS'])

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

chroma_client = chromadb.PersistentClient(path=app.config['CHROMA_PATH'])

if not app.config['GEMINI_API_KEY']:
    raise ValueError("GEMINI_API_KEY environment variable is required")

llm = ChatGoogleGenerativeAI(
    api_key=app.config['GEMINI_API_KEY'],
    model=app.config['GEMINI_MODEL'],
    temperature=0.1,
    max_retries=2,
)

try:
    init_db()
except (psycopg2.Error, RuntimeError) as e:
    logger.error(f"Failed to initialize database: {e}")

# Each browser gets a random client id (see frontend/src/utils/api.ts); files are scoped to it.
CLIENT_ID_RE = re.compile(r'^[A-Za-z0-9-]{16,64}$')
UID_RE = re.compile(r'^[0-9a-f-]{36}$')


def allowed_extensions(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']


def stored_path(file_uid):
    return os.path.join(app.config['UPLOAD_FOLDER'], f"{file_uid}.pdf")


def resolve_path(file_row):
    """Path of a file on disk. Older versions stored files under their original name."""
    path = stored_path(file_row['uid'])
    if os.path.exists(path):
        return path
    legacy = os.path.join(app.config['UPLOAD_FOLDER'], os.path.basename(file_row['name']))
    return legacy if os.path.exists(legacy) else None


def error(message, status):
    return jsonify({"error": message}), status


# --- Request hooks & error handlers ---

@app.before_request
def require_client_id():
    if request.method == 'OPTIONS' or request.endpoint in (None, 'home'):
        return None
    client_id = request.headers.get('X-Client-Id', '')
    if not CLIENT_ID_RE.match(client_id):
        return error("Missing or invalid X-Client-Id header", 401)
    g.client_id = client_id
    return None


@app.errorhandler(RequestEntityTooLarge)
def too_large(_e):
    return error("File is too large (max 16 MB)", 413)


@app.errorhandler(Exception)
def unhandled(e):
    if hasattr(e, 'code') and isinstance(e.code, int) and e.code < 500:
        return error(getattr(e, 'description', 'Request error'), e.code)
    logger.exception("Unhandled error")
    return error("Internal server error", 500)


# --- Routes ---

@app.route("/")
def home():
    if ping():
        return jsonify({"message": "TermTalk API is running", "database": "ok"})
    return error("Database connection failed", 500)


@app.route("/upload", methods=["POST"])
def upload_file():
    if 'file' not in request.files:
        return error("No file uploaded", 400)

    file = request.files['file']
    if not file.filename:
        return error("No selected file", 400)
    if not allowed_extensions(file.filename):
        return error("Invalid file type", 400)

    display_name = secure_filename(file.filename)[:255] or "document.pdf"
    file_uid = str(uuid4())
    path = stored_path(file_uid)
    file.save(path)

    try:
        with db_cursor() as cur:
            cur.execute(
                "INSERT INTO files (name, uid, status, owner_id) VALUES (%s, %s, 'Uploaded', %s)",
                (display_name, file_uid, g.client_id),
            )
    except Exception:
        logger.exception("Failed to record upload")
        if os.path.exists(path):
            os.remove(path)
        return error("Could not save the file", 500)

    return jsonify({"message": f"File {display_name} uploaded successfully.", "uid": file_uid}), 200


@app.route("/files", methods=["GET"])
def get_all_files():
    with db_cursor() as cur:
        cur.execute(
            "SELECT id, uid, name, status FROM files WHERE owner_id = %s ORDER BY id;",
            (g.client_id,),
        )
        files = cur.fetchall()
    return jsonify(files)


@app.route("/delete-file/<string:file_uid>", methods=["DELETE"])
def delete_file(file_uid):
    with db_cursor() as cur:
        cur.execute(
            "DELETE FROM files WHERE uid = %s AND owner_id = %s RETURNING uid, name;",
            (file_uid, g.client_id),
        )
        file = cur.fetchone()

    if not file:
        return error("File not found", 404)

    path = resolve_path(file)
    if path:
        try:
            os.remove(path)
        except OSError as e:
            logger.warning(f"Could not remove {path}: {e}")

    try:
        chroma_client.delete_collection(name=file_uid)
    except Exception as e:
        logger.warning(f"Could not delete collection {file_uid}: {e}")

    return jsonify({"message": f"File {file['name']} deleted successfully"}), 200


@app.route("/chat", methods=["POST"])
def chat():
    """Answer a question about one of the caller's documents using RAG."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error("Invalid JSON payload", 400)

    user_query = str(data.get("question", "")).strip()
    file_uid = str(data.get("file_uid", "")).strip()
    if not user_query or not file_uid:
        return error("Missing question or file_uid", 400)
    if not UID_RE.match(file_uid):
        return error("Invalid file_uid", 400)

    with db_cursor() as cur:
        cur.execute(
            "SELECT status FROM files WHERE uid = %s AND owner_id = %s;",
            (file_uid, g.client_id),
        )
        file = cur.fetchone()
    if not file:
        return error("File not found", 404)
    if file['status'] != 'Completed':
        return error(f"This document is not ready yet (status: {file['status']})", 409)

    history = rag.sanitize_history(data.get("history"))
    # Follow-up questions are often vague ("what about the second one?"),
    # so retrieve with the previous question too.
    last_user = next((m['content'] for m in reversed(history) if m['role'] == 'user'), '')
    retrieval_query = f"{last_user}\n{user_query}" if last_user else user_query

    try:
        collection = chroma_client.get_collection(name=file_uid)
        results = collection.query(
            query_texts=[retrieval_query],
            n_results=app.config['N_RESULTS'],
            include=['documents', 'metadatas'],
        )
    except Exception:
        logger.exception(f"Chroma query failed for {file_uid}")
        return error("Could not search this document. Try re-uploading it.", 500)

    docs = (results.get('documents') or [[]])[0]
    metadatas = (results.get('metadatas') or [[]])[0]
    if not docs:
        return jsonify({"answer": "I don't know.", "sources": [], "source": None, "page": None}), 200

    messages = rag.build_messages(user_query, rag.build_context(docs, metadatas), history)
    try:
        llm_response = llm.invoke(messages)
    except Exception:
        logger.exception("LLM call failed")
        return error("The AI model failed to answer. Please try again.", 502)

    answer = rag.message_text(getattr(llm_response, "content", llm_response))
    sources = rag.build_sources(metadatas)
    return jsonify({
        "answer": answer,
        "sources": sources,
        # Kept for older clients.
        "source": sources[0]["source"] if sources else None,
        "page": sources[0]["page"] if sources else None,
    }), 200


# --- Background processing ---

def reset_stale_jobs():
    """Files left in 'Processing' by a crash are put back in the queue."""
    with db_cursor() as cur:
        cur.execute(
            "UPDATE files SET status = 'Uploaded', updated_at = now() "
            "WHERE status = 'Processing' AND updated_at < now() - make_interval(mins => %s) "
            "RETURNING name;",
            (app.config['STALE_PROCESSING_MINUTES'],),
        )
        for row in cur.fetchall():
            logger.warning(f"Re-queued stale file {row['name']}")


def claim_next_file():
    """Atomically take one queued file, so concurrent workers never process the same one."""
    with db_cursor() as cur:
        cur.execute("""
            UPDATE files SET status = 'Processing', updated_at = now()
            WHERE id = (
                SELECT id FROM files WHERE status = 'Uploaded'
                ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1
            )
            RETURNING id, uid, name;
        """)
        return cur.fetchone()


def set_status(file_id, status):
    with db_cursor() as cur:
        cur.execute(
            "UPDATE files SET status = %s, updated_at = now() WHERE id = %s;",
            (status, file_id),
        )


def process_file(file):
    path = resolve_path(file)
    if not path:
        raise FileNotFoundError(f"File not found on disk for {file['uid']}")

    raw_document = PyPDFLoader(path).load()
    if not raw_document:
        raise ValueError("No content loaded")

    chunks = rag.make_splitter().split_documents(raw_document)
    if not chunks:
        raise ValueError("No text found in PDF (is it scanned?)")

    documents, metadatas, ids = rag.build_chunk_records(chunks, file['uid'], file['name'])
    # Start from a clean collection, in case an interrupted run left partial chunks.
    try:
        chroma_client.delete_collection(name=file['uid'])
    except Exception as e:
        # Expected on a first run, when there is no collection to delete yet.
        logger.info(f"No existing collection removed for {file['uid']}: {e}")
    collection = chroma_client.create_collection(name=file['uid'])
    collection.add(documents=documents, metadatas=metadatas, ids=ids)
    logger.info(f"Stored {len(documents)} chunks for {file['name']}")


def process_pending_files():
    try:
        reset_stale_jobs()
    except Exception:
        logger.exception("Could not reset stale jobs")

    for _ in range(app.config['MAX_FILES_PER_RUN']):
        try:
            file = claim_next_file()
        except Exception:
            logger.exception("Could not claim a file")
            return
        if not file:
            return

        logger.info(f"Processing file: {file['name']} (UID: {file['uid']})")
        try:
            process_file(file)
            set_status(file['id'], 'Completed')
            logger.info(f"Successfully processed {file['name']}")
        except Exception:
            logger.exception(f"Error processing {file['name']}")
            try:
                set_status(file['id'], 'Failed')
            except Exception:
                logger.exception("Could not mark file as Failed")


scheduler = APScheduler()
scheduler.init_app(app)
scheduler.add_job(
    id='process-pdfs', func=process_pending_files, trigger='interval',
    seconds=15, max_instances=1, coalesce=True, misfire_grace_time=60,
)

# With the debug reloader, this module is imported in a watcher process and again in the
# serving child; only start the scheduler in the process that serves requests.
if not app.debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
    scheduler.start()


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
