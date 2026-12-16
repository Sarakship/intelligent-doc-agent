"""Deterministic checks over one invoice and documents in the chat scope."""

import re
from collections.abc import Callable, Collection
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, Field

from ..schemas.extraction import Record
from .parsing import Section


class Citation(BaseModel):
    number: int
    document_id: str
    filename: str
    section: str
    excerpt: str


class Finding(BaseModel):
    check: str
    status: Literal["policy_violation", "verified_discrepancy", "potential_risk", "cannot_validate", "passed"]
    message: str
    citations: list[int] = Field(default_factory=list)
    review_action: str | None = None
    reviewed_document: str | None = None
    reviewed_document_id: str | None = None


def net_days(value: str) -> int | None:
    match = re.fullmatch(r"net\s*[- ]?\s*(\d+)\s*(?:days?)?", value, re.IGNORECASE)
    return int(match[1]) if match else None


def amount(value: str) -> Decimal | None:
    try:
        number = Decimal(value.replace(",", ""))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number >= 0 else None


def supporting_section(sections: list[Section], value: str, monetary: bool = False) -> Section | None:
    if not value:
        return None
    if monetary:
        number = amount(value)
        if number is None:
            return None
        pattern = r"(?<![\w.,-])\d+(?:,\d{3})*(?:\.\d+)?(?![\w]|[.,]\d)"
    else:
        pattern = r"(?<!\w)" + r"\s+".join(map(re.escape, value.split())) + r"(?!\w)"
    for section in sections:
        for match in re.finditer(pattern, section.text, re.IGNORECASE):
            if not monetary or amount(match[0]) == number:
                start = max(0, match.start() - 190)
                end = match.end() + 190
                excerpt = section.text[start:end]
                if start and not section.text[start - 1].isspace() and not excerpt[0].isspace():
                    excerpt = re.sub(r"^\S+\s+", "", excerpt)
                if end < len(section.text) and not section.text[end].isspace() and not excerpt[-1].isspace():
                    excerpt = re.sub(r"\s+\S+$", "", excerpt)
                excerpt = excerpt.strip()
                return Section(section.label, ("…" if start else "") + excerpt + ("…" if end < len(section.text) else ""))
    return None


ReadSections = Callable[[str], list[Section]]
Cite = Callable[[Record, Section], int]


def cannot_validate(check: str, message: str, review_action: str) -> Finding:
    return Finding(check=check, status="cannot_validate", message=message, review_action=review_action)


def missing_contract_finding(contract_id: str, contracts: list[Record]) -> Finding:
    if not contract_id:
        return cannot_validate(
            "Matching contract", "The invoice’s contract reference is missing. It is needed to identify the agreed terms.",
            "Please check the original invoice for the contract ID.",
        )
    if not contracts:
        return cannot_validate(
            "Matching contract", f"Contract {contract_id} is missing from this review. It is needed to compare payment terms and the invoice amount.",
            f"Please check that contract {contract_id} is available for review.",
        )
    return cannot_validate(
        "Matching contract", f"Several contracts have ID {contract_id}. The current contract is needed to confirm the terms.",
        "Please check which contract applies to this invoice.",
    )


