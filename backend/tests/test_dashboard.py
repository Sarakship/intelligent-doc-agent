from app.routers.documents import DocumentSummary, save_summary
from app.schemas.extraction import ExtractionResult
from app.services.parsing import Section

from .fixtures import DocumentApiTestCase, reply, tool_call


class DashboardTests(DocumentApiTestCase):
    def test_dashboard_counts_ready_documents(self):
        # The dashboard counts each analyzed fixture by category and status.
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 200, response.text)
        dashboard = response.json()
        self.assertEqual(dashboard["total_documents"], 3)
        self.assertEqual(dashboard["categories"], {"invoice": 1, "contract": 1, "business_policy": 1})
        self.assertEqual(dashboard["processing"], {"ready": 3})
        self.assertEqual(dashboard["analysis"], {"ready": 3})

    def test_dashboard_can_show_one_document_with_evidence(self):
        # The document view shows only that contract's finding and its source excerpts.
        dashboard = self.client.get("/api/dashboard").json()
        contract_finding = next(item for item in dashboard["findings"] if item["document_id"] == self.contract)
        self.assertEqual(contract_finding["status"], "potential_risk")
        self.assertIn("contracts over USD 50,000", contract_finding["message"])
        self.assertIn("Please check whether approval was recorded", contract_finding["review_action"])
        self.assertEqual([source["document_id"] for source in contract_finding["sources"]], [self.contract, self.policy])
        scoped = self.client.get("/api/dashboard", params={"document_id": self.contract}).json()
        self.assertEqual(scoped["findings"], [item for item in dashboard["findings"] if item["document_id"] == self.contract])
        self.assertEqual([item["document_id"] for item in scoped["review"]], [self.contract])
        self.assertEqual(self.client.get("/api/dashboard", params={"document_id": "missing"}).status_code, 404)
        self.assertEqual(len(dashboard["review"]), 2)
        self.generate.assert_not_called()

    def test_dashboard_and_chat_show_the_same_contract_rule(self):
        # The two screens explain the same approval rule.
        scoped = self.client.get("/api/dashboard", params={"document_id": self.contract}).json()
        contract_finding = scoped["findings"][0]
        self.generate.side_effect = [tool_call("validate_documents", "C-101"), reply("Approval is required.")]
        chat = self.client.post("/api/chat", json={"question": "Check contract C-101 for approval."})
        self.assertEqual(chat.status_code, 201, chat.text)
        self.assertEqual(chat.json()["answer"]["findings"][0]["message"], contract_finding["message"])

    def test_deleting_policy_removes_its_evidence(self):
        # Removing the policy changes the approval result on the next dashboard request.
        self.assertEqual(self.client.delete("/api/documents/" + self.policy).status_code, 204)
        dashboard = self.client.get("/api/dashboard").json()
        self.assertEqual(dashboard["total_documents"], 2)
        contract_finding = next(item for item in dashboard["findings"] if item["document_id"] == self.contract)
        self.assertEqual(contract_finding["status"], "cannot_validate")
        self.assertEqual(contract_finding["sources"], [])
        self.assertEqual(contract_finding["check"], "Does this contract need extra approval?")
        self.assertIn("contract approval policy is missing", contract_finding["message"])
        self.assertIn("needed to determine when extra approval is required", contract_finding["message"])
        self.assertEqual(contract_finding["review_action"], "Please check which company policy covers contract approvals.")

    def test_contract_approval_explains_which_policy_to_use(self):
        # The reviewer gets a different instruction for multiple policies and a policy with no rule.
        other_policy = "d" * 32
        self.save(other_policy, "Expense policy.pdf", "business_policy", {
            "policy_name": "Expense policy", "requirements": "Keep expense receipts.",
        }, "Keep expense receipts.")

        def finding():
            return self.client.get("/api/dashboard", params={"document_id": self.contract}).json()["findings"][0]

        self.assertIn("applicable policy is unclear", finding()["message"])
        self.assertEqual(finding()["review_action"], "Please check which policy covers this contract.")
        self.assertEqual(self.client.delete("/api/documents/" + self.policy).status_code, 204)
        self.assertEqual(finding()["status"], "cannot_validate")
        self.assertIn("contract approval limit is missing or unclear in Expense policy.pdf", finding()["message"])


    def test_invoice_policy_violation_requires_explicit_payment_evidence(self):
        # An explicit violation has source text and conflicting approval data stays uncertain.
        self.assertEqual(self.client.delete("/api/documents/" + self.policy).status_code, 204)
        policy_text = "Invoices over USD 1,000 require approval before payment."
        self.save(self.policy, "Approval policy.pdf", "business_policy", {
            "policy_name": "Approval policy", "invoice_approval_threshold": 1000, "currency": "USD",
            "requirements": policy_text,
        }, policy_text)
        attributes = {"contract_id": "C-101", "customer": "Example Co", "invoice_amount": 1200,
                      "payment_terms": "Net 30", "currency": "USD"}
        for document_id, invoice_id, payment_statuses in (
            ("e" * 32, "INV-201", "Payment status: Paid without approval."),
            ("f" * 32, "INV-202", "Payment status: Paid without approval.\nPayment status: Approved."),
        ):
            summary = DocumentSummary(
                id=document_id, filename=f"{invoice_id}.pdf", file_type="pdf", uploaded_at="2026-12-13",
                size_bytes=100, status="ready", ai_status="ready", search_status="pending", error=None,
            )
            analysis = ExtractionResult(category="invoice", summary=invoice_id, rationale="Test fixture",
                                        attributes={**attributes, "invoice_id": invoice_id})
            save_summary(summary, [
                Section("Page 1", f"Invoice {invoice_id} for contract C-101. Total USD 1,200.00. Payment terms Net 30."),
                Section("Page 2", payment_statuses),
            ], analysis)

        confirmed = self.client.get("/api/dashboard", params={"document_id": "e" * 32}).json()["findings"]
        self.assertEqual([(item["check"], item["status"]) for item in confirmed], [("Invoice approval", "policy_violation")])
        self.assertIn(("e" * 32, "Page 2", "Payment status: Paid without approval."), [
            (source["document_id"], source["section"], source["excerpt"]) for source in confirmed[0]["sources"]
        ])
        self.assertTrue(any("approval before payment" in source["excerpt"] for source in confirmed[0]["sources"]))
        uncertain = self.client.get("/api/dashboard", params={"document_id": "f" * 32}).json()["findings"]
        self.assertEqual([(item["check"], item["status"]) for item in uncertain], [("Invoice approval", "potential_risk")])


    def test_dashboard_lists_failed_and_unanalyzed_uploads(self):
        # Failed uploads and pending analysis have distinct review actions.
        failed = self.client.post("/api/documents", files={"files": ("bad.pdf", b"broken")}).json()[0]
        pending = DocumentSummary(
            id="d" * 32, filename="Pending.pdf", file_type="pdf", uploaded_at="2026-12-13", size_bytes=10,
            status="ready", ai_status="pending", search_status="pending", error=None,
        )
        save_summary(pending, [Section("Page 1", "Awaiting analysis.")])
        dashboard = self.client.get("/api/dashboard").json()
        self.assertEqual(dashboard["processing"], {"ready": 4, "failed": 1})
        self.assertEqual(dashboard["categories"]["unclassified"], 1)
        by_id = {item["document_id"]: item for item in dashboard["review"]}
        self.assertEqual(by_id[failed["id"]]["reasons"], [failed["error"]])
        self.assertEqual(by_id[failed["id"]]["action"], "upload")
        self.assertEqual(by_id[pending.id]["reasons"], ["Analysis is pending."])
        self.assertEqual(by_id[pending.id]["action"], "analyze")


    def test_dashboard_ignores_unrelated_legacy_field_notes(self):
        # Legacy fields from other categories do not create a review item.
        document_id = "e" * 32
        self.save(document_id, "Policy addendum.pdf", "business_policy", {
            "policy_name": "Policy addendum", "requirements": "Keep approval records",
        }, "Policy addendum. Keep approval records.", ["contract_id", "start_date", "invoice_amount"])
        review = self.client.get("/api/dashboard").json()["review"]
        self.assertNotIn(document_id, {item["document_id"] for item in review})
