"""Strict authorization-before-retrieval grounded QA engine.

Guarantees:
1. Computes authorized document IDs BEFORE querying chunks or facts.
2. Prioritizes structured ExtractedFact records over raw OCR lines.
3. Suppresses bare document headings (e.g. 'DOD PRESCRIPTION', 'LABORATORY REPORT').
4. Deduplicates citations by (document_id, page_number) and identical answer lines.
5. Never mentions, counts, or hints at inaccessible documents.
"""

import re
import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session, joinedload

from app.models.extracted_fact import ExtractedFact
from app.models.patient import Patient
from app.models.retrieval import DocumentChunk
from app.services.retrieval.access import get_authorized_document_ids

INSUFFICIENT_EVIDENCE_MSG = (
    "Insufficient evidence: I could not find this information in the medical records available to you."
)

_INSUFFICIENT_BY_LANG: dict[str, str] = {
    "en": INSUFFICIENT_EVIDENCE_MSG,
    "hi": "पर्याप्त प्रमाण नहीं मिला: मुझे आपके लिए उपलब्ध चिकित्सा रिकॉर्ड में यह जानकारी नहीं मिली।",
    "mr": "पुरेसा पुरावा सापडला नाही: तुमच्यासाठी उपलब्ध वैद्यकीय नोंदींमध्ये ही माहिती सापडली नाही.",
    "sd": "ناکافي ثبوت: توهان لاءِ دستياب طبي ريڪارڊ ۾ هي معلومات نه ملي.",
    "kn": "ಸಾಕಷ್ಟು ಸಾಕ್ಷ್ಯವಿಲ್ಲ: ನಿಮಗೆ ಲಭ್ಯವಿರುವ ವೈದ್ಯಕೀಯ ದಾಖಲೆಗಳಲ್ಲಿ ಈ ಮಾಹಿತಿ ಕಂಡುಬಂದಿಲ್ಲ.",
}

# Structural/question words that should NOT match bare headings like "DOD PRESCRIPTION".
_STOPWORDS = {
    "what", "was", "were", "is", "are", "the", "my", "in", "on", "of", "for",
    "to", "a", "an", "and", "or", "with", "from", "available", "recorded",
    "documented", "document", "documents", "report", "reports", "record", "records",
    "value", "values", "result", "results", "level", "levels", "show", "tell",
    "me", "give", "which", "when", "this", "that", "have", "has", "been", "about",
    "uploaded", "laboratory", "lab", "does", "say", "mentioned", "latest", "last",
    "please", "can", "you", "your", "prescription", "summary", "discharge",
    "instructions", "medicine", "medicines", "medication", "medications", "drug", "drugs",
    "follow", "followup",
    # Common Hindi/Marathi question words
    "क्या", "था", "थी", "थे", "है", "हैं", "मेरा", "मेरी", "मेरे", "माझा", "माझी", "माझे",
    "काय", "होता", "होती", "होते", "आहे", "आहेत", "कौन", "कोणत्या", "कोणती", "किती",
    "में", "मध्ये", "का", "के", "की", "चा", "ची", "चे", "पिछला", "शेवटचा", "परिणाम", "मान", "मूल्य",
}

_MULTILINGUAL_TERM_MAP: dict[str, tuple[str, ...]] = {
    "हीमोग्लोबिन": ("haemoglobin", "hemoglobin"),
    "हिमोग्लोबिन": ("haemoglobin", "hemoglobin"),
    "ग्लूकोज": ("glucose",),
    "ग्लुकोज": ("glucose",),
    "शुगर": ("glucose", "sugar"),
    "साखर": ("glucose", "sugar"),
    "कोलेस्ट्रॉल": ("cholesterol",),
    "कोलेस्टेरॉल": ("cholesterol",),
    "क्रिएटिनिन": ("creatinine",),
    "क्रिएटिनाइन": ("creatinine",),
    "पोटैशियम": ("potassium",),
    "पोटॅशियम": ("potassium",),
    "सोडियम": ("sodium",),
    "बुखार": ("fever",),
    "ताप": ("fever",),
    "पल्स": ("pulse",),
    "नाड़ी": ("pulse",),
    "नाडी": ("pulse",),
    "वजन": ("weight",),
    "तापमान": ("temperature", "temp"),
    "तारीख": ("date", "review", "visit"),
    "दिनांक": ("date", "review", "visit"),
    "तपासणी": ("checkup", "date", "review", "visit"),
    "जांच": ("checkup", "date", "test", "review"),
    "सांगा": ("tell",),
    "बताओ": ("tell",),
}

