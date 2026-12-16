from unittest import TestCase

from app.schemas.extraction import CATEGORY_FIELDS, FIELD_PURPOSES, ExtractionResult, Record, extraction_schema


class ExtractionSchemaTests(TestCase):
    def test_automatic_extraction_supports_fields_from_every_category(self):
        # Each display field reaches Gemini and numeric amounts stay numeric.
        schema = extraction_schema()
        attributes = schema["properties"]["attributes"]
        fields = {key for labels in CATEGORY_FIELDS.values() for key in labels}
        self.assertEqual(set(attributes["properties"]), fields)
        self.assertEqual(set(attributes["required"]), fields)
        self.assertEqual(set(FIELD_PURPOSES), fields)
        self.assertEqual(attributes["properties"]["invoice_amount"], {"type": "number", "nullable": True})
        self.assertEqual(attributes["properties"]["invoice_id"], {"type": "string", "nullable": True})

    def test_selected_category_limits_the_schema(self):
        # Reclassification sends only the fields available for the chosen category.
        properties = extraction_schema("invoice")["properties"]
        self.assertEqual(properties["category"]["enum"], ["invoice"])
        self.assertEqual(set(properties["attributes"]["properties"]), set(CATEGORY_FIELDS["invoice"]))
        self.assertEqual(properties["attributes"]["properties"]["invoice_date"], {"type": "string", "nullable": True})
        self.assertEqual(CATEGORY_FIELDS["invoice"]["invoice_date"], "Invoice date")
        self.assertTrue(extraction_schema("other")["properties"]["attributes"]["properties"])

    def test_saved_invoice_uses_the_legacy_total_when_needed(self):
        # Old SQLite records used the generic amount key.
        saved = '{"category":"invoice","summary":"Invoice","rationale":"Legacy","attributes":{"amount":125}}'
        record = Record("invoice", "Original.pdf", ExtractionResult.from_saved(saved))
        self.assertEqual(record.invoice_total, "125")
        self.assertIsNone(ExtractionResult.from_saved(None))
