"""Local semantic search over the section text already stored in SQLite."""

import sqlite3
import sys
from contextlib import closing
from threading import Lock

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from ..storage.database import connect


if sys.platform == "darwin":
    # Avoid a native thread-pool crash during embedding inference in FastAPI workers.
    import torch
    torch.set_num_threads(1)


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_model: SentenceTransformer | None = None
_model_lock = Lock()
_index_lock = Lock()
_index: faiss.IndexFlatIP | None = None
_mapping: list[tuple[str, int]] = []


def model() -> SentenceTransformer:
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                _model = SentenceTransformer(MODEL_NAME)
    return _model


def embeddings(texts: list[str]) -> np.ndarray:
    vectors = model().encode(texts, convert_to_numpy=True, normalize_embeddings=True)
    return np.asarray(vectors, dtype="float32")


def rebuild_index(connection: sqlite3.Connection) -> None:
    global _index, _mapping
    with _index_lock:
        rows = connection.execute(
            "SELECT document_id, position, embedding FROM section_embeddings ORDER BY document_id, position"
        ).fetchall()
        if not rows:
            _index = None
            _mapping = []
            return
        vectors = np.vstack([np.frombuffer(row["embedding"], dtype="float32") for row in rows])
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        _index = index
        _mapping = [(row["document_id"], row["position"]) for row in rows]


def index_document(database_path: str, document_id: str, sections: list[tuple[int, str]]) -> None:
    with closing(connect(database_path)) as connection:
        try:
            vectors = embeddings([text for _, text in sections])
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                exists = connection.execute(
                    "SELECT 1 FROM documents WHERE id = ?", (document_id,)
                ).fetchone()
                if exists is None:
                    return
                connection.execute("DELETE FROM section_embeddings WHERE document_id = ?", (document_id,))
                connection.executemany(
                    "INSERT INTO section_embeddings (document_id, position, embedding) VALUES (?, ?, ?)",
                    ((document_id, position, vector.tobytes()) for (position, _), vector in zip(sections, vectors, strict=True)),
                )
                connection.execute("UPDATE documents SET search_status = 'ready' WHERE id = ?", (document_id,))
        except Exception:
            with connection:
                connection.execute(
                    "UPDATE documents SET search_status = 'failed' WHERE id = ? AND search_status != 'ready'",
                    (document_id,),
                )
            raise
        rebuild_index(connection)


def search(
    database_path: str, query: str, limit: int = 5, document_ids: set[str] | None = None,
) -> list[dict[str, object]]:
    with _index_lock:
        index = _index
        mapping = list(_mapping)
    if index is None:
        return []
    query_vector = embeddings([query])
    candidate_count = index.ntotal if document_ids else min(limit, index.ntotal)
    scores, labels = index.search(query_vector, candidate_count)
    results = []
    with closing(connect(database_path)) as connection:
        for score, label in zip(scores[0], labels[0]):
            if label < 0:
                continue
            document_id, position = mapping[label]
            if document_ids and document_id not in document_ids:
                continue
            row = connection.execute(
                """SELECT d.id, d.filename, s.label, s.text
                   FROM documents d JOIN sections s ON s.document_id = d.id
                   WHERE d.id = ? AND s.position = ?""",
                (document_id, position),
            ).fetchone()
            if row:
                results.append({"document_id": row["id"], "filename": row["filename"], "section": row["label"], "text": row["text"], "score": round(float(score), 3)})
                if len(results) == limit:
                    break
    return results


def index_missing_documents(database_path: str) -> None:
    """Backfill sections from documents saved before semantic search existed."""
    with closing(connect(database_path)) as connection:
        documents = connection.execute(
            """SELECT d.id FROM documents d
               JOIN sections s ON s.document_id = d.id
               LEFT JOIN section_embeddings e ON e.document_id = s.document_id AND e.position = s.position
               WHERE d.status = 'ready' AND (e.document_id IS NULL OR d.search_status != 'ready')
               GROUP BY d.id"""
        ).fetchall()
        batches = []
        for document in documents:
            rows = connection.execute(
                "SELECT position, text FROM sections WHERE document_id = ? ORDER BY position", (document["id"],)
            ).fetchall()
            batches.append((document["id"], [(row["position"], row["text"]) for row in rows]))
    for document_id, sections in batches:
        index_document(database_path, document_id, sections)
