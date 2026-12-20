import logging
import re
from dataclasses import dataclass
from typing import Literal

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
_UNCERTAINTY_RE = re.compile(
    r"\b(possible|probable|suspected|likely|unlikely|rule out|uncertain|if\b|review|pending)\b",
    re.IGNORECASE,
)
_HINGLISH_RE = re.compile(
    r"\b(kya|hai|hain|hota|hoti|hote|kaise|kab|kyu|kyun|matlab|dawai|dawa|bukhar|dard|"
    r"lena|leni|lene|khana|peena|raat|subah|dopahar|behtar|accha|acha|theek|thik|"
    r"mujhe|mera|meri|uska|uski|karna|karo|batao|bataye|ya|nahi|nhi|aur|ke|ki|ka|ko|se|mein|par)\b",
    re.IGNORECASE,
)
_MARATHI_WORDS_RE = re.compile(
    r"(?:आहे|आहेत|काय|कसे|कसा|कशी|म्हणजे|औषध|औषधे|गोळी|गोळ्या|ताप|सकाळी|दुपारी|संध्याकाळी|रात्री|"
    r"जेवणापूर्वी|जेवणानंतर|माझ्या|तुमच्या|\b(?:aahe|kay|kasa|kashi|mhanje|aushadh|sakaali|dupari|sandhyakali|ratri)\b)",
    re.IGNORECASE,
)

_SYSTEM_PROMPT = """You explain medical terms from patient records in plain, easy-to-understand language.
Rules:
1. Reply in the requested language/script (English, Hindi Devanagari, Marathi Devanagari, or Hinglish/Romanized Marathi if the user typed in Roman script).
2. Explain ONLY what the requested term, abbreviation, or measurement means in 1-2 short, clear sentences.
3. Preserve all numbers, units, negation (no, none, negative), and uncertainty qualifiers (possible, suspected, probable, if ... continues).
4. If OCR split a table row across lines (e.g. 'After 5 5' on one line and 'mg tablet food tablets' on the next) or separated numbers from column headers (e.g. 'Medicine Dose How often When Days Qty'), align the numbers with their column headers and units from the full document text rather than guessing.
5. NEVER diagnose the patient, interpret whether a value is normal/abnormal for them, or recommend starting, stopping, or changing any treatment.
6. If the user asks what medicine/treatment to give, or asks for a diagnosis, DO NOT rephrase their question. Directly refuse in the user's language, stating you can only explain medical terms from their record, not diagnose or recommend treatment.
7. Output plain text only (no markdown **asterisks**)."""


@dataclass(frozen=True)
class TermExplanation:
    term: str
    explanation: str
    model: str
    uncertainty_noted: bool


SupportedLang = Literal["en", "hi", "mr", "sd", "kn"]


def resolve_explanation_script_rule(
    clean_term: str, language: SupportedLang | None = None
) -> str:
    """Choose response language rule prioritizing explicit query script/keywords, then UI language."""
    has_devanagari = bool(re.search(r"[\u0900-\u097F]", clean_term))
    has_marathi = bool(_MARATHI_WORDS_RE.search(clean_term))
    has_hinglish = bool(_HINGLISH_RE.search(clean_term))

    if has_devanagari:
        if has_marathi or language == "mr":
            return "Reply ONLY in Marathi (Devanagari script)."
        return "Reply ONLY in Hindi (Devanagari script)."
    if has_marathi:
        return "Reply ONLY in Marathi."
    if has_hinglish:
        return (
            "Reply ONLY in Hinglish (Hindi written in Roman/Latin letters, e.g. "
            "'Homeopathy ek alternative medicine system hai...'). "
            "NEVER reply in pure English and NEVER use Devanagari script."
        )
    if language == "hi":
        return "Reply ONLY in simple, patient-friendly Hindi (Devanagari script)."
    if language == "mr":
        return "Reply ONLY in simple, patient-friendly Marathi (Devanagari script)."
    if language == "sd":
        return "Reply ONLY in simple, patient-friendly Sindhi (Perso-Arabic script سنڌي). Keep drug names, test names, numbers, and units in exact English spelling."
    if language == "kn":
        return "Reply ONLY in simple, patient-friendly Kannada (ಕನ್ನಡ script). Keep drug names, test names, numbers, and units in exact English spelling."
    return "Reply ONLY in simple English."


def explain_medical_term(
    term: str, context: str = "", language: SupportedLang | None = None
) -> TermExplanation:
    """Explain a medical term in plain language (en, hi, mr, sd, kn) using Groq LLM."""
    settings = get_settings()
    if not settings.llm_api_key:
        raise RuntimeError("LLM_API_KEY is not configured.")

    model = settings.llm_model or "openai/gpt-oss-20b"
    clean_term = term.strip()
    clean_context = context.strip()

    script_rule = resolve_explanation_script_rule(clean_term, language=language)
    user_msg = f"User query: {clean_term}\nLanguage/script requirement: {script_rule}"
    if clean_context and clean_context.lower() != clean_term.lower():
        user_msg += (
            "\nDocument context (use headers/adjacent lines to align split table rows, "
            "and preserve numbers, units, negation, and uncertainty):\n"
            f"{clean_context[:3000]}"
        )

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
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                "temperature": 0.1,
                "max_tokens": 450,
                "reasoning_effort": "low",
            },
            timeout=20.0,
        )
        res.raise_for_status()
        data = res.json()
        content = str(data["choices"][0]["message"]["content"]).replace("**", "").strip()
    except Exception as exc:
        logger.warning("Groq term explanation failed: %s", type(exc).__name__)
        raise RuntimeError("Could not generate plain-language explanation right now.") from exc

    uncertainty_noted = bool(_UNCERTAINTY_RE.search(f"{clean_term} {clean_context} {content}"))
    return TermExplanation(
        term=clean_term,
        explanation=content,
        model=model,
        uncertainty_noted=uncertainty_noted,
    )
