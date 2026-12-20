"""Intent router bridging Sarvam STT, Groq Explainer, Authorized RAG, and TTS.

Strict guarantees:
- Authorization is resolved BEFORE reading/transcribing audio or querying records.
- Never fabricates medical values, diagnoses, or treatment recommendations.
- Never mentions or hints at inaccessible, expired, or revoked documents.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from typing import Literal

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document_page import DocumentPage
from app.models.patient import Patient
from app.models.share_grant import ShareGrant
from app.services.explainer import _HINGLISH_RE, _MARATHI_WORDS_RE, explain_medical_term
from app.services.retrieval.access import get_authorized_document_ids
from app.services.retrieval.engine import INSUFFICIENT_EVIDENCE_MSG, answer_question
from app.services.voice.stt import LANGUAGE_MAP
from app.services.voice.tts import synthesize

logger = logging.getLogger(__name__)

_GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"

# Fast deterministic intent cues (used directly and as fallback when LLM_API_KEY is unset).
_STRICT_EXPLAIN_RE = re.compile(
    r"\b(?:what\s+does\s+.+\s+mean|meaning\s+of|explain|define|abbreviation)\b|"
    r"(?:का\s*मतलब|क्या\s*होता\s*है|म्हणजे\s*काय|என்றால்\s*என்ன|అంటే\s*ఏమిటి|মানে\s*কি|અર્થ\s*શું)",
    re.IGNORECASE,
)
_EXPLAIN_INTENT_RE = re.compile(
    r"\b(?:what(?:'s|\s+is|\s+are|\s+does)|\bmeaning\s+of|\bexplain|\bdefine|\babbreviation|"
    r"tell\s+me\s+about|kya\s+hota\s+hai|kya\s+matlab|matlab\s+kya|mhanje\s+kay|kya\s+hai)\b|"
    r"(?:का\s*मतलब|क्या\s*होता\s*है|क्या\s*है|म्हणजे\s*काय|என்றால்\s*என்ன|అంటే\s*ఏమిటి|মানে\s*কি|અર્થ\s*શું)",
    re.IGNORECASE,
)
_RAG_INTENT_RE = re.compile(
    r"\b(?:my\s+(?:last|latest|past|previous|uploaded|prescription|report|record|lab|blood|hba1c|glucose|bp|follow|diagnosis|medicine|medications?|dose|dosage|vitals?|test|results?|checkup|date)|"
    r"in\s+my\s+(?:record|records|report|reports|prescription|prescriptions|file|files)|"
    r"meri\s+(?:purani|pichli|last|report|prescription|dawai)|"
    r"mere\s+(?:report|record|dawai|prescription)|"
    r"what\s+was(?:\s+my|\s+the)?|which\s+medicine|what\s+medicine|recorded|prescribed|follow[- ]?up\s+instruction)\b|"
    r"(?:मेरी|मेरा|मेरे|माझ्या|माझी|माझा)\s*(?:पिछली|पुरानी|रिपोर्ट|रिकॉर्ड|प्रिस्क्रिप्शन|तपासणी|जांच|तारीख|दवाई|औषध)?",
    re.IGNORECASE,
)

_INSUFFICIENT_BY_LANG: dict[str, str] = {
    "en": INSUFFICIENT_EVIDENCE_MSG,
    "hi": "पर्याप्त प्रमाण नहीं मिला: मुझे आपके लिए उपलब्ध चिकित्सा रिकॉर्ड में यह जानकारी नहीं मिली।",
    "mr": "पुरेसा पुरावा सापडला नाही: तुमच्यासाठी उपलब्ध वैद्यकीय नोंदींमध्ये ही माहिती सापडली नाही.",
    "sd": "ناکافي ثبوت: توهان لاءِ دستياب طبي ريڪارڊ ۾ هي معلومات نه ملي.",
    "kn": "ಸಾಕಷ್ಟು ಸಾಕ್ಷ್ಯವಿಲ್ಲ: ನಿಮಗೆ ಲಭ್ಯವಿರುವ ವೈದ್ಯಕೀಯ ದಾಖಲೆಗಳಲ್ಲಿ ಈ ಮಾಹಿತಿ ಕಂಡುಬಂದಿಲ್ಲ.",
}


@dataclass(frozen=True)
class AssistantResult:
    route: Literal["explain", "rag"]
    language: str
    transcript: str
    answer: str
    citations: list[dict]
    insufficient_evidence: bool
    audio_base64: str | None = None
    detected_language: str | None = None


def _language_label(app_lang: str) -> str:
    if app_lang == "hinglish":
        return "Hinglish (Hindi written in Roman/Latin script)"
    entry = LANGUAGE_MAP.get(app_lang)
    if entry:
        return f"{entry[0]} ({entry[1]})"
    return "English (en-IN)"


def _call_groq_text(system_prompt: str, user_prompt: str, max_tokens: int = 350) -> str | None:
    """Thin LLM helper using the existing Groq config. Returns None if unavailable."""
    settings = get_settings()
    if not settings.llm_api_key:
        return None
    model = settings.llm_model or "openai/gpt-oss-20b"
    try:
        res = httpx.post(
            _GROQ_CHAT_URL,
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.0,
                "max_tokens": max(max_tokens, 180),
                "reasoning_effort": "low",
            },
            timeout=20.0,
        )
        res.raise_for_status()
        content = str(res.json()["choices"][0]["message"]["content"]).replace("**", "").strip()
        return content or None
    except Exception as exc:
        detail = (
            f"HTTP {exc.response.status_code}"
            if isinstance(exc, httpx.HTTPStatusError)
            else type(exc).__name__
        )
        logger.warning("Groq helper call failed: %s", detail)
        return None


def classify_intent(query: str) -> Literal["explain", "rag"]:
    """Classify user query into 'explain' (medical terminology) or 'rag' (patient history)."""
    clean = (query or "").strip()
    if not clean:
        return "rag"

    has_rag_cue = bool(_RAG_INTENT_RE.search(clean))
    has_explain_cue = bool(_EXPLAIN_INTENT_RE.search(clean))
    if has_rag_cue and not _STRICT_EXPLAIN_RE.search(clean):
        return "rag"
    if has_explain_cue and not has_rag_cue:
        return "explain"

    # Ambiguous query: ask Groq for a single-word classification if configured.
    llm_route = _call_groq_text(
        "Classify the medical assistant query into exactly one word: "
        "'explain' if asking what a medical term, medicine/drug name (e.g. paracetamol, dolo650), abbreviation, dosage pattern (like 0-0-1), or test name means; "
        "'rag' if asking about the patient's own history, past prescriptions, medicines, lab values, follow-up dates, or records. "
        "Reply ONLY with 'explain' or 'rag'.",
        clean,
        max_tokens=120,
    )
    if llm_route:
        tok = llm_route.lower().strip(" .`\"'")
        if tok == "explain":
            return "explain"
        if tok == "rag":
            return "rag"

    return "explain" if has_explain_cue else "rag"


def _translate_query_to_english(query: str, language: str) -> str:
    """Translate non-English RAG search intent to English while preserving numbers/units/drug names."""
    if language == "en":
        return query
    translated = _call_groq_text(
        "Translate this medical-record lookup question into concise English search terms. "
        "Preserve ALL numbers, units, drug names, test names (e.g. HbA1c), and negation exactly. "
        "Output ONLY the translated question, nothing else.",
        query,
        max_tokens=250,
    )
    return translated or query


def _render_grounded_answer(
    english_answer: str, language: str, insufficient: bool, query: str = ""
) -> str:
    """Render a grounded RAG answer (or insufficient-evidence notice) in the target language."""
    if insufficient:
        if language in _INSUFFICIENT_BY_LANG:
            return _INSUFFICIENT_BY_LANG[language]
        translated = _call_groq_text(
            f"Translate this message strictly into {_language_label(language)}. "
            "Do not add any extra information or mention hidden documents.",
            INSUFFICIENT_EVIDENCE_MSG,
            max_tokens=180,
        )
        return translated or INSUFFICIENT_EVIDENCE_MSG

    lang_desc = _language_label(language)
    rendered = _call_groq_text(
        f"Answer the patient's question naturally and concisely in {lang_desc} (1-2 clear sentences suitable for speaking aloud), "
        "using ONLY the provided Grounded record facts.\n"
        "CRITICAL RULES:\n"
        "1. Select only the facts relevant to the patient's question. Ignore unrelated OCR noise or artifacts "
        "(such as 'Phone or address', 'oooo', patient IDs unless asked, or medicine expiry dates when asked for a checkup/visit date).\n"
        "2. Write ALL normal prose, labels, and explanations cleanly in "
        f"{lang_desc} (never leave broken English fragments like 'or' / 'if' / 'Phone' mixed into sentences).\n"
        "3. Keep exact drug names (e.g., Paracetamol, Dolo650), test names (e.g., HbA1c, Glucose), numbers, units (mg, mg/dL), and dates verbatim.\n"
        "4. Preserve negation and uncertainty qualifiers (e.g., 'if the fever continues', 'possible') accurately.\n"
        "5. NEVER add outside facts, diagnoses, or treatment advice. Plain text only (no markdown).",
        f"Patient question: {query}\n\nGrounded record facts:\n{english_answer}",
        max_tokens=450,
    )
    return rendered or english_answer


def resolve_authorized_doc_context(
    db: Session,
    patient: Patient,
    document_id: uuid.UUID | None = None,
    share_token: str | None = None,
) -> tuple[set[uuid.UUID], str]:
    """Return (authorized_ids, context_text_for_optional_doc).

    Authorization is enforced strictly before returning any document context.
    """
    authorized_ids = get_authorized_document_ids(db, patient)

    if share_token:
        grant = (
            db.query(ShareGrant)
            .filter(ShareGrant.token == share_token.strip())
            .first()
        )
        if grant is not None and grant.is_active():
            authorized_ids |= {d.id for d in grant.documents}

    context_text = ""
    if document_id is not None and document_id in authorized_ids:
        pages = (
            db.query(DocumentPage)
            .filter(DocumentPage.document_id == document_id)
            .order_by(DocumentPage.page_number)
            .limit(2)
            .all()
        )
        context_text = "\n".join(p.extracted_text or "" for p in pages)[:3000]

    return authorized_ids, context_text


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")


def _resolve_script_language(text: str, query: str, fallback_lang: str) -> str:
    """Ensure Devanagari/Kannada queries and replies use a matching TTS/reply language."""
    combined = f"{query}\n{text}"
    if _DEVANAGARI_RE.search(combined):
        if fallback_lang == "mr" or _MARATHI_WORDS_RE.search(combined):
            return "mr"
        return "hi"
    if _KANNADA_RE.search(combined):
        return "kn"
    if fallback_lang == "en" and _HINGLISH_RE.search(combined):
        return "hinglish"
    return fallback_lang


async def route_assistant_query(
    db: Session,
    patient: Patient,
    query: str,
    language: str,
    *,
    authorized_ids: set[uuid.UUID],
    doc_context: str = "",
    detected_language: str | None = None,
    with_tts: bool = True,
) -> AssistantResult:
    """Route a typed or transcribed query to Groq Explainer or Authorized RAG + TTS."""
    resolved_lang = (language or "en").strip().lower()
    if resolved_lang == "auto":
        resolved_lang = "en"
    if resolved_lang == "en":
        resolved_lang = _resolve_script_language("", query, resolved_lang)

    route = classify_intent(query)

    if route == "explain":
        lang_desc = _language_label(resolved_lang)
        if resolved_lang in ("en", "hi", "mr", "sd", "kn"):
            explainer_lang: Literal["en", "hi", "mr", "sd", "kn"] = resolved_lang  # type: ignore[assignment]
            try:
                explained = explain_medical_term(
                    f"{query} (Keep all medical terms, drug names, lab tests, abbreviations, numbers, and units in exact English spelling; do not translate them.)",
                    context=doc_context,
                    language=explainer_lang,
                )
                answer = explained.explanation
            except RuntimeError:
                answer = (
                    "Plain-language explanation is temporarily unavailable. "
                    "Please check your document or try again later."
                )
        else:
            # Avoid conflicting 'Reply ONLY in simple English' rule from explain_medical_term().
            ctx_block = f"\nDocument context:\n{doc_context[:3000]}" if doc_context else ""
            explained_text = _call_groq_text(
                f"You explain medical terms from patient records in plain, easy-to-understand {lang_desc}.\n"
                "Rules:\n"
                f"1. Reply in {lang_desc} in 1-2 short, clear sentences suitable for speaking aloud.\n"
                "2. Keep ALL medical terms, drug names, lab test names, clinical abbreviations (OD, BD, TDS, SOS), "
                "numbers, dosages, and units in their EXACT original English spelling and pronunciation. "
                "DO NOT translate medical terms into local dictionary words.\n"
                "3. Preserve negation and uncertainty qualifiers (possible, suspected, if ... continues).\n"
                "4. NEVER diagnose or recommend starting, stopping, or changing treatment.\n"
                "5. Plain text only (no markdown).",
                f"User query: {query}{ctx_block}",
                max_tokens=300,
            )
            answer = explained_text or (
                "Plain-language explanation is temporarily unavailable. "
                "Please check your document or try again later."
            )
        citations: list[dict] = []
        insufficient = False
    else:
        search_query = _translate_query_to_english(query, resolved_lang)
        rag_lang: Literal["en", "hi", "mr", "sd", "kn"] | None = (
            resolved_lang if resolved_lang in ("en", "hi", "mr", "sd", "kn") else "en"
        )
        rag_result = answer_question(db, patient, search_query, language=rag_lang)
        insufficient = rag_result.insufficient_evidence
        # Defense in depth: ensure every returned citation belongs to authorized_ids.
        citations = [
            c for c in rag_result.citations if uuid.UUID(str(c["document_id"])) in authorized_ids
        ] if not insufficient else []
        if not insufficient and not citations:
            insufficient = True
        answer = _render_grounded_answer(
            rag_result.answer, resolved_lang, insufficient, query=query
        )

    reply_lang = _resolve_script_language(answer, query, resolved_lang)
    audio_b64 = await synthesize(answer, reply_lang) if with_tts else None

    return AssistantResult(
        route=route,
        language=reply_lang,
        transcript=query,
        answer=answer,
        citations=citations,
        insufficient_evidence=insufficient,
        audio_base64=audio_b64,
        detected_language=detected_language,
    )
