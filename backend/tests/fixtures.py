import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from google.genai import types

from app.main import app
from app.routers.documents import DocumentSummary, save_summary
from app.schemas.extraction import ExtractionResult
from app.services.clarification import RequestAssessment
from app.services.parsing import Section
from app.storage import database


def tool_call(name, query):
    return types.GenerateContentResponse(candidates=[types.Candidate(
        content=types.Content(role="model", parts=[types.Part.from_function_call(
            name=name, args={"query": query},
        )])
    )])


def reply(text):
    return types.GenerateContentResponse(candidates=[types.Candidate(
        content=types.Content(role="model", parts=[types.Part.from_text(text=text)])
    )])


def allow_complete_request(_client, context):
    return RequestAssessment(decision="proceed", question=context["question"])


class DocumentApiTestCase(TestCase):
    invoice = "a" * 32
    contract = "b" * 32
    policy = "c" * 32

    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(database, "DATA_DIR", folder))
        self.enterContext(patch.object(database, "UPLOAD_DIR", folder / "uploads"))
        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": "test-only"}))
        self.client = self.enterContext(TestClient(app))
        provider = self.enterContext(patch("app.services.gemini.genai.Client"))
        self.generate = provider.return_value.__enter__.return_value.models.generate_content
        self.assess = self.enterContext(patch("app.services.agent.assess_request", side_effect=allow_complete_request))
        self.save(self.invoice, "Invoice.pdf", "invoice", {
            "invoice_id": "INV-101", "contract_id": "C-101", "invoice_amount": 12000,
            "payment_terms": "Net 45", "currency": "USD",
        }, "Invoice INV-101 for contract C-101. Total USD 12,000.00. Payment terms Net 45.")
        self.save(self.contract, "Contract.pdf", "contract", {
            "contract_id": "C-101", "invoice_limit": 10000, "contract_value": 60000,
            "currency": "USD", "payment_terms": "Net 30",
        }, "Contract C-101. Contract value USD 60,000.00. Per-invoice cap USD 10,000.00. Payment terms Net 30.")
        self.save(self.policy, "Policy.pdf", "business_policy", {
            "invoice_approval_threshold": 10000, "contract_approval_threshold": 50000, "currency": "USD",
            "policy_name": "Approval policy", "requirements": "Additional approval above the applicable threshold",
        }, "Invoices above USD 10,000.00 require additional approval. Contracts above USD 50,000.00 require additional approval.")

    def save(self, document_id, filename, category, attributes, text, missing_information=None):
        summary = DocumentSummary(
            id=document_id, filename=filename, file_type="pdf", uploaded_at="2026-12-13",
            size_bytes=100, status="ready", ai_status="ready", search_status="pending", error=None,
        )
        analysis = ExtractionResult(category=category, summary=filename, rationale="Test fixture",
                                    attributes=attributes, missing_information=missing_information or [])
        save_summary(summary, [Section("Page 1", text)], analysis)
