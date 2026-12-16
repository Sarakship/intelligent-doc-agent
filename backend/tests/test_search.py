from unittest.mock import patch

import numpy as np

from .fixtures import DocumentApiTestCase, reply, tool_call


class SearchTests(DocumentApiTestCase):
    def test_search_returns_source_and_rejects_unknown_tool(self):
        # The agent ignores unknown tools and cites the indexed source it retrieved.
        self.generate.side_effect = [tool_call("unknown", ""), tool_call("search_documents", "terms"), reply("Net 30 [1].")]

        def fixture_embeddings(texts):
            return np.array([[0, 1] if "Per-invoice" in text else [1, 0] for text in texts], dtype="float32")

        with patch("app.services.search.embeddings", side_effect=fixture_embeddings):
            response = self.client.post("/api/chat", json={"question": "What are the terms?", "document_ids": [self.contract]})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(self.generate.call_count, 3)
        self.assertEqual(response.json()["answer"]["tools"], ["search_documents"])
        sources = response.json()["answer"]["sources"]
        self.assertEqual([(source["document_id"], source["section"]) for source in sources], [(self.contract, "Page 1")])
