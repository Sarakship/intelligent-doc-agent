import json

from google.genai import errors

from .fixtures import DocumentApiTestCase, reply, tool_call


class ChatTests(DocumentApiTestCase):
    def test_validation_returns_findings_and_sources(self):
        # The chat response includes the validation results and the documents they came from.
        self.generate.side_effect = [
            tool_call("get_metadata", "INV-101"),
            tool_call("validate_documents", "INV-101"),
            reply("The contract checks found discrepancies [1] [2]. The policy requires approval [3]."),
        ]
        response = self.client.post("/api/chat", json={"question": "Does INV-101 comply?"})
        self.assertEqual(response.status_code, 201, response.text)
        turn = response.json()
        self.assertEqual(turn["answer"]["tools"], ["get_metadata", "validate_documents"])
        self.assertEqual([item["status"] for item in turn["answer"]["findings"]], [
            "verified_discrepancy", "verified_discrepancy", "potential_risk",
        ])
        self.assertEqual({source["document_id"] for source in turn["answer"]["sources"]}, {
            self.invoice, self.contract, self.policy,
        })

    def test_ambiguous_invoice_question_asks_which_then_uses_the_reply(self):
        # A singular invoice request waits for the user to choose an invoice.
        second_invoice = "d" * 32
        self.save(second_invoice, "Invoice-102.pdf", "invoice", {
            "invoice_id": "INV-102", "contract_id": "C-101", "invoice_amount": 3000,
            "payment_terms": "Net 30", "currency": "USD",
        }, "Invoice INV-102 for contract C-101. Total USD 3,000.00. Payment terms Net 30.")
        scope = [self.invoice, second_invoice, self.contract, self.policy]
        response = self.client.post("/api/chat", json={
            "question": "Does the invoice comply with its contract and our approval policy?",
            "document_ids": scope,
        })
        self.assertEqual(response.status_code, 201, response.text)
        answer = response.json()["answer"]
        self.assertIn("Which invoice should I check?", answer["text"])
        self.assertIn("INV-101", answer["text"])
        self.assertIn("INV-102", answer["text"])
        self.assertEqual(answer["findings"], [])

        response = self.client.post("/api/chat", json={"question": "INV-101", "document_ids": scope})
        self.assertEqual(response.status_code, 201, response.text)
        answer = response.json()["answer"]
        self.assertIn("Invoice terms are Net 45. Contract terms are Net 30.", answer["text"])
        self.assertEqual(answer["tools"], ["validate_documents"])
        self.assertEqual({source["document_id"] for source in answer["sources"]}, {self.invoice, self.contract, self.policy})
        self.generate.assert_not_called()


    def test_validated_findings_supply_the_answer_when_gemini_returns_no_text(self):
        # Completed findings supply a usable answer when Gemini returns no final text.
        self.generate.side_effect = [tool_call("validate_documents", "INV-101"), reply("")]
        response = self.client.post("/api/chat", json={"question": "Does INV-101 comply?"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertIn("Invoice terms are Net 45. Contract terms are Net 30.", response.json()["answer"]["text"])
        self.assertTrue(response.json()["answer"]["findings"])


    def test_contract_to_invoice_asks_which_linked_invoice_and_stays_on_topic(self):
        # Clarification offers only linked invoices and keeps policy out of the comparison.
        self.save("d" * 32, "Invoice-102.pdf", "invoice", {
            "invoice_id": "INV-102", "contract_id": "C-101", "invoice_amount": 3000,
            "payment_terms": "Net 15", "currency": "USD",
        }, "Invoice INV-102 for contract C-101. Total USD 3,000.00. Payment terms Net 15.")
        self.save("e" * 32, "Invoice-103.pdf", "invoice", {
            "invoice_id": "INV-103", "invoice_amount": 800, "currency": "USD",
        }, "Invoice INV-103. Total USD 800.00.")
        response = self.client.post("/api/chat", json={"question": "Does the contract comply with its invoice"})
        self.assertEqual(response.status_code, 201, response.text)
        answer = response.json()["answer"]
        self.assertIn("Which invoice should I check?", answer["text"])
        self.assertIn("INV-101", answer["text"])
        self.assertIn("INV-102", answer["text"])
        self.assertNotIn("INV-103", answer["text"])
        self.assertTrue(answer["needs_clarification"])
        self.assertEqual(answer["findings"], [])
        self.assertEqual(answer["tools"], [])

        response = self.client.post("/api/chat", json={"question": "INV-102"})
        self.assertEqual(response.status_code, 201, response.text)
        answer = response.json()["answer"]
        self.assertIn("Invoice terms are Net 15. Contract terms are Net 30.", answer["text"])
        self.assertEqual([item["check"] for item in answer["findings"]], ["Payment terms", "Invoice amount limit"])
        self.assertEqual({source["filename"] for source in answer["sources"]}, {"Invoice-102.pdf", "Contract.pdf"})
        self.generate.assert_not_called()


    def test_scope_excludes_unselected_contract_and_policy(self):
        # An explicitly scoped API request may only use the documents it includes.
        self.generate.side_effect = [tool_call("validate_documents", "INV-101"), reply("Select the contract and policy.")]
        response = self.client.post("/api/chat", json={"question": "Check this invoice", "document_ids": [self.invoice]})
        self.assertEqual(response.status_code, 201, response.text)
        turn = response.json()
        self.assertEqual(turn["document_ids"], [self.invoice])
        self.assertTrue(all(item["status"] == "cannot_validate" for item in turn["answer"]["findings"]))
        self.assertEqual([item["check"] for item in turn["answer"]["findings"]], ["Matching contract", "Invoice approval"])
        self.assertIn("missing from this review", turn["answer"]["findings"][0]["message"])
        self.assertEqual(turn["answer"]["findings"][0]["review_action"], "Please check that contract C-101 is available for review.")
        self.assertEqual(turn["answer"]["sources"], [])


    def test_provider_errors_return_clear_messages_without_saving_turns(self):
        for status, provider_status, message in (
            (502, None, "Chat could not finish the request."),
            (429, "RESOURCE_EXHAUSTED", "Gemini’s request limit was reached."),
            (503, "UNAVAILABLE", "Gemini is temporarily unavailable."),
            (504, "DEADLINE_EXCEEDED", "Gemini took too long to respond."),
        ):
            with self.subTest(status=status):
                if provider_status is None:
                    self.generate.side_effect = RuntimeError("provider unavailable")
                else:
                    self.generate.side_effect = errors.APIError(
                        status, {"error": {"code": status, "status": provider_status, "message": "Provider error"}},
                    )
                response = self.client.post("/api/chat", json={"question": "Does INV-101 comply?"})
                self.assertEqual(response.status_code, status, response.text)
                self.assertIn(message, response.json()["detail"])
                self.assertEqual(self.client.get("/api/chat").json()["turns"], [])
