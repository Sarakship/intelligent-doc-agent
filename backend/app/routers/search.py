import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..storage import database
from ..services.search import index_missing_documents, search


router = APIRouter(prefix="/search", tags=["search"])
logger = logging.getLogger(__name__)


class SearchResult(BaseModel):
    document_id: str
    filename: str
    section: str
    text: str
    score: float


@router.get("", response_model=list[SearchResult])
def search_documents(q: str, limit: int = 5) -> list[SearchResult]:
    query = q.strip()
    if len(query) < 2:
        raise HTTPException(422, "Search for at least two characters.")
    if not 1 <= limit <= 10:
        raise HTTPException(422, "Limit must be between 1 and 10.")
    try:
        index_missing_documents(str(database.path()))
    except Exception:
        logger.exception("Search backfill failed")
        raise HTTPException(503, "Search indexing is not available. Check the backend logs.")
    return [SearchResult(**result) for result in search(str(database.path()), query, limit)]
