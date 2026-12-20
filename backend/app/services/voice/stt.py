"""Sarvam AI Saaras v4 remote Speech-to-Text service.

Privacy:
- Sends ONLY the audio bytes and a small static list of medical keyterms.
- Never sends document content, patient identifiers, or prior answers.
- Never logs the API key, raw audio, or full transcripts above DEBUG.
"""

from __future__ import annotations

import io
import logging
import math
import shutil
import subprocess
import time
import wave
from dataclasses import dataclass
from typing import Final

import numpy as np
from scipy.signal import resample_poly

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Single source of truth: app code -> (native UI label, Sarvam BCP-47 code).
# Note: Konkani is `kok-IN` (not `gom`) and Odia is `od-IN` (not `or`).
LANGUAGE_MAP: Final[dict[str, tuple[str, str]]] = {
    "auto": ("Auto-detect", "unknown"),
    "en": ("English", "en-IN"),
    "hinglish": ("Hinglish", "hi-IN"),
    "as": ("অসমীয়া", "as-IN"),
    "bn": ("বাংলা", "bn-IN"),
    "brx": ("बड़ो", "brx-IN"),
    "doi": ("डोगरी", "doi-IN"),
    "gu": ("ગુજરાતી", "gu-IN"),
    "hi": ("हिन्दी", "hi-IN"),
    "kn": ("ಕನ್ನಡ", "kn-IN"),
    "ks": ("کٲشُر", "ks-IN"),
    "gom": ("कोंकणी", "kok-IN"),
    "mai": ("मैथिली", "mai-IN"),
    "ml": ("മലയാളം", "ml-IN"),
    "mni": ("মৈতৈলোন্", "mni-IN"),
    "mr": ("मराठी", "mr-IN"),
    "ne": ("नेपाली", "ne-IN"),
    "or": ("ଓଡ଼ିଆ", "od-IN"),
    "pa": ("ਪੰਜਾਬੀ", "pa-IN"),
    "sa": ("संस्कृतम्", "sa-IN"),
    "sat": ("ᱥᱟᱱᱛᱟᱲᱤ", "sat-IN"),
    "sd": ("سنڌي", "sd-IN"),
    "ta": ("தமிழ்", "ta-IN"),
    "te": ("తెలుగు", "te-IN"),
    "ur": ("اردو", "ur-IN"),
}

# Inverse mapping for auto-detected responses (excludes `auto` and `hinglish`).
SARVAM_TO_APP_LANGUAGE: Final[dict[str, str]] = {
    sarvam_code: app_code
    for app_code, (_label, sarvam_code) in LANGUAGE_MAP.items()
    if app_code not in {"auto", "hinglish"}
}

# Static medical keyterms only (NEVER derived from patient documents or DB).
# Sarvam Saaras v4 limits: at most 50 terms, at most 64 characters each.
MEDICAL_KEYTERMS: Final[tuple[str, ...]] = (
    "HbA1c",
    "haemoglobin",
    "hemoglobin",
    "glucose",
    "creatinine",
    "cholesterol",
    "triglycerides",
    "TSH",
    "bilirubin",
    "platelet",
    "WBC",
    "RBC",
    "BP",
    "SpO2",
    "paracetamol",
    "amoxicillin",
    "metformin",
    "cetirizine",
    "azithromycin",
    "pantoprazole",
    "atorvastatin",
    "amlodipine",
    "losartan",
    "ibuprofen",
    "aspirin",
    "insulin",
    "omeprazole",
    "levothyroxine",
    "OD",
    "BD",
    "TDS",
    "QID",
    "SOS",
    "mg",
    "mcg",
    "mL",
    "g/dL",
    "mg/dL",
    "follow-up",
    "prescription",
)

_EXT_BY_CONTENT_TYPE: Final[dict[str, str]] = {
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/wave": ".wav",
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/opus": ".opus",
    "audio/mp4": ".mp4",
    "audio/x-m4a": ".m4a",
    "audio/m4a": ".m4a",
    "audio/aac": ".aac",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/flac": ".flac",
    "audio/aiff": ".aiff",
    "audio/amr": ".amr",
    "audio/x-ms-wma": ".wma",
}

_TARGET_SAMPLE_RATE = 16000
_RETRY_BACKOFF_SECONDS = 0.6


