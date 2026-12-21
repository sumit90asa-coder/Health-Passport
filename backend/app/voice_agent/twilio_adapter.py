"""Twilio Programmable Voice webhook + bidirectional Media Streams WebSocket adapter.

Audio contract (Twilio Media Streams):
- Inbound `media.payload`: base64-encoded raw G.711 mu-law (8 kHz, mono, NO WAV header).
- Outbound `media.payload`: base64-encoded raw G.711 mu-law (8 kHz, mono, NO WAV header).
- Reuses existing `voice_agent.conversation`, `voice_agent.session_manager`,
  `voice_agent.speech_to_text`, `voice_agent.text_to_speech`, and PostgreSQL RAG pipeline.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import threading
import time
from datetime import datetime, timezone
from typing import Mapping
from xml.sax.saxutils import escape as xml_escape, quoteattr

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.core.auth import get_current_patient
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.call_log import CallLog, mask_phone
from app.models.patient import Patient
from app.voice_agent.audio_processor import (
    audio_bytes_to_mulaw_8k,
    is_silence,
    mulaw_to_pcm16,
    pcm16_to_wav,
    resample_pcm16,
)
from app.voice_agent.config import ensure_demo_mode_allowed
from app.voice_agent.conversation import process_turn, start_call
from app.voice_agent.session_manager import session_manager
from app.voice_agent.speech_to_text import transcribe_call_audio

logger = logging.getLogger(__name__)
twilio_router = APIRouter(prefix="/voice-agent/twilio", tags=["voice-agent-twilio"])

# Twilio sends 20 ms frames at 8 kHz (160 bytes mu-law/frame).
_MIN_SPEECH_BYTES = 160 * 15  # ~300 ms minimum voiced utterance
_SILENCE_HANGOVER_FRAMES = 45  # ~900 ms trailing silence ends utterance
_MULAW_CHUNK_BYTES = 3200  # 400 ms outbound chunks

_OUTBOUND_RATE_LOCK = threading.Lock()
_OUTBOUND_RATE_BUCKETS: dict[str, list[float]] = {}
_OUTBOUND_MAX_PER_MINUTE = 5


def _check_outbound_rate_limit(actor_key: str) -> None:
    now = time.monotonic()
    with _OUTBOUND_RATE_LOCK:
        hits = [t for t in _OUTBOUND_RATE_BUCKETS.get(actor_key, []) if now - t < 60.0]
        if len(hits) >= _OUTBOUND_MAX_PER_MINUTE:
            raise HTTPException(
                status_code=429,
                detail="Outbound call rate limit exceeded. Please wait a minute before trying again.",
            )
        hits.append(now)
        _OUTBOUND_RATE_BUCKETS[actor_key] = hits


def _upsert_call_log(
    call_sid: str,
    *,
    stream_sid: str | None = None,
    patient_id=None,
    direction: str | None = None,
    from_number: str | None = None,
    to_number: str | None = None,
    status: str | None = None,
    detected_language: str | None = None,
    duration_seconds: int | None = None,
    failure_reason: str | None = None,
    ended: bool = False,
) -> None:
    """Persist minimal masked call metadata without ever breaking the active call."""
    if not call_sid:
        return
    db = SessionLocal()
    try:
        row = db.query(CallLog).filter(CallLog.call_sid == call_sid).first()
        if row is None:
            row = CallLog(
                call_sid=call_sid,
                direction=direction or "inbound",
                from_masked=mask_phone(from_number),
                to_masked=mask_phone(to_number),
                status=status or "initiated",
            )
            db.add(row)
        if stream_sid:
            row.stream_sid = stream_sid
        if patient_id is not None:
            row.patient_id = patient_id
        if status:
            row.status = status
        if detected_language:
            row.detected_language = detected_language
        if duration_seconds is not None:
            row.duration_seconds = duration_seconds
        if failure_reason:
            row.failure_reason = failure_reason[:200]
        if ended:
            row.ended_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("call_log event=persist_failed type=%s", type(exc).__name__)
    finally:
        db.close()


def compute_twilio_signature(auth_token: str, url: str, params: Mapping[str, str]) -> str:
    """Compute Twilio X-Twilio-Signature (HMAC-SHA1 base64 per Twilio security spec)."""
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params.keys()))
    digest = hmac.new(auth_token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def validate_twilio_signature(
    auth_token: str,
    url: str,
    params: Mapping[str, str],
    signature: str | None,
) -> bool:
    if not auth_token or not signature:
        return False
    try:
        from twilio.request_validator import RequestValidator

        return bool(RequestValidator(auth_token).validate(url, dict(params), signature.strip()))
    except ImportError:
        expected = compute_twilio_signature(auth_token, url, params)
        return hmac.compare_digest(expected, signature.strip())


_TWILIO_LANG_LOCALE: dict[str, str] = {
    "en": "en-IN",
    "hi": "hi-IN",
    "mr": "mr-IN",
}


def build_twiml_gather_response(
    text: str,
    language: str,
    gather_url: str,
    *,
    hangup: bool = False,
) -> str:
    """Build TwiML <Say> + <Gather input="dtmf speech"> (works on free Twilio Trial accounts)."""
    locale = _TWILIO_LANG_LOCALE.get(language, "en-IN")
    voice = "Polly.Aditi" if language in ("en", "hi") else "Google.mr-IN-Standard-A"
    safe_text = xml_escape(text or "")
    if hangup:
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<Response><Say language="{locale}" voice="{voice}">{safe_text}</Say><Hangup /></Response>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Gather input="dtmf speech" language="{locale}" speechTimeout="auto" timeout="8" action={quoteattr(gather_url)} method="POST">'
        f'<Say language="{locale}" voice="{voice}">{safe_text}</Say>'
        "</Gather>"
        f'<Redirect method="POST">{xml_escape(gather_url)}</Redirect>'
        "</Response>"
    )


def build_twiml_stream_response(stream_wss_url: str) -> str:
    """Build TwiML XML that connects an incoming call to the bidirectional Media Stream."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        "<Connect>"
        f"<Stream url={quoteattr(stream_wss_url)} />"
        "</Connect>"
        "</Response>"
    )


