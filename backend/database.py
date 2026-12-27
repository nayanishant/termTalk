import logging
import os
import threading
from contextlib import contextmanager

import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

load_dotenv()

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL")
POOL_MIN = int(os.getenv("DB_POOL_MIN", "1"))
POOL_MAX = int(os.getenv("DB_POOL_MAX", "10"))

_pool = None
_pool_lock = threading.Lock()


def _get_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                if not DATABASE_URL:
                    raise RuntimeError("DATABASE_URL environment variable is required")
                _pool = ThreadedConnectionPool(POOL_MIN, POOL_MAX, DATABASE_URL)
    return _pool


@contextmanager
def db_cursor(dict_rows=True):
    """Yield a cursor from the pool; commit on success, roll back on error."""
    pool = _get_pool()
    conn = pool.getconn()
    broken = False
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor) if dict_rows else conn.cursor()
        try:
            yield cur
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except psycopg2.Error:
                broken = True
            raise
        finally:
            cur.close()
    finally:
        pool.putconn(conn, close=broken or conn.closed != 0)


def ping():
    try:
        with db_cursor(dict_rows=False) as cur:
            cur.execute("SELECT 1;")
        return True
    except Exception as e:
        logger.error(f"Database ping failed: {e}")
        return False


def init_db():
    with db_cursor(dict_rows=False) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                uid VARCHAR(100) NOT NULL UNIQUE,
                status VARCHAR(20) DEFAULT 'Uploaded',
                owner_id VARCHAR(64),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
        """)
        # Migrations for databases created by earlier versions.
        # Files are stored on disk by uid now, so names no longer need to be unique.
        cur.execute("ALTER TABLE files DROP CONSTRAINT IF EXISTS files_name_key;")
        cur.execute("ALTER TABLE files ALTER COLUMN name TYPE VARCHAR(255);")
        cur.execute("ALTER TABLE files ADD COLUMN IF NOT EXISTS owner_id VARCHAR(64);")
        cur.execute(
            "ALTER TABLE files ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();"
        )
        cur.execute("CREATE INDEX IF NOT EXISTS files_owner_idx ON files (owner_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS files_status_idx ON files (status);")
    logger.info("Database initialized successfully.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
