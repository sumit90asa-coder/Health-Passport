"""Replaceable LLM extraction provider with a deterministic regex/line fallback.

When no LLM credentials are configured, DeterministicExtractor extracts only fields
explicitly evidenced in the text and marks missing fields as None/needs_review.
"""

import re
from typing import Protocol

from app.schemas.extraction import CandidateFact, DocumentType, ExtractionOutput
from app.services.document_processing.date_classifier import extract_context_dates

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
    ("follow_up", re.compile(r"^(?:follow\s*[\-\s]?up|review\s*date)\s*[:\s]*(.+)$", re.IGNORECASE)),
    ("patient_identifier", re.compile(r"^(?:id|patient(?:'s)?\s*(?:id|name))\s*[:\s]*(.+)$", re.IGNORECASE)),
    ("prescriber", re.compile(r"^.*reg\.?\s*no\.?\s*[:\s]*.*$", re.IGNORECASE)),
    ("advice", re.compile(r"^(?:\*\s*|advice\s*:\s*|seg\s*:\s*|sig\s*:\s*)(.+)$", re.IGNORECASE)),
    ("manufacturer", re.compile(r"^mfgr\s*:\s*(.+)$", re.IGNORECASE)),
    ("lot_number", re.compile(r"^lot\s*no\.?\s*:\s*(.+)$", re.IGNORECASE)),
    ("expiry_date", re.compile(r"^exp(?:iry)?\s*date\s*:\s*(.+)$", re.IGNORECASE)),
    ("filled_by", re.compile(r"^filled\s*by\s*:\s*(.+)$", re.IGNORECASE)),
]
_RX_SECTION_HEADERS: dict[str, str] = {
    "diagnosis": "diagnosis",
    "complaints": "complaints",
    "findings": "findings",
    "advice": "additional_instructions",
    "advice given": "additional_instructions",
    "tests advised": "tests_advised",
    "medical facility": "medical_facility",
    "(subscription)": "medication_name",
}
_RX_FORM_MED_RE = re.compile(
    r"\b(?P<form>TAB|CAP|SYP|INJ|DROPS|OINT)\.\s*(?P<name>[A-Z][A-Za-z0-9\-]+(?:\s+[A-Z][A-Za-z0-9\-]+)?)",
    re.IGNORECASE,
)
_MED_LINE_RE = re.compile(
    r"^\s*(?:\d+[.)]\s*)?"
    r"(?:medication\s*[:\-]\s*)?"
    r"(?:(?P<form>tab|cap|syr|inj|oint|drops?)\.?\s+)?"
    r"(?P<name>[A-Z][A-Za-z0-9\- ]{2,40}?)\s+"
    r"(?P<strength>\d+(?:\.\d+)?\s*(?:mg|mcg|g|mL|ml|units?))\b\.?"
    r"(?:\s*[,\-–]?\s*(?P<directions>.+))?$",
    re.IGNORECASE,
)
# Handles tabular clinic Rx rows without inline strength, including fused OCR prefixes like "1)TAB." or "3TAB."
_TABLE_MED_LINE_RE = re.compile(
    r"^\s*(?:(?P<num>\d+)\s*[.)]?\s*)?"
    r"(?P<form>TAB|CAP|SYR|INJ|OINT|DROPS?)\.?\s*"
    r"(?P<name>[A-Z][A-Za-z0-9\- ]{2,35}?)"
    r"(?:\s+(?P<rest>(?:\d+(?:/\d+)?\s*(?:morn(?:ing)?|mom(?:ing)?|aft(?:ernoon)?|at|eve(?:ning)?|night|once|twice|daily|bd|tds|od|sos|s0s).*|\d+\s*days?.*)))?$",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(r"\b(\d+(?:\s*[\-–]\s*\d+)?\s*days?|\d+\s*weeks?|\d+\s*months?)\b", re.IGNORECASE)
_TABLE_NOTE_LINE_RE = re.compile(r"^\s*\(?\s*(?:before\s*food|after\s*food|with\s*food|before\s*meals|after\s*meals)\b", re.IGNORECASE)
_DIRECTIONS_LINE_RE = re.compile(
    r"\b(?:take|tab|cap|twice|once|three times|daily|times a day|after meals|before meals|after\s*food|before\s*food|s[o0]s|every \d+\s*h(?:ours?|rs?)|for \d+\s*days?|days?|x\s*\d+)\b",
    re.IGNORECASE,
)
_OCR_SUSPECT_RE = re.compile(r"\bs0s\b|moming|\b\d[a-z]+\d\b", re.IGNORECASE)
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
        found_followup = False

        # Context-aware date extraction handles DD-MMM-YYYY, glued timestamps, and ignores EXP/DOB/EDITION dates.
        for cd in extract_context_dates(pages, "prescription"):
            if cd.date_type == "prescribing_date" and not found_date:
                found_date = True
                facts.append(
                    CandidateFact(
                        field_name="prescribing_date",
                        extracted_value=cd.raw_text,
                        original_wording=cd.evidence_line,
                        supporting_quote=cd.evidence_line,
                        page_number=cd.page_number,
                        confidence=cd.confidence,
                    )
                )
            elif cd.date_type == "follow_up_date" and not found_followup:
                found_followup = True
                facts.append(
                    CandidateFact(
                        field_name="follow_up_date",
                        extracted_value=cd.raw_text,
                        original_wording=cd.evidence_line,
                        supporting_quote=cd.evidence_line,
                        page_number=cd.page_number,
                        confidence=cd.confidence,
                    )
                )

        for page_num, text in pages:
            lines = [raw.strip() for raw in text.splitlines() if raw.strip()]
            i = 0
            while i < len(lines):
                line = lines[i]
                if re.search(
                    r"prescrib(?:ing|ed)?\s*date|\bdate\s*:|\bexp(?:iry)?\s*date|\bedition\s+of",
                    line,
                    re.IGNORECASE,
                ):
                    i += 1
                    continue

                if re.match(r"^for\s*\(", line, re.IGNORECASE) and i + 1 < len(lines):
                    facts.append(
                        CandidateFact(
                            field_name="patient_identifier",
                            extracted_value=lines[i + 1],
                            original_wording=lines[i + 1],
                            supporting_quote=lines[i + 1],
                            page_number=page_num,
                            confidence=0.80,
                        )
                    )
                    i += 2
                    continue

                if line.lower() == "(inscription)":
                    j = i + 1
                    while j < len(lines) and not lines[j].startswith("(") and not re.match(
                        r"^(?:seg|sig|mfgr|lot|exp)\b", lines[j], re.IGNORECASE
                    ):
                        facts.append(
                            CandidateFact(
                                field_name="medication_name",
                                extracted_value=lines[j],
                                original_wording=lines[j],
                                supporting_quote=lines[j],
                                page_number=page_num,
                                confidence=0.78,
                            )
                        )
                        j += 1
                    i = j
                    continue

                section_field = _RX_SECTION_HEADERS.get(line.rstrip(":").strip().lower())
                if section_field and i + 1 < len(lines):
                    next_val = lines[i + 1]
                    if next_val.rstrip(":").strip().lower() not in _RX_SECTION_HEADERS:
                        facts.append(
                            CandidateFact(
                                field_name=section_field,
                                extracted_value=next_val,
                                original_wording=next_val,
                                supporting_quote=next_val,
                                page_number=page_num,
                                confidence=0.80,
                            )
                        )
                        i += 2
                        continue

                if re.search(r"\b(?:BP|Temp|Pulse|SpO2|Weight)\b", line, re.IGNORECASE) and re.search(r"\d", line):
                    facts.append(
                        CandidateFact(
                            field_name="vitals",
                            extracted_value=line,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.80,
                        )
                    )
                    i += 1
                    continue

                matched_kv = False
                for field_name, pattern in _RX_KV_RULES:
                    m_kv = pattern.match(line)
                    if m_kv:
                        val = m_kv.group(1).strip() if m_kv.lastindex else line
                        if val:
                            facts.append(
                                CandidateFact(
                                    field_name=field_name,
                                    extracted_value=val,
                                    original_wording=line,
                                    supporting_quote=line,
                                    page_number=page_num,
                                    confidence=0.80,
                                )
                            )
                        matched_kv = True
                        break
                if matched_kv or _MED_HEADER_RE.match(line):
                    i += 1
                    continue

                m_row = _PIPE_MED_ROW_RE.match(line)
                if m_row:
                    name = m_row.group("name").strip(" :-,")
                    dosage = m_row.group("dosage").strip()
                    duration = (m_row.group("duration") or "").strip()
                    directions = f"{dosage} ({duration})" if duration else dosage
                    facts.append(
                        CandidateFact(
                            field_name="medication_name",
                            extracted_value=name,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.82,
                        )
                    )
                    facts.append(
                        CandidateFact(
                            field_name="dosage_directions",
                            extracted_value=directions,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.80,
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

                    if directions is None and i + 1 < len(lines):
                        next_line = lines[i + 1]
                        if not _MED_LINE_RE.match(next_line) and _DIRECTIONS_LINE_RE.search(next_line):
                            directions = next_line
                            dir_quote = next_line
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
                    continue

                m_tab = _TABLE_MED_LINE_RE.match(line)
                if m_tab and not re.search(r"\bmedicine\s+name\b", line, re.IGNORECASE):
                    form = m_tab.group("form").upper()
                    name = m_tab.group("name").strip(" :-,.")
                    rest = (m_tab.group("rest") or "").strip()
                    row_conf = 0.58 if _OCR_SUSPECT_RE.search(line) else 0.74

                    # Extract duration separately if present on the same medication row.
                    m_dur = _DURATION_RE.search(rest)
                    duration = m_dur.group(1) if m_dur else None

                    # Attach immediate meal/timing note on the following line without merging adjacent medications.
                    instructions = None
                    if i + 1 < len(lines) and _TABLE_NOTE_LINE_RE.search(lines[i + 1]):
                        instructions = lines[i + 1]
                        i += 1

                    facts.append(
                        CandidateFact(
                            field_name="medication_name",
                            extracted_value=f"{form}. {name}",
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=row_conf,
                        )
                    )
                    if rest:
                        facts.append(
                            CandidateFact(
                                field_name="dosage_directions",
                                extracted_value=rest,
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=row_conf,
                            )
                        )
                    if duration:
                        facts.append(
                            CandidateFact(
                                field_name="duration",
                                extracted_value=duration,
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=0.80,
                            )
                        )
                    if instructions:
                        facts.append(
                            CandidateFact(
                                field_name="instructions",
                                extracted_value=instructions,
                                original_wording=instructions,
                                supporting_quote=instructions,
                                page_number=page_num,
                                confidence=0.72,
                            )
                        )
                    i += 1
                    continue

                m_form_med = _RX_FORM_MED_RE.search(line)
                if m_form_med and "|" not in line:
                    med_name = f"{m_form_med.group('form').upper()}. {m_form_med.group('name').strip()}"
                    facts.append(
                        CandidateFact(
                            field_name="medication_name",
                            extracted_value=med_name,
                            original_wording=line,
                            supporting_quote=line,
                            page_number=page_num,
                            confidence=0.80,
                        )
                    )
                    dose_match = re.search(r"\b\d+\s*-\s*\d+\s*-\s*\d+\b", line)
                    if dose_match:
                        facts.append(
                            CandidateFact(
                                field_name="dosage_directions",
                                extracted_value=dose_match.group(0),
                                original_wording=line,
                                supporting_quote=line,
                                page_number=page_num,
                                confidence=0.76,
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

                if re.search(r"report(?:ed)?\s*(?:date|on)|date\s+reported", line, re.IGNORECASE):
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

                if re.search(r"admission\s*date|date\s+of\s+admission|admitted\s+on", line, re.IGNORECASE):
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
                elif re.search(r"discharge\s*date|date\s+of\s+discharge|discharged\s+on", line, re.IGNORECASE):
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