def _public_base_for_request(request: Request) -> str:
    settings = get_settings()
    if settings.twilio_webhook_base_url.strip():
        return settings.twilio_webhook_base_url.strip().rstrip("/")
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}".rstrip("/")


def _verify_twilio_request(request: Request, params: Mapping[str, str], signature: str | None) -> None:
    """Validate X-Twilio-Signature strictly in production; allow explicit unsigned demo only locally."""
    settings = get_settings()
    is_prod = settings.app_env.lower() == "production"
    if not is_prod and not settings.twilio_validate_signature:
        return

    if not signature or not signature.strip():
        if not is_prod and settings.calling_demo_mode and settings.twilio_allow_unsigned_demo:
            logger.warning(
                "twilio_webhook event=unsigned_demo_allowed path=%s",
                request.url.path,
            )
            return
        logger.warning(
            "twilio_webhook event=missing_signature_rejected path=%s",
            request.url.path,
        )
        raise HTTPException(status_code=403, detail="Missing Twilio signature.")

    if not settings.twilio_auth_token.strip():
        logger.error("twilio_webhook event=auth_token_missing path=%s", request.url.path)
        raise HTTPException(status_code=503, detail="Twilio signature verification is not configured.")
    full_url = f"{_public_base_for_request(request)}{request.url.path}"
    if request.url.query:
        full_url = f"{full_url}?{request.url.query}"
    if not validate_twilio_signature(settings.twilio_auth_token.strip(), full_url, params, signature):
        logger.warning(
            "twilio_webhook event=invalid_signature_rejected path=%s",
            request.url.path,
        )
        raise HTTPException(status_code=403, detail="Invalid Twilio signature.")


