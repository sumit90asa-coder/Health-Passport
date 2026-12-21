"""TTS for the telephone calling agent using SARVAM_CALLING_API_KEY with edge-tts fallback."""

from __future__ import annotations

import logging

from app.services.voice.tts import synthesize as edge_synthesize
from app.voice_agent.config import get_calling_config
from app.voice_agent.language_manager import SARVAM_LANG_CODE

logger = logging.getLogger(__name__)

_STATIC_PROMPT_AUDIO_CACHE: dict[tuple[str, str], str] = {}


async def synthesize_call_audio(
    text: str,
    language: str,
    *,
    cache_key: str | None = None,
) -> str | None:
    """Return base64 audio for a spoken prompt/answer.

    Caches ONLY non-sensitive static prompts when `cache_key` is provided.
    Never caches patient-specific medical answers across calls.
    """
    if not (text or "").strip():
        return None
    if cache_key and (language, cache_key) in _STATIC_PROMPT_AUDIO_CACHE:
        return _STATIC_PROMPT_AUDIO_CACHE[(language, cache_key)]

    audio_b64: str | None = None
    cfg = get_calling_config()
    if cfg.sarvam_calling_api_key:
        try:
            from sarvamai import SarvamAI

            client = SarvamAI(api_subscription_key=cfg.sarvam_calling_api_key)
            res = client.text_to_speech.convert(
                text=text[:500],
                language_code=SARVAM_LANG_CODE.get(language, "en-IN"),
                model=cfg.sarvam_tts_model if cfg.sarvam_tts_model in ("bulbul:v3", "bulbul:v4-flash") else "bulbul:v3",
                output_audio_codec="wav",
                speech_sample_rate=8000,
                pace=0.88,
            )
            audios = getattr(res, "audios", None) or []
            if audios:
                audio_b64 = str(audios[0])
        except Exception as exc:
            logger.warning("Sarvam calling TTS failed (%s); falling back to edge-tts.", type(exc).__name__)

    if not audio_b64:
        audio_b64 = await edge_synthesize(text, language)

    if cache_key and audio_b64:
        _STATIC_PROMPT_AUDIO_CACHE[(language, cache_key)] = audio_b64
    return audio_b64
