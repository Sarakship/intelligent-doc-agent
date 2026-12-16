from unittest import TestCase

from app.services.parsing import Section
from app.services.validation import amount, net_days, supporting_section


class ValidationTests(TestCase):
    def test_net_days_accepts_document_wording(self):
        # A Net 30 clause and a Net-30 days clause mean the same thing.
        self.assertEqual(net_days("Net 30"), net_days("Net-30 days"))
        self.assertEqual(net_days("Net 30"), 30)

    def test_amount_rejects_invalid_values(self):
        # Negative or non-finite values cannot be used as limits.
        for value in ("-1", "NaN", "not stated"):
            with self.subTest(value=value):
                self.assertIsNone(amount(value))

    def test_money_evidence_matches_whole_amount(self):
        # A different amount that starts with the same digits is not evidence.
        sections = [Section("Page 1", "Total USD 10,000"), Section("Page 2", "Total USD 1,000.00")]
        self.assertEqual(supporting_section(sections, "1000", monetary=True), sections[1])
