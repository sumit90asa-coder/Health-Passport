"""Lightweight multilingual TTS layer using edge-tts with clean fallback.

If no server voice exists for a language or synthesis fails, returns (None, None)
so the frontend can fall back to window.speechSynthesis without failing the response.
"""

from __future__ import annotations

import base64
import logging
import re
from typing import Final

logger = logging.getLogger(__name__)

# Natural Microsoft Edge neural voices available for Indian languages + English-IN.
EDGE_TTS_VOICES: Final[dict[str, str]] = {
    "en": "en-IN-NeerjaNeural",
    "hinglish": "hi-IN-SwaraNeural",
    "hi": "hi-IN-SwaraNeural",
    "bn": "bn-IN-TanishaaNeural",
    "gu": "gu-IN-DhwaniNeural",
    "kn": "kn-IN-SapnaNeural",
    "ml": "ml-IN-SobhanaNeural",
    "mr": "mr-IN-AarohiNeural",
    "ne": "ne-NP-HemkalaNeural",
    "ta": "ta-IN-PallaviNeural",
    "te": "te-IN-ShrutiNeural",
    "ur": "ur-IN-GulNeural",
}

_CITATION_BRACKET_RE = re.compile(r"\[[^\]]{1,120}\]")
_MARKDOWN_RE = re.compile(r"[*_`#]+")
_WHITESPACE_RE = re.compile(r"\s+")


def prepare_speech_text(text: str, max_chars: int = 360) -> str:
    """Strip markdown and citation brackets and keep spoken reply concise (1-3 sentences)."""
    cleaned = _CITATION_BRACKET_RE.sub("", text or "")
    cleaned = _MARKDOWN_RE.sub("", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    if not cleaned:
        return ""
    sentences = re.split(r"(?<=[.!?।])\s+", cleaned)
    short = " ".join(sentences[:3]).strip()
    return short[:max_chars].strip()


async def synthesize(text: str, language: str) -> str | None:
    """Return base64-encoded MP3 audio string, or None when unavailable/failed."""
    lang_key = (language or "").strip().lower()
    spoken = prepare_speech_text(text)
    if lang_key in ("en", "auto", "") and re.search(r"[\u0900-\u097F]", spoken):
        lang_key = "hi"
    voice = EDGE_TTS_VOICES.get(lang_key)
    if not voice or not spoken:
        return None
    try:
        import edge_tts

        communicate = edge_tts.Communicate(spoken, voice=voice)
        audio_chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                audio_chunks.append(chunk["data"])
        if not audio_chunks:
            return None
        return base64.b64encode(b"".join(audio_chunks)).decode("ascii")
    except Exception as exc:
        logger.warning("TTS synthesis failed for lang=%s: %s", language, type(exc).__name__)
        return None
