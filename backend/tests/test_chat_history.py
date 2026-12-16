import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.storage import database

from .fixtures import DocumentApiTestCase, reply


class ChatHistoryTests(DocumentApiTestCase):
    def test_saved_turn_loads_after_restart(self):
        # A fresh app instance can load the turn saved in SQLite.
        self.generate.return_value = reply("The contract uses Net 30.")
        response = self.client.post("/api/chat", json={"question": "What are the terms?"})
        self.assertEqual(response.status_code, 201, response.text)
        with TestClient(app) as restarted:
            self.assertEqual(restarted.get("/api/chat").json()["turns"], [response.json()])

    def test_hiding_saved_history_keeps_context(self):
        # Clearing visible messages keeps the previous question available as context.
        self.generate.return_value = reply("Answer")
        first = {"question": "Check invoice terms", "document_ids": [self.invoice]}
        self.assertEqual(self.client.post("/api/chat", json=first).status_code, 201)
        self.assertEqual(self.client.delete("/api/chat/history").status_code, 204)
        with TestClient(app) as restarted:
            self.assertEqual(restarted.get("/api/chat").json(), {"turns": [], "document_ids": [self.invoice]})
            follow_up = {"question": "Can you explain those terms?", "document_ids": [self.invoice]}
            response = restarted.post("/api/chat", json=follow_up)
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(restarted.get("/api/chat").json()["turns"], [response.json()])
        prompt = self.generate.call_args.kwargs["contents"][0].parts[0].text
        self.assertEqual(json.loads(prompt)["recent_turns"], [{"question": first["question"], "answer": "Answer"}])

    def test_restart_chat_excludes_old_context_after_reopening(self):
        # Restart persists an empty conversation and keeps context only from new turns.
        self.generate.return_value = reply("Answer")
        first = {"question": "Check invoice terms", "document_ids": [self.invoice]}
        self.assertEqual(self.client.post("/api/chat", json=first).status_code, 201)
        self.assertEqual(self.client.post("/api/chat/restart").status_code, 204)
        with TestClient(app) as restarted:
            self.assertEqual(restarted.get("/api/chat").json(), {"turns": [], "document_ids": []})
            new = {"question": "What is the invoice total?", "document_ids": [self.invoice]}
            response = restarted.post("/api/chat", json=new)
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(restarted.get("/api/chat").json()["turns"], [response.json()])
            prompt = self.generate.call_args.kwargs["contents"][0].parts[0].text
            self.assertEqual(json.loads(prompt)["recent_turns"], [])
            self.assertEqual(restarted.post("/api/chat", json=first).status_code, 201)
            prompt = self.generate.call_args.kwargs["contents"][0].parts[0].text
            self.assertEqual(json.loads(prompt)["recent_turns"], [])

    def test_migrates_existing_chat_history(self):
        # Old databases keep their messages and can be opened more than once.
        with (
            TemporaryDirectory() as temporary,
            patch.object(database, "DATA_DIR", Path(temporary)),
            patch.object(database, "UPLOAD_DIR", Path(temporary) / "uploads"),
        ):
            with closing(sqlite3.connect(database.path())) as connection, connection:
                connection.execute("""
                    CREATE TABLE chat_turns (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT NOT NULL,
                        answer_json TEXT NOT NULL, scope_json TEXT NOT NULL
                    )
                """)
                connection.execute("INSERT INTO chat_turns (question, answer_json, scope_json) VALUES (?, ?, ?)", (
                    "Old message", json.dumps({"text": "Old answer", "sources": [], "findings": [], "tools": []}),
                    json.dumps([self.invoice]),
                ))
            for _ in range(2):
                with TestClient(app) as migrated:
                    turns = migrated.get("/api/chat").json()["turns"]
                    self.assertEqual([(turn["question"], turn["document_ids"]) for turn in turns], [("Old message", [self.invoice])])