async def _send_mulaw_audio(
    ws: WebSocket,
    stream_sid: str,
    audio_b64: str | None,
    mark_name: str,
) -> None:
    """Convert base64 TTS output to raw 8 kHz mu-law (NO WAV header) and stream to Twilio."""
    if not audio_b64 or not stream_sid:
        return
    raw_bytes = base64.b64decode(audio_b64)
    mulaw_bytes = await run_in_threadpool(audio_bytes_to_mulaw_8k, raw_bytes)
    if not mulaw_bytes:
        logger.warning("Could not convert TTS audio to mu-law 8kHz (ffmpeg missing for MP3 fallback?).")
        return
    for i in range(0, len(mulaw_bytes), _MULAW_CHUNK_BYTES):
        chunk = mulaw_bytes[i : i + _MULAW_CHUNK_BYTES]
        await ws.send_json(
            {
                "event": "media",
                "streamSid": stream_sid,
                "media": {"payload": base64.b64encode(chunk).decode("ascii")},
            }
        )
    await ws.send_json(
        {
            "event": "mark",
            "streamSid": stream_sid,
            "mark": {"name": mark_name},
        }
    )


@twilio_router.post("/incoming")
async def twilio_incoming_call(
    request: Request,
    x_twilio_signature: str | None = Header(default=None),
) -> Response:
    """Twilio Voice webhook: validates signature and returns TwiML <Connect><Stream>."""
    form = await request.form()
    params = {str(k): str(v) for k, v in form.items()}
    _verify_twilio_request(request, params, x_twilio_signature)

    try:
        ensure_demo_mode_allowed()
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    call_sid = params.get("CallSid", "").strip() or "unknown-call"
    base = _public_base_for_request(request)
    ws_base = base.replace("https://", "wss://").replace("http://", "ws://")
    stream_path = get_settings().twilio_media_stream_path or "/api/v1/voice-agent/twilio/stream"
    stream_url = f"{ws_base}{stream_path}"

    logger.info("twilio_webhook event=incoming_accepted call_sid=%s mode=%s", call_sid, "gather" if get_settings().twilio_use_gather_mode else "stream")
    _upsert_call_log(
        call_sid,
        direction="inbound",
        from_number=params.get("From"),
        to_number=params.get("To"),
        status="ringing",
    )
    if get_settings().twilio_use_gather_mode:
        welcome = await start_call(call_sid, with_tts=False)
        gather_url = f"{base}/api/v1/voice-agent/twilio/gather"
        return Response(
            content=build_twiml_gather_response(welcome.reply_text, welcome.language, gather_url),
            media_type="application/xml",
        )
    return Response(content=build_twiml_stream_response(stream_url), media_type="application/xml")


@twilio_router.post("/gather")
async def twilio_gather_turn(
    request: Request,
    x_twilio_signature: str | None = Header(default=None),
) -> Response:
    """Turn-by-turn TwiML <Gather> handler (works 100% free on Twilio Trial sandbox)."""
    form = await request.form()
    params = {str(k): str(v) for k, v in form.items()}
    _verify_twilio_request(request, params, x_twilio_signature)

    try:
        ensure_demo_mode_allowed()
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    call_sid = params.get("CallSid", "").strip() or "unknown-call"
    digits = params.get("Digits", "").strip() or None
    speech = params.get("SpeechResult", "").strip()
    base = _public_base_for_request(request)
    gather_url = f"{base}/api/v1/voice-agent/twilio/gather"

    session = session_manager.get(call_sid)
    if session is None:
        welcome = await start_call(call_sid, with_tts=False)
        return Response(
            content=build_twiml_gather_response(welcome.reply_text, welcome.language, gather_url),
            media_type="application/xml",
        )

    db = SessionLocal()
    try:
        res = await process_turn(db, session, speech, dtmf=digits, with_tts=False)
    finally:
        db.close()

    _upsert_call_log(
        call_sid,
        patient_id=session.patient_id,
        status="completed" if res.should_hangup else "in-progress",
        detected_language=res.language,
        ended=res.should_hangup,
    )
    logger.info("twilio_gather call_sid=%s stage=%s lang=%s hangup=%s", call_sid, res.stage, res.language, res.should_hangup)
    return Response(
        content=build_twiml_gather_response(
            res.reply_text, res.language, gather_url, hangup=res.should_hangup
        ),
        media_type="application/xml",
    )