_HEADING_RE = re.compile(
    r"^(?:dod\s+)?(?:prescription|laboratory\s+report|pathology\s*&?\s*biochemistry\s+report|"
    r"discharge\s+summary|sample\s+document.*|medical\s+facility.*|medicine\s+name\s+dosage.*)$",
    re.IGNORECASE,
)

# Intent mapping from natural-language questions to structured ExtractedFact field names.
_INTENT_FIELDS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\b(?:medicine|medicines|medication|medications|drug|drugs|tablet|capsule)\b|(?:दवा|दवाई|दवाइयाँ|दवाइयां|औषध|औषधे|गोळी|गोळ्या)", re.I), ("medication_name", "strength", "dosage_directions", "duration")),
    (re.compile(r"\bfollow[- ]?up\b|(?:फॉलो[- ]?अप|दोबारा|पुढची\s*भेट|पुनर्तपासणी|सल्ले|सलाह)", re.I), ("follow_up_instructions", "follow_up_date", "additional_instructions")),
    (re.compile(r"\b(?:blood\s+pressure|bp)\b|(?:ब्लड\s*प्रेशर|रक्तचाप|रक्तदाब|बीपी)", re.I), ("vital_signs",)),
    (re.compile(r"\bhba1c\b", re.I), ("lab_result",)),
)


@dataclass(frozen=True)
class RetrievalAnswer:
    answer: str
    citations: list[dict]
    insufficient_evidence: bool


def _query_terms(question: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z0-9\u0900-\u097F]+", question.lower())
    meaningful = [t for t in tokens if len(t) >= 2 and t not in _STOPWORDS]
    expanded: list[str] = []
    for t in meaningful:
        expanded.append(t)
        if t in _MULTILINGUAL_TERM_MAP:
            expanded.extend(_MULTILINGUAL_TERM_MAP[t])
        elif t == "hemoglobin":
            expanded.append("haemoglobin")
        elif t == "haemoglobin":
            expanded.append("hemoglobin")
        elif t == "pressure" and "blood" in tokens:
            expanded.append("bp")
    return list(dict.fromkeys(expanded))


