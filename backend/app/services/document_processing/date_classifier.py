"""Context-aware clinical date extraction and classification.

Distinguishes clinical dates from metadata/form/expiry/DOB dates by nearby labels,
and supports numeric + month-name formats (including glued timestamps like
'27-Apr-202004:37PM').
"""

import re
from dataclasses import dataclass

_MONTH_NAMES = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"

# Order matters: ISO, DD-MMM-YYYY (allowing glued time digits after year), numeric DD/MM or MM/DD.
DATE_TOKEN_RE = re.compile(
    rf"(?P<iso>\d{{4}}-\d{{2}}-\d{{2}})"
    rf"|(?P<dmy_alpha>\d{{1,2}}[\s\-/]{_MONTH_NAMES}[\s\-/]\d{{2,4}})"
    rf"|(?P<numeric>\b\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{2,4}}\b)",
    re.IGNORECASE,
)

# Non-clinical labels that must never be mistaken for a clinical prescription/visit date.
_IGNORED_CONTEXT_RE = re.compile(
    r"\b(?:exp(?:iry)?\s*date|edition\s+of|dob|date\s+of\s+birth|born|lot\s+no|reg\.?\s*no)\b",
    re.IGNORECASE,
)

_CONTEXT_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("specimen_date", re.compile(r"\bspecimen\s*date|\bcollected(?:\s+on)?|\bcollection\s+date", re.IGNORECASE)),
    ("report_date", re.compile(r"\breport(?:ed)?\s*(?:date|on)|\bdate\s+reported", re.IGNORECASE)),
    ("admission_date", re.compile(r"\badmission\s*date|\bdate\s+of\s+admission|\badmitted\s+on", re.IGNORECASE)),
    ("discharge_date", re.compile(r"\bdischarge\s*date|\bdate\s+of\s+discharge|\bdischarged\s+on", re.IGNORECASE)),
    ("follow_up_date", re.compile(r"\bfollow[- ]?up\b|\breview\s+date\b", re.IGNORECASE)),
    ("prescribing_date", re.compile(r"\bprescrib(?:ing|ed)?\s*date|\bdate\s*(?::|$)", re.IGNORECASE)),
)


@dataclass(frozen=True)
class ClassifiedDate:
    date_type: str
    raw_text: str
    evidence_line: str
    page_number: int
    confidence: float


def extract_context_dates(pages: list[tuple[int, str]], doc_type: str) -> list[ClassifiedDate]:
    """Extract dates classified by nearby label context while skipping form/expiry/DOB dates."""
    found: list[ClassifiedDate] = []
    for page_num, text in pages:
        lines = [raw.strip() for raw in text.splitlines() if raw.strip()]
        for idx, line in enumerate(lines):
            if _IGNORED_CONTEXT_RE.search(line):
                continue

            date_type: str | None = None
            for candidate_type, pattern in _CONTEXT_RULES:
                if pattern.search(line):
                    date_type = candidate_type
                    break

            if date_type is None:
                continue

            # Keep follow_up_date separate from prescribing_date on prescriptions.
            if doc_type == "prescription" and date_type not in ("prescribing_date", "follow_up_date"):
                continue

            evidence_line = line
            match = DATE_TOKEN_RE.search(line)
            if not match and idx + 1 < len(lines) and not _IGNORED_CONTEXT_RE.search(lines[idx + 1]):
                match = DATE_TOKEN_RE.search(lines[idx + 1])
                if match:
                    evidence_line = lines[idx + 1]
            if not match:
                continue

            raw_text = match.group(0).strip()
            # Clean trailing glued time digits when DD-MMM-YYYY ran into HH:MM (e.g. "27-Apr-202004" -> "27-Apr-2020").
            raw_text = re.sub(rf"({_MONTH_NAMES}[\s\-/]\d{{4}})\d{{1,2}}$", r"\1", raw_text, flags=re.IGNORECASE)
            conf = 0.85 if match.group("iso") or match.group("dmy_alpha") else 0.82
            found.append(
                ClassifiedDate(
                    date_type=date_type,
                    raw_text=raw_text,
                    evidence_line=evidence_line,
                    page_number=page_num,
                    confidence=conf,
                )
            )
    return found
