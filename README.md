# TermTalk

TermTalk is an intelligent document analysis tool designed to help users understand and query Terms and Conditions (T&C) documents. It leverages Retrieval-Augmented Generation (RAG) to provide accurate, context-aware answers to user questions based on uploaded PDF documents.

## Features

- **PDF Upload**: Upload T&C documents (PDF format).
- **Automated Processing**: Background processing of PDFs to extract text, split into chunks, and generate embeddings.
- **RAG-powered Chat**: Ask questions about the uploaded documents and get answers citing every page used. Follow-up questions keep the conversation's context.
- **File Management**: View and delete uploaded files. Each browser only sees its own documents.

## Tech Stack

### Frontend
- **Framework**: [Next.js](https://nextjs.org/) (React)
- **Styling**: [Tailwind CSS](https://tailwindcss.com/)
- **UI Components**: [Radix UI](https://www.radix-ui.com/), [Lucide React](https://lucide.dev/) (Icons)
- **HTTP Client**: Axios

### Backend
- **Framework**: [Flask](https://flask.palletsprojects.com/) (Python)
- **Database**: PostgreSQL (Metadata), [ChromaDB](https://www.trychroma.com/) (Vector Store)
- **LLM**: Google Gemini (default `gemini-2.5-flash`, set `GEMINI_MODEL` to change) via `langchain-google-genai`
- **Embeddings**: ChromaDB's default local model (`all-MiniLM-L6-v2`, ONNX; about 80 MB, downloaded on first use)
- **Task Queue**: APScheduler (for background PDF processing)
- **PDF Processing**: `pypdf`, `langchain-text-splitters`

## Backend Architecture & Workflow

The backend is built with Flask and orchestrates the document processing and RAG pipeline.

### 1. Document Processing Pipeline (Background Job)
When a PDF is uploaded, it is saved as `<uid>.pdf` and queued. An `APScheduler` job runs every 15 seconds and works through the queue:
1. **Ingestion**: Each file with `Uploaded` status is claimed atomically (`FOR UPDATE SKIP LOCKED`), so no two workers process the same file. Files stuck in `Processing` for 15 minutes (e.g. after a crash) are re-queued.
2. **Extraction**: `PyPDFLoader` extracts raw text from the PDF.
3. **Chunking**: `RecursiveCharacterTextSplitter` breaks text into chunks of up to 1000 characters (200 overlap), preferring paragraph, numbered-clause and sentence boundaries.
4. **Embedding & Storage**: Chunks are embedded and stored in `ChromaDB` with metadata (1-based page number, source file).
5. **Completion**: File status updates to `Completed`.

### 2. RAG (Retrieval-Augmented Generation) Workflow
When a user asks a question:
1. **Check**: The file must belong to the caller and be `Completed`.
2. **Retrieval**: `ChromaDB` returns the 6 most relevant chunks for the question (plus the previous question, so follow-ups work).
3. **Augmentation**: The chunks, labelled with their page numbers, become the context; recent chat history is included.
4. **Generation**: Gemini (temperature 0.1) answers based *only* on the context.
5. **Response**: The answer is returned with every distinct source page that was retrieved.

## Prerequisites

- **Node.js** (v18 or higher)
- **Python** (v3.8 or higher)
- **PostgreSQL** (running and accessible)
- **Google Gemini API Key**

## Installation

### 1. Clone the Repository

```bash
git clone <repository-url>
cd termTalk
```

### 2. Backend Setup

Navigate to the backend directory:

```bash
cd backend
```

Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Set up environment variables:
Create a `.env` file in the `backend` directory with the following variables:

```env
GEMINI_API_KEY=your_gemini_api_key
DATABASE_URL=postgresql://user:password@localhost:5432/termtalk_db
UPLOAD_FOLDER=uploads
CHROMA_PATH=chroma_db
# Optional
GEMINI_MODEL=gemini-2.5-flash
CORS_ORIGINS=http://localhost:3000        # comma-separated frontend origins
# FLASK_DEBUG=1                           # local development only
```
*(Note: Ensure your PostgreSQL database is created. Tables and migrations are applied on startup.)*

Run the backend server:

```bash
python server.py
```
The server will start on `http://localhost:5000`.

Run the tests:

```bash
pip install -r requirements-dev.txt
pytest
```

#### Docker

```bash
docker build -t termtalk-backend .
docker run -p 5000:5000 --env-file .env \
  -v termtalk-uploads:/app/uploads -v termtalk-chroma:/app/chroma_db termtalk-backend
```

The image runs gunicorn with one worker (the scheduler and Chroma's on-disk store live in that process) and never the Flask debugger. `.env` is excluded from the image; pass it at run time.

### 3. Frontend Setup

Navigate to the frontend directory:

```bash
cd ../frontend
```

Install dependencies:

```bash
npm install
```

Create `frontend/.env`:

```env
NEXT_PUBLIC_BACKEND_URL=http://127.0.0.1:5000
```

Run the development server:

```bash
npm run dev
```
The frontend will be available at `http://localhost:3000`.

## Usage

1. Open the frontend application in your browser.
2. Upload a PDF document (e.g., a Terms and Conditions file).
3. Wait for the status to change to "Completed" (processed by the background job). Only completed documents can be opened.
4. Select the file and start chatting to ask questions about its content.

## API Reference

Every endpoint except `/` requires an `X-Client-Id` header (a random id the frontend generates once per browser and keeps in `localStorage`). Files are scoped to that id. This keeps users' documents apart, but it is not authentication: anyone who has an id can use it. Put real auth in front of the API before exposing it publicly.

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Health check |
| `POST` | `/upload` | Upload a PDF file (max 16 MB) |
| `GET` | `/files` | List the caller's files (empty list if none) |
| `DELETE` | `/delete-file/<uid>` | Delete a file and its embeddings |
| `POST` | `/chat` | Query a completed document: `file_uid`, `question`, optional `history` (`[{role: "user"\|"assistant", content}]`). Returns `answer` and `sources` (`[{source, page}]`) |

## License

[MIT](LICENSE)