@twilio_router.post("/status")
async def twilio_call_status(
    request: Request,
    x_twilio_signature: str | None = Header(default=None),
) -> dict:
    """Twilio status callback: updates CallLog and cleans up session on terminal states."""
    form = await request.form()
    params = {str(k): str(v) for k, v in form.items()}
    _verify_twilio_request(request, params, x_twilio_signature)

    call_sid = params.get("CallSid", "").strip()
    call_status = params.get("CallStatus", "").strip().lower()
    raw_dur = params.get("CallDuration", "").strip()
    dur = int(raw_dur) if raw_dur.isdigit() else None
    terminal = call_status in {"completed", "failed", "busy", "no-answer", "canceled"}
    if call_sid:
        _upsert_call_log(
            call_sid,
            status=call_status or None,
            duration_seconds=dur,
            ended=terminal,
        )
        if terminal:
            session_manager.end(call_sid)
    logger.info("twilio_status call_sid=%s status=%s", call_sid, call_status)
    return {"call_sid": call_sid, "status": call_status}


@twilio_router.websocket("/stream")
async def twilio_media_stream(ws: WebSocket) -> None:
    """Bidirectional Twilio Media Streams WebSocket (mulaw 8 kHz mono)."""
    await ws.accept()
    try:
        ensure_demo_mode_allowed()
    except PermissionError:
        await ws.close(code=1008)
        return

    call_sid: str | None = None
    stream_sid = ""
    speech_buf = bytearray()
    heard_voice = False
    trailing_silence = 0
    mark_counter = 0

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            event = str(msg.get("event", "")).lower()

            if event == "connected":
                continue

            if event == "start":
                start_obj = msg.get("start") or {}
                stream_sid = str(msg.get("streamSid") or start_obj.get("streamSid") or "")
                call_sid = str(start_obj.get("callSid") or stream_sid or "twilio-call")
                welcome = await start_call(call_sid, with_tts=True)
                _upsert_call_log(
                    call_sid,
                    stream_sid=stream_sid,
                    status="in-progress",
                    detected_language=welcome.language,
                )
                mark_counter += 1
                await _send_mulaw_audio(ws, stream_sid, welcome.audio_base64, f"reply-{mark_counter}")
                continue

            if event == "clear":
                speech_buf.clear()
                heard_voice = False
                trailing_silence = 0
                if call_sid:
                    sess = session_manager.get(call_sid)
                    if sess is not None:
                        sess.next_response_id()
                continue

            if event == "mark":
                continue

            if event == "stop":
                break

            if event == "dtmf" and call_sid:
                digit = str((msg.get("dtmf") or {}).get("digit", "")).strip()
                session = session_manager.get(call_sid)
                if session is None or not digit:
                    continue
                speech_buf.clear()
                heard_voice = False
                trailing_silence = 0
                if stream_sid:
                    await ws.send_json({"event": "clear", "streamSid": stream_sid})
                db = SessionLocal()
                try:
                    res = await process_turn(db, session, "", dtmf=digit, with_tts=True)
                finally:
                    db.close()
                _upsert_call_log(
                    call_sid,
                    patient_id=session.patient_id,
                    detected_language=res.language,
                )
                mark_counter += 1
                await _send_mulaw_audio(ws, stream_sid, res.audio_base64, f"reply-{mark_counter}")
                if res.should_hangup:
                    break
                continue

            if event == "media" and call_sid:
                payload_b64 = (msg.get("media") or {}).get("payload", "")
                if not payload_b64:
                    continue
                try:
                    mulaw_frame = base64.b64decode(payload_b64, validate=True)
                except Exception:
                    logger.warning("twilio_stream event=malformed_audio call_sid=%s", call_sid)
                    continue
                pcm_frame = mulaw_to_pcm16(mulaw_frame)
                silent = is_silence(pcm_frame)

                if not silent:
                    heard_voice = True
                    trailing_silence = 0
                    speech_buf.extend(pcm_frame)
                    continue

                if heard_voice:
                    speech_buf.extend(pcm_frame)
                    trailing_silence += 1
                    if trailing_silence < _SILENCE_HANGOVER_FRAMES:
                        continue
                    if len(speech_buf) < _MIN_SPEECH_BYTES * 2:
                        speech_buf.clear()
                        heard_voice = False
                        trailing_silence = 0
                        continue

                    session = session_manager.get(call_sid)
                    if session is None:
                        break
                    pcm16k = await run_in_threadpool(resample_pcm16, bytes(speech_buf), 8000, 16000)
                    wav_bytes = pcm16_to_wav(pcm16k, sample_rate=16000)
                    speech_buf.clear()
                    heard_voice = False
                    trailing_silence = 0

                    transcript = await run_in_threadpool(
                        transcribe_call_audio, wav_bytes, "caller.wav", session.language
                    )
                    db = SessionLocal()
                    try:
                        res = await process_turn(db, session, transcript, with_tts=True)
                    finally:
                        db.close()
                    mark_counter += 1
                    await _send_mulaw_audio(ws, stream_sid, res.audio_base64, f"reply-{mark_counter}")
                    if res.should_hangup:
                        break
    except WebSocketDisconnect:
        logger.info("twilio_stream event=disconnected call_sid=%s", call_sid)
    except Exception as exc:
        logger.error("twilio_stream event=error call_sid=%s type=%s", call_sid, type(exc).__name__)
        if call_sid:
            _upsert_call_log(call_sid, status="failed", failure_reason=type(exc).__name__, ended=True)
    finally:
        if call_sid:
            _upsert_call_log(call_sid, status="completed", ended=True)
            session_manager.end(call_sid)


