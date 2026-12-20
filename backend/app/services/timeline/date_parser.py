"""Conservative clinical date parser.

Never guesses ambiguous DD/MM vs MM/DD dates and never fabricates day/month precision
for partial dates. Ambiguous or partial dates stay None and are flagged needs_review.
"""

import re
from dataclasses import dataclass
from datetime import date

_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_SLASH_OR_DASH_RE = re.compile(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$")
_PARTIAL_RE = re.compile(r"^\d{4}(?:-\d{2})?$")


@dataclass(frozen=True)
class ParsedDate:
    normalized_date: date | None
    original_text: str | None
    confidence: float
    review_status: str  # verified | needs_review
    reason: str | None = None


def parse_clinical_date(raw: str | None) -> ParsedDate:
    if not raw or not raw.strip():
        return ParsedDate(
            normalized_date=None,
            original_text=None,
            confidence=0.0,
            review_status="needs_review",
            reason="Date missing from document.",
        )

    text = raw.strip()

    m_iso = _ISO_RE.match(text)
    if m_iso:
        try:
            year, month, day = map(int, m_iso.groups())
            return ParsedDate(
                normalized_date=date(year, month, day),
                original_text=text,
                confidence=0.95,
                review_status="verified",
            )
        except ValueError:
            return ParsedDate(
                normalized_date=None,
                original_text=text,
                confidence=0.0,
                review_status="needs_review",
                reason="Invalid calendar date.",
            )

    m_sd = _SLASH_OR_DASH_RE.match(text)
    if m_sd:
        a, b, year = map(int, m_sd.groups())
        if a > 12 and b <= 12:
            # Unambiguous DD-MM-YYYY / DD/MM/YYYY.
            try:
                return ParsedDate(
                    normalized_date=date(year, b, a),
                    original_text=text,
                    confidence=0.90,
                    review_status="verified",
                )
            except ValueError:
                return ParsedDate(
                    normalized_date=None,
                    original_text=text,
                    confidence=0.0,
                    review_status="needs_review",
                    reason="Invalid calendar date.",
                )
        if b > 12 and a <= 12:
            # Unambiguous MM/DD/YYYY.
            try:
                return ParsedDate(
                    normalized_date=date(year, a, b),
                    original_text=text,
                    confidence=0.90,
                    review_status="verified",
                )
            except ValueError:
                return ParsedDate(
                    normalized_date=None,
                    original_text=text,
                    confidence=0.0,
                    review_status="needs_review",
                    reason="Invalid calendar date.",
                )
        if a <= 12 and b <= 12:
            return ParsedDate(
                normalized_date=None,
                original_text=text,
                confidence=0.35,
                review_status="needs_review",
                reason="Ambiguous date format (day and month both <= 12).",
            )
        return ParsedDate(
            normalized_date=None,
            original_text=text,
            confidence=0.0,
            review_status="needs_review",
            reason="Invalid calendar date.",
        )

    if _PARTIAL_RE.match(text):
        return ParsedDate(
            normalized_date=None,
            original_text=text,
            confidence=0.40,
            review_status="needs_review",
            reason="Partial date lacks day/month precision.",
        )

    return ParsedDate(
        normalized_date=None,
        original_text=text,
        confidence=0.0,
        review_status="needs_review",
        reason="Unrecognized date format.",
    )
