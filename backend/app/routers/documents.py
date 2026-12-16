import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..storage import database
from ..storage.database import connect, load_sections
from ..schemas.extraction import CATEGORY_FIELDS, FIELD_PURPOSES, Category, ExtractionResult
from ..services.intelligence import classify_and_extract
from ..services.gemini import gemini_failure, gemini_model
from ..services.parsing import DocumentError, Section, extract_sections
from ..services.search import index_document, rebuild_index


router = APIRouter(prefix="/documents", tags=["documents"])
logger = logging.getLogger(__name__)
MAX_FILE_SIZE = 10 * 1024**2
MAX_BATCH_SIZE = 5
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class DocumentSummary(BaseModel):
    id: str
    filename: str
    file_type: str
    uploaded_at: str
    size_bytes: int
    status: Literal["ready", "failed"]
    error: str | None
    ai_status: Literal["pending", "ready", "failed"]
    search_status: Literal["pending", "ready", "failed"]
    category: Category | None = None
    summary: str | None = None


class DocumentDetail(DocumentSummary):
    sections: list[Section]
    intelligence: ExtractionResult | None
    attribute_labels: dict[str, str]
    attribute_purposes: dict[str, str]


class CategoryUpdate(BaseModel):
    category: Category


def save_summary(summary: DocumentSummary, sections: list[Section], intelligence: ExtractionResult | None = None) -> None:
    with closing(connect()) as connection, connection:
        connection.execute(
            """INSERT INTO documents (id, filename, file_type, uploaded_at, size_bytes, status, error, ai_status, intelligence_json, search_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (summary.id, summary.filename, summary.file_type, summary.uploaded_at, summary.size_bytes,
             summary.status, summary.error, summary.ai_status,
             intelligence.model_dump_json() if intelligence else None, summary.search_status),
        )
        connection.executemany(
            "INSERT INTO sections (document_id, position, label, text) VALUES (?, ?, ?, ?)",
            ((summary.id, position, section.label, section.text) for position, section in enumerate(sections)),
        )


def extract_intelligence(sections: list[Section], category: Category | None = None) -> ExtractionResult | None:
    text = "\n\n".join(f"{section.label}: {section.text}" for section in sections)
    return classify_and_extract(text, category)


def read_upload(upload: UploadFile, summary: DocumentSummary) -> bytes:
    if summary.file_type not in CONTENT_TYPES:
        raise DocumentError("Unsupported file type. Choose a PDF or DOCX file.")
    if summary.size_bytes > MAX_FILE_SIZE:
        raise DocumentError("This file exceeds the 10 MB limit.")
    contents = upload.file.read(MAX_FILE_SIZE + 1)
    summary.size_bytes = len(contents)
    if len(contents) > MAX_FILE_SIZE:
        raise DocumentError("This file exceeds the 10 MB limit.")
    if not contents:
        raise DocumentError("This file is empty.")
    return contents


def analyze_upload(summary: DocumentSummary, sections: list[Section]) -> ExtractionResult | None:
    try:
        intelligence = extract_intelligence(sections)
    except Exception:
        logger.exception("AI extraction failed for %s", summary.id)
        summary.ai_status = "failed"
        return None
    if intelligence:
        summary.ai_status = "ready"
    return intelligence


def index_upload(summary: DocumentSummary, sections: list[Section]) -> None:
    try:
        index_document(str(database.path()), summary.id, [(position, section.text) for position, section in enumerate(sections)])
        summary.search_status = "ready"
    except Exception:
        logger.exception("Search indexing failed for %s", summary.id)
        with closing(connect()) as connection:
            row = connection.execute("SELECT search_status FROM documents WHERE id = ?", (summary.id,)).fetchone()
        if row is not None:
            summary.search_status = row["search_status"]


def save_failed_upload(summary: DocumentSummary, message: str) -> DocumentSummary:
    summary.status = "failed"
    summary.error = message
    save_summary(summary, [])
    return summary


def process_upload(upload: UploadFile) -> DocumentSummary:
    filename = Path((upload.filename or "Unnamed file").replace("\\", "/")).name
    file_type = Path(filename).suffix.removeprefix(".").lower()
    summary = DocumentSummary(
        id=uuid4().hex,
        filename=filename,
        file_type=file_type,
        uploaded_at=datetime.now(timezone.utc).isoformat(),
        size_bytes=upload.size or 0,
        status="failed",
        error=None,
        ai_status="pending",
        search_status="pending",
    )
    try:
        contents = read_upload(upload, summary)
        sections = extract_sections(file_type, contents)
    except Exception as error:
        if isinstance(error, DocumentError):
            message = str(error)
        else:
            logger.debug("Could not parse upload %s", summary.id, exc_info=True)
            message = f"This {file_type.upper()} could not be read. It may be damaged."
        return save_failed_upload(summary, message)

    path = database.UPLOAD_DIR / f"{summary.id}.{file_type}"
    try:
        path.write_bytes(contents)
        intelligence = analyze_upload(summary, sections)
        summary.status = "ready"
        save_summary(summary, sections, intelligence)
    except (OSError, sqlite3.Error):
        path.unlink(missing_ok=True)
        logger.exception("Could not save upload %s", summary.id)
        return save_failed_upload(summary, "This file could not be saved. Try uploading it again.")

    if intelligence:
        summary.category = intelligence.category
        summary.summary = intelligence.summary
    index_upload(summary, sections)
    return summary


@router.post("", status_code=201)
def upload_documents(files: Annotated[list[UploadFile], File()]) -> list[DocumentSummary]:
    if len(files) > MAX_BATCH_SIZE:
        raise HTTPException(422, "Upload up to five files at a time.")
    return [process_upload(upload) for upload in files]


@router.get("")
def list_documents() -> list[DocumentSummary]:
    with closing(connect()) as connection:
        rows = connection.execute("""
            SELECT id, filename, file_type, uploaded_at, size_bytes, status, error, ai_status, search_status,
                json_extract(intelligence_json, '$.category') AS category,
                json_extract(intelligence_json, '$.summary') AS summary
            FROM documents ORDER BY uploaded_at DESC
        """).fetchall()
    return [DocumentSummary(**row) for row in rows]


@router.get("/{document_id}")
def get_document(document_id: str) -> DocumentDetail:
    with closing(connect()) as connection:
        connection.execute("BEGIN")
        row = connection.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Document not found.")
        sections = load_sections(connection, document_id)
    intelligence = ExtractionResult.from_saved(row["intelligence_json"])
    labels = CATEGORY_FIELDS.get(intelligence.category, {}) if intelligence else {}
    return DocumentDetail(
        **row, sections=sections, intelligence=intelligence,
        category=intelligence.category if intelligence else None,
        summary=intelligence.summary if intelligence else None,
        attribute_labels=labels,
        attribute_purposes={key: FIELD_PURPOSES[key] for key in labels},
    )


@router.get("/{document_id}/original", response_class=FileResponse)
def open_original(document_id: str) -> FileResponse:
    with closing(connect()) as connection:
        row = connection.execute(
            "SELECT id, filename, file_type FROM documents WHERE id = ? AND status = 'ready'",
            (document_id,),
        ).fetchone()
    if row is None or row["file_type"] not in CONTENT_TYPES:
        raise HTTPException(404, "Original document not found.")
    file_type = row["file_type"]
    path = database.UPLOAD_DIR / f"{row['id']}.{file_type}"
    if not path.is_file():
        raise HTTPException(404, "Original document not found.")
    return FileResponse(
        path, media_type=CONTENT_TYPES[file_type], filename=row["filename"],
        content_disposition_type="inline" if file_type == "pdf" else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


def analyze_saved_document(document_id: str, category: Category | None = None, *, refresh: bool = False) -> DocumentDetail:
    document = get_document(document_id)
    if document.status != "ready":
        raise HTTPException(409, "Only readable documents can be analyzed.")
    if document.intelligence is not None and category is None and not refresh:
        return document
    try:
        result = extract_intelligence(document.sections, category)
    except Exception as error:
        logger.warning("AI extraction failed for %s (%s, model=%s, upstream_status=%s)",
                       document_id, type(error).__name__, gemini_model(), getattr(error, "code", None))
        if document.intelligence is None:
            with closing(connect()) as connection, connection:
                connection.execute(
                    "UPDATE documents SET ai_status = 'failed' WHERE id = ? AND intelligence_json IS NULL",
                    (document_id,),
                )
        status, message = gemini_failure(error) or (502, "Document analysis failed. Try again.")
        raise HTTPException(status, message) from error
    if result is None:
        raise HTTPException(503, "Set GEMINI_API_KEY and restart FastAPI to analyze documents.")

    with closing(connect()) as connection, connection:
        expected = document.intelligence.model_dump_json() if document.intelligence else None
        updated = connection.execute(
            """UPDATE documents SET intelligence_json = ?, ai_status = 'ready'
               WHERE id = ? AND intelligence_json IS ?""",
            (result.model_dump_json(), document_id, expected),
        )
    if updated.rowcount == 0:
        get_document(document_id)
        raise HTTPException(409, "The analysis changed. Refresh the document and try again.")
    return get_document(document_id)


@router.post("/{document_id}/analysis")
def retry_analysis(document_id: str, refresh: bool = False) -> DocumentDetail:
    return analyze_saved_document(document_id, refresh=refresh)


@router.patch("/{document_id}/category")
def update_category(document_id: str, update: CategoryUpdate) -> DocumentDetail:
    return analyze_saved_document(document_id, update.category)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str) -> Response:
    path = None
    staged = None
    try:
        with closing(connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "Document not found.")
            if row["status"] == "ready":
                path = database.UPLOAD_DIR / f"{row['id']}.{row['file_type']}"
                if path.exists():
                    staged = path.with_suffix(".deleting")
                    path.rename(staged)
            connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    except (OSError, sqlite3.Error) as error:
        if path is not None and staged is not None and staged.exists():
            staged.rename(path)
        logger.exception("Could not delete upload %s", document_id)
        raise HTTPException(500, "This document could not be deleted. Try again.") from error

    if staged is not None:
        staged.unlink(missing_ok=True)
    with closing(connect()) as connection:
        rebuild_index(connection)
    return Response(status_code=204)