# --- Outbound International Calling (explicit confirmation + E.164 + geo-permission check) ---

_E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")
_COUNTRY_PREFIXES: tuple[tuple[str, str], ...] = (
    ("+971", "AE"),
    ("+91", "IN"),
    ("+44", "GB"),
    ("+65", "SG"),
    ("+61", "AU"),
    ("+49", "DE"),
    ("+33", "FR"),
    ("+81", "JP"),
    ("+1", "US"),
)


class OutboundPreviewRequest(BaseModel):
    to_number: str = Field(..., min_length=7, max_length=24)


class OutboundCallRequest(BaseModel):
    to_number: str = Field(..., min_length=7, max_length=24)
    confirmed: bool = False


def normalize_e164(raw: str) -> str:
    """Normalize and validate phone number in strict E.164 format (+<country><number>)."""
    cleaned = re.sub(r"[\s\-()]", "", (raw or "").strip())
    if not _E164_RE.fullmatch(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Phone number must be in E.164 format (e.g. +919876543210 or +14155550100).",
        )
    return cleaned


def infer_country_code(e164: str) -> str | None:
    for prefix, iso in _COUNTRY_PREFIXES:
        if e164.startswith(prefix):
            return iso
    return None


def check_geo_permission(country_code: str | None) -> tuple[bool, str]:
    """Check allowed list + Twilio Voice DialingPermissions (fails closed when disallowed)."""
    settings = get_settings()
    allowed = {c.strip().upper() for c in settings.twilio_allowed_countries.split(",") if c.strip()}
    if not country_code or country_code.upper() not in allowed:
        return False, "country_not_enabled"

    sid = settings.twilio_account_sid.strip()
    tok = settings.twilio_auth_token.strip()
    if not sid or not tok:
        return True, "allowed_by_config_twilio_unchecked"
    try:
        resp = httpx.get(
            f"https://voice.twilio.com/v1/DialingPermissions/Countries/{country_code.upper()}",
            auth=(sid, tok),
            timeout=10.0,
        )
        if resp.status_code == 200:
            enabled = bool(resp.json().get("low_risk_numbers_enabled"))
            return enabled, ("enabled" if enabled else "disabled_in_twilio_geo_permissions")
        if resp.status_code == 401:
            # Twilio Try out Voice sandbox blocks the DialingPermissions REST API.
            return True, "trial_api_restricted_check_console"
        return False, f"twilio_geo_check_http_{resp.status_code}"
    except Exception as exc:
        logger.warning("twilio_geo_check event=error type=%s", type(exc).__name__)
        return False, "twilio_geo_check_unavailable"


@twilio_router.post("/outbound/preview")
def preview_outbound_call(
    payload: OutboundPreviewRequest,
    _patient: Patient = Depends(get_current_patient),
) -> dict:
    """Validate E.164 destination, country permissions, and caller ID before confirmation."""
    settings = get_settings()
    to_number = normalize_e164(payload.to_number)
    country = infer_country_code(to_number)
    permitted, geo_status = check_geo_permission(country)
    caller_id = settings.twilio_phone_number.strip()
    return {
        "to_number": to_number,
        "country_code": country,
        "caller_id": caller_id or None,
        "permitted": permitted,
        "geo_permission_status": geo_status,
        "requires_confirmation": True,
    }


