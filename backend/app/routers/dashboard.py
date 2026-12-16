from collections import Counter
from contextlib import closing
from functools import cache, partial
from sqlite3 import Row
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..storage.database import analyzed_records, connect, load_sections
from ..schemas.extraction import CATEGORY_FIELDS, EXTRACTION_FIELDS, FIELD_PURPOSES, REVIEW_FIELDS, Record
from ..services.parsing import Section
from ..services.validation import Citation, Finding, ReadSections, validate_contract_approval, validate_invoice


router = APIRouter(prefix="/dashboard", tags=["dashboard"])

class ReviewItem(BaseModel):
    document_id: str
    filename: str
    reasons: list[str]
    action: Literal["upload", "analyze", "fields", "findings"]


class DashboardFinding(Finding):
    document_id: str
    filename: str
    sources: list[Citation]


class Dashboard(BaseModel):
    total_documents: int
    categories: dict[str, int]
    processing: dict[str, int]
    analysis: dict[str, int]
    findings: list[DashboardFinding]
    review: list[ReviewItem]


def field_review_reasons(record: Record) -> list[str]:
    fields = REVIEW_FIELDS.get(record.analysis.category, ())
    labels = CATEGORY_FIELDS.get(record.analysis.category, {})
    missing = [
        f"Missing {labels[field].lower()}. Needed to {FIELD_PURPOSES[field]}."
        for field in record.missing_review_fields()
    ]
    if missing:
        return missing

    reasons = []
    # Some older analyses list unrelated schema keys as missing.
    for note in record.analysis.missing_information:
        key = note.strip().lower().replace(" ", "_")
        if key in fields:
            reasons.append(f"The {labels[key].lower()} is unclear. Needed to {FIELD_PURPOSES[key]}.")
        elif key not in EXTRACTION_FIELDS:
            reasons.append(note)
    return reasons


def append_citation(sources: list[Citation], record: Record, section: Section) -> int:
    number = len(sources) + 1
    sources.append(Citation(number=number, document_id=record.id, filename=record.filename,
                            section=section.label, excerpt=section.text[:600]))
    return number


def document_findings(record: Record, records: list[Record], read_sections: ReadSections) -> list[DashboardFinding]:
    sources: list[Citation] = []
    cite = partial(append_citation, sources)
    category = record.analysis.category
    if category == "invoice":
        checks = validate_invoice(record.id, records, read_sections, cite)
    elif category == "contract":
        checks = [validate_contract_approval(record, records, read_sections, cite)]
    else:
        return []
    return [
        DashboardFinding(
            **finding.model_dump(), document_id=record.id, filename=record.filename,
            sources=[sources[number - 1] for number in finding.citations],
        )
        for finding in checks if finding.status != "passed"
    ]


def review_item(document: Row, record: Record | None, findings: list[DashboardFinding]) -> ReviewItem | None:
    item = {"document_id": document["id"], "filename": document["filename"]}
    if document["status"] == "failed":
        return ReviewItem(**item, action="upload", reasons=[document["error"] or "Upload failed."])
    if record is None:
        message = "Analysis failed." if document["ai_status"] == "failed" else "Analysis is pending."
        return ReviewItem(**item, action="analyze", reasons=[message])

    reasons = field_review_reasons(record)
    if findings:
        return ReviewItem(
            **item, action="findings",
            reasons=[*(finding.message for finding in findings), *reasons],
        )
    if reasons:
        return ReviewItem(**item, action="fields", reasons=reasons)
    return None


@router.get("")
def dashboard(document_id: str | None = None) -> Dashboard:
    findings = []
    review = []
    with closing(connect()) as connection:
        connection.execute("BEGIN")
        documents = connection.execute(
            "SELECT id, filename, status, error, ai_status, intelligence_json FROM documents ORDER BY uploaded_at DESC"
        ).fetchall()
        ready = [row for row in documents if row["status"] == "ready"]
        analyzed = analyzed_records(ready)
        records = {record.id: record for record in analyzed}
        read_sections = cache(partial(load_sections, connection))

        targets = documents if document_id is None else [row for row in documents if row["id"] == document_id]
        if not targets and document_id is not None:
            raise HTTPException(404, "Document not found.")

        for document in targets:
            record = records.get(document["id"])
            checks = document_findings(record, analyzed, read_sections) if record else []
            findings.extend(checks)
            item = review_item(document, record, checks)
            if item:
                review.append(item)

    review_priority = {"upload": 0, "findings": 1, "fields": 2, "analyze": 3}
    review.sort(key=lambda item: review_priority[item.action])
    return Dashboard(
        total_documents=len(documents),
        categories=Counter(records[row["id"]].analysis.category if row["id"] in records else "unclassified" for row in ready),
        processing=Counter(row["status"] for row in documents),
        analysis=Counter(row["ai_status"] for row in ready),
        findings=findings,
        review=review,
    )
