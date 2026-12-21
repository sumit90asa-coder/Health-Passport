"""Bidirectional WebSocket endpoint for Exotel AgentStream / Voicebot (PCM16 8 kHz mono)."""

from __future__ import annotations

import base64
import io
import json
import logging
import shutil
import subprocess
import time
import wave

import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from app.db.session import SessionLocal
from app.voice_agent.audio_processor import is_silence, pcm16_to_wav, resample_pcm16
from app.voice_agent.config import ensure_demo_mode_allowed
from app.voice_agent.conversation import process_turn, start_call
from app.voice_agent.session_manager import session_manager
from app.voice_agent.speech_to_text import transcribe_call_audio

logger = logging.getLogger(__name__)
ws_router = APIRouter(prefix="/voice-agent", tags=["voice-agent-ws"])

_MIN_SPEECH_BYTES = 16000 * 0.5  # 500 ms @ 8 kHz PCM16
_SILENCE_HANGOVER_BYTES = 16000 * 1.4  # 1.4 s trailing silence ends utterance
_MAX_UTTERANCE_BYTES = 16000 * 8.0  # Flush after 8 s even on noisy PSTN lines
_EXOTEL_CHUNK_BYTES = 3200  # 200 ms PCM16 @ 8 kHz (Exotel accepts multiples of 320 bytes)
_EXOTEL_SILENCE_RMS = 0.015  # Balanced for Indian mobile microphones & PSTN hum
_PATIENT_ID_DIGITS = 6


def _tts_bytes_to_pcm16_8k(raw_audio: bytes) -> bytes:
    """Convert WAV or MP3 TTS output to raw 8 kHz mono 16-bit signed linear PCM (NO header)."""
    if not raw_audio:
        return b""
    if raw_audio[:4] == b"RIFF":
        with wave.open(io.BytesIO(raw_audio), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
        if sw == 2:
            pcm16 = frames
        else:
            pcm16 = np.frombuffer(frames, dtype=np.uint8).astype(np.int16).tobytes()
        if ch > 1:
            samples = np.frombuffer(pcm16, dtype=np.int16)
            usable = (samples.size // ch) * ch
            pcm16 = samples[:usable].reshape(-1, ch).mean(axis=1).astype(np.int16).tobytes()
        return resample_pcm16(pcm16, sr, 8000)

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return b""
    try:
        proc = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-ac",
                "1",
                "-ar",
                "8000",
                "-f",
                "s16le",
                "pipe:1",
            ],
            input=raw_audio,
            capture_output=True,
            timeout=15,
        )
        return proc.stdout if proc.returncode == 0 else b""
    except Exception:
        return b""


async def _send_exotel_audio(
    ws: WebSocket,
    stream_sid: str,
    audio_b64: str | None,
    mark_name: str,
) -> float:
    """Stream raw 8 kHz PCM16 to Exotel and return playback duration in seconds."""
    if not audio_b64:
        return 0.0
    pcm8k = await run_in_threadpool(_tts_bytes_to_pcm16_8k, base64.b64decode(audio_b64))
    if not pcm8k:
        return 0.0
    # Pad to multiple of 320 bytes as required by Exotel AgentStream.
    rem = len(pcm8k) % 320
    if rem:
        pcm8k += b"\x00" * (320 - rem)
    for i in range(0, len(pcm8k), _EXOTEL_CHUNK_BYTES):
        chunk = pcm8k[i : i + _EXOTEL_CHUNK_BYTES]
        await ws.send_json(
            {
                "event": "media",
                "stream_sid": stream_sid,
                "media": {"payload": base64.b64encode(chunk).decode("ascii")},
            }
        )
    await ws.send_json(
        {
            "event": "mark",
            "stream_sid": stream_sid,
            "mark": {"name": mark_name},
        }
    )
    # 8 kHz * 2 bytes/sample = 16,000 bytes/sec
    return len(pcm8k) / 16000.0