@twilio_router.post("/outbound/call")
def initiate_outbound_call(
    payload: OutboundCallRequest,
    patient: Patient = Depends(get_current_patient),
) -> dict:
    """Initiate an outbound Twilio call ONLY after explicit user confirmation."""
    _check_outbound_rate_limit(str(patient.id))
    if not payload.confirmed:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation (confirmed=true) is required before initiating a chargeable call.",
        )

    settings = get_settings()
    to_number = normalize_e164(payload.to_number)
    country = infer_country_code(to_number)
    permitted, geo_status = check_geo_permission(country)
    if not permitted:
        raise HTTPException(
            status_code=403,
            detail=f"Outbound calling to {country or 'unknown country'} is not permitted ({geo_status}).",
        )

    sid = settings.twilio_account_sid.strip()
    tok = settings.twilio_auth_token.strip()
    caller_id = settings.twilio_phone_number.strip()
    base = settings.twilio_webhook_base_url.strip().rstrip("/")
    if not sid or not tok or not caller_id or not base:
        raise HTTPException(
            status_code=503,
            detail="Twilio outbound calling is not fully configured in .env.",
        )

    webhook_path = settings.twilio_webhook_path or "/api/v1/voice-agent/twilio/incoming"
    try:
        resp = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json",
            auth=(sid, tok),
            data={
                "From": caller_id,
                "To": to_number,
                "Url": f"{base}{webhook_path}",
            },
            timeout=20.0,
        )
    except Exception as exc:
        logger.error("twilio_outbound event=network_error type=%s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Could not reach Twilio Calls API.") from exc

    if resp.status_code >= 400:
        err_code = None
        err_msg = "Twilio rejected outbound call."
        try:
            body = resp.json()
            err_code = body.get("code")
            err_msg = str(body.get("message") or err_msg)
        except Exception:
            pass
        logger.warning(
            "twilio_outbound event=api_error http=%s code=%s country=%s",
            resp.status_code,
            err_code,
            country,
        )
        raise HTTPException(
            status_code=502,
            detail={"code": err_code, "message": err_msg},
        )

    data = resp.json()
    call_sid = str(data.get("sid") or "")
    status = str(data.get("status") or "queued")
    _upsert_call_log(
        call_sid,
        patient_id=patient.id,
        direction="outbound",
        from_number=caller_id,
        to_number=to_number,
        status=status,
    )
    logger.info("twilio_outbound event=queued call_sid=%s country=%s status=%s", call_sid, country, status)
    return {
        "call_sid": call_sid,
        "status": status,
        "to_number": to_number,
        "country_code": country,
        "caller_id": caller_id,
        "geo_permission_status": geo_status,
    }


@twilio_router.get("/diagnostics")
def twilio_diagnostics() -> dict:
    """Privacy-safe diagnostics: reports subsystem readiness without exposing secrets or patient data."""
    settings = get_settings()
    db_ok = False
    try:
        db = SessionLocal()
        try:
            db.query(CallLog.id).limit(1).all()
            db_ok = True
        finally:
            db.close()
    except Exception:
        db_ok = False

    return {
        "status": "ok" if db_ok else "degraded",
        "environment": settings.app_env,
        "signature_validation_default": bool(settings.twilio_validate_signature),
        "unsigned_demo_allowed": (
            settings.app_env.lower() != "production"
            and bool(settings.calling_demo_mode)
            and bool(settings.twilio_allow_unsigned_demo)
        ),
        "webhook_base_configured": bool(settings.twilio_webhook_base_url.strip()),
        "webhook_path": settings.twilio_webhook_path,
        "media_stream_path": settings.twilio_media_stream_path,
        "caller_id_configured": bool(settings.twilio_phone_number.strip()),
        "twilio_credentials_configured": bool(
            settings.twilio_account_sid.strip() and settings.twilio_auth_token.strip()
        ),
        "stt_tts_calling_key_configured": bool(settings.sarvam_calling_api_key.strip()),
        "allowed_countries": [
            c.strip().upper() for c in settings.twilio_allowed_countries.split(",") if c.strip()
        ],
        "database_available": db_ok,
    }