def payment_terms_check(
    invoice: Record, contract: Record, invoice_sections: list[Section], contract_sections: list[Section], cite: Cite,
) -> Finding:
    invoice_terms, contract_terms = invoice.field("payment_terms"), contract.field("payment_terms")
    invoice_days, contract_days = net_days(invoice_terms), net_days(contract_terms)
    invoice_source = supporting_section(invoice_sections, invoice_terms)
    contract_source = supporting_section(contract_sections, contract_terms)
    if (
        not supporting_section(invoice_sections, invoice.field("contract_id"))
        or not supporting_section(contract_sections, contract.field("contract_id"))
    ):
        return cannot_validate(
            "Payment terms", "A matching contract ID is missing or unclear. It is needed to link the invoice to the agreed terms.",
            "Please check the contract ID on the invoice and the contract.",
        )
    if invoice_source is None or contract_source is None or None in (invoice_days, contract_days):
        documents = []
        if invoice_source is None or invoice_days is None:
            documents.append("the invoice")
        if contract_source is None or contract_days is None:
            documents.append("the contract")
        where = " and ".join(documents)
        return cannot_validate(
            "Payment terms", f"The payment period in {where} is missing or unclear. It is needed to determine when payment is due.",
            f"Please check the payment terms in {where}, such as Net 30.",
        )

    return Finding(
        check="Payment terms", status="passed" if invoice_days == contract_days else "verified_discrepancy",
        message=f"Invoice terms are {invoice_terms}. Contract terms are {contract_terms}.",
        citations=[cite(invoice, invoice_source), cite(contract, contract_source)],
        review_action="Please check the agreed payment terms before scheduling payment." if invoice_days != contract_days else None,
    )


def shared_currency(currency: str, rule: Record, sections: list[Section], rule_sections: list[Section]) -> bool:
    return bool(
        re.fullmatch(r"[A-Z]{3}", currency)
        and rule.field("currency").upper() == currency
        and supporting_section(sections, currency)
        and supporting_section(rule_sections, currency)
    )


def unapproved_payment_source(invoice_sections: list[Section]) -> tuple[str, Section] | None:
    statuses = re.findall(
        r"^(payment status:[ \t]*([^\r\n]+))",
        "\n".join(section.text for section in invoice_sections), re.I | re.M,
    )
    if {value.strip().rstrip(".").casefold() for _, value in statuses} != {"paid without approval"}:
        return None
    line = statuses[0][0].strip()
    source = supporting_section(invoice_sections, line)
    return (line, source) if source else None


def invoice_amount_check(
    invoice: Record, rule: Record, invoice_sections: list[Section], rule_sections: list[Section], cite: Cite,
    *, approval: bool = False,
) -> Finding:
    check = "Invoice approval" if approval else "Invoice amount limit"
    if not approval and not (
        supporting_section(invoice_sections, invoice.field("contract_id"))
        and supporting_section(rule_sections, rule.field("contract_id"))
    ):
        return cannot_validate(
            check, "A matching contract ID is missing or unclear. It is needed to identify the billing limit.",
            "Please check the contract ID on the invoice and the contract.",
        )

    invoice_total = invoice.invoice_total
    total = amount(invoice_total)
    total_source = supporting_section(invoice_sections, invoice_total, monetary=True)
    if total is None or total_source is None:
        return cannot_validate(
            check, "The invoice total is missing or unclear. It is needed to compare the invoice with the limit.",
            "Please check the total amount due on the original invoice.",
        )

    rule_value = rule.field("invoice_approval_threshold" if approval else "invoice_limit")
    limit = amount(rule_value)
    rule_source = supporting_section(rule_sections, rule_value, monetary=True)
    explanation = "Policy limit before extra approval" if approval else "Contract limit per invoice"
    if limit is None or rule_source is None:
        detail = "amount that triggers extra invoice approval" if approval else "maximum amount allowed per invoice"
        return cannot_validate(
            check, f"The {detail} is missing or unclear in {rule.filename}. That amount is needed for comparison with the invoice total.",
            f"Please check the {detail} in {rule.filename}.",
        )

    currency = invoice.field("currency").upper()
    if not shared_currency(currency, rule, invoice_sections, rule_sections):
        return cannot_validate(
            check, "A common currency is missing or unclear. Both amounts need the same currency for a direct comparison.",
            f"Please check the currency on the invoice total and on the limit in {rule.filename}.",
        )

    if approval:
        supported_rule = all(word in rule_source.text.casefold() for word in ("invoice", "approval"))
    else:
        supported_rule = re.search(r"\binvoice\b", rule_source.text, re.I) and re.search(
            r"\b(cap|limit|maximum|exceed)\b", rule_source.text, re.I,
        )
    if not supported_rule:
        return cannot_validate(
            check, f"The wording for the {explanation.lower()} is unclear in {rule.filename}. It is needed to confirm which limit applies.",
            f"Please check the wording in {rule.filename} for when this amount applies.",
        )

    total_label = f"{currency} {total.normalize():,f}"
    limit_label = f"{currency} {limit.normalize():,f}"
    message = f"Invoice total {total_label}. {explanation} {limit_label}."
    citations = [cite(invoice, total_source), cite(rule, rule_source)]
    if total <= limit:
        return Finding(check=check, status="passed", message=message, citations=citations)
    if not approval:
        return Finding(
            check=check, status="verified_discrepancy", citations=citations,
            message=f"The invoice total of {total_label} is above the contract limit of {limit_label} per invoice.",
            review_action="Please check whether the invoice amount has an approved exception.",
        )

    policy_limit = re.search(
        rf"\binvoices\s+(?:over|above)\s+{currency}\s+([\d,.]+)\s+require\s+approval\s+before\s+payment\b",
        rule_source.text, re.I,
    )
    payment_evidence = unapproved_payment_source(invoice_sections)
    if not policy_limit or amount(policy_limit[1]) != limit or payment_evidence is None:
        return Finding(
            check=check, status="potential_risk", citations=citations,
            message=f"The invoice total of {total_label} is above the policy’s extra approval limit of {limit_label}.",
            review_action="Please check whether approval was recorded for this invoice and when.",
        )
    status_line, status_source = payment_evidence
    if status_line.casefold() not in total_source.text.casefold():
        citations.append(cite(invoice, status_source))
    return Finding(
        check=check, status="policy_violation", citations=citations,
        message=f"The policy requires approval before paying invoices over {limit_label}. "
                f"This invoice totals {total_label} and says it was paid without approval.",
        review_action="Please check whether the payment record shows approval before payment.",
    )


