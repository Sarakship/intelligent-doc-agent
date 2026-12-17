import json
import logging
from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints

from ..storage import database
from ..services.agent import Answer, run_agent
from ..services.gemini import gemini_api_key, gemini_failure, gemini_model
from ..storage.database import connect


router = APIRouter(prefix="/chat", tags=["chat"])
# Use Uvicorn's logger so tool usage appears at the default server log level.
logger = logging.getLogger("uvicorn.error").getChild("chat")


class ChatRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    document_ids: list[Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]] = Field(
        default_factory=list, max_length=12
    )


class ChatTurn(BaseModel):
    id: int
    question: str
    answer: Answer
    document_ids: list[str]


class ChatHistory(BaseModel):
    turns: list[ChatTurn]
    document_ids: list[str]


def active_chat(connection):
    # Keep the original conversation when upgrading from the multi-chat UI.
    return connection.execute("""
        SELECT id, history_hidden_through, context_hidden_through FROM chat_sessions
        WHERE EXISTS (SELECT 1 FROM chat_turns WHERE session_id = chat_sessions.id)
        ORDER BY id LIMIT 1
    """).fetchone()


def turn_context(row) -> dict:
    answer = json.loads(row["answer_json"])
    context = {"question": row["question"], "answer": answer["text"][:1500]}
    if answer.get("needs_clarification"):
        context["needs_clarification"] = True
        if pending := answer.get("pending_document_request"):
            context["pending_document_request"] = pending
    return context


@router.get("")
def chat_history() -> ChatHistory:
    with closing(connect()) as connection:
        connection.execute("BEGIN")
        chat = active_chat(connection)
        if chat is None:
            return ChatHistory(turns=[], document_ids=[])
        rows = connection.execute(
            "SELECT * FROM chat_turns WHERE session_id = ? ORDER BY id DESC LIMIT 30", (chat["id"],)
        ).fetchall()
    turns = [
        ChatTurn(id=row["id"], question=row["question"], answer=Answer.model_validate_json(row["answer_json"]),
                 document_ids=json.loads(row["scope_json"]))
        for row in reversed(rows) if row["id"] > chat["history_hidden_through"]
    ]
    document_ids = json.loads(rows[0]["scope_json"]) if rows[0]["id"] > chat["context_hidden_through"] else []
    return ChatHistory(turns=turns, document_ids=document_ids)


@router.delete("/history", status_code=204)
def clear_saved_history() -> Response:
    with closing(connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        chat = active_chat(connection)
        if chat is not None:
            connection.execute("""
                UPDATE chat_sessions SET history_hidden_through =
                    (SELECT MAX(id) FROM chat_turns WHERE session_id = chat_sessions.id)
                WHERE id = ?
            """, (chat["id"],))
    return Response(status_code=204)


@router.post("/restart", status_code=204)
def restart_chat() -> Response:
    with closing(connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        chat = active_chat(connection)
        if chat is not None:
            last_turn = connection.execute(
                "SELECT MAX(id) FROM chat_turns WHERE session_id = ?", (chat["id"],)
            ).fetchone()[0]
            connection.execute(
                "UPDATE chat_sessions SET history_hidden_through = ?, context_hidden_through = ? WHERE id = ?",
                (last_turn, last_turn, chat["id"]),
            )
    return Response(status_code=204)


@router.post("", status_code=201)
def send_chat_message(request: ChatRequest) -> ChatTurn:
    api_key = gemini_api_key()
    if not api_key:
        raise HTTPException(503, "Set GEMINI_API_KEY and restart FastAPI to use chat.")
    document_ids = sorted(set(request.document_ids))
    with closing(connect()) as connection:
        connection.execute("BEGIN")
        chat = active_chat(connection)
        session_id = chat["id"] if chat else None
        context_start = chat["context_hidden_through"] if chat else 0
        recent = connection.execute(
            "SELECT * FROM chat_turns WHERE session_id = ? ORDER BY id DESC LIMIT 1", (session_id,)
        ).fetchall()
        ready_ids = {row["id"] for row in connection.execute("SELECT id FROM documents WHERE status = 'ready'")}
    if set(document_ids) - ready_ids:
        raise HTTPException(409, "A selected document is unavailable. Update the selection and try again.")
    history = [
        turn_context(row) for row in reversed(recent)
        if row["id"] > context_start and json.loads(row["scope_json"]) == document_ids
    ]
    try:
        answer = run_agent(connect, str(database.path()), api_key, request.question, document_ids, history)
    except Exception as error:
        logger.warning("Chat request failed (%s, model=%s, upstream_status=%s)",
                       type(error).__name__, gemini_model(), getattr(error, "code", None))
        status, message = gemini_failure(error) or (502, "Chat could not finish the request. Try again.")
        raise HTTPException(status, message) from error
    with closing(connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        current = active_chat(connection)
        if session_id is None:
            if current is not None:
                raise HTTPException(409, "The conversation changed. Reopen the chat and try again.")
            session_id = connection.execute("INSERT INTO chat_sessions DEFAULT VALUES").lastrowid
        elif current is None or current["id"] != session_id or current["context_hidden_through"] != context_start:
            raise HTTPException(409, "The conversation was restarted. Send your message again.")
        latest = connection.execute("SELECT MAX(id) FROM chat_turns WHERE session_id = ?", (session_id,)).fetchone()[0]
        if latest != (recent[0]["id"] if recent else None):
            raise HTTPException(409, "The conversation changed. Reopen the chat and try again.")
        turn_id = connection.execute(
            "INSERT INTO chat_turns (question, answer_json, scope_json, session_id) VALUES (?, ?, ?, ?)",
            (request.question, answer.model_dump_json(), json.dumps(document_ids), session_id),
        ).lastrowid
    logger.info("Chat turn %s tools used: %s", turn_id, ", ".join(answer.tools) or "none")
    return ChatTurn(id=turn_id, question=request.question, answer=answer, document_ids=document_ids)