class SttError(Exception):
    """Structured, user-safe STT failure using stable API error codes."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class SttResult:
    transcript: str
    language: str
    stt_language_code: str
    request_id: str


def resolve_sarvam_language(app_language: str) -> tuple[str, str]:
    """Return (sarvam_language_code, sarvam_mode) for an internal app code."""
    settings = get_settings()
    code = (app_language or "auto").strip().lower()
    if code not in LANGUAGE_MAP:
        raise SttError(
            "invalid_language",
            f"Unsupported language code: {app_language}",
            status_code=400,
        )
    _label, sarvam_code = LANGUAGE_MAP[code]
    if code == "hinglish":
        return sarvam_code, settings.sarvam_stt_hinglish_mode
    return sarvam_code, settings.sarvam_stt_mode


def _extension_for_content_type(content_type: str | None) -> str:
    base = (content_type or "").split(";", 1)[0].strip().lower()
    return _EXT_BY_CONTENT_TYPE.get(base, ".webm")


def _resample_wav_to_16k_mono(audio_bytes: bytes) -> tuple[bytes, float]:
    """Convert WAV bytes in-process to 16 kHz mono 16-bit PCM WAV using stdlib + scipy."""
    with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if framerate <= 0 or channels <= 0:
        raise SttError("invalid_audio", "Could not read the recording; please try again.", 400)

    duration = nframes / float(framerate)
    if sampwidth == 1:
        samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sampwidth == 2:
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        samples = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise SttError("invalid_audio", "Unsupported WAV bit depth; please try again.", 400)

    if channels > 1:
        usable = (samples.size // channels) * channels
        samples = samples[:usable].reshape(-1, channels).mean(axis=1)

    if framerate != _TARGET_SAMPLE_RATE and samples.size > 0:
        gcd = math.gcd(_TARGET_SAMPLE_RATE, framerate)
        up = _TARGET_SAMPLE_RATE // gcd
        down = framerate // gcd
        samples = resample_poly(samples, up, down).astype(np.float32)

    pcm16 = np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
    out = io.BytesIO()
    with wave.open(out, "wb") as wf_out:
        wf_out.setnchannels(1)
        wf_out.setsampwidth(2)
        wf_out.setframerate(_TARGET_SAMPLE_RATE)
        wf_out.writeframes(pcm16.tobytes())
    return out.getvalue(), duration


def _convert_with_ffmpeg(audio_bytes: bytes, ext: str) -> tuple[bytes, float] | None:
    """Convert non-WAV audio via ffmpeg if installed; return None if unavailable."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        "pipe:0",
        "-ac",
        "1",
        "-ar",
        str(_TARGET_SAMPLE_RATE),
        "-f",
        "wav",
        "pipe:1",
    ]
    try:
        proc = subprocess.run(cmd, input=audio_bytes, capture_output=True, timeout=15)
        if proc.returncode != 0 or not proc.stdout:
            return None
        with wave.open(io.BytesIO(proc.stdout), "rb") as wf:
            duration = wf.getnframes() / float(wf.getframerate() or _TARGET_SAMPLE_RATE)
        return proc.stdout, duration
    except Exception:
        return None


def normalize_audio(
    audio_bytes: bytes,
    content_type: str | None = None,
    filename: str | None = None,
) -> tuple[bytes, str, float | None]:
    """Prepare audio for Sarvam STT.

    Returns (payload_bytes, safe_filename, duration_seconds_or_None).
    """
    settings = get_settings()
    if not audio_bytes:
        raise SttError("invalid_audio", "Recording is empty. Please try again.", 400)

    ext = _extension_for_content_type(content_type)
    if filename and "." in filename:
        cand_ext = "." + filename.rsplit(".", 1)[1].lower()
        if cand_ext in set(_EXT_BY_CONTENT_TYPE.values()):
            ext = cand_ext

    # WAV: normalize strictly in-process (hermetic, no ffmpeg required).
    is_wav = ext == ".wav" or audio_bytes[:4] == b"RIFF"
    if is_wav:
        try:
            wav_bytes, duration = _resample_wav_to_16k_mono(audio_bytes)
        except SttError:
            raise
        except Exception as exc:
            raise SttError("invalid_audio", "Could not read the recording; please try again.", 400) from exc
        if duration > settings.stt_max_seconds:
            raise SttError(
                "audio_too_long",
                f"Recording is limited to {settings.stt_max_seconds} seconds.",
                400,
            )
        return wav_bytes, "recording.wav", duration

    # Non-WAV containers: use ffmpeg when available; otherwise send raw bytes directly.
    converted = _convert_with_ffmpeg(audio_bytes, ext)
    if converted is not None:
        wav_bytes, duration = converted
        if duration > settings.stt_max_seconds:
            raise SttError(
                "audio_too_long",
                f"Recording is limited to {settings.stt_max_seconds} seconds.",
                400,
            )
        return wav_bytes, "recording.wav", duration

    return audio_bytes, f"recording{ext}", None


