"""Replaceable LLM extraction provider with a deterministic regex/line fallback.

When no LLM credentials are configured, DeterministicExtractor extracts only fields
explicitly evidenced in the text and marks missing fields as None/needs_review.
"""

import re
from typing import Protocol

from app.schemas.extraction import CandidateFact, DocumentType, ExtractionOutput

_DATE_RE = (
    r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|\d{1,2}[-\s](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-\s,]*\d{2,4})\b"
)
_PIPE_MED_ROW_RE = re.compile(
    r"^\s*(?:\d+\s*[\)\.]\s*)?(?P<name>(?:TAB|CAP|SYP|INJ|DROPS|OINT)\.?\s+[^|]+|[A-Z][A-Za-z0-9\-\.\s]{2,45}?)"
    r"\s*\|\s*(?P<dosage>[^|]+?)(?:\s*\|\s*(?P<duration>[^|]+))?\s*$",
    re.IGNORECASE,
)
_MED_HEADER_RE = re.compile(r"^\s*(?:medicin(?:e|al)\s+name|drug|medication)\s*\|", re.IGNORECASE)
_RX_KV_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("follow_up", re.compile(r"^follow\s*[\-\s]?up\s*:\s*(.+)$", re.IGNORECASE)),
    ("patient_identifier", re.compile(r"^(?:id|patient)\s*:\s*(.+)$", re.IGNORECASE)),
    ("prescriber", re.compile(r"^.*reg\.?\s*no\s*:\s*.+$", re.IGNORECASE)),
    ("advice", re.compile(r"^(?:\*\s*|advice\s*:\s*|seg\s*:\s*|sig\s*:\s*)(.+)$", re.IGNORECASE)),
]
_MED_LINE_RE = re.compile(
    r"^\s*(?:medication\s*[:\-]\s*)?"
    r"(?P<name>[A-Z][A-Za-z0-9\- ]{2,40}?)\s+"
    r"(?P<strength>\d+(?:\.\d+)?\s*(?:mg|mcg|g|mL|ml|units?))"
    r"(?:\s*[,\-–]?\s*(?P<directions>.+))?$",
    re.IGNORECASE,
)
_LAB_UNIT_RE = re.compile(
    r"(?P<value>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>g/dL|mg/dL|mmol/L|µmol/L|umol/L|mEq/L|U/L|IU/L|%|10\^9/L|10\^12/L|fL|pg|ng/mL|pg/mL|mmHg)"
    r"(?:\s+(?P<ref>(?:ref(?:erence)?(?:\s*range)?\s*[:\-]?\s*)?\d+(?:\.\d+)?\s*[\-–to]+\s*\d+(?:\.\d+)?(?:\s*[A-Za-z/%^]+)?))?",
    re.IGNORECASE,
)
_LAB_KNOWN_HEADER_RE = re.compile(r"^\s*(?:test(?:\s+name)?|analyte|parameter)\s+result\b", re.IGNORECASE)


class LLMExtractionProvider(Protocol):
    name: str

    def extract(self, doc_type: DocumentType, pages: list[tuple[int, str]]) -> ExtractionOutput: ...


