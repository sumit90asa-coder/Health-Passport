"""Hermetic tests for the patient-aware multilingual telephone AI calling agent.

Exercises the REAL PostgreSQL/SQLite Patient table and REAL `answer_question()` RAG engine
with synthetic patients & documents — zero hardcoded medical answers and zero network calls.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.patient import Patient
from app.models.retrieval import DocumentChunk
from app.voice_agent import config as va_config
from app.voice_agent import speech_to_text as va_stt
from app.voice_agent.audio_processor import is_silence, pcm16_to_wav, resample_pcm16
from app.voice_agent.patient_resolver import normalize_patient_code
from app.voice_agent.session_manager import session_manager


def _seed_patient(db, *, name: str, email: str, code: str, filename: str, text: str) -> Patient:
    p = Patient(name=name, email=email, patient_code=code)
    db.add(p)
    db.flush()
    doc = Document(
        patient_id=p.id,
        original_filename=filename,
        storage_key=f"va-{code}",
        mime_type="application/pdf",
        document_type="prescription",
        processing_status="completed",
        page_count=1,
        checksum=f"chk-{code}",
    )
    db.add(doc)
    db.flush()
    db.add(
        DocumentPage(
            document_id=doc.id,
            page_number=1,
            extracted_text=text,
            extraction_method="embedded_pdf",
            processing_status="completed",
        )
    )
    db.add(
        DocumentChunk(
            document_id=doc.id,
            patient_id=p.id,
            page_number=1,
            chunk_index=0,
            chunk_text=text,
        )
    )
    db.commit()
    return p


def test_normalize_patient_code_handles_spoken_and_compact_formats():
    assert normalize_patient_code("h p dash k 6 6 z 7 s") == "HP-K66Z7S"
    assert normalize_patient_code("HP K66Z7S") == "HP-K66Z7S"
    assert normalize_patient_code("hp1001") == "HP1001"
    assert normalize_patient_code("h p one two three four five six") == "HP-123456"


def test_audio_resample_and_silence_detection():
    silent = np.zeros(800, dtype=np.int16).tobytes()
    assert is_silence(silent) is True
    t = np.linspace(0, 0.1, 800, endpoint=False)
    tone = (0.4 * np.sin(2 * np.pi * 440 * t) * 32767).astype(np.int16).tobytes()
    assert is_silence(tone) is False
    pcm16k = resample_pcm16(tone, 8000, 16000)
    assert len(pcm16k) == len(tone) * 2
    wav = pcm16_to_wav(pcm16k, 16000)
    assert wav[:4] == b"RIFF"


def test_calling_agent_uses_separate_sarvam_calling_api_key(monkeypatch):
    # Ensure calling agent does NOT fall back to web app's SARVAM_API_KEY.
    monkeypatch.setattr(
        va_config,
        "get_settings",
        lambda: SimpleNamespace(
            calling_demo_mode=True,
            app_env="development",
            sarvam_api_key="sk_web_only",
            sarvam_calling_api_key="",
            sarvam_stt_model="saaras:v4",
            sarvam_calling_tts_model="bulbul:v2",
            calling_webhook_secret="",
            calling_session_ttl_seconds=900,
            calling_max_id_retries=3,
            calling_public_base_url="",
            exotel_account_sid="",
            exotel_phone_number="",
        ),
    )
    assert va_config.get_calling_config().sarvam_calling_api_key == ""
    assert va_stt.transcribe_call_audio(b"RIFF...", "a.wav", "en") == ""


def test_full_call_lifecycle_with_real_rag_and_cross_patient_isolation(client, db_session):
    _seed_patient(
        db_session,
        name="Patient A",
        email="va.a@example.invalid",
        code="HP-AAA111",
        filename="rx_patient_a.pdf",
        text="Tab. Paracetamol 650 mg after food\nFollow-up review after 5 days",
    )
    _seed_patient(
        db_session,
        name="Patient B",
        email="va.b@example.invalid",
        code="HP-BBB222",
        filename="private_lab_b.pdf",
        text="Fasting Glucose: 210 mg/dL",
    )

    # 1. Incoming call
    r0 = client.post("/api/v1/voice-agent/incoming", json={"call_sid": "c-1"})
    assert r0.status_code == 200
    assert r0.json()["stage"] == "language_select"

    # 2. Choose Marathi via DTMF 2
    r1 = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"dtmf": "2", "with_tts": False},
    )
    assert r1.status_code == 200
    assert r1.json()["language"] == "mr"
    assert r1.json()["stage"] == "awaiting_patient_id"

    # 3. Speak alphanumeric Patient ID for A
    r2 = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"text": "h p dash a a a 1 1 1", "with_tts": False},
    )
    assert r2.json()["stage"] == "confirming_patient_id"
    assert "HP-AAA111" in r2.json()["reply_text"].replace(", ", "")

    # 4. Confirm YES
    r3 = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"text": "हो", "with_tts": False},
    )
    assert r3.json()["stage"] == "ready"

    # 5. Ask medicines -> real RAG retrieves Paracetamol 650 mg
    r4 = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"text": "What medicines were prescribed to me?", "with_tts": False},
    )
    assert "Paracetamol" in r4.json()["reply_text"]
    assert "650 mg" in r4.json()["reply_text"]
    assert r4.json()["citations"]

    # 6. Ask source naturally -> does NOT read raw filename aloud
    r_src = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"text": "Where did this information come from?", "with_tts": False},
    )
    assert "rx_patient_a.pdf" not in r_src.json()["reply_text"]

    # 7. Cross-patient isolation: asking about glucose MUST NOT leak Patient B's 210 mg/dL
    r_iso = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"text": "What is my fasting glucose level?", "with_tts": False},
    )
    assert "210" not in r_iso.json()["reply_text"]
    assert r_iso.json()["citations"] == []

    # 8. Switch language mid-call to English without losing Patient A context
    r_sw = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"text": "English", "with_tts": False},
    )
    assert r_sw.json()["language"] == "en"
    assert r_sw.json()["stage"] == "ready"

    # 9. Emergency escalation
    r_em = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"text": "I have severe chest pain", "with_tts": False},
    )
    assert "108" in r_em.json()["reply_text"] or "112" in r_em.json()["reply_text"]

    # 10. Graceful end wipes session completely
    r_end = client.post(
        "/api/v1/voice-agent/call/c-1/turn",
        json={"text": "thank you goodbye", "with_tts": False},
    )
    assert r_end.json()["should_hangup"] is True
    assert session_manager.get("c-1") is None


def test_invalid_patient_id_retries_and_production_block(client, db_session, monkeypatch):
    client.post("/api/v1/voice-agent/incoming", json={"call_sid": "c-bad"})
    client.post("/api/v1/voice-agent/call/c-bad/turn", json={"dtmf": "3", "with_tts": False})

    for _ in range(3):
        client.post("/api/v1/voice-agent/call/c-bad/turn", json={"text": "HP-NOPE99", "with_tts": False})
        r = client.post("/api/v1/voice-agent/call/c-bad/turn", json={"dtmf": "1", "with_tts": False})
        if r.json()["should_hangup"]:
            break
    assert r.json()["stage"] == "ended"
    assert session_manager.get("c-bad") is None

    # Production environment MUST block Patient ID-only access.
    monkeypatch.setattr(
        va_config,
        "get_settings",
        lambda: SimpleNamespace(
            calling_demo_mode=True,
            app_env="production",
            sarvam_api_key="",
            sarvam_calling_api_key="",
            sarvam_stt_model="saaras:v4",
            sarvam_calling_tts_model="bulbul:v2",
            calling_webhook_secret="",
            calling_session_ttl_seconds=900,
            calling_max_id_retries=3,
            calling_public_base_url="",
            exotel_account_sid="",
            exotel_phone_number="",
        ),
    )
    blocked = client.post("/api/v1/voice-agent/incoming", json={"call_sid": "c-prod"})
    assert blocked.status_code == 403


def test_webhook_secret_enforced_when_configured(client, monkeypatch):
    monkeypatch.setattr(
        va_config,
        "get_settings",
        lambda: SimpleNamespace(
            calling_demo_mode=True,
            app_env="development",
            sarvam_api_key="",
            sarvam_calling_api_key="",
            sarvam_stt_model="saaras:v4",
            sarvam_calling_tts_model="bulbul:v2",
            calling_webhook_secret="top-secret-hook",
            calling_session_ttl_seconds=900,
            calling_max_id_retries=3,
            calling_public_base_url="",
            exotel_account_sid="",
            exotel_phone_number="",
        ),
    )
    assert client.post("/api/v1/voice-agent/incoming", json={"call_sid": "c-sec"}).status_code == 403
    ok = client.post(
        "/api/v1/voice-agent/incoming",
        json={"call_sid": "c-sec"},
        headers={"X-Webhook-Secret": "top-secret-hook"},
    )
    assert ok.status_code == 200
    session_manager.end("c-sec")


def test_silence_timeout_ends_call(client):
    client.post("/api/v1/voice-agent/incoming", json={"call_sid": "c-sil"})
    for _ in range(3):
        r = client.post("/api/v1/voice-agent/call/c-sil/turn", json={"text": "", "with_tts": False})
    assert r.json()["should_hangup"] is True
    assert session_manager.get("c-sil") is None


def test_websocket_interrupt_and_hangup(client):
    with client.websocket_connect("/api/v1/voice-agent/ws/c-ws") as ws:
        welcome = ws.receive_json()
        assert welcome["event"] == "reply"
        assert welcome["stage"] == "language_select"
        ws.send_json({"event": "interrupt"})
        assert ws.receive_json()["event"] == "cleared"
        ws.send_json({"event": "hangup"})
    assert session_manager.get("c-ws") is None
