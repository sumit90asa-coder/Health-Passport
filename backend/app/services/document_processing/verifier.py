import re
from dataclasses import dataclass

from app.schemas.extraction import CandidateFact


@dataclass(frozen=True)
class VerificationResult:
    verification_status: str  # verified | quote_not_found | value_mismatch | unit_mismatch | row_mismatch | missing_value
    review_status: str  # verified | needs_review
    reason: str | None = None


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def verify_fact(fact: CandidateFact, page_text: str) -> VerificationResult:
    """Verify every extracted claim against the exact cited page text and lab row."""
    if not fact.extracted_value or not fact.extracted_value.strip():
        return VerificationResult(
            verification_status="missing_value",
            review_status="needs_review",
            reason="Field was not present in the document.",
        )

    quote_norm = _normalize(fact.supporting_quote)
    page_norm = _normalize(page_text)
    if not quote_norm or quote_norm not in page_norm:
        return VerificationResult(
            verification_status="quote_not_found",
            review_status="needs_review",
            reason="Supporting quotation was not found verbatim on the cited page.",
        )

    value_norm = _normalize(fact.extracted_value)
    quote_compact = _compact(fact.supporting_quote)
    value_compact = _compact(fact.extracted_value)
    # Allow OCR spacing variance like "13.4g/dL" matching normalized "13.4 g/dL".
    if value_norm not in quote_norm and value_compact not in quote_compact:
        return VerificationResult(
            verification_status="value_mismatch",
            review_status="needs_review",
            reason="Extracted value does not match the supporting quotation.",
        )

    if fact.unit:
        if fact.unit.lower() not in quote_norm:
            return VerificationResult(
                verification_status="unit_mismatch",
                review_status="needs_review",
                reason="Unit from extracted value is missing from the supporting quotation.",
            )

    # Lab row integrity: ensure the test name and value share the same row/line on the page.
    if fact.field_name == "lab_result" and fact.test_name:
        test_norm = _normalize(fact.test_name)
        matching_rows = [
            _normalize(line)
            for line in page_text.splitlines()
            if test_norm in _normalize(line)
        ]
        if not matching_rows:
            return VerificationResult(
                verification_status="row_mismatch",
                review_status="needs_review",
                reason=f"Test row '{fact.test_name}' could not be located on page {fact.page_number}.",
            )
        if not any(value_norm in row or value_compact in _compact(row) for row in matching_rows):
            return VerificationResult(
                verification_status="row_mismatch",
                review_status="needs_review",
                reason=f"Extracted value '{fact.extracted_value}' does not appear on the '{fact.test_name}' row.",
            )

    review_status = "verified" if fact.confidence >= 0.7 else "needs_review"
    return VerificationResult(verification_status="verified", review_status=review_status)
