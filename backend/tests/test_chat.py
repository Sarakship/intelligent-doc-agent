import json
from unittest.mock import patch

import numpy as np

from app.services.clarification import assess_request

from .fixtures import DocumentApiTestCase, reply, tool_call


class ChatTests(DocumentApiTestCase):
    def test_agent_clarifies_then_answers_from_a_cited_passage(self):
        self.assess.side_effect = assess_request
        question = "What should I look at in INV-101?"
        self.generate.side_effect = [
            reply(json.dumps({"decision": "clarify", "question": "Which detail of INV-101 should I look up?"})),
            reply(json.dumps({"decision": "proceed", "question": "What are the payment terms in INV-101?"})),
            tool_call("search_documents", "payment terms"),
            reply("INV-101 states Net 45 [1]."),
        ]
        scope = {"document_ids": [self.invoice]}
        response = self.client.post("/api/chat", json={**scope, "question": question})
        self.assertEqual(response.status_code, 201, response.text)
        clarification = response.json()["answer"]
        self.assertTrue(clarification["needs_clarification"])
        self.assertEqual(clarification["tools"], [])
        self.assertEqual(self.generate.call_count, 1)

        with patch("app.services.search.embeddings", side_effect=lambda texts: np.ones((len(texts), 1), dtype="float32")):
            response = self.client.post("/api/chat", json={**scope, "question": "The payment terms"})

        self.assertEqual(response.status_code, 201, response.text)
        answer = response.json()["answer"]
        self.assertFalse(answer["needs_clarification"])
        self.assertEqual(answer["tools"], ["search_documents"])
        self.assertEqual(answer["text"], "INV-101 states Net 45 [1].")
        self.assertEqual([(source["document_id"], source["section"]) for source in answer["sources"]], [
            (self.invoice, "Page 1"),
        ])
        self.assertIn("Payment terms Net 45", answer["sources"][0]["excerpt"])
        routing_context = json.loads(self.generate.call_args_list[1].kwargs["contents"])
        self.assertEqual(routing_context["recent_turns"][0]["question"], question)