def candidate_policies(document: Record, policies: list[Record], read_sections: ReadSections) -> list[Record]:
    """Keep policies with an unrestricted scope or a scope that names the customer."""
    customer = document.field("customer").casefold()
    matches = []
    for policy in policies:
        scope = policy.field("applicable_entities")
        if not scope:
            clauses = [
                match[1] for section in read_sections(policy.id)
                for match in re.finditer(r"\b(?:applies to|applicable to)\s+([^.!?\n]+)", section.text, re.I)
            ]
            scope = " ".join(clauses)
        if not scope or (customer and re.search(rf"(?<!\w){re.escape(customer)}(?!\w)", scope.casefold())):
            matches.append(policy)
    return matches


def invoice_approval_check(
    invoice: Record, policies: list[Record], sections: list[Section], read_sections: ReadSections, cite: Cite,
) -> Finding:
    if not policies:
        return cannot_validate(
            "Invoice approval", "The invoice approval policy is missing. It is needed to determine when extra approval is required.",
            "Please check which company policy covers invoice approvals.",
        )
    policies = candidate_policies(invoice, policies, read_sections)
    if not policies:
        return cannot_validate("Invoice approval", "No uploaded policy establishes coverage for this customer.",
                               "Check which policy governs this invoice.")
    if len(policies) > 1:
        return cannot_validate(
            "Invoice approval", "The applicable policy is unclear. It is needed to determine the approval limit.",
            "Please check which policy covers this invoice.",
        )
    policy = policies[0]
    return invoice_amount_check(invoice, policy, sections, read_sections(policy.id), cite, approval=True)


