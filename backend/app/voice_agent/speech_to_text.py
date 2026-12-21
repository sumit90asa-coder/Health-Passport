"""Sarvam Saaras v4 STT for the telephone calling agent using SARVAM_CALLING_API_KEY."""

from __future__ import annotations

import io
import logging

from app.voice_agent.config import get_calling_config
from app.voice_agent.language_manager import SARVAM_LANG_CODE
from app.services.voice.stt import MEDICAL_KEYTERMS

logger = logging.getLogger(__name__)


def transcribe_call_audio(audio_bytes: bytes, filename: str, language: str = "en") -> str:
    """Transcribe caller audio using the separate SARVAM_CALLING_API_KEY.

    Returns empty string if key is absent, audio is empty, or transcription fails.
    """
    if not audio_bytes:
        return ""
    cfg = get_calling_config()
    if not cfg.sarvam_calling_api_key:
        logger.warning("SARVAM_CALLING_API_KEY is not configured for calling agent STT.")
        return ""

    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=cfg.sarvam_calling_api_key)
    buf = io.BytesIO(audio_bytes)
    buf.name = filename if "." in filename else "caller.wav"
    sarvam_code = SARVAM_LANG_CODE.get(language, "unknown")

    try:
        res = client.speech_to_text.transcribe(
            file=buf,
            model=cfg.sarvam_stt_model,
            mode="transcribe",
            language_code=sarvam_code,
            keyterms=list(MEDICAL_KEYTERMS),
            request_options={"timeout_in_seconds": 15},
        )
        return (res.transcript or "").strip()
    except Exception as exc:
        logger.error("Calling agent STT failed: %s", type(exc).__name__)
        return ""
