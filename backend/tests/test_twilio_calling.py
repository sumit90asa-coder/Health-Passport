"""Hermetic tests for Twilio Programmable Voice webhooks & bidirectional Media Streams."""

from __future__ import annotations

import base64
import io
import wave
from types import SimpleNamespace

import numpy as np

from app.voice_agent import twilio_adapter as tw
from app.voice_agent.audio_processor import audio_bytes_to_mulaw_8k, mulaw_to_pcm16, pcm16_to_mulaw
from app.voice_agent.session_manager import session_manager


def _make_fake_settings(**overrides):
    base = dict(
        app_env="development",
        calling_demo_mode=True,
        twilio_account_sid="AC_TEST_ONLY",
        twilio_auth_token="test-auth-token",
        twilio_phone_number="+10000000000",
        twilio_webhook_base_url="https://demo.ngrok-free.app",
        twilio_webhook_path="/api/v1/voice-agent/twilio/incoming",
        twilio_media_stream_path="/api/v1/voice-agent/twilio/stream",
        twilio_validate_signature=True,
        twilio_allow_unsigned_demo=False,
        twilio_use_gather_mode=False,
        twilio_allowed_countries="IN,US",
        sarvam_calling_api_key="",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _make_wav_16k(duration_s: float = 0.2) -> bytes:
    n = int(16000 * duration_s)
    t = np.linspace(0, duration_s, n, endpoint=False)
    pcm = (0.3 * np.sin(2 * np.pi * 440 * t) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def test_mulaw_roundtrip_and_no_wav_header():
    wav_bytes = _make_wav_16k(0.2)
    mulaw = audio_bytes_to_mulaw_8k(wav_bytes)
    assert len(mulaw) > 0
    # Must be raw mu-law 8 kHz mono (NO RIFF/WAV header).
    assert mulaw[:4] != b"RIFF"
    # 0.2 s at 8000 Hz mu-law is ~1600 bytes (1 byte/sample).
    assert abs(len(mulaw) - 1600) <= 10

    pcm = mulaw_to_pcm16(mulaw)
    assert len(pcm) == len(mulaw) * 2
    assert len(pcm16_to_mulaw(pcm)) == len(mulaw)


def test_twilio_signature_and_incoming_twiml(client, monkeypatch):
    monkeypatch.setattr(tw, "get_settings", lambda: _make_fake_settings())
    url = "https://demo.ngrok-free.app/api/v1/voice-agent/twilio/incoming"
    params = {"CallSid": "CA123", "From": "+919000000001"}

    # Invalid signature must be rejected.
    bad = client.post(
        "/api/v1/voice-agent/twilio/incoming",
        data=params,
        headers={"X-Twilio-Signature": "bad-sig"},
    )
    assert bad.status_code == 403

    # Valid signature returns TwiML <Connect><Stream url="wss://..."/>.
    sig = tw.compute_twilio_signature("test-auth-token", url, params)
    ok = client.post(
        "/api/v1/voice-agent/twilio/incoming",
        data=params,
        headers={"X-Twilio-Signature": sig},
    )
    assert ok.status_code == 200
    assert "application/xml" in ok.headers["content-type"]
    assert "<Connect>" in ok.text
    assert 'wss://demo.ngrok-free.app/api/v1/voice-agent/twilio/stream' in ok.text


def test_twilio_status_callback_cleans_session(client, monkeypatch):
    monkeypatch.setattr(tw, "get_settings", lambda: _make_fake_settings())
    session_manager.create("CA_DONE")
    assert session_manager.get("CA_DONE") is not None

    url = "https://demo.ngrok-free.app/api/v1/voice-agent/twilio/status"
    params = {"CallSid": "CA_DONE", "CallStatus": "completed"}
    sig = tw.compute_twilio_signature("test-auth-token", url, params)
    res = client.post(
        "/api/v1/voice-agent/twilio/status",
        data=params,
        headers={"X-Twilio-Signature": sig},
    )
    assert res.status_code == 200
    assert session_manager.get("CA_DONE") is None


def test_twilio_media_stream_lifecycle_and_raw_mulaw_output(client, monkeypatch):
    wav_b64 = base64.b64encode(_make_wav_16k(0.1)).decode("ascii")

    async def _fake_tts(text, language, *, cache_key=None):
        return wav_b64

    monkeypatch.setattr("app.voice_agent.conversation.synthesize_call_audio", _fake_tts)

    with client.websocket_connect("/api/v1/voice-agent/twilio/stream") as ws:
        ws.send_json({"event": "connected", "protocol": "Call"})
        ws.send_json(
            {
                "event": "start",
                "streamSid": "MZ_TEST_1",
                "start": {"streamSid": "MZ_TEST_1", "callSid": "CA_WS_1"},
            }
        )
        media_msg = ws.receive_json()
        assert media_msg["event"] == "media"
        assert media_msg["streamSid"] == "MZ_TEST_1"
        payload = base64.b64decode(media_msg["media"]["payload"])
        assert payload[:4] != b"RIFF"

        mark_msg = ws.receive_json()
        assert mark_msg["event"] == "mark"
        assert mark_msg["streamSid"] == "MZ_TEST_1"

        # Send DTMF '3' for English selection (server clears active playback first).
        ws.send_json({"event": "dtmf", "streamSid": "MZ_TEST_1", "dtmf": {"digit": "3"}})
        assert ws.receive_json()["event"] == "clear"
        reply_media = ws.receive_json()
        assert reply_media["event"] == "media"
        ws.receive_json()  # mark

        ws.send_json({"event": "stop", "streamSid": "MZ_TEST_1"})

    assert session_manager.get("CA_WS_1") is None


def test_missing_signature_rejected_and_production_overrides_demo_flag(client, monkeypatch):
    monkeypatch.setattr(tw, "get_settings", lambda: _make_fake_settings())
    assert (
        client.post("/api/v1/voice-agent/twilio/incoming", data={"CallSid": "CA_MISS"}).status_code
        == 403
    )

    monkeypatch.setattr(
        tw, "get_settings", lambda: _make_fake_settings(twilio_allow_unsigned_demo=True)
    )
    assert (
        client.post("/api/v1/voice-agent/twilio/incoming", data={"CallSid": "CA_DEMO"}).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/voice-agent/twilio/incoming",
            data={"CallSid": "CA_DEMO"},
            headers={"X-Twilio-Signature": "wrong-sig"},
        ).status_code
        == 403
    )

    monkeypatch.setattr(
        tw,
        "get_settings",
        lambda: _make_fake_settings(
            app_env="production",
            twilio_validate_signature=False,
            twilio_allow_unsigned_demo=True,
        ),
    )
    assert (
        client.post("/api/v1/voice-agent/twilio/incoming", data={"CallSid": "CA_PROD"}).status_code
        == 403
    )


def test_outbound_preview_validation_confirmation_and_api_errors(client, monkeypatch):
    monkeypatch.setattr(tw, "get_settings", lambda: _make_fake_settings())
    headers = {"X-Patient-Email": "caller.demo@example.invalid"}

    bad_num = client.post(
        "/api/v1/voice-agent/twilio/outbound/preview",
        json={"to_number": "9876543210"},
        headers=headers,
    )
    assert bad_num.status_code == 400

    monkeypatch.setattr(
        tw.httpx,
        "get",
        lambda *a, **kw: SimpleNamespace(
            status_code=200,
            json=lambda: {"low_risk_numbers_enabled": True},
        ),
    )
    prev_in = client.post(
        "/api/v1/voice-agent/twilio/outbound/preview",
        json={"to_number": "+91 98765-43210"},
        headers=headers,
    )
    assert prev_in.status_code == 200
    assert prev_in.json()["country_code"] == "IN"
    assert prev_in.json()["permitted"] is True
    assert prev_in.json()["requires_confirmation"] is True

    prev_gb = client.post(
        "/api/v1/voice-agent/twilio/outbound/preview",
        json={"to_number": "+442079460958"},
        headers=headers,
    )
    assert prev_gb.status_code == 200
    assert prev_gb.json()["permitted"] is False
    assert prev_gb.json()["geo_permission_status"] == "country_not_enabled"

    unconf = client.post(
        "/api/v1/voice-agent/twilio/outbound/call",
        json={"to_number": "+919876543210", "confirmed": False},
        headers=headers,
    )
    assert unconf.status_code == 400

    disallowed = client.post(
        "/api/v1/voice-agent/twilio/outbound/call",
        json={"to_number": "+442079460958", "confirmed": True},
        headers=headers,
    )
    assert disallowed.status_code == 403

    monkeypatch.setattr(
        tw.httpx,
        "post",
        lambda *a, **kw: SimpleNamespace(
            status_code=201,
            json=lambda: {"sid": "CA_OUT_1", "status": "queued"},
        ),
    )
    ok = client.post(
        "/api/v1/voice-agent/twilio/outbound/call",
        json={"to_number": "+919876543210", "confirmed": True},
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json()["call_sid"] == "CA_OUT_1"

    monkeypatch.setattr(
        tw.httpx,
        "post",
        lambda *a, **kw: SimpleNamespace(
            status_code=400,
            json=lambda: {"code": 21215, "message": "Account not authorized to call destination"},
        ),
    )
    fail = client.post(
        "/api/v1/voice-agent/twilio/outbound/call",
        json={"to_number": "+919876543210", "confirmed": True},
        headers=headers,
    )
    assert fail.status_code == 502
    assert fail.json()["detail"]["code"] == 21215


def test_twilio_diagnostics_and_malformed_media_and_clear(client, monkeypatch):
    monkeypatch.setattr(tw, "get_settings", lambda: _make_fake_settings())
    diag = client.get("/api/v1/voice-agent/twilio/diagnostics")
    assert diag.status_code == 200
    body = diag.json()
    assert body["signature_validation_default"] is True
    assert body["caller_id_configured"] is True
    # Must never expose secrets.
    assert "test-auth-token" not in str(body)

    wav_b64 = base64.b64encode(_make_wav_16k(0.1)).decode("ascii")

    async def _fake_tts(text, language, *, cache_key=None):
        return wav_b64

    monkeypatch.setattr("app.voice_agent.conversation.synthesize_call_audio", _fake_tts)

    with client.websocket_connect("/api/v1/voice-agent/twilio/stream") as ws:
        ws.send_json({"event": "connected"})
        ws.send_json(
            {"event": "start", "streamSid": "MZ_M", "start": {"streamSid": "MZ_M", "callSid": "CA_M"}}
        )
        ws.receive_json()  # media
        ws.receive_json()  # mark
        # Malformed base64 payload must NOT crash the stream.
        ws.send_json({"event": "media", "streamSid": "MZ_M", "media": {"payload": "%%%NOT_B64%%%"}})
        # Clear event resets buffer cleanly.
        ws.send_json({"event": "clear", "streamSid": "MZ_M"})
        ws.send_json({"event": "dtmf", "streamSid": "MZ_M", "dtmf": {"digit": "3"}})
        # Server sends clear before playing new reply after DTMF.
        assert ws.receive_json()["event"] == "clear"
        assert ws.receive_json()["event"] == "media"
        ws.receive_json()  # mark
        ws.send_json({"event": "stop", "streamSid": "MZ_M"})
    assert session_manager.get("CA_M") is None
