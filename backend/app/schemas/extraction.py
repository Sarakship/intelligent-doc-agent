from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, Field


Category = Literal["contract", "invoice", "purchase_order", "business_policy", "other"]
DOCUMENT_CATEGORIES = get_args(Category)

CATEGORY_FIELDS: dict[Category, dict[str, str]] = {
    "contract": {
        "contract_id": "Contract ID", "customer": "Customer", "start_date": "Start date",
        "end_date": "End date", "contract_value": "Contract value", "currency": "Currency",
        "payment_terms": "Payment terms", "invoice_limit": "Per-invoice cap",
    },
    "invoice": {
        "invoice_id": "Invoice ID", "invoice_date": "Invoice date", "contract_id": "Contract reference", "customer": "Customer",
        "invoice_amount": "Invoice amount", "currency": "Currency", "payment_terms": "Payment terms",
    },
    "purchase_order": {
        "purchase_order_id": "PO number", "vendor": "Vendor", "amount": "Amount",
        "currency": "Currency", "issue_date": "Issue date",
    },
    "business_policy": {
        "policy_name": "Policy name", "applicable_entities": "Applicable entities",
        "thresholds": "Thresholds", "invoice_approval_threshold": "Invoice approval threshold",
        "contract_approval_threshold": "Contract approval threshold", "currency": "Currency",
        "requirements": "Requirements",
    },
}

EXTRACTION_FIELDS = tuple(dict.fromkeys(key for fields in CATEGORY_FIELDS.values() for key in fields))
REVIEW_FIELDS = {
    "contract": ("contract_id", "customer", "start_date", "end_date", "contract_value", "payment_terms"),
    "invoice": ("invoice_id", "invoice_date", "contract_id", "customer", "invoice_amount", "payment_terms"),
    "purchase_order": ("purchase_order_id", "vendor", "amount", "issue_date"),
    "business_policy": ("policy_name", "requirements"),
}
FIELD_PURPOSES = {
    "contract_id": "match the invoice to the correct agreement",
    "customer": "identify who the invoice or contract is for",
    "start_date": "check when the agreement takes effect",
    "end_date": "check when the agreement expires",
    "contract_value": "check the agreed total value",
    "currency": "compare amounts in the correct currency",
    "payment_terms": "check when payment is due",
    "invoice_limit": "check the maximum amount allowed per invoice",
    "invoice_id": "identify the invoice in payment records",
    "invoice_date": "check when the invoice was issued",
    "invoice_amount": "check the total due",
    "purchase_order_id": "match the order to deliveries and invoices",
    "vendor": "identify who is supplying the order",
    "amount": "check the amount authorized by the purchase order",
    "issue_date": "check when the purchase order was issued",
    "policy_name": "identify which policy applies",
    "applicable_entities": "check who or what the policy covers",
    "thresholds": "check when the policy’s rules apply",
    "invoice_approval_threshold": "check when an invoice needs extra approval",
    "contract_approval_threshold": "check when a contract needs extra approval",
    "requirements": "check what the policy requires",
}
NUMERIC_FIELDS = {
    "amount", "contract_value", "invoice_amount", "invoice_limit",
    "invoice_approval_threshold", "contract_approval_threshold",
}


class ExtractionResult(BaseModel):
    category: Category
    summary: str = Field(max_length=1_000)
    entities: list[str] = Field(default_factory=list, max_length=20)
    rationale: str = Field(max_length=1_000)
    attributes: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    missing_information: list[str] = Field(default_factory=list, max_length=20)


    @classmethod
    def from_saved(cls, data: str | None) -> "ExtractionResult | None":
        return cls.model_validate_json(data) if data else None


@dataclass
class Record:
    id: str
    filename: str
    analysis: ExtractionResult

    def field(self, name: str) -> str:
        value = self.analysis.attributes.get(name)
        return "" if value is None or isinstance(value, bool) else str(value).strip()

    @property
    def invoice_total(self) -> str:
        # Older invoice analyses stored the total as "amount".
        return self.field("invoice_amount") or self.field("amount")

    def references(self, *fields: str) -> set[str]:
        return {self.id, self.filename, Path(self.filename).stem, *(self.field(field) for field in fields)} - {""}

    def matches(self, reference: str) -> bool:
        return reference.casefold() in {value.casefold() for value in self.references("invoice_id", "contract_id")}

    def missing_review_fields(self) -> list[str]:
        return [
            field for field in REVIEW_FIELDS.get(self.analysis.category, ())
            if not (self.invoice_total if field == "invoice_amount" else self.field(field))
        ]


def extraction_schema(category: Category | None = None) -> dict:
    """Use Gemini's schema format and keep the stored result compatible with older analyses."""
    fields = CATEGORY_FIELDS.get(category) or EXTRACTION_FIELDS
    categories = [category] if category is not None else list(DOCUMENT_CATEGORIES)
    properties = {
        "category": {"type": "string", "enum": categories},
        "summary": {"type": "string"},
        "entities": {"type": "array", "items": {"type": "string"}},
        "rationale": {"type": "string"},
        "attributes": {
            "type": "object",
            "properties": {
                key: {"type": "number" if key in NUMERIC_FIELDS else "string", "nullable": True}
                for key in fields
            },
            "required": list(fields),
        },
        "missing_information": {"type": "array", "items": {"type": "string"}},
    }
    return {"type": "object", "properties": properties, "required": list(properties)}
