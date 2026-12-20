"""Replaceable LLM extraction provider with a deterministic regex/line fallback.

When no LLM credentials are configured, DeterministicExtractor extracts only fields
explicitly evidenced in the text and marks missing fields as None/needs_review.
"""

import re
from typing import Protocol

from app.schemas.extraction import CandidateFact, DocumentType, ExtractionOutput

_DATE_RE = r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b"
_MED_LINE_RE = re.compile(
    r"^\s*(?:\d+[.)]\s*)?"
    r"(?:medication\s*[:\-]\s*)?"
    r"(?:(?P<form>tab|cap|syr|inj|oint|drops?)\.?\s+)?"
    r"(?P<name>[A-Z][A-Za-z0-9\- ]{2,40}?)\s+"
    r"(?P<strength>\d+(?:\.\d+)?\s*(?:mg|mcg|g|mL|ml|units?))\b\.?"
    r"(?:\s*[,\-–]?\s*(?P<directions>.+))?$",
    re.IGNORECASE,
)
_DIRECTIONS_LINE_RE = re.compile(
    r"\b(?:take|tab|cap|twice|once|three times|daily|times a day|after meals|before meals|s[o0]s|every \d+\s*h(?:ours?|rs?)|for \d+\s*days?|days?|x\s*\d+)\b",
    re.IGNORECASE,
)
_OCR_SUSPECT_RE = re.compile(r"\bs0s\b|\b\d[a-z]+\d\b", re.IGNORECASE)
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

        for page_num, text in pages:
            lines = [raw.strip() for raw in text.splitlines() if raw.strip()]
            i = 0
            while i < len(lines):
                line = lines[i]

                if re.search(r"prescrib(?:ing|ed)?\s*date|\bdate\s*:", line, re.IGNORECASE):
                    m_date = re.search(_DATE_RE, line)
                    if m_date and not found_date:
                        found_date = True
                        facts.append(
                            CandidateFact(
                                field_name="prescribing_date",
                                extracted_value=m_date.group(1),
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=0.82,
                            )
                        )
                    i += 1
                    continue

                m_med = _MED_LINE_RE.match(line)
                if m_med:
                    name = m_med.group("name").strip(" :-,.")
                    strength = m_med.group("strength").strip()
                    directions = (m_med.group("directions") or "").strip() or None
                    dir_quote = line
                    dir_conf = 0.72 if directions else 0.0

                    # Support prescriptions where dosage directions wrap onto the next line.
                    if directions is None and i + 1 < len(lines):
                        next_line = lines[i + 1]
                        if not _MED_LINE_RE.match(next_line) and _DIRECTIONS_LINE_RE.search(next_line):
                            directions = next_line
                            dir_quote = next_line
                            # Lower confidence when OCR looks suspect (e.g. "S0s" instead of "SOS").
                            dir_conf = 0.55 if _OCR_SUSPECT_RE.search(next_line) else 0.74
                            i += 1

                    facts.append(
                        CandidateFact(
                            field_name="medication_name",
                            extracted_value=name,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.78,
                        )
                    )
                    facts.append(
                        CandidateFact(
                            field_name="strength",
                            extracted_value=strength,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.85,
                        )
                    )
                    facts.append(
                        CandidateFact(
                            field_name="dosage_directions",
                            extracted_value=directions,
                            original_wording=dir_quote,
                            supporting_quote=dir_quote if directions else "",
                            page_number=page_num,
                            confidence=dir_conf,
                        )
                    )
                i += 1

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