def _is_heading_noise(line: str) -> bool:
    stripped = line.strip(" :|-•*")
    if not stripped or len(stripped) < 4:
        return True
    return bool(_HEADING_RE.match(stripped))


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def answer_question(
    db: Session,
    patient: Patient,
    question: str,
    language: Literal["en", "hi", "mr", "sd", "kn"] | None = None,
) -> RetrievalAnswer:
    insufficient_msg = _INSUFFICIENT_BY_LANG.get(language or "en", INSUFFICIENT_EVIDENCE_MSG)

    # Step 1: Strictly resolve authorized documents on the backend BEFORE any query.
    authorized_ids: set[uuid.UUID] = get_authorized_document_ids(db, patient)
    if not authorized_ids:
        return RetrievalAnswer(insufficient_msg, [], True)

    q_lower = question.lower()
    terms = _query_terms(question)

    # Detect question intent to prioritize structured facts over generic OCR text.
    is_med_query = bool(_INTENT_FIELDS[0][0].search(q_lower))
    is_followup_query = bool(_INTENT_FIELDS[1][0].search(q_lower))
    is_bp_query = bool(_INTENT_FIELDS[2][0].search(q_lower))
    is_hba1c_query = bool(_INTENT_FIELDS[3][0].search(q_lower))
    is_blood_group_query = bool(
        re.search(r"\bblood\s+group\b|\bblood\s+type\b|ब्लड\s*ग्रुप|रक्तगट", q_lower)
    )

    # Step 2: Check structured ExtractedFact rows strictly inside authorized_ids first.
    if is_med_query or is_followup_query:
        target_fields = (
            ("medication_name", "strength", "dosage_directions")
            if is_med_query
            else ("follow_up_instructions", "follow_up_date", "follow_up", "additional_instructions")
        )
        facts = (
            db.query(ExtractedFact)
            .options(joinedload(ExtractedFact.document), joinedload(ExtractedFact.page))
            .filter(
                ExtractedFact.document_id.in_(authorized_ids),
                ExtractedFact.field_name.in_(target_fields),
            )
            .order_by(ExtractedFact.created_at)
            .all()
        )
        answer_lines: list[str] = []
        citations: list[dict] = []
        seen_text: set[str] = set()
        seen_cit_pages: set[tuple[str, int]] = set()
        seen_name_pages: set[tuple[str, int]] = set()

        for fact in facts:
            val = _clean_text(fact.corrected_value or fact.extracted_value or "")
            if not val or fact.document is None or fact.page is None:
                continue
            doc_name = fact.document.original_filename
            page_num = fact.page.page_number
            display = val if is_med_query else f"{fact.field_name.replace('_', ' ').title()}: {val}"
            norm = display.lower()
            if norm not in seen_text:
                seen_text.add(norm)
                answer_lines.append(display)
            if (str(fact.document_id), page_num) not in seen_cit_pages and (doc_name.lower(), page_num) not in seen_name_pages:
                seen_cit_pages.add((str(fact.document_id), page_num))
                seen_name_pages.add((doc_name.lower(), page_num))
                citations.append(
                    {
                        "document_id": str(fact.document_id),
                        "document_name": doc_name,
                        "page_number": page_num,
                        "chunk_id": str(fact.id),
                        "supporting_text": _clean_text(fact.supporting_quote or val)[:300],
                    }
                )

        if answer_lines and citations:
            return RetrievalAnswer("\n".join(answer_lines), citations, False)

    # Step 3: SQL pre-filter chunks strictly inside authorized_ids (private docs never enter memory).
    chunks = (
        db.query(DocumentChunk)
        .options(joinedload(DocumentChunk.document))
        .filter(DocumentChunk.document_id.in_(authorized_ids))
        .all()
    )
    if not chunks:
        return RetrievalAnswer(insufficient_msg, [], True)

    matches: list[tuple[int, DocumentChunk, str]] = []
    for chunk in chunks:
        for raw_line in chunk.chunk_text.splitlines():
            line = _clean_text(raw_line)
            if _is_heading_noise(line):
                continue
            low = line.lower()

            if is_bp_query:
                if re.search(r"\b(?:blood\s+pressure|bp)\b.*\d{2,3}\s*/\s*\d{2,3}", low) or re.search(r"\d{2,3}\s*/\s*\d{2,3}\s*mmhg", low):
                    matches.append((5, chunk, line))
                continue

            if is_blood_group_query:
                if re.search(r"\bblood\s+(?:group|type)\b", low):
                    matches.append((5, chunk, line))
                continue

            if is_hba1c_query:
                if "hba1c" in low and re.search(r"\d+(?:\.\d+)?\s*%", low):
                    matches.append((5, chunk, line))
                continue

            if is_followup_query:
                if re.search(r"\bfollow[- ]?up\b|\breview\s+date\b", low):
                    matches.append((4, chunk, line))
                continue

            if is_med_query:
                if re.search(
                    r"\b(?:tab|cap|syp|inj|drops|oint|solution|mg|mcg|ml|tablet|capsule|t\.i\.d|b\.i\.d|seg\s*:|sig\s*:)\b|\d+\s*-\s*\d+\s*-\s*\d+",
                    low,
                ):
                    matches.append((4, chunk, line))
                continue

            if not terms:
                continue
            score = sum(1 for term in terms if re.search(rf"\b{re.escape(term)}\b", low))
            # Boost lines that actually contain numeric measurements/units for clinical questions.
            if score > 0 and re.search(r"\d", low):
                score += 1
            if score > 0:
                matches.append((score, chunk, line))

    if not matches:
        return RetrievalAnswer(insufficient_msg, [], True)

    matches.sort(key=lambda item: (-item[0], item[1].page_number))

    # Step 4: Deduplicate identical answer lines AND deduplicate citations by (document_name, page_number).
    answer_lines = []
    citations = []
    seen_lines: set[str] = set()
    seen_doc_pages: set[tuple[str, int]] = set()
    for _score, chunk, line in matches:
        if chunk.document_id not in authorized_ids or chunk.document is None:
            continue
        norm_line = line.lower()
        if norm_line in seen_lines:
            continue
        seen_lines.add(norm_line)
        doc_name = chunk.document.original_filename
        answer_lines.append(line)
        dp_key = (doc_name.lower(), chunk.page_number)
        if dp_key not in seen_doc_pages:
            seen_doc_pages.add(dp_key)
            citations.append(
                {
                    "document_id": str(chunk.document_id),
                    "document_name": doc_name,
                    "page_number": chunk.page_number,
                    "chunk_id": str(chunk.id),
                    "supporting_text": line[:300],
                }
            )
        if len(answer_lines) >= 4:
            break

    if not answer_lines or not citations:
        return RetrievalAnswer(insufficient_msg, [], True)

    return RetrievalAnswer("\n".join(answer_lines), citations, False)
