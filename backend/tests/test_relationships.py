import json

from app.services.clarification import RequestAssessment

from .fixtures import DocumentApiTestCase, reply


class RelationshipTests(DocumentApiTestCase):
    def test_reference_is_not_used_as_output_category(self):
        question = "What else links to the approval policy?"
        self.assess.side_effect = None
        self.assess.return_value = RequestAssessment(decision="proceed", question=question,
            category="business_policy", library_mode="list", relationship_reference="Approval policy")
        self.generate.return_value = reply(json.dumps({"connections": [
            {"document_id": self.invoice, "reason": "The invoice exceeds the invoice threshold.",
             "reference_quote": "Invoices above USD 10,000.00", "document_quote": "Total USD 12,000.00"},
            {"document_id": self.contract, "reason": "Unsupported", "reference_quote": "Invalid quotation.",
             "document_quote": "Invalid quotation."},
        ]}))
        answer = self.client.post("/api/chat", json={"question": question}).json()["answer"]
        self.assertIn("Invoice.pdf", answer["text"])
        self.assertNotIn("Unsupported", answer["text"])
        self.assertEqual({c["document_id"] for c in answer["sources"]}, {self.invoice, self.policy})

    def test_selected_documents_bound_candidate_search(self):
        q = "What other files refer to Invoice.pdf?"
        self.assess.side_effect = None
        self.assess.return_value = RequestAssessment(decision="proceed", question=q, relationship_reference="Invoice.pdf")
        answer = self.client.post("/api/chat", json={"question": q, "document_ids": [self.invoice]}).json()["answer"]
        self.assertIn("no supported connection", answer["text"])
        self.generate.assert_not_called()

    def test_scoped_policy_links_named_organization_without_threshold_test(self):
        self.save("e"*32, "Remote-Policy.docx", "business_policy", {
            "applicable_entities": "Meadow Works", "policy_name": "Remote policy",
        }, "This policy covers Meadow Works. Invoices over USD 10 require approval.")
        self.save("f"*32, "Order.pdf", "purchase_order", {"vendor": "Meadow Works"},
                  "Purchase order for Meadow Works, USD 5.")
        q = "Which files have a connection to the remote policy?"
        self.assess.side_effect = None
        self.assess.return_value = RequestAssessment(decision="proceed", question=q,
            relationship_reference="remote policy", all_relationships=True)
        answer = self.client.post("/api/chat", json={"question": q}).json()["answer"]
        self.assertIn("Order.pdf", answer["text"])
        self.assertNotIn("Invoice.pdf", answer["text"])
        self.generate.assert_not_called()

    def test_outgoing_reference_uses_source_document_and_returns_requested_type(self):
        q = "Which agreement does INV-101 refer to?"
        self.assess.side_effect = None
        self.assess.return_value = RequestAssessment(decision="proceed", question=q,
            relationship_reference="INV-101", relationship_category="contract", reference_direction="outgoing")
        answer = self.client.post("/api/chat", json={"question": q}).json()["answer"]
        self.assertIn("Contract.pdf", answer["text"])
        self.assertIn("C-101", answer["text"])
        self.assertEqual({c["document_id"] for c in answer["sources"]}, {self.invoice, self.contract})
