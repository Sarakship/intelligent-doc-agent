from contextlib import asynccontextmanager, closing

from fastapi import FastAPI

from .services.gemini import gemini_api_key
from .services.search import rebuild_index
from .storage import database
from .routers import chat, dashboard, documents, search


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with closing(database.connect()) as connection:
        database.initialize(connection)
        rebuild_index(connection)
    yield


app = FastAPI(title="Document Intelligence", lifespan=lifespan)
app.include_router(documents.router, prefix="/api")
app.include_router(search.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")


@app.get("/api/health")
def health() -> dict[str, bool | str]:
    return {"status": "ok", "gemini_configured": bool(gemini_api_key())}