def validate_invoice(
    reference: str, records: Collection[Record], read_sections: ReadSections, cite: Cite, *, include_policy: bool = True,
) -> list[Finding]:
    matches = [
        record for record in records if record.analysis.category == "invoice" and (not reference or record.matches(reference))
    ]
    if len(matches) != 1:
        return [cannot_validate(
            "Invoice selection", "A unique invoice reference is missing. It is needed to identify the invoice to review.",
            "Please check the exact invoice ID or filename.",
        )]

    invoice = matches[0]
    contract_id = invoice.field("contract_id")
    invoice_sections = read_sections(invoice.id)
    contracts = [
        record for record in records
        if contract_id and record.analysis.category == "contract" and record.field("contract_id").casefold() == contract_id.casefold()
    ]
    if len(contracts) == 1:
        contract = contracts[0]
        contract_sections = read_sections(contract.id)
        findings = [
            payment_terms_check(invoice, contract, invoice_sections, contract_sections, cite),
            invoice_amount_check(invoice, contract, invoice_sections, contract_sections, cite),
        ]
    else:
        findings = [missing_contract_finding(contract_id, contracts)]
    if include_policy:
        policies = [record for record in records if record.analysis.category == "business_policy"]
        findings.append(invoice_approval_check(invoice, policies, invoice_sections, read_sections, cite))
    return [
        finding.model_copy(update={"reviewed_document": invoice.filename, "reviewed_document_id": invoice.id})
        for finding in findings
    ]


def validate_contract_approval(contract: Record, records: Collection[Record], read_sections: ReadSections, cite: Cite) -> Finding:
    """Check the explicit contract-value rule when exactly one policy applies."""
    check = "Does this contract need extra approval?"

    policies = [record for record in records if record.analysis.category == "business_policy"]
    if not policies:
        return cannot_validate(
            check,
            "The contract approval policy is missing. It is needed to determine when extra approval is required.",
            "Please check which company policy covers contract approvals.",
        )
    policies = candidate_policies(contract, policies, read_sections)
    if not policies:
        return cannot_validate(check, "No uploaded policy establishes coverage for this customer.",
                               "Check which policy governs this contract.")
    if len(policies) > 1:
        return cannot_validate(
            check,
            "The applicable policy is unclear. It is needed to determine the approval limit.",
            "Please check which policy covers this contract.",
        )

    policy = policies[0]
    contract_sections = read_sections(contract.id)
    policy_sections = read_sections(policy.id)
    value_text = contract.field("contract_value")
    threshold_text = policy.field("contract_approval_threshold")
    value, threshold = amount(value_text), amount(threshold_text)
    value_source = supporting_section(contract_sections, value_text, monetary=True)
    threshold_source = supporting_section(policy_sections, threshold_text, monetary=True)
    currency = contract.field("currency").upper()
    if value is None or value_source is None:
        return cannot_validate(
            check, "The contract’s total value is missing or unclear. It is needed to determine whether extra approval is required.",
            "Please check the total value in the signed contract.",
        )
    if threshold is None or threshold_source is None or not all(
        word in threshold_source.text.casefold() for word in ("contract", "approval")
    ):
        return cannot_validate(
            check,
            f"The contract approval limit is missing or unclear in {policy.filename}. It is needed to determine whether extra approval is required.",
            f"Please check the contract approval limit in {policy.filename}.",
        )
    if not shared_currency(currency, policy, contract_sections, policy_sections):
        return cannot_validate(
            check,
            "A common currency is missing or unclear. Both amounts need the same currency for a direct comparison.",
            "Please check the currency on the contract total and on the policy’s approval limit.",
        )

    requires_approval = value > threshold
    contract_amount = f"{currency} {value.normalize():,f}"
    approval_limit = f"{currency} {threshold.normalize():,f}"
    message = (
        f"The policy requires extra approval for contracts over {approval_limit}. "
        f"This contract is worth {contract_amount}."
        + (f" Approval rule: {threshold_source.text.strip()}" if requires_approval and len(threshold_source.text) < 350
           else "" if requires_approval else " This policy does not require extra approval.")
    )
    return Finding(
        check=check, status="potential_risk" if requires_approval else "passed", message=message,
        citations=[cite(contract, value_source), cite(policy, threshold_source)],
        review_action="Please check whether approval was recorded for this contract and who approved it." if requires_approval else None,
    )