class DeterministicExtractor:
    """Deterministic fallback extractor used when no external LLM provider is configured."""

    name = "deterministic_fallback"

    def extract(self, doc_type: DocumentType, pages: list[tuple[int, str]]) -> ExtractionOutput:
        if doc_type == "prescription":
            return ExtractionOutput(
                facts=self._extract_prescription(pages),
                provider=self.name,
                warnings=["Extracted using deterministic fallback (no LLM credentials configured)."],
            )
        if doc_type == "lab_report":
            return ExtractionOutput(
                facts=self._extract_lab_report(pages),
                provider=self.name,
                warnings=["Extracted using deterministic fallback (no LLM credentials configured)."],
            )
        if doc_type == "discharge_summary":
            return ExtractionOutput(
                facts=self._extract_discharge_summary(pages),
                provider=self.name,
                warnings=["Extracted using deterministic fallback (no LLM credentials configured)."],
            )
        return ExtractionOutput(
            facts=[],
            provider=self.name,
            warnings=["Document type unknown; manual review required."],
        )

    def _extract_prescription(self, pages: list[tuple[int, str]]) -> list[CandidateFact]:
        facts: list[CandidateFact] = []
        found_date = False

        def add_fact(
            field_name: str,
            value: str | None,
            quote: str,
            page_num: int,
            confidence: float,
        ) -> None:
            facts.append(
                CandidateFact(
                    field_name=field_name,
                    extracted_value=value,
                    original_wording=quote,
                    supporting_quote=quote,
                    page_number=page_num,
                    confidence=confidence,
                )
            )

        for page_num, text in pages:
            lines = [raw.strip() for raw in text.splitlines() if raw.strip()]
            for idx, line in enumerate(lines):
                if re.search(r"prescrib(?:ing|ed)?\s*date|\bdate\s*(?::|$)", line, re.IGNORECASE) and not re.search(
                    r"exp\s*date|follow\s*up", line, re.IGNORECASE
                ):
                    m_date = re.search(_DATE_RE, line, re.IGNORECASE)
                    quote = line
                    if not m_date and idx + 1 < len(lines):
                        m_date = re.search(_DATE_RE, lines[idx + 1], re.IGNORECASE)
                        if m_date:
                            quote = lines[idx + 1]
                    if m_date and not found_date:
                        found_date = True
                        add_fact("prescribing_date", m_date.group(1), quote, page_num, 0.82)
                    continue

                if re.search(r"\b(?:BP|Temp|Pulse|SpO2|Weight)\b", line, re.IGNORECASE) and re.search(r"\d", line):
                    add_fact("vitals", line, line, page_num, 0.80)
                    continue

                matched_kv = False
                for field_name, pattern in _RX_KV_RULES:
                    m_kv = pattern.match(line)
                    if m_kv:
                        val = m_kv.group(1).strip() if m_kv.lastindex else line
                        if val:
                            add_fact(field_name, val, line, page_num, 0.80)
                        matched_kv = True
                        break
                if matched_kv or _MED_HEADER_RE.match(line):
                    continue

                m_row = _PIPE_MED_ROW_RE.match(line)
                if m_row:
                    name = m_row.group("name").strip(" :-,")
                    dosage = m_row.group("dosage").strip()
                    duration = (m_row.group("duration") or "").strip()
                    directions = f"{dosage} ({duration})" if duration else dosage
                    add_fact("medication_name", name, line, page_num, 0.82)
                    add_fact("dosage_directions", directions, line, page_num, 0.80)
                    continue

                m_med = _MED_LINE_RE.match(line)
                if m_med:
                    name = m_med.group("name").strip(" :-,")
                    strength = m_med.group("strength").strip()
                    directions = (m_med.group("directions") or "").strip() or None
                    add_fact("medication_name", name, line, page_num, 0.78)
                    add_fact("strength", strength, line, page_num, 0.85)
                    add_fact("dosage_directions", directions, line, page_num, 0.72 if directions else 0.0)

        if not found_date and pages:
            facts.append(
                CandidateFact(
                    field_name="prescribing_date",
                    extracted_value=None,
                    original_wording="Not found in document text",
                    supporting_quote="",
                    page_number=pages[0][0],
                    confidence=0.0,
                )
            )
        return facts

    def _extract_lab_report(self, pages: list[tuple[int, str]]) -> list[CandidateFact]:
        facts: list[CandidateFact] = []
        found_specimen_date = False
        found_report_date = False

        for page_num, text in pages:
            for raw_line in text.splitlines():
                line = raw_line.strip()
                if not line or _LAB_KNOWN_HEADER_RE.match(line):
                    continue

                if re.search(r"specimen\s*date|collected", line, re.IGNORECASE):
                    m_date = re.search(_DATE_RE, line)
                    if m_date and not found_specimen_date:
                        found_specimen_date = True
                        facts.append(
                            CandidateFact(
                                field_name="specimen_date",
                                extracted_value=m_date.group(1),
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=0.85,
                            )
                        )
                    continue

                if re.search(r"report\s*date", line, re.IGNORECASE):
                    m_date = re.search(_DATE_RE, line)
                    if m_date and not found_report_date:
                        found_report_date = True
                        facts.append(
                            CandidateFact(
                                field_name="report_date",
                                extracted_value=m_date.group(1),
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=0.85,
                            )
                        )
                    continue

                m_lab = _LAB_UNIT_RE.search(line)
                if m_lab:
                    prefix = line[: m_lab.start()].strip(" :|\t-")
                    # Ignore lines without a clear test name before the numeric result.
                    if not prefix or not re.search(r"[A-Za-z]", prefix):
                        continue
                    value = m_lab.group("value").strip()
                    unit = m_lab.group("unit").strip()
                    ref_range = (m_lab.group("ref") or "").strip() or None
                    formatted_value = f"{value} {unit}"
                    facts.append(
                        CandidateFact(
                            field_name="lab_result",
                            extracted_value=formatted_value,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.82,
                            test_name=prefix,
                            unit=unit,
                        )
                    )
                    if ref_range:
                        facts.append(
                            CandidateFact(
                                field_name="reference_range",
                                extracted_value=ref_range,
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=0.78,
                                test_name=prefix,
                            )
                        )

        if not found_specimen_date and pages:
            facts.append(
                CandidateFact(
                    field_name="specimen_date",
                    extracted_value=None,
                    original_wording="Not found in document text",
                    supporting_quote="",
                    page_number=pages[0][0],
                    confidence=0.0,
                )
            )
        if not found_report_date and pages:
            facts.append(
                CandidateFact(
                    field_name="report_date",
                    extracted_value=None,
                    original_wording="Not found in document text",
                    supporting_quote="",
                    page_number=pages[0][0],
                    confidence=0.0,
                )
            )
        return facts

    def _extract_discharge_summary(self, pages: list[tuple[int, str]]) -> list[CandidateFact]:
        facts: list[CandidateFact] = []
        found_admission = False
        found_discharge = False

        for page_num, text in pages:
            for raw_line in text.splitlines():
                line = raw_line.strip()
                if not line:
                    continue

                if re.search(r"admission\s*date", line, re.IGNORECASE):
                    m_date = re.search(_DATE_RE, line)
                    if m_date and not found_admission:
                        found_admission = True
                        facts.append(
                            CandidateFact(
                                field_name="admission_date",
                                extracted_value=m_date.group(1),
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=0.85,
                            )
                        )
                elif re.search(r"discharge\s*date", line, re.IGNORECASE):
                    m_date = re.search(_DATE_RE, line)
                    if m_date and not found_discharge:
                        found_discharge = True
                        facts.append(
                            CandidateFact(
                                field_name="discharge_date",
                                extracted_value=m_date.group(1),
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=0.85,
                            )
                        )
                elif re.search(r"follow[- ]?up", line, re.IGNORECASE):
                    facts.append(
                        CandidateFact(
                            field_name="follow_up_instructions",
                            extracted_value=line,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.76,
                        )
                    )
                elif re.search(r"^(?:event|hospital course|procedure|summary)\s*[:\-]", line, re.IGNORECASE):
                    facts.append(
                        CandidateFact(
                            field_name="documented_event",
                            extracted_value=line.split(":", 1)[-1].strip() if ":" in line else line,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.70,
                        )
                    )

        if not found_admission and pages:
            facts.append(
                CandidateFact(
                    field_name="admission_date",
                    extracted_value=None,
                    original_wording="Not found in document text",
                    supporting_quote="",
                    page_number=pages[0][0],
                    confidence=0.0,
                )
            )
        if not found_discharge and pages:
            facts.append(
                CandidateFact(
                    field_name="discharge_date",
                    extracted_value=None,
                    original_wording="Not found in document text",
                    supporting_quote="",
                    page_number=pages[0][0],
                    confidence=0.0,
                )
            )
        return facts


def get_extraction_provider(provider_name: str, api_key: str) -> LLMExtractionProvider:
    # shortcut: only deterministic fallback is wired until an external LLM provider key is configured.
    return DeterministicExtractor()
