"""Multilingual Voice & Chat Assistant endpoints with strict authorization-first checks."""

import json
import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.auth import get_current_patient
from app.core.config import get_settings
from app.db.session import get_db
from app.models.patient import Patient
from app.models.retrieval import RetrievalConversation, RetrievalMessage
from app.schemas.retrieval import CitationItem
from app.services.voice.router import (
    _call_groq_text,
    _language_label,
    resolve_authorized_doc_context,
    route_assistant_query,
)
from app.services.voice.stt import (
    LANGUAGE_MAP,
    SttError,
    normalize_audio,
    transcribe_audio,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/assistant", tags=["assistant"])

_MAX_AUDIO_BYTES = 15 * 1024 * 1024
_UI_CACHE_LOCK = threading.Lock()
_UI_TRANSLATION_CACHE: dict[str, dict[str, str]] = {}


def _ui_cache_file() -> Path:
    return get_settings().storage_path / "ui_translations_cache.json"


def _load_ui_cache_locked() -> None:
    if _UI_TRANSLATION_CACHE:
        return
    path = _ui_cache_file()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for lang, mapping in data.items():
                    if isinstance(mapping, dict):
                        _UI_TRANSLATION_CACHE[lang] = {
                            str(k): str(v) for k, v in mapping.items()
                        }
        except Exception as exc:
            logger.warning("Failed to load UI translation cache: %s", type(exc).__name__)


def _save_ui_cache_locked() -> None:
    try:
        path = _ui_cache_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(_UI_TRANSLATION_CACHE, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Failed to save UI translation cache: %s", type(exc).__name__)


class AssistantQueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    language: str = Field(default="en", min_length=2, max_length=16)
    document_id: uuid.UUID | None = None
    share_token: str | None = Field(default=None, max_length=128)
    conversation_id: uuid.UUID | None = None


class AssistantResponse(BaseModel):
    conversation_id: uuid.UUID | None = None
    route: str
    language: str
    transcript: str
    answer: str
    citations: list[CitationItem]
    insufficient_evidence: bool
    audio_url_or_base64: str | None = None
    detected_language: str | None = None


def _persist_assistant_turn(
    db: Session,
    patient: Patient,
    user_text: str,
    result,
    conversation_id: uuid.UUID | None,
) -> uuid.UUID:
    """Save user and assistant turns into RetrievalConversation so Ask history survives reload."""
    owner_email = patient.email.strip().lower()
    conv: RetrievalConversation | None = None
    if conversation_id is not None:
        conv = (
            db.query(RetrievalConversation)
            .filter(
                RetrievalConversation.id == conversation_id,
                RetrievalConversation.owner_email == owner_email,
            )
            .first()
        )
    if conv is None:
        conv = RetrievalConversation(
            owner_email=owner_email,
            title=user_text.strip()[:80] or "Medical record query",
        )
        db.add(conv)
        db.flush()

    db.add(
        RetrievalMessage(
            conversation_id=conv.id,
            role="user",
            content=user_text.strip(),
            citations=[],
            insufficient_evidence=False,
        )
    )
    db.add(
        RetrievalMessage(
            conversation_id=conv.id,
            role="assistant",
            content=result.answer,
            citations=result.citations,
            insufficient_evidence=result.insufficient_evidence,
        )
    )
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    return conv.id


def _error_payload(code: str, message: str) -> dict:
    return {"code": code, "message": message}


@router.get("/languages")
def list_supported_languages() -> list[dict[str, str]]:
    """Return the app language codes, native labels, and Sarvam BCP-47 codes."""
    return [
        {"code": code, "label": label, "sarvam_code": sarvam_code}
        for code, (label, sarvam_code) in LANGUAGE_MAP.items()
    ]


class UiTranslationsRequest(BaseModel):
    language: str = Field(..., min_length=2, max_length=16)
    strings: dict[str, str] = Field(..., max_length=600)


class UiTranslationsResponse(BaseModel):
    language: str
    translations: dict[str, str]
    translated_count: int = 0
    cached: bool = False


_UI_BATCH_SEP = "\n###\n"


def _sarvam_translate_batch(lang: str, chunk: dict[str, str]) -> dict[str, str]:
    """Translate UI strings using Sarvam's native Indic translation API (no Groq 429s)."""
    settings = get_settings()
    api_key = (settings.sarvam_api_key or "").strip()
    if not api_key:
        return {}
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=api_key)
    sarvam_code = LANGUAGE_MAP[lang][1]
    kwargs: dict[str, str] = {"target_language_code": sarvam_code}
    if lang == "hinglish":
        kwargs.update(model="mayura:v1", mode="code-mixed", output_script="roman")
    else:
        kwargs.update(model="sarvam-translate:v1")

    keys = list(chunk.keys())
    values = [chunk[k] for k in keys]
    joined = _UI_BATCH_SEP.join(values)
    # Sarvam translate limit is ~2000 chars per request; split smaller if needed.
    if len(joined) <= 1800 and len(values) > 1:
        try:
            res = client.text.translate(input=joined, source_language_code="en-IN", **kwargs)
            parts = [p.strip() for p in (res.translated_text or "").split("###")]
            if len(parts) == len(keys) and all(parts):
                return dict(zip(keys, parts))
        except Exception as exc:
            logger.warning("Sarvam batch translate failed (%s): %s", lang, type(exc).__name__)

    # Exact 1-to-1 fallback per item when separator count differs or chunk is long.
    out: dict[str, str] = {}
    for k, v in zip(keys, values):
        try:
            res = client.text.translate(input=v, source_language_code="en-IN", **kwargs)
            text = (res.translated_text or "").strip()
            if text:
                out[k] = text
        except Exception as exc:
            logger.warning("Sarvam item translate failed (%s): %s", lang, type(exc).__name__)
    return out


def _translate_ui_chunk(lang: str, lang_desc: str, chunk: dict[str, str]) -> dict[str, str]:
    sarvam_out = _sarvam_translate_batch(lang, chunk)
    if len(sarvam_out) >= max(1, len(chunk) // 2):
        return sarvam_out

    # Fallback to Groq JSON translation if Sarvam is unconfigured.
    prompt = (
        f"Translate the JSON values below from English into natural, concise UI text in {lang_desc}.\n"
        "RULES:\n"
        "1. Return ONLY a valid JSON object with the EXACT same keys.\n"
        "2. Keep placeholders like {name}, {count}, {page}, {title}, {seconds}, {total} UNCHANGED.\n"
        "3. Keep brand/abbreviations like 'Health Passport', 'OCR', 'PDF', 'JPG', 'PNG', 'RAG', 'Groq', 'Sarvam AI', 'HbA1c' unchanged when natural.\n"
        "4. No markdown fences or commentary."
    )
    raw = _call_groq_text(prompt, json.dumps(chunk, ensure_ascii=False), max_tokens=4000)
    if not raw:
        return sarvam_out
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return {k: str(v) for k, v in parsed.items() if k in chunk and str(v).strip()}
    except Exception as exc:
        logger.warning("UI translation chunk JSON parse failed: %s", type(exc).__name__)
    return sarvam_out


@router.post("/ui-translations", response_model=UiTranslationsResponse)
async def translate_ui_strings(payload: UiTranslationsRequest) -> UiTranslationsResponse:
    """Translate UI chrome strings into any Sarvam-supported language, cached on disk."""
    lang = payload.language.strip().lower()
    if lang not in LANGUAGE_MAP or lang == "auto":
        raise HTTPException(
            status_code=400,
            detail=_error_payload("invalid_language", f"Unsupported language code: {payload.language}"),
        )
    if lang == "en":
        return UiTranslationsResponse(
            language=lang,
            translations=payload.strings,
            translated_count=len(payload.strings),
            cached=True,
        )

    def _run_serialized() -> tuple[dict[str, str], int, bool]:
        with _UI_CACHE_LOCK:
            _load_ui_cache_locked()
            cached_map = _UI_TRANSLATION_CACHE.setdefault(lang, {})
            missing = {k: v for k, v in payload.strings.items() if k not in cached_map}
            if not missing:
                merged = {k: cached_map.get(k, v) for k, v in payload.strings.items()}
                diff = sum(1 for k, v in payload.strings.items() if merged.get(k) != v)
                return merged, diff, True

            lang_desc = _language_label(lang)
            items = list(missing.items())
            # Small batches fit comfortably inside Sarvam translate's ~2000-char limit.
            chunks = [dict(items[i : i + 18]) for i in range(0, len(items), 18)]
            added = 0
            for chunk in chunks:
                res = _translate_ui_chunk(lang, lang_desc, chunk)
                if res:
                    cached_map.update(res)
                    added += len(res)
            if added > 0:
                _save_ui_cache_locked()

            merged = {k: cached_map.get(k, v) for k, v in payload.strings.items()}
            diff = sum(1 for k, v in payload.strings.items() if merged.get(k) != v)
            return merged, diff, False

    translations, translated_count, was_cached = await run_in_threadpool(_run_serialized)
    return UiTranslationsResponse(
        language=lang,
        translations=translations,
        translated_count=translated_count,
        cached=was_cached,
    )


@router.post("/query", response_model=AssistantResponse)
async def assistant_query(
    payload: AssistantQueryRequest,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> AssistantResponse:
    # Step A: Authorization strictly first.
    authorized_ids, doc_context = resolve_authorized_doc_context(
        db, patient, document_id=payload.document_id, share_token=payload.share_token
    )
    lang = payload.language.strip().lower()
    if lang not in LANGUAGE_MAP:
        raise HTTPException(
            status_code=400,
            detail=_error_payload("invalid_language", f"Unsupported language code: {payload.language}"),
        )

    result = await route_assistant_query(
        db,
        patient,
        payload.question.strip(),
        lang,
        authorized_ids=authorized_ids,
        doc_context=doc_context,
    )
    conv_id = (
        None
        if payload.share_token
        else _persist_assistant_turn(
            db, patient, payload.question.strip(), result, payload.conversation_id
        )
    )
    return AssistantResponse(
        conversation_id=conv_id,
        route=result.route,
        language=result.language,
        transcript=result.transcript,
        answer=result.answer,
        citations=[CitationItem(**c) for c in result.citations],
        insufficient_evidence=result.insufficient_evidence,
        audio_url_or_base64=result.audio_base64,
        detected_language=result.detected_language,
    )


@router.post("/voice", response_model=AssistantResponse)
async def assistant_voice(
    audio: UploadFile = File(...),
    language: str = Form("auto"),
    document_id: uuid.UUID | None = Form(None),
    share_token: str | None = Form(None),
    conversation_id: uuid.UUID | None = Form(None),
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> AssistantResponse:
    # Step A: Authorization strictly BEFORE reading or sending any audio to Sarvam.
    authorized_ids, doc_context = resolve_authorized_doc_context(
        db, patient, document_id=document_id, share_token=share_token
    )
    requested_lang = (language or "auto").strip().lower()
    if requested_lang not in LANGUAGE_MAP:
        raise HTTPException(
            status_code=400,
            detail=_error_payload("invalid_language", f"Unsupported language code: {language}"),
        )

    raw_bytes = await audio.read(_MAX_AUDIO_BYTES + 1)
    if len(raw_bytes) > _MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=400,
            detail=_error_payload("invalid_audio", "Recording is too large. Please keep it under 30 seconds."),
        )

    # Step A2: Normalize audio and invoke Sarvam Saaras v4 in a threadpool.
    try:
        norm_bytes, safe_name, _duration = await run_in_threadpool(
            normalize_audio, raw_bytes, audio.content_type, audio.filename
        )
        stt_res = await run_in_threadpool(
            transcribe_audio, norm_bytes, safe_name, requested_lang
        )
    except SttError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=_error_payload(exc.code, exc.message),
        ) from exc

    detected = stt_res.language if requested_lang == "auto" else None
    result = await route_assistant_query(
        db,
        patient,
        stt_res.transcript,
        stt_res.language,
        authorized_ids=authorized_ids,
        doc_context=doc_context,
        detected_language=detected,
    )
    conv_id = (
        None
        if share_token
        else _persist_assistant_turn(
            db, patient, stt_res.transcript, result, conversation_id
        )
    )
    return AssistantResponse(
        conversation_id=conv_id,
        route=result.route,
        language=result.language,
        transcript=result.transcript,
        answer=result.answer,
        citations=[CitationItem(**c) for c in result.citations],
        insufficient_evidence=result.insufficient_evidence,
        audio_url_or_base64=result.audio_base64,
        detected_language=result.detected_language,
    )
