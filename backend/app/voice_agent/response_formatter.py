"""Format RAG evidence into short, natural spoken answers for telephone callers."""

from __future__ import annotations

import re

from app.voice_agent.language_manager import prompt

_SOURCE_ASK_RE = re.compile(
    r"\b(where\s+did|which\s+(?:report|document|record)|source)\b|कहाँ से|किस रिपोर्ट|कोठून|कोणत्या रिपोर्ट",
    re.I,
)
_BRACKETS_RE = re.compile(r"\[[^\]]{1,160}\]")
_FILENAME_RE = re.compile(r"\b[\w-]+\.(?:pdf|png|jpe?g)\b", re.I)
_MARKDOWN_RE = re.compile(r"[*_`#]+")
_WHITESPACE_RE = re.compile(r"\s+")


def caller_asked_source(text: str) -> bool:
    return bool(_SOURCE_ASK_RE.search(text or ""))


def simplify_for_speech(text: str, max_chars: int = 340) -> str:
    """Strip filenames, citation brackets, and markdown while preserving numbers/units/dates."""
    cleaned = _BRACKETS_RE.sub("", text or "")
    cleaned = _FILENAME_RE.sub("your record", cleaned)
    cleaned = _MARKDOWN_RE.sub("", cleaned)
    cleaned = cleaned.replace("\n", ". ")
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(" ", 1)[0].strip() + "."
    return cleaned


def describe_source_naturally(lang: str, source_doc_type: str | None) -> str:
    key = {
        "prescription": "source_prescription",
        "lab_report": "source_lab_report",
        "discharge_summary": "source_discharge_summary",
    }.get(source_doc_type or "", "source_generic")
    return prompt(lang, key)