@ws_router.websocket("/ws")
async def exotel_voicebot_ws(ws: WebSocket) -> None:
    """Fixed WSS endpoint for Exotel Voicebot / AgentStream (PCM16 8 kHz mono)."""
    await ws.accept()
    try:
        ensure_demo_mode_allowed()
    except PermissionError:
        await ws.close(code=1008)
        return

    call_sid: str | None = None
    stream_sid = ""
    speech_buf = bytearray()
    dtmf_id_buf = ""
    heard_voice = False
    trailing_silence_bytes = 0
    speaking_until = 0.0
    mark_counter = 0

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            event = str(msg.get("event", "")).lower()

            if event == "connected":
                logger.info("exotel_ws event=connected")
                continue

            if event == "start":
                start_obj = msg.get("start") or {}
                stream_sid = str(msg.get("stream_sid") or msg.get("streamSid") or start_obj.get("stream_sid") or "")
                call_sid = str(start_obj.get("call_sid") or start_obj.get("callSid") or stream_sid or "exotel-call")
                logger.info("exotel_ws event=start call_sid=%s stream_sid=%s", call_sid, stream_sid)
                welcome = await start_call(call_sid, with_tts=True)
                mark_counter += 1
                dur = await _send_exotel_audio(ws, stream_sid, welcome.audio_base64, f"reply-{mark_counter}")
                speaking_until = time.monotonic() + dur + 0.4
                continue

            if event in {"stop", "hangup"}:
                break

            if event == "mark":
                continue

            if event == "clear":
                speech_buf.clear()
                heard_voice = False
                trailing_silence_bytes = 0
                if call_sid:
                    sess = session_manager.get(call_sid)
                    if sess is not None:
                        sess.next_response_id()
                continue

            if event == "dtmf" and call_sid:
                digit = str((msg.get("dtmf") or {}).get("digit", "")).strip()
                session = session_manager.get(call_sid)
                if session is None or not digit:
                    continue
                speech_buf.clear()
                heard_voice = False
                trailing_silence_bytes = 0
                logger.info("exotel_ws event=dtmf call_sid=%s stage=%s", call_sid, session.stage)

                # Buffer single keypad presses until all 6 digits (or '#') are entered.
                if session.stage == "awaiting_patient_id":
                    if digit == "#":
                        if not dtmf_id_buf:
                            continue
                        submitted = dtmf_id_buf
                        dtmf_id_buf = ""
                    elif digit == "*":
                        dtmf_id_buf = ""
                        continue
                    elif digit.isdigit():
                        dtmf_id_buf += digit
                        if len(dtmf_id_buf) < _PATIENT_ID_DIGITS:
                            # Keep listening patiently while caller types the remaining digits.
                            speaking_until = 0.0
                            continue
                        submitted = dtmf_id_buf
                        dtmf_id_buf = ""
                    else:
                        continue
                else:
                    dtmf_id_buf = ""
                    submitted = digit

                if stream_sid:
                    await ws.send_json({"event": "clear", "stream_sid": stream_sid})
                db = SessionLocal()
                try:
                    res = await process_turn(db, session, "", dtmf=submitted, with_tts=True)
                finally:
                    db.close()
                logger.info("exotel_ws event=reply call_sid=%s stage=%s lang=%s", call_sid, res.stage, res.language)
                mark_counter += 1
                dur = await _send_exotel_audio(ws, stream_sid, res.audio_base64, f"reply-{mark_counter}")
                speaking_until = time.monotonic() + dur + 0.4
                if res.should_hangup:
                    break
                continue

            if event == "media" and call_sid:
                # Ignore audio frames while the agent prompt is still playing (prevents echo loops).
                if time.monotonic() < speaking_until:
                    continue
                # Pause voice processing while caller is actively typing digits of their Patient ID.
                if dtmf_id_buf:
                    continue
                payload_b64 = (msg.get("media") or {}).get("payload", "")
                if not payload_b64:
                    continue
                try:
                    pcm_frame = base64.b64decode(payload_b64, validate=True)
                except Exception:
                    continue
                if is_silence(pcm_frame, rms_threshold=_EXOTEL_SILENCE_RMS):
                    if heard_voice:
                        speech_buf.extend(pcm_frame)
                        trailing_silence_bytes += len(pcm_frame)
                        if trailing_silence_bytes < _SILENCE_HANGOVER_BYTES:
                            continue
                        if len(speech_buf) < _MIN_SPEECH_BYTES:
                            speech_buf.clear()
                            heard_voice = False
                            trailing_silence_bytes = 0
                            continue
                        session = session_manager.get(call_sid)
                        if session is None:
                            break
                        pcm16k = await run_in_threadpool(resample_pcm16, bytes(speech_buf), 8000, 16000)
                        wav_bytes = pcm16_to_wav(pcm16k, sample_rate=16000)
                        speech_buf.clear()
                        heard_voice = False
                        trailing_silence_bytes = 0
                        transcript = await run_in_threadpool(
                            transcribe_call_audio, wav_bytes, "caller.wav", session.language
                        )
                        if not transcript:
                            continue
                        db = SessionLocal()
                        try:
                            res = await process_turn(db, session, transcript, with_tts=True)
                        finally:
                            db.close()
                        logger.info("exotel_ws event=reply call_sid=%s stage=%s lang=%s", call_sid, res.stage, res.language)
                        mark_counter += 1
                        dur = await _send_exotel_audio(ws, stream_sid, res.audio_base64, f"reply-{mark_counter}")
                        speaking_until = time.monotonic() + dur + 0.4
                        if res.should_hangup:
                            break
                else:
                    heard_voice = True
                    trailing_silence_bytes = 0
                    speech_buf.extend(pcm_frame)
                    if len(speech_buf) >= _MAX_UTTERANCE_BYTES:
                        session = session_manager.get(call_sid)
                        if session is None:
                            break
                        pcm16k = await run_in_threadpool(resample_pcm16, bytes(speech_buf), 8000, 16000)
                        wav_bytes = pcm16_to_wav(pcm16k, sample_rate=16000)
                        speech_buf.clear()
                        heard_voice = False
                        trailing_silence_bytes = 0
                        transcript = await run_in_threadpool(
                            transcribe_call_audio, wav_bytes, "caller.wav", session.language
                        )
                        if not transcript:
                            continue
                        db = SessionLocal()
                        try:
                            res = await process_turn(db, session, transcript, with_tts=True)
                        finally:
                            db.close()
                        logger.info("exotel_ws event=reply call_sid=%s stage=%s lang=%s", call_sid, res.stage, res.language)
                        mark_counter += 1
                        dur = await _send_exotel_audio(ws, stream_sid, res.audio_base64, f"reply-{mark_counter}")
                        speaking_until = time.monotonic() + dur + 0.4
                        if res.should_hangup:
                            break
    except WebSocketDisconnect:
        logger.info("exotel_ws event=disconnected call_sid=%s", call_sid)
    except Exception as exc:
        logger.error("exotel_ws event=error call_sid=%s type=%s", call_sid, type(exc).__name__)
    finally:
        if call_sid:
            session_manager.end(call_sid)


