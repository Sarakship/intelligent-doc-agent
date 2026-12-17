"""Resolve document choices before running a known validation check."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from ..schemas.extraction import Category, Record


VALIDATION_REQUEST = re.compile(
    r"\b(?:compl\w*|validat\w*|compar\w*|approval|approved|violat\w*|match\w*|flagged|check)\b", re.I,
)
POLICY_REQUEST = re.compile(r"\b(?:polic\w*|approval|approved)\b", re.I)
ValidationAction = Literal["validate", "compare_related"]


@dataclass(frozen=True)
class DocumentComparison:
    category: Category
    label: str
    reference_field: str
    related_category: Category
    related_label: str
    relationship_field: str
    missing_relationship: str

    @property
    def selection_question(self) -> str:
        return f"Which {self.label} should I check?"


COMPARISONS = (
    DocumentComparison(
        category="invoice",
        label="invoice",
        reference_field="invoice_id",
        related_category="contract",
        related_label="contract",
        relationship_field="contract_id",
        missing_relationship=(
            "I couldn’t find an invoice linked to that contract. "
            "Check the invoice’s contract reference or select the matching documents."
        ),
    ),
)


class PendingDocumentRequest(BaseModel):
    category: Category
    action: ValidationAction
    candidate_ids: list[str]


@dataclass(frozen=True)
class DocumentRequest:
    category: Category
    action: ValidationAction = "validate"
    document_id: str | None = None
    clarification: str = ""
    pending: PendingDocumentRequest | None = None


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


def linked_documents(candidates: list[Record], related: list[Record], field: str) -> list[Record]:
    if len(related) != 1:
        return candidates
    reference = related[0].field(field).casefold()
    return [record for record in candidates if reference and record.field(field).casefold() == reference]


def _exact_matches(question: str, candidates: list[Record], field: str) -> list[Record]:
    reference = question.strip().casefold()
    return [record for record in candidates if reference in {value.casefold() for value in record.references(field)}]


def _ask_for_document(
    comparison: DocumentComparison, action: ValidationAction, choices: list[Record], *, exact_filename: bool = False,
) -> DocumentRequest:
    if exact_filename:
        instruction = "Please give one exact filename."
    else:
        options = ", ".join(record.field(comparison.reference_field) or record.filename for record in choices[:5])
        article = "an" if comparison.label[0].casefold() in "aeiou" else "a"
        instruction = f"Reply with {article} {comparison.label} ID or filename, such as {options}."
    return DocumentRequest(
        category=comparison.category,
        action=action,
        clarification=f"{comparison.selection_question} {instruction}",
        pending=PendingDocumentRequest(
            category=comparison.category, action=action, candidate_ids=[record.id for record in choices],
        ),
    )


def _resolve_comparison(
    question: str, records: list[Record], previous: dict | None, comparison: DocumentComparison,
) -> DocumentRequest | None:
    candidates = [record for record in records if record.analysis.category == comparison.category]
    pending = previous.get("pending_document_request") if previous else None
    reply = []
    if pending and pending["category"] == comparison.category:
        allowed = set(pending["candidate_ids"])
        matches = _exact_matches(question, candidates, comparison.reference_field)
        reply = [record for record in matches if record.id in allowed]
        if len(reply) == 1:
            return DocumentRequest(comparison.category, pending["action"], document_id=reply[0].id)
        if len(reply) > 1:
            return _ask_for_document(comparison, pending["action"], reply, exact_filename=True)
        if matches and pending["action"] == "compare_related":
            return DocumentRequest(comparison.category, "compare_related", clarification=comparison.missing_relationship)
    elif not pending and previous and previous["answer"].startswith(comparison.selection_question):
        # Older saved turns used the clarification text to identify a pending choice.
        reply = _exact_matches(question, candidates, comparison.reference_field)

    comparison_question = previous["question"] if reply and previous else question
    named = reply or named_documents(question, candidates)
    related = [record for record in records if record.analysis.category == comparison.related_category]
    named_related = named_documents(comparison_question, related)
    label = re.escape(comparison.label)
    singular = re.search(rf"\b(?:the|this|that|its) {label}\b", comparison_question, re.I)
    validation_request = VALIDATION_REQUEST.search(comparison_question)
    compare_related = (
        bool(singular or named) and bool(validation_request)
        and bool(named_related or re.search(rf"\b{re.escape(comparison.related_label)}\b", comparison_question, re.I))
        and not POLICY_REQUEST.search(comparison_question)
    )
    action: ValidationAction = "compare_related" if compare_related else "validate"

    choices = candidates
    if compare_related:
        choices = linked_documents(candidates, named_related or related, comparison.relationship_field)
        if named:
            choices = [record for record in choices if record in named]
        if not choices:
            return DocumentRequest(comparison.category, action, clarification=comparison.missing_relationship)
        if len(choices) == 1:
            return DocumentRequest(comparison.category, action, document_id=choices[0].id)

    if len(reply) > 1:
        return _ask_for_document(comparison, action, reply, exact_filename=True)
    if reply:
        return DocumentRequest(comparison.category, action, document_id=reply[0].id)

    if len(choices) > 1 and singular and validation_request and not named:
        refers_to_previous = (
            re.search(rf"\b(?:this|that) {label}\b", question, re.I)
            and previous and len(named_documents(previous["question"], choices)) == 1
        )
        if not refers_to_previous:
            return _ask_for_document(comparison, action, choices)
    return None


def resolve_document_request(question: str, records: list[Record], previous: dict | None) -> DocumentRequest | None:
    for comparison in COMPARISONS:
        request = _resolve_comparison(question, records, previous, comparison)
        if request is not None:
            return request
    return None
