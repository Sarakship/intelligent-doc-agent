import json
from unittest.mock import patch

import pymupdf

from .fixtures import DocumentApiTestCase, reply


class DocumentTests(DocumentApiTestCase):
    def test_upload_keeps_original_available_after_analysis_failure(self):
        # A provider outage leaves the readable original and extracted sections available.
        with pymupdf.open() as file:
            page = file.new_page()
            page.insert_text((72, 72), "Invoice INV-102")
            contents = file.tobytes()
        self.generate.side_effect = RuntimeError("provider unavailable")
        with patch("app.routers.documents.index_document"):
            response = self.client.post("/api/documents", files={"files": ("new.pdf", contents, "application/pdf")})

        self.assertEqual(response.status_code, 201, response.text)
        uploaded = response.json()[0]
        self.assertEqual((uploaded["status"], uploaded["ai_status"]), ("ready", "failed"))
        endpoint = f"/api/documents/{uploaded['id']}"
        self.assertIn("Invoice INV-102", self.client.get(endpoint).json()["sections"][0]["text"])
        self.assertEqual(self.client.get(f"{endpoint}/original").content, contents)

    def test_existing_analysis_is_reused(self):
        # Reading existing analysis does not call Gemini.
        endpoint = f"/api/documents/{self.contract}"
        self.assertEqual(self.client.get(endpoint).json()["summary"], "Contract.pdf")
        self.assertEqual(self.client.post(f"{endpoint}/analysis").json()["summary"], "Contract.pdf")
        self.generate.assert_not_called()

    def test_reanalysis_replaces_summary_and_cleans_missing_fields(self):
        # An explicit refresh saves the new analysis and removes contradictory missing-field notes.
        endpoint = f"/api/documents/{self.contract}"
        self.generate.return_value = reply(json.dumps({
            "category": "contract",
            "summary": "The agreement caps each invoice at USD 10,000.",
            "rationale": "The text is a contract and states commercial terms.",
            "entities": [],
            "attributes": {"invoice_limit": 10000, "payment_terms": "Net 30", "issue_date": None},
            "missing_information": ["invoice_limit", "issue_date", "customer"],
        }))
        response = self.client.post(f"{endpoint}/analysis?refresh=true")
        self.assertEqual(response.status_code, 200, response.text)
        analysis = response.json()["intelligence"]
        self.assertEqual(analysis["attributes"], {"invoice_limit": 10000, "payment_terms": "Net 30"})
        self.assertEqual(analysis["missing_information"], ["customer"])
        self.assertEqual(self.client.get(endpoint).json()["intelligence"], analysis)
        self.generate.assert_called_once()
        self.assertIn("Per-invoice cap USD 10,000.00", self.generate.call_args.kwargs["contents"])

    def test_failed_refresh_keeps_previous_analysis(self):
        # A provider failure leaves the previous summary available.
        endpoint = f"/api/documents/{self.contract}"
        self.generate.side_effect = RuntimeError("provider unavailable")
        self.assertEqual(self.client.post(f"{endpoint}/analysis?refresh=true").status_code, 502)
        self.assertEqual(self.client.get(endpoint).json()["intelligence"]["summary"], "Contract.pdf")