def _error_body_text(body: object) -> str:
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            return f"{err.get('code', '')} {err.get('message', '')}".lower()
        return str(body).lower()
    return str(body or "").lower()


def _map_sarvam_api_error(status_code: int | None, body: object) -> SttError:
    text = _error_body_text(body)
    if status_code == 403 or "invalid_api_key" in text:
        logger.error("Sarvam STT authentication failed (status=%s).", status_code)
        return SttError(
            "stt_auth_failed",
            "Voice input is temporarily unavailable due to a server configuration error.",
            503,
        )
    if status_code == 400:
        if any(tok in text for tok in ("30 second", "duration", "too long", "exceed")):
            return SttError(
                "audio_too_long",
                "Recording is limited to 30 seconds.",
                400,
            )
        return SttError(
            "invalid_audio",
            "Could not read the recording; please try again.",
            400,
        )
    if status_code in (429, 503):
        return SttError(
            "stt_unavailable",
            "Voice service is temporarily busy. Please try again or type your question.",
            503,
        )
    logger.error("Sarvam STT unexpected error (status=%s).", status_code)
    return SttError(
        "stt_unavailable",
        "Voice service is unavailable right now. Please type your question instead.",
        503,
    )


def _create_sarvam_client(api_key: str):
    from sarvamai import SarvamAI

    return SarvamAI(api_subscription_key=api_key)


def transcribe_audio(audio_bytes: bytes, filename: str, language: str = "auto") -> SttResult:
    """Single mock boundary for Sarvam Saaras v4 speech-to-text transcription."""
    settings = get_settings()
    if not audio_bytes:
        raise SttError("invalid_audio", "Recording is empty. Please try again.", 400)

    sarvam_lang, mode = resolve_sarvam_language(language)

    api_key = (settings.sarvam_api_key or "").strip()
    if not api_key:
        raise SttError(
            "stt_not_configured",
            "Voice input is not set up; please type your question instead.",
            503,
        )

    from sarvamai.core.api_error import ApiError

    client = _create_sarvam_client(api_key)
    safe_name = filename if "." in filename else "recording.webm"
    last_error: SttError | None = None

    for attempt in range(2):
        buf = io.BytesIO(audio_bytes)
        buf.name = safe_name
        try:
            response = client.speech_to_text.transcribe(
                file=buf,
                model=settings.sarvam_stt_model,
                mode=mode,
                language_code=sarvam_lang,
                keyterms=list(MEDICAL_KEYTERMS),
                request_options={"timeout_in_seconds": int(settings.stt_timeout_seconds)},
            )
            transcript = (response.transcript or "").strip()
            detected_code = response.language_code
            request_id = response.request_id or ""

            if not transcript:
                raise SttError(
                    "no_speech_detected",
                    "Could not hear anything. Please try again or pick a language.",
                    400,
                )

            if language == "auto":
                if not detected_code or detected_code not in SARVAM_TO_APP_LANGUAGE:
                    raise SttError(
                        "no_speech_detected",
                        "Could not detect language from the recording. Please try again or pick a language.",
                        400,
                    )
                resolved_app_lang = SARVAM_TO_APP_LANGUAGE[detected_code]
                resolved_sarvam_code = detected_code
            else:
                resolved_app_lang = language.strip().lower()
                resolved_sarvam_code = detected_code or sarvam_lang

            logger.info(
                "Sarvam STT ok: request_id=%s lang=%s sarvam_code=%s",
                request_id,
                resolved_app_lang,
                resolved_sarvam_code,
            )
            return SttResult(
                transcript=transcript,
                language=resolved_app_lang,
                stt_language_code=resolved_sarvam_code,
                request_id=request_id,
            )
        except SttError:
            raise
        except ApiError as exc:
            mapped = _map_sarvam_api_error(exc.status_code, exc.body)
            last_error = mapped
            if exc.status_code in (429, 503) and attempt == 0:
                time.sleep(_RETRY_BACKOFF_SECONDS)
                continue
            raise mapped from exc
        except Exception as exc:
            logger.error("Sarvam STT request failed: %s", type(exc).__name__)
            last_error = SttError(
                "stt_unavailable",
                "Voice service is unavailable right now. Please type your question instead.",
                503,
            )
            if attempt == 0:
                time.sleep(_RETRY_BACKOFF_SECONDS)
                continue
            raise last_error from exc

    raise last_error or SttError(
        "stt_unavailable",
        "Voice service is unavailable right now. Please type your question instead.",
        503,
    )
