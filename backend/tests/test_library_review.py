import json

from app.routers.documents import DocumentSummary, save_summary
from app.services.clarification import assess_request
from app.services.library_review import MODEL_DOCUMENT_LIMIT
from app.services.parsing import Section

from .fixtures import DocumentApiTestCase, reply, tool_call


class LibraryReviewTests(DocumentApiTestCase):
    def test_summary_includes_all_uploads_and_reports_partial_coverage(self):
        # Library summaries use the full inventory, including files without saved analysis.
        for index in range(7):
            self.save(f"{index:032x}", f"Note-{index}.pdf", "other", {}, f"Note {index}.")
        for identifier, filename, status in (
            ("d" * 32, "Pending.pdf", "ready"), ("e" * 32, "Unreadable.pdf", "failed"),
        ):
            save_summary(DocumentSummary(
                id=identifier, filename=filename, file_type="pdf", uploaded_at="2026-01-01",
                size_bytes=100, status=status, ai_status="pending", search_status="pending", error=None,
            ), [Section("Page 1", "Readable preview.")] if status == "ready" else [])
        self.generate.return_value = reply("The library contains terms, policies, and notes.")

        response = self.client.post("/api/chat", json={"question": "Summarize all uploaded documents"})

        self.assertEqual(response.status_code, 201, response.text)
        answer = response.json()["answer"]
        self.assertFalse(answer["needs_clarification"])
        self.assertIn("12 (10 analyzed, 1 preview only, 1 unreadable)", answer["text"])
        self.assertIn("The library contains terms", answer["text"])
        self.assess.assert_not_called()
        self.generate.assert_called_once()
        entries = {entry["filename"]: entry for entry in json.loads(self.generate.call_args.kwargs["contents"])["documents"]}
        self.assertEqual(len(entries), 12)
        self.assertEqual(entries["Pending.pdf"]["preview"], "Readable preview.")
        self.assertEqual(entries["Unreadable.pdf"]["status"], "unreadable")
        self.assertIn("Note-6.pdf", entries)

    def test_analysis_uses_rule_findings_only_for_documents_in_scope(self):
        # Python attaches the original evidence to each finding within the selected scope.
        response = self.client.post("/api/chat", json={
            "question": "What discrepancies are there in invoices?",
            "document_ids": [self.invoice, self.contract],
        })

        self.assertEqual(response.status_code, 201, response.text)
        self.generate.assert_not_called()
        answer = response.json()["answer"]
        self.assertEqual({finding["reviewed_document"] for finding in answer["findings"]}, {"Invoice.pdf"})
        self.assertTrue(all(finding["status"] == "verified_discrepancy" for finding in answer["findings"]))
        payment_terms = next(check for check in answer["findings"] if check["check"] == "Payment terms")
        self.assertEqual(payment_terms["status"], "verified_discrepancy")
        lookup = {source["number"]: source["filename"] for source in answer["sources"]}
        self.assertEqual(set(lookup.values()), {"Invoice.pdf", "Contract.pdf"})
        self.assertEqual([lookup[number] for number in payment_terms["citations"]], ["Invoice.pdf", "Contract.pdf"])

    def test_missing_policy_threshold_does_not_borrow_another_findings_citations(self):
        # Removing the contract rule leaves its finding uncited even when other evidence exists.
        self.assertEqual(self.client.delete(f"/api/documents/{self.policy}").status_code, 204)
        self.save(self.policy, "Invoice-Policy.pdf", "business_policy", {
            "policy_name": "Invoice approval", "invoice_approval_threshold": 10000, "currency": "USD",
        }, "Invoices over USD 10,000 require approval before payment.")
        response = self.client.post("/api/chat", json={"question": "What approval issues are there across the library?"})

        self.assertEqual(response.status_code, 201, response.text)
        self.generate.assert_not_called()
        answer = response.json()["answer"]
        contract = next(finding for finding in answer["findings"] if finding["reviewed_document"] == "Contract.pdf")
        invoice = next(finding for finding in answer["findings"] if finding["check"] == "Invoice approval")
        self.assertIn("contract approval limit is missing or unclear in Invoice-Policy.pdf", contract["message"])
        self.assertEqual(contract["citations"], [])
        self.assertIsNone(contract["review_action"])
        self.assertEqual(invoice["status"], "potential_risk")
        lookup = {source["number"]: source["filename"] for source in answer["sources"]}
        self.assertEqual([lookup[number] for number in invoice["citations"]], ["Invoice.pdf", "Invoice-Policy.pdf"])
        self.assertEqual(set(lookup), {number for finding in answer["findings"] for number in finding["citations"]})

    def test_assessment_can_route_an_overview_request_with_no_explicit_scope_phrase(self):
        # Gemini can route a natural library question through the same review path.
        self.assess.side_effect = assess_request
        self.generate.side_effect = [
            reply(json.dumps({"decision": "proceed", "question": "Give an overview of the uploaded files.", "library_mode": "summary"})),
            reply("Here is an overview of the library."),
        ]
        response = self.client.post("/api/chat", json={"question": "What have I uploaded so far?"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertIn("3 (3 analyzed)", response.json()["answer"]["text"])
        self.assertEqual(self.generate.call_count, 2)

    def test_contract_requests_use_only_contracts(self):
        # The list, summary, and normal lookup paths honor the requested type.
        response = self.client.post("/api/chat", json={"question": "Show me only the contracts"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["answer"]["text"], "- Contract.pdf")
        self.generate.assert_not_called()

        self.generate.return_value = reply("The contract states Net 30.")
        response = self.client.post("/api/chat", json={"question": "Summarize the contracts"})
        self.assertEqual(response.status_code, 201, response.text)
        entries = json.loads(self.generate.call_args.kwargs["contents"])["documents"]
        self.assertEqual([entry["filename"] for entry in entries], ["Contract.pdf"])

        self.generate.side_effect = [tool_call("get_metadata", ""), reply("The contract states Net 30.")]
        response = self.client.post("/api/chat", json={"question": "What are the payment terms for contracts?"})
        self.assertEqual(response.status_code, 201, response.text)
        result = self.generate.call_args.kwargs["contents"][-1].parts[0].function_response.response
        self.assertEqual([entry["filename"] for entry in result["documents"]], ["Contract.pdf"])

    def test_missing_information_does_not_report_other_issues(self):
        # A document with a known mismatch still returns only its missing fields.
        response = self.client.post("/api/chat", json={"question": "What information is missing from Invoice.pdf?"})
        self.assertEqual(response.status_code, 201, response.text)
        answer = response.json()["answer"]
        self.assertEqual({item["check"] for item in answer["findings"]}, {"Invoice date", "Customer"})
        self.assertEqual({item["reviewed_document_id"] for item in answer["findings"]}, {self.invoice})
        self.assertEqual(answer["sources"], [])
        self.generate.assert_not_called()

    def test_large_library_uses_saved_summaries_without_excluding_files(self):
        # Large requests still cover all files without a large Gemini request.
        for index in range(MODEL_DOCUMENT_LIMIT):
            self.save(f"{index:032x}", f"File-{index}.pdf", "other", {}, "Sample text.")
        response = self.client.post("/api/chat", json={"question": "Summarize every file"})

        self.assertEqual(response.status_code, 201, response.text)
        self.generate.assert_not_called()
        text = response.json()["answer"]["text"]
        self.assertIn(f"{MODEL_DOCUMENT_LIMIT + 3} ({MODEL_DOCUMENT_LIMIT + 3} analyzed)", text)
        self.assertIn("**File-0.pdf**", text)
        self.assertIn(f"**File-{MODEL_DOCUMENT_LIMIT - 1}.pdf**", text)

    def test_mandatory_review_includes_extractor_flags_across_categories(self):
        self.save("e" * 32, "Order.pdf", "purchase_order", {
            "purchase_order_id": "PO-42", "amount": 20, "vendor": "Vendor", "issue_date": "2025-04-01",
        }, "Order total 20", missing_information=["currency"])
        answer = self.client.post("/api/chat", json={
            "question": "Identify documents with missing mandatory information",
        }).json()["answer"]
        self.assertIn("4 (4 analyzed)", answer["text"])
        self.assertEqual({f["reviewed_document"] for f in answer["findings"]},
                         {"Invoice.pdf", "Contract.pdf", "Order.pdf"})

    def test_party_filter_preserves_partial_names_and_word_boundaries(self):
        for i, name in enumerate(["BlueWater Marine", "Blue Water Supply", "Deepblue Water"]):
            self.save(f"{i:032x}", f"Agreement-{i}.pdf", "contract", {"customer": name}, name)
        from app.services.clarification import RequestAssessment
        self.assess.side_effect = None
        question = "Summarize contracts for Blue Water"
        self.assess.return_value = RequestAssessment(decision="proceed", question=question,
                                                     library_mode="summary", entity="Blue Water")
        self.generate.return_value = reply("Two agreements.")
        self.client.post("/api/chat", json={"question": question}).raise_for_status()
        entries = json.loads(self.generate.call_args.kwargs["contents"])["documents"]
        self.assertEqual({e["filename"] for e in entries}, {"Agreement-0.pdf", "Agreement-1.pdf"})

    def test_document_id_is_resolved_even_when_router_labels_it_a_party(self):
        from app.services.clarification import RequestAssessment
        question = "What is the value of contract C-101?"
        self.assess.side_effect = None
        self.assess.return_value = RequestAssessment(decision="proceed", question=question, entity="C-101")
        self.generate.side_effect = [tool_call("get_metadata", "C-101"), reply("60,000 USD.")]
        answer = self.client.post("/api/chat", json={"question": question}).json()["answer"]
        self.assertEqual(answer["tools"], ["get_metadata"])
        result = self.generate.call_args.kwargs["contents"][-1].parts[0].function_response.response
        self.assertEqual([d["filename"] for d in result["documents"]], ["Contract.pdf"])

    def test_scoped_approval_policy_requires_customer_coverage(self):
        self.client.delete(f"/api/documents/{self.policy}").raise_for_status()
        self.save(self.policy, "Procurement.docx", "business_policy", {
            "applicable_entities": "Alder Research", "currency": "USD",
            "contract_approval_threshold": 5000,
        }, "Contracts over USD 5,000 require written approval.")
        for i, customer in enumerate(("Alder Research", "Summit Supply")):
            self.save(f"{i:032x}", f"Agreement-{i}.pdf", "contract", {
                "customer": customer, "contract_value": 8000, "currency": "USD",
            }, f"Agreement with {customer} totaling USD 8,000.")
        answer = self.client.post("/api/chat", json={"question": "Which contracts need approval?"}).json()["answer"]
        statuses = {f["reviewed_document"]: f["status"] for f in answer["findings"]}
        self.assertEqual(statuses["Agreement-0.pdf"], "potential_risk")
        self.assertEqual(statuses["Agreement-1.pdf"], "cannot_validate")
        self.assertIn("Contracts requiring extra approval: Agreement-0.pdf.", answer["text"])

    def test_contract_compliance_excludes_policy_findings(self):
        from app.services.clarification import RequestAssessment
        question = "Review invoices against their associated contracts."
        self.assess.side_effect = None
        self.assess.return_value = RequestAssessment(decision="proceed", question=question, library_mode="analysis")
        answer = self.client.post("/api/chat", json={"question": question}).json()["answer"]
        self.assertEqual({f["check"] for f in answer["findings"]}, {"Payment terms", "Invoice amount limit"})
        self.assertIn("Verified contract discrepancies: Invoice.pdf", answer["text"])
