"""FastAPI REST endpoints for the patient-aware multilingual telephone calling agent."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.voice_agent.config import ensure_demo_mode_allowed, get_calling_config
from app.voice_agent.conversation import process_turn, start_call
from app.voice_agent.session_manager import session_manager
from app.voice_agent.telephony import build_exotel_stream_response, verify_webhook_secret

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice-agent", tags=["voice-agent"])


class IncomingCallRequest(BaseModel):
    call_sid: str | None = None
    from_number: str = ""
    to_number: str = ""


class CallTurnRequest(BaseModel):
    text: str = Field(default="", max_length=600)
    dtmf: str | None = Field(default=None, max_length=24)
    with_tts: bool = True


class CallStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=40)


def _check_auth(x_webhook_secret: str | None) -> None:
    if not verify_webhook_secret(x_webhook_secret):
        raise HTTPException(status_code=403, detail="Invalid webhook secret.")
    try:
        ensure_demo_mode_allowed()
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/health")
def calling_agent_health() -> dict:
    cfg = get_calling_config()
    return {
        "status": "ok",
        "demo_mode_enabled": cfg.demo_mode and not cfg.is_production,
        "sarvam_calling_key_configured": bool(cfg.sarvam_calling_api_key),
        "exotel_configured": bool(cfg.exotel_account_sid and cfg.exotel_phone_number),
        "webhook_secret_configured": bool(cfg.webhook_secret),
    }


@router.post("/incoming")
async def incoming_call(
    payload: IncomingCallRequest,
    x_webhook_secret: str | None = Header(default=None),
) -> dict:
    _check_auth(x_webhook_secret)
    call_sid = payload.call_sid or f"call-{uuid.uuid4().hex[:12]}"
    res = await start_call(call_sid, with_tts=True)
    cfg = get_calling_config()
    stream_url = (
        f"{cfg.public_base_url.replace('https://', 'wss://').replace('http://', 'ws://')}"
        f"/api/v1/voice-agent/ws/{call_sid}"
        if cfg.public_base_url
        else f"/api/v1/voice-agent/ws/{call_sid}"
    )
    logger.info("Incoming call started: call_sid=%s", call_sid)
    return {
        **build_exotel_stream_response(call_sid, stream_url),
        "stage": res.stage,
        "language": res.language,
        "reply_text": res.reply_text,
        "audio_base64": res.audio_base64,
        "latency_ms": res.latency_ms,
    }


@router.post("/call/{call_sid}/turn")
async def call_turn(
    call_sid: str,
    payload: CallTurnRequest,
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None),
) -> dict:
    _check_auth(x_webhook_secret)
    session = session_manager.get(call_sid)
    if session is None:
        raise HTTPException(status_code=404, detail="Call session not found or expired.")
    res = await process_turn(
        db, session, payload.text, dtmf=payload.dtmf, with_tts=payload.with_tts
    )
    return {
        "call_sid": res.call_sid,
        "stage": res.stage,
        "language": res.language,
        "reply_text": res.reply_text,
        "audio_base64": res.audio_base64,
        "citations": res.citations,
        "should_hangup": res.should_hangup,
        "latency_ms": res.latency_ms,
    }


@router.post("/call/{call_sid}/status")
def call_status(
    call_sid: str,
    payload: CallStatusRequest,
    x_webhook_secret: str | None = Header(default=None),
) -> dict:
    _check_auth(x_webhook_secret)
    st = payload.status.strip().lower()
    if st in {"completed", "failed", "busy", "no-answer", "canceled", "ended"}:
        session_manager.end(call_sid)
    return {"call_sid": call_sid, "status": st}


@router.post("/call/{call_sid}/end")
def end_call(
    call_sid: str,
    x_webhook_secret: str | None = Header(default=None),
) -> dict:
    _check_auth(x_webhook_secret)
    session_manager.end(call_sid)
    return {"call_sid": call_sid, "stage": "ended"}
