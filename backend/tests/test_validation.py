from unittest import TestCase

from app.schemas.extraction import ExtractionResult, Record
from app.services.parsing import Section
from app.services.validation import validate_invoice


class ValidationTests(TestCase):
    def setUp(self):
        self.sections = {}
        self.citations = []
        self.contract = self.record(
            "DEMO-C100", "contract",
            "Contract DEMO-C100. Per-invoice cap USD 5,000. Payment terms Net 30.",
            contract_id="DEMO-C100", invoice_limit=5000, payment_terms="Net 30", currency="USD",
        )

    def record(self, reference, category, *pages, **attributes):
        self.sections[reference] = [Section(f"Page {number}", page) for number, page in enumerate(pages, 1)]
        analysis = ExtractionResult(category=category, summary=reference, rationale="Test fixture", attributes=attributes)
        return Record(reference, f"{reference}.pdf", analysis)

    def cite(self, record, section):
        self.citations.append((record.id, section))
        return len(self.citations)

    def test_paid_without_approval_is_a_policy_violation(self):
        invoice = self.record(
            "DEMO-I101", "invoice",
            "Invoice DEMO-I101 for contract DEMO-C100. Total USD 1,200. Payment terms Net 30.",
            "Payment status: Paid without approval.",
            invoice_id="DEMO-I101", contract_id="DEMO-C100", invoice_amount=1200,
            payment_terms="Net 30", currency="USD",
        )
        policy = self.record(
            "Approval policy", "business_policy", "Invoices over USD 1,000 require approval before payment.",
            invoice_approval_threshold=1000, currency="USD",
        )
        findings = validate_invoice(invoice.id, [invoice, self.contract, policy], self.sections.__getitem__, self.cite)

        approval = next(finding for finding in findings if finding.check == "Invoice approval")
        self.assertEqual(approval.status, "policy_violation")
        sources = [self.citations[number - 1] for number in approval.citations]
        self.assertIn((invoice.id, self.sections[invoice.id][1]), sources)
        self.assertIn((policy.id, self.sections[policy.id][0]), sources)

    def test_mismatched_payment_terms_cite_invoice_and_contract(self):
        invoice = self.record(
            "DEMO-I102", "invoice",
            "Invoice DEMO-I102 for contract DEMO-C100. Total USD 800. Payment terms Net 45.",
            invoice_id="DEMO-I102", contract_id="DEMO-C100", invoice_amount=800,
            payment_terms="Net 45", currency="USD",
        )
        findings = validate_invoice(
            invoice.id, [invoice, self.contract], self.sections.__getitem__, self.cite, include_policy=False,
        )

        payment_terms = next(finding for finding in findings if finding.check == "Payment terms")
        self.assertEqual(payment_terms.status, "verified_discrepancy")
        self.assertIn("Invoice terms are Net 45. Contract terms are Net 30.", payment_terms.message)
        self.assertEqual([self.citations[number - 1] for number in payment_terms.citations], [
            (invoice.id, self.sections[invoice.id][0]),
            (self.contract.id, self.sections[self.contract.id][0]),
        ])

    def test_missing_contract_reference_requires_review(self):
        invoice = self.record(
            "DEMO-I103", "invoice", "Invoice DEMO-I103. Total USD 800. Payment terms Net 30.",
            invoice_id="DEMO-I103", invoice_amount=800, payment_terms="Net 30", currency="USD",
        )
        findings = validate_invoice(
            invoice.id, [invoice, self.contract], self.sections.__getitem__, self.cite, include_policy=False,
        )

        self.assertEqual(len(findings), 1)
        finding = findings[0]
        self.assertEqual((finding.check, finding.status), ("Matching contract", "cannot_validate"))
        self.assertIn("contract reference is missing", finding.message)
        self.assertIn("check the original invoice", finding.review_action)
        self.assertEqual(finding.citations, [])