@ws_router.websocket("/ws/{call_sid}")
async def calling_agent_ws(ws: WebSocket, call_sid: str) -> None:
    # If Exotel sends literal `{call_sid}` unexpanded, handle it with the Exotel Voicebot PCM16 protocol.
    if call_sid in ("{call_sid}", "%7Bcall_sid%7D"):
        await exotel_voicebot_ws(ws)
        return
    await ws.accept()
    try:
        ensure_demo_mode_allowed()
    except PermissionError as exc:
        await ws.send_json({"event": "error", "detail": str(exc)})
        await ws.close(code=1008)
        return

    session = session_manager.get(call_sid)
    if session is None:
        welcome = await start_call(call_sid, with_tts=True)
        session = session_manager.get(call_sid)
        await ws.send_json(
            {
                "event": "reply",
                "stage": welcome.stage,
                "language": welcome.language,
                "text": welcome.reply_text,
                "audio_base64": welcome.audio_base64,
                "should_hangup": welcome.should_hangup,
            }
        )

    audio_buffer = bytearray()

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            event = str(msg.get("event", "")).lower()

            if event in {"stop", "hangup"}:
                break

            # Caller barge-in: drop buffered audio and invalidate stale responses.
            if event == "interrupt":
                audio_buffer.clear()
                if session is not None:
                    session.next_response_id()
                await ws.send_json({"event": "cleared"})
                continue

            if event == "media":
                payload_b64 = msg.get("media", {}).get("payload", "")
                if payload_b64:
                    audio_buffer.extend(base64.b64decode(payload_b64))
                continue

            caller_text = ""
            dtmf = None
            if event == "dtmf":
                dtmf = str(msg.get("dtmf", {}).get("digit", "")).strip()
            elif event == "text":
                caller_text = str(msg.get("text", "")).strip()
            elif event == "utterance_end":
                if not audio_buffer or is_silence(bytes(audio_buffer)):
                    audio_buffer.clear()
                else:
                    pcm16k = await run_in_threadpool(resample_pcm16, bytes(audio_buffer), 8000, 16000)
                    wav_bytes = pcm16_to_wav(pcm16k, sample_rate=16000)
                    audio_buffer.clear()
                    lang = session.language if session is not None else "en"
                    caller_text = await run_in_threadpool(
                        transcribe_call_audio, wav_bytes, "caller.wav", lang
                    )
            else:
                continue

            if session is None:
                break
            req_id = session.next_response_id()
            db = SessionLocal()
            try:
                res = await process_turn(db, session, caller_text, dtmf=dtmf, with_tts=True)
            finally:
                db.close()

            # Drop outdated reply if caller barged in during processing.
            if session.active_response_id != req_id and not res.should_hangup:
                continue

            await ws.send_json(
                {
                    "event": "reply",
                    "stage": res.stage,
                    "language": res.language,
                    "text": res.reply_text,
                    "audio_base64": res.audio_base64,
                    "citations": res.citations,
                    "should_hangup": res.should_hangup,
                    "latency_ms": res.latency_ms,
                }
            )
            if res.should_hangup:
                break
    except WebSocketDisconnect:
        logger.info("Voice agent WS disconnected: call_sid=%s", call_sid)
    finally:
        session_manager.end(call_sid)
