"""Resolve common invoice references before handing a question to Gemini."""

import re
from dataclasses import dataclass

from ..schemas.extraction import Record


INVOICE_CLARIFICATION = "Which invoice should I check?"
SINGULAR_INVOICE = re.compile(r"\b(?:the|this|that|its) invoice\b", re.I)
VALIDATION_REQUEST = re.compile(
    r"\b(?:compl\w*|validat\w*|compar\w*|approval|approved|violat\w*|match\w*|flagged|check)\b", re.I,
)
POLICY_REQUEST = re.compile(r"\b(?:polic\w*|approval|approved)\b", re.I)


@dataclass(frozen=True)
class InvoiceRequest:
    clarification: str = ""
    invoice_id: str | None = None
    include_policy: bool = True


def named_documents(text: str, candidates: list[Record]) -> list[Record]:
    generic_names = {"document", "invoice", "contract", "policy", "business policy", "purchase order", "other"}
    return [
        record for record in candidates if any(
            re.search(rf"(?<![\w-]){re.escape(reference)}(?![\w-])", text, re.I)
            for reference in record.references(
                "policy_name" if record.analysis.category == "business_policy" else f"{record.analysis.category}_id"
            )
            if reference.casefold() not in generic_names
        )
    ]


def invoices_for_contract(invoices: list[Record], contracts: list[Record]) -> list[Record]:
    if len(contracts) != 1:
        return invoices
    contract_id = contracts[0].field("contract_id").casefold()
    return [record for record in invoices if contract_id and record.field("contract_id").casefold() == contract_id]


def resolve_invoice_request(question: str, records: list[Record], previous: dict[str, str] | None) -> InvoiceRequest:
    invoices = [record for record in records if record.analysis.category == "invoice"]
    invoice_reply = []
    if previous and previous["answer"].startswith(INVOICE_CLARIFICATION):
        reference = question.strip().casefold()
        invoice_reply = [
            record for record in invoices
            if reference in {value.casefold() for value in record.references("invoice_id")}
        ]

    comparison = previous["question"] if invoice_reply and previous else question
    named_invoices = invoice_reply or named_documents(question, invoices)
    contracts = [record for record in records if record.analysis.category == "contract"]
    named_contracts = named_documents(comparison, contracts)
    singular_invoice = SINGULAR_INVOICE.search(comparison)
    validation_request = VALIDATION_REQUEST.search(comparison)
    contract_only = (
        bool(singular_invoice or named_invoices) and bool(validation_request)
        and bool(named_contracts or re.search(r"\bcontract\b", comparison, re.I))
        and not POLICY_REQUEST.search(comparison)
    )

    choices = invoices
    if contract_only:
        choices = invoices_for_contract(invoices, named_contracts or contracts)
        if named_invoices:
            choices = [record for record in choices if record in named_invoices]
        if not choices:
            return InvoiceRequest(
                clarification="I couldn’t find an invoice linked to that contract. "
                              "Check the invoice’s contract reference or select the matching documents.",
            )
        if len(choices) == 1:
            return InvoiceRequest(invoice_id=choices[0].id, include_policy=False)

    if len(invoice_reply) > 1:
        return InvoiceRequest(clarification=f"{INVOICE_CLARIFICATION} Please give one exact filename.")
    if invoice_reply:
        return InvoiceRequest(invoice_id=invoice_reply[0].id, include_policy=not contract_only)

    if len(choices) > 1 and singular_invoice and validation_request and not named_invoices:
        refers_to_previous = (
            re.search(r"\b(?:this|that) invoice\b", question, re.I)
            and previous and len(named_documents(previous["question"], choices)) == 1
        )
        if not refers_to_previous:
            options = ", ".join(record.field("invoice_id") or record.filename for record in choices[:5])
            return InvoiceRequest(
                clarification=f"{INVOICE_CLARIFICATION} Reply with an invoice ID or filename, such as {options}.",
            )
    return InvoiceRequest()
