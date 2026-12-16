import os
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from dotenv import load_dotenv

from ..schemas.extraction import ExtractionResult, Record
from ..services.parsing import Section


BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")
DATA_DIR = Path(os.environ.get("DOCUMENT_DATA_DIR", BACKEND_DIR / "data")).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"


def path() -> Path:
    return DATA_DIR / "documents.sqlite3"


def connect(database_path: str | Path | None = None) -> sqlite3.Connection:
    connection = sqlite3.connect(path() if database_path is None else database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def load_sections(connection: sqlite3.Connection, document_id: str) -> list[Section]:
    return [Section(**row) for row in connection.execute(
        "SELECT label, text FROM sections WHERE document_id = ? ORDER BY position", (document_id,)
    )]


def analyzed_records(rows: Iterable[sqlite3.Row]) -> list[Record]:
    return [
        Record(row["id"], row["filename"], analysis)
        for row in rows if (analysis := ExtractionResult.from_saved(row["intelligence_json"])) is not None
    ]


def initialize(connection: sqlite3.Connection) -> None:
    with connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                uploaded_at TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('ready', 'failed')),
                error TEXT
            );

            CREATE TABLE IF NOT EXISTS sections (
                document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                label TEXT NOT NULL,
                text TEXT NOT NULL,
                PRIMARY KEY (document_id, position)
            );

            CREATE TABLE IF NOT EXISTS section_embeddings (
                document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                embedding BLOB NOT NULL,
                PRIMARY KEY (document_id, position)
            );

            CREATE TABLE IF NOT EXISTS chat_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            );

            CREATE TABLE IF NOT EXISTS chat_turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer_json TEXT NOT NULL,
                scope_json TEXT NOT NULL,
                session_id INTEGER REFERENCES chat_sessions(id) ON DELETE CASCADE
            );
        """)
        connection.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(documents)")}
        if "ai_status" not in columns:
            connection.execute("ALTER TABLE documents ADD COLUMN ai_status TEXT NOT NULL DEFAULT 'pending'")
        if "intelligence_json" not in columns:
            connection.execute("ALTER TABLE documents ADD COLUMN intelligence_json TEXT")
        if "search_status" not in columns:
            connection.execute("ALTER TABLE documents ADD COLUMN search_status TEXT NOT NULL DEFAULT 'pending'")
        session_columns = {row["name"] for row in connection.execute("PRAGMA table_info(chat_sessions)")}
        if "history_hidden_through" not in session_columns:
            connection.execute("ALTER TABLE chat_sessions ADD COLUMN history_hidden_through INTEGER NOT NULL DEFAULT 0")
        if "context_hidden_through" not in session_columns:
            connection.execute("ALTER TABLE chat_sessions ADD COLUMN context_hidden_through INTEGER NOT NULL DEFAULT 0")
        chat_columns = {row["name"] for row in connection.execute("PRAGMA table_info(chat_turns)")}
        if "session_id" not in chat_columns:
            connection.execute(
                "ALTER TABLE chat_turns ADD COLUMN session_id INTEGER REFERENCES chat_sessions(id) ON DELETE CASCADE"
            )
        if connection.execute("SELECT 1 FROM chat_turns WHERE session_id IS NULL LIMIT 1").fetchone():
            session_id = connection.execute("INSERT INTO chat_sessions (title) VALUES ('Previous conversation')").lastrowid
            connection.execute("UPDATE chat_turns SET session_id = ? WHERE session_id IS NULL", (session_id,))
        connection.execute("CREATE INDEX IF NOT EXISTS chat_turns_session ON chat_turns(session_id, id)")
