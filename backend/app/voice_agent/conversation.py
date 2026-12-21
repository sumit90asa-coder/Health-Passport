"""Conversation orchestrator for Health Passport's telephone AI calling agent."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.voice_agent.config import ensure_demo_mode_allowed, get_calling_config
from app.voice_agent.language_manager import (
    detect_language_choice,
    is_emergency,
    is_end_call,
    is_no,
    is_repeat_request,
    is_yes,
    prompt,
)
from app.voice_agent.patient_resolver import normalize_patient_code, resolve_patient_by_code
from app.voice_agent.rag_adapter import query_patient_records
from app.voice_agent.response_formatter import (
    caller_asked_source,
    describe_source_naturally,
    simplify_for_speech,
)
from app.voice_agent.session_manager import CallSession, session_manager
from app.voice_agent.text_to_speech import synthesize_call_audio

_PRONOUN_FOLLOWUP_RE = re.compile(
    r"\b(when\s+(?:should|do)\s+i\s+take\s+(?:them|it)|how\s+to\s+take\s+(?:them|it)|dosage|timing)\b|"
    r"कब\s*लेनी|कधी\s*घ्यायची|कधी\s*घ्यायचे",
    re.I,
)


@dataclass
class AgentTurnResult:
    call_sid: str
    stage: str
    language: str
    reply_text: str
    audio_base64: str | None = None
    citations: list[dict] = field(default_factory=list)
    should_hangup: bool = False
    latency_ms: dict[str, int] = field(default_factory=dict)


def _rewrite_followup_query(session: CallSession, text: str) -> str:
    """Resolve simple pronoun follow-ups like 'when should I take them?' using call history."""
    if _PRONOUN_FOLLOWUP_RE.search(text or ""):
        return f"{text} medicines dosage directions schedule"
    return text


async def _speak(
    session: CallSession,
    text: str,
    *,
    cache_key: str | None = None,
    with_tts: bool = True,
) -> tuple[str | None, int]:
    t0 = time.perf_counter()
    audio = (
        await synthesize_call_audio(text, session.language, cache_key=cache_key)
        if with_tts
        else None
    )
    return audio, int((time.perf_counter() - t0) * 1000)


async def start_call(call_sid: str, *, with_tts: bool = True) -> AgentTurnResult:
    ensure_demo_mode_allowed()
    session = session_manager.create(call_sid)
    text = prompt(session.language, "welcome")
    session.add_turn("agent", text)
    audio, tts_ms = await _speak(session, text, cache_key="welcome", with_tts=with_tts)
    return AgentTurnResult(
        call_sid=call_sid,
        stage=session.stage,
        language=session.language,
        reply_text=text,
        audio_base64=audio,
        latency_ms={"tts": tts_ms},
    )


async def process_turn(
    db: Session,
    session: CallSession,
    caller_text: str = "",
    *,
    dtmf: str | None = None,
    with_tts: bool = True,
) -> AgentTurnResult:
    ensure_demo_mode_allowed()
    cfg = get_calling_config()
    text = (caller_text or "").strip()
    latency: dict[str, int] = {}

    if not text and not dtmf:
        session.silence_count += 1
        if session.silence_count >= 3:
            bye = prompt(session.language, "goodbye")
            audio, tts_ms = await _speak(session, bye, cache_key="goodbye", with_tts=with_tts)
            session_manager.end(session.call_sid)
            return AgentTurnResult(
                call_sid=session.call_sid,
                stage="ended",
                language=session.language,
                reply_text=bye,
                audio_base64=audio,
                should_hangup=True,
                latency_ms={"tts": tts_ms},
            )
        msg = prompt(session.language, "silence")
        audio, tts_ms = await _speak(session, msg, cache_key="silence", with_tts=with_tts)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage=session.stage,
            language=session.language,
            reply_text=msg,
            audio_base64=audio,
            latency_ms={"tts": tts_ms},
        )

    session.silence_count = 0
    if text:
        session.add_turn("caller", text)

    # Emergency escalation always takes highest priority.
    if text and is_emergency(text):
        msg = prompt(session.language, "emergency")
        session.add_turn("agent", msg)
        audio, tts_ms = await _speak(session, msg, cache_key="emergency", with_tts=with_tts)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage=session.stage,
            language=session.language,
            reply_text=msg,
            audio_base64=audio,
            latency_ms={"tts": tts_ms},
        )

    # Graceful call termination at any stage.
    if text and is_end_call(text):
        bye = prompt(session.language, "goodbye")
        audio, tts_ms = await _speak(session, bye, cache_key="goodbye", with_tts=with_tts)
        lang = session.language
        session_manager.end(session.call_sid)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage="ended",
            language=lang,
            reply_text=bye,
            audio_base64=audio,
            should_hangup=True,
            latency_ms={"tts": tts_ms},
        )

    # Stage 1: Language selection.
    if session.stage == "language_select":
        chosen = detect_language_choice(text, dtmf)
        if not chosen:
            msg = prompt(session.language, "welcome")
            audio, tts_ms = await _speak(session, msg, cache_key="welcome", with_tts=with_tts)
            return AgentTurnResult(
                call_sid=session.call_sid,
                stage=session.stage,
                language=session.language,
                reply_text=msg,
                audio_base64=audio,
                latency_ms={"tts": tts_ms},
            )
        session.language = chosen
        session.stage = "awaiting_patient_id"
        msg = prompt(chosen, "ask_id")
        session.add_turn("agent", msg)
        audio, tts_ms = await _speak(session, msg, cache_key="ask_id", with_tts=with_tts)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage=session.stage,
            language=session.language,
            reply_text=msg,
            audio_base64=audio,
            latency_ms={"tts": tts_ms},
        )

    # Stage 2: Collect Patient ID (spoken or DTMF).
    if session.stage == "awaiting_patient_id":
        raw_id = text or (dtmf or "")
        code = normalize_patient_code(raw_id)
        if not code or len(code) < 3:
            session.id_retries += 1
            if session.id_retries >= cfg.max_id_retries:
                msg = prompt(session.language, "max_retries")
                audio, tts_ms = await _speak(session, msg, cache_key="max_retries", with_tts=with_tts)
                lang = session.language
                session_manager.end(session.call_sid)
                return AgentTurnResult(
                    call_sid=session.call_sid,
                    stage="ended",
                    language=lang,
                    reply_text=msg,
                    audio_base64=audio,
                    should_hangup=True,
                    latency_ms={"tts": tts_ms},
                )
            msg = prompt(session.language, "invalid_id")
            session.add_turn("agent", msg)
            audio, tts_ms = await _speak(session, msg, cache_key="invalid_id", with_tts=with_tts)
            return AgentTurnResult(
                call_sid=session.call_sid,
                stage=session.stage,
                language=session.language,
                reply_text=msg,
                audio_base64=audio,
                latency_ms={"tts": tts_ms},
            )
        session.pending_patient_code = code
        session.stage = "confirming_patient_id"
        spoken_code = ", ".join(code)
        msg = prompt(session.language, "confirm_id", code=spoken_code)
        session.add_turn("agent", msg)
        audio, tts_ms = await _speak(session, msg, with_tts=with_tts)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage=session.stage,
            language=session.language,
            reply_text=msg,
            audio_base64=audio,
            latency_ms={"tts": tts_ms},
        )

    # Stage 3: Confirm recognized Patient ID before binding DB patient.
    if session.stage == "confirming_patient_id":
        if is_no(text, dtmf):
            session.pending_patient_code = None
            session.stage = "awaiting_patient_id"
            msg = prompt(session.language, "ask_id")
            session.add_turn("agent", msg)
            audio, tts_ms = await _speak(session, msg, cache_key="ask_id", with_tts=with_tts)
            return AgentTurnResult(
                call_sid=session.call_sid,
                stage=session.stage,
                language=session.language,
                reply_text=msg,
                audio_base64=audio,
                latency_ms={"tts": tts_ms},
            )
        if not is_yes(text, dtmf):
            spoken_code = ", ".join(session.pending_patient_code or "")
            msg = prompt(session.language, "confirm_id", code=spoken_code)
            audio, tts_ms = await _speak(session, msg, with_tts=with_tts)
            return AgentTurnResult(
                call_sid=session.call_sid,
                stage=session.stage,
                language=session.language,
                reply_text=msg,
                audio_base64=audio,
                latency_ms={"tts": tts_ms},
            )

        t0 = time.perf_counter()
        patient = resolve_patient_by_code(db, session.pending_patient_code or "")
        latency["db_lookup"] = int((time.perf_counter() - t0) * 1000)
        if patient is None:
            session.pending_patient_code = None
            session.id_retries += 1
            if session.id_retries >= cfg.max_id_retries:
                msg = prompt(session.language, "max_retries")
                audio, tts_ms = await _speak(session, msg, cache_key="max_retries", with_tts=with_tts)
                lang = session.language
                session_manager.end(session.call_sid)
                return AgentTurnResult(
                    call_sid=session.call_sid,
                    stage="ended",
                    language=lang,
                    reply_text=msg,
                    audio_base64=audio,
                    should_hangup=True,
                    latency_ms={**latency, "tts": tts_ms},
                )
            session.stage = "awaiting_patient_id"
            msg = prompt(session.language, "invalid_id")
            session.add_turn("agent", msg)
            audio, tts_ms = await _speak(session, msg, cache_key="invalid_id", with_tts=with_tts)
            return AgentTurnResult(
                call_sid=session.call_sid,
                stage=session.stage,
                language=session.language,
                reply_text=msg,
                audio_base64=audio,
                latency_ms={**latency, "tts": tts_ms},
            )

        session.patient_id = patient.id
        session.patient_code = patient.patient_code
        session.pending_patient_code = None
        session.stage = "ready"
        msg = prompt(session.language, "ready")
        session.add_turn("agent", msg)
        audio, tts_ms = await _speak(session, msg, cache_key="ready", with_tts=with_tts)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage=session.stage,
            language=session.language,
            reply_text=msg,
            audio_base64=audio,
            latency_ms={**latency, "tts": tts_ms},
        )

    # Stage 4: Ready — answer questions strictly for the session-bound patient.
    if session.patient_id is None:
        session.stage = "awaiting_patient_id"
        msg = prompt(session.language, "ask_id")
        audio, tts_ms = await _speak(session, msg, cache_key="ask_id", with_tts=with_tts)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage=session.stage,
            language=session.language,
            reply_text=msg,
            audio_base64=audio,
            latency_ms={"tts": tts_ms},
        )

    # Language switch during active call while preserving patient context.
    switched = detect_language_choice(text, dtmf)
    if switched:
        session.language = switched
        if is_repeat_request(text) and session.last_answer_en:
            reply = simplify_for_speech(session.last_answer_en)
            session.last_answer_spoken = reply
            session.add_turn("agent", reply)
            audio, tts_ms = await _speak(session, reply, with_tts=with_tts)
            return AgentTurnResult(
                call_sid=session.call_sid,
                stage=session.stage,
                language=session.language,
                reply_text=reply,
                audio_base64=audio,
                citations=session.last_citations,
                latency_ms={"tts": tts_ms},
            )
        # If the caller only asked to switch language, confirm with the guided menu.
        if len(text.split()) <= 4 or dtmf:
            msg = prompt(switched, "ready")
            session.add_turn("agent", msg)
            audio, tts_ms = await _speak(session, msg, cache_key="ready", with_tts=with_tts)
            return AgentTurnResult(
                call_sid=session.call_sid,
                stage=session.stage,
                language=session.language,
                reply_text=msg,
                audio_base64=audio,
                latency_ms={"tts": tts_ms},
            )

    # Repeat last answer when requested.
    if is_repeat_request(text) and session.last_answer_spoken:
        audio, tts_ms = await _speak(session, session.last_answer_spoken, with_tts=with_tts)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage=session.stage,
            language=session.language,
            reply_text=session.last_answer_spoken,
            audio_base64=audio,
            citations=session.last_citations,
            latency_ms={"tts": tts_ms},
        )

    # Natural source explanation for the previous answer.
    if caller_asked_source(text) and session.last_citations:
        first_name = str(session.last_citations[0].get("document_name", "")).lower()
        doc_type = (
            "discharge_summary"
            if "discharge" in first_name
            else "lab_report"
            if "lab" in first_name or "report" in first_name
            else "prescription"
            if "rx" in first_name or "prescrip" in first_name
            else "generic"
        )
        msg = describe_source_naturally(session.language, doc_type)
        session.add_turn("agent", msg)
        audio, tts_ms = await _speak(session, msg, cache_key=f"source_{doc_type}", with_tts=with_tts)
        return AgentTurnResult(
            call_sid=session.call_sid,
            stage=session.stage,
            language=session.language,
            reply_text=msg,
            audio_base64=audio,
            citations=session.last_citations,
            latency_ms={"tts": tts_ms},
        )

    rag_query = _rewrite_followup_query(session, text)
    t_rag = time.perf_counter()
    rag = query_patient_records(db, session.patient_id, rag_query, session.language)
    latency["rag"] = int((time.perf_counter() - t_rag) * 1000)

    if rag.insufficient_evidence:
        reply = prompt(session.language, "missing")
        session.last_citations = []
        session.last_answer_en = None
    else:
        reply = simplify_for_speech(rag.answer)
        session.last_citations = rag.citations
        session.last_answer_en = rag.answer

    session.last_answer_spoken = reply
    session.add_turn("agent", reply)
    audio, tts_ms = await _speak(session, reply, with_tts=with_tts)
    latency["tts"] = tts_ms

    return AgentTurnResult(
        call_sid=session.call_sid,
        stage=session.stage,
        language=session.language,
        reply_text=reply,
        audio_base64=audio,
        citations=rag.citations,
        latency_ms=latency,
    )
