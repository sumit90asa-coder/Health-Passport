"""Hermetic tests for Sarvam Saaras v4 STT, intent routing, TTS, and privacy isolation.

No network calls and no ffmpeg required.
"""

from __future__ import annotations

import io
import wave
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest
from sarvamai.core.api_error import ApiError

from app.core.config import get_settings
from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.patient import Patient
from app.models.retrieval import DocumentChunk, DocumentGrant
from app.services.voice import stt as stt_mod
from app.services.voice import tts as tts_mod
from app.services.voice.stt import (
    LANGUAGE_MAP,
    MEDICAL_KEYTERMS,
    SARVAM_TO_APP_LANGUAGE,
    SttError,
    SttResult,
    normalize_audio,
    resolve_sarvam_language,
    transcribe_audio,
)


def _make_wav_bytes(
    *, sample_rate: int = 44100, channels: int = 2, duration_s: float = 1.0
) -> bytes:
    nframes = int(sample_rate * duration_s)
    t = np.linspace(0, duration_s, nframes, endpoint=False)
    tone = (0.3 * np.sin(2 * np.pi * 440.0 * t) * 32767).astype(np.int16)
    if channels == 2:
        data = np.column_stack([tone, tone]).ravel()
    else:
        data = tone
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(data.tobytes())
    return buf.getvalue()


def test_language_mapping_and_special_codes():
    assert LANGUAGE_MAP["gom"][1] == "kok-IN"
    assert LANGUAGE_MAP["or"][1] == "od-IN"
    assert LANGUAGE_MAP["auto"][1] == "unknown"
    assert LANGUAGE_MAP["en"][1] == "en-IN"
    assert LANGUAGE_MAP["hinglish"][1] == "hi-IN"
    assert resolve_sarvam_language("gom") == ("kok-IN", get_settings().sarvam_stt_mode)
    assert resolve_sarvam_language("or") == ("od-IN", get_settings().sarvam_stt_mode)
    assert resolve_sarvam_language("auto") == ("unknown", get_settings().sarvam_stt_mode)
    assert resolve_sarvam_language("en") == ("en-IN", get_settings().sarvam_stt_mode)
    assert resolve_sarvam_language("hinglish") == ("hi-IN", get_settings().sarvam_stt_hinglish_mode)
    # Inverse mapping round-trips special codes back to app codes.
    assert SARVAM_TO_APP_LANGUAGE["kok-IN"] == "gom"
    assert SARVAM_TO_APP_LANGUAGE["od-IN"] == "or"
    assert SARVAM_TO_APP_LANGUAGE["ta-IN"] == "ta"


def test_static_keyterms_respect_sarvam_limits():
    assert len(MEDICAL_KEYTERMS) <= 50
    assert all(1 <= len(term) <= 64 for term in MEDICAL_KEYTERMS)


def test_wav_resampling_44k_stereo_to_16k_mono_pcm16():
    src = _make_wav_bytes(sample_rate=44100, channels=2, duration_s=1.2)
    out_bytes, filename, duration = normalize_audio(src, "audio/wav", "clip.wav")
    assert filename == "recording.wav"
    assert abs((duration or 0.0) - 1.2) < 0.02
    with wave.open(io.BytesIO(out_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16000
        out_dur = wf.getnframes() / float(wf.getframerate())
        assert abs(out_dur - 1.2) < 0.02


def test_normalize_audio_rejects_empty_and_over_30s():
    with pytest.raises(SttError) as exc_empty:
        normalize_audio(b"", "audio/wav", "empty.wav")
    assert exc_empty.value.code == "invalid_audio"

    long_wav = _make_wav_bytes(sample_rate=16000, channels=1, duration_s=31.0)
    with pytest.raises(SttError) as exc_long:
        normalize_audio(long_wav, "audio/wav", "long.wav")
    assert exc_long.value.code == "audio_too_long"


def test_transcribe_audio_missing_key_returns_stt_not_configured(monkeypatch):
    monkeypatch.setattr(
        stt_mod,
        "get_settings",
        lambda: SimpleNamespace(
            sarvam_api_key="",
            sarvam_stt_model="saaras:v4",
            sarvam_stt_mode="transcribe",
            sarvam_stt_hinglish_mode="codemix",
            stt_timeout_seconds=25.0,
        ),
    )
    with pytest.raises(SttError) as exc:
        transcribe_audio(_make_wav_bytes(sample_rate=16000, channels=1, duration_s=0.5), "a.wav", "en")
    assert exc.value.code == "stt_not_configured"


def test_transcribe_audio_sends_saaras_v4_static_keyterms_and_auto_detects(monkeypatch):
    captured = {}

    def _fake_transcribe(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            request_id="req-123",
            transcript="HbA1c என்றால் என்ன?",
            language_code="ta-IN",
            language_probability=0.98,
        )

    fake_client = SimpleNamespace(speech_to_text=SimpleNamespace(transcribe=_fake_transcribe))
    monkeypatch.setattr(
        stt_mod,
        "get_settings",
        lambda: SimpleNamespace(
            sarvam_api_key="sk_test_dummy",
            sarvam_stt_model="saaras:v4",
            sarvam_stt_mode="transcribe",
            sarvam_stt_hinglish_mode="codemix",
            stt_timeout_seconds=25.0,
        ),
    )
    monkeypatch.setattr(stt_mod, "_create_sarvam_client", lambda key: fake_client)

    res = transcribe_audio(_make_wav_bytes(sample_rate=16000, channels=1, duration_s=0.5), "q.wav", "auto")
    assert captured["model"] == "saaras:v4"
    assert captured["language_code"] == "unknown"
    assert captured["keyterms"] == list(MEDICAL_KEYTERMS)
    assert res == SttResult(
        transcript="HbA1c என்றால் என்ன?",
        language="ta",
        stt_language_code="ta-IN",
        request_id="req-123",
    )


def test_transcribe_audio_auto_null_language_returns_no_speech_detected(monkeypatch):
    fake_client = SimpleNamespace(
        speech_to_text=SimpleNamespace(
            transcribe=lambda **kwargs: SimpleNamespace(
                request_id="req-null", transcript="hello", language_code=None
            )
        )
    )
    monkeypatch.setattr(
        stt_mod,
        "get_settings",
        lambda: SimpleNamespace(
            sarvam_api_key="sk_test_dummy",
            sarvam_stt_model="saaras:v4",
            sarvam_stt_mode="transcribe",
            sarvam_stt_hinglish_mode="codemix",
            stt_timeout_seconds=25.0,
        ),
    )
    monkeypatch.setattr(stt_mod, "_create_sarvam_client", lambda key: fake_client)

    with pytest.raises(SttError) as exc:
        transcribe_audio(_make_wav_bytes(sample_rate=16000, channels=1, duration_s=0.5), "q.wav", "auto")
    assert exc.value.code == "no_speech_detected"


@pytest.mark.parametrize(
    "status_code,body,expected_code,expected_calls",
    [
        (400, {"error": {"message": "corrupt audio"}}, "invalid_audio", 1),
        (400, {"error": {"message": "audio duration exceeds 30 seconds"}}, "audio_too_long", 1),
        (403, {"error": {"code": "invalid_api_key_error"}}, "stt_auth_failed", 1),
        (429, {"error": {"message": "rate limited"}}, "stt_unavailable", 2),
        (503, {"error": {"message": "service unavailable"}}, "stt_unavailable", 2),
    ],
)
def test_transcribe_audio_error_mapping_and_single_retry(
    monkeypatch, status_code, body, expected_code, expected_calls
):
    calls = {"n": 0}

    def _boom(**kwargs):
        calls["n"] += 1
        raise ApiError(status_code=status_code, body=body)

    fake_client = SimpleNamespace(speech_to_text=SimpleNamespace(transcribe=_boom))
    monkeypatch.setattr(
        stt_mod,
        "get_settings",
        lambda: SimpleNamespace(
            sarvam_api_key="sk_test_dummy",
            sarvam_stt_model="saaras:v4",
            sarvam_stt_mode="transcribe",
            sarvam_stt_hinglish_mode="codemix",
            stt_timeout_seconds=25.0,
        ),
    )
    monkeypatch.setattr(stt_mod, "_create_sarvam_client", lambda key: fake_client)
    monkeypatch.setattr(stt_mod.time, "sleep", lambda _s: None)

    with pytest.raises(SttError) as exc:
        transcribe_audio(_make_wav_bytes(sample_rate=16000, channels=1, duration_s=0.5), "q.wav", "en")
    assert exc.value.code == expected_code
    assert calls["n"] == expected_calls


def test_tts_prepare_speech_text_strips_citations_and_markdown():
    out = tts_mod.prepare_speech_text("**Haemoglobin** is 13.2 g/dL [Lab Report, Page 1]. Next sentence.")
    assert "[" not in out
    assert "**" not in out
    assert "13.2 g/dL" in out


def test_voice_and_query_routing_explain_and_rag(client, db_session, monkeypatch):
    from app.services.voice import router as vrouter

    monkeypatch.setattr(
        vrouter,
        "explain_medical_term",
        lambda term, context="", language=None: SimpleNamespace(
            explanation="0-0-1 means taking one dose at night (not a diagnosis)."
        ),
    )
    async def _fake_tts(text, language):
        return "FAKE_AUDIO_B64"

    monkeypatch.setattr(vrouter, "synthesize", _fake_tts)

    # Text query: terminology intent -> explain route
    r_explain = client.post(
        "/api/v1/assistant/query",
        json={"question": "What does 0-0-1 mean?", "language": "en"},
        headers={"X-Patient-Email": "alice@example.invalid"},
    )
    assert r_explain.status_code == 200
    body = r_explain.json()
    assert body["route"] == "explain"
    assert "0-0-1" in body["answer"]
    assert body["audio_url_or_base64"] == "FAKE_AUDIO_B64"

    # Voice query: auto-detected Tamil explain route drives reply language & TTS
    monkeypatch.setattr(
        "app.api.v1.assistant.transcribe_audio",
        lambda b, fn, lang: SttResult(
            transcript="HbA1c என்றால் என்ன?",
            language="ta",
            stt_language_code="ta-IN",
            request_id="req-ta",
        ),
    )
    wav = _make_wav_bytes(sample_rate=16000, channels=1, duration_s=0.5)
    r_voice = client.post(
        "/api/v1/assistant/voice",
        data={"language": "auto"},
        files={"audio": ("q.wav", wav, "audio/wav")},
        headers={"X-Patient-Email": "alice@example.invalid"},
    )
    assert r_voice.status_code == 200
    vbody = r_voice.json()
    assert vbody["route"] == "explain"
    assert vbody["language"] == "ta"
    assert vbody["detected_language"] == "ta"
    assert vbody["transcript"] == "HbA1c என்றால் என்ன?"


def test_voice_rag_enforces_strict_authorization_and_no_private_leak(client, db_session, monkeypatch):
    from app.services.voice import router as vrouter

    # Create patient with one private lab report containing glucose 142 mg/dL
    patient = Patient(name="Pat", email="pat.voice@example.invalid", patient_code="HP-V001")
    db_session.add(patient)
    db_session.flush()

    private_doc = Document(
        patient_id=patient.id,
        original_filename="private_glucose_report.pdf",
        storage_key="private-key-v1",
        mime_type="application/pdf",
        document_type="lab_report",
        processing_status="completed",
        page_count=1,
        checksum="chk-voice-priv-1",
    )
    db_session.add(private_doc)
    db_session.flush()

    page = DocumentPage(
        document_id=private_doc.id,
        page_number=1,
        extracted_text="Fasting Glucose: 142 mg/dL",
        extraction_method="embedded_pdf",
        processing_status="completed",
    )
    db_session.add(page)
    db_session.flush()

    chunk = DocumentChunk(
        document_id=private_doc.id,
        patient_id=patient.id,
        page_number=1,
        chunk_index=0,
        chunk_text="Fasting Glucose: 142 mg/dL",
    )
    db_session.add(chunk)

    # Create an expired/revoked grant for the clinician
    grant = DocumentGrant(
        patient_id=patient.id,
        document_id=private_doc.id,
        recipient_email="doc.revoked@example.invalid",
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        revoked_at=datetime.now(timezone.utc),
    )
    db_session.add(grant)
    db_session.commit()

    spoken_texts: list[str] = []

    async def _capture_tts(text, language):
        spoken_texts.append(text)
        return "TTS_B64"

    monkeypatch.setattr(vrouter, "synthesize", _capture_tts)
    monkeypatch.setattr(
        "app.api.v1.assistant.transcribe_audio",
        lambda b, fn, lang: SttResult(
            transcript="What is my glucose level?",
            language="en",
            stt_language_code="en-IN",
            request_id="req-g",
        ),
    )

    wav = _make_wav_bytes(sample_rate=16000, channels=1, duration_s=0.5)
    r = client.post(
        "/api/v1/assistant/voice",
        data={"language": "en"},
        files={"audio": ("q.wav", wav, "audio/wav")},
        headers={"X-Patient-Email": "doc.revoked@example.invalid"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["route"] == "rag"
    assert data["insufficient_evidence"] is True
    assert data["citations"] == []
    assert "142" not in data["answer"]
    assert "private_glucose_report" not in data["answer"]
    assert spoken_texts and "142" not in spoken_texts[0]


def test_classify_intent_distinguishes_general_terms_from_personal_records():
    from app.services.voice.router import classify_intent

    assert classify_intent("what is paracetamol") == "explain"
    assert classify_intent("what is dolo650") == "explain"
    assert classify_intent("what does 0-0-1 mean") == "explain"
    assert classify_intent("what is my prescribed medicine") == "rag"
    assert classify_intent("What was the recorded glucose value?") == "rag"
    assert classify_intent("What was my latest haemoglobin result?") == "rag"


def test_devanagari_query_selects_hindi_or_marathi_tts_even_when_ui_is_english(
    client, monkeypatch
):
    from app.services.voice import router as vrouter

    tts_calls: list[tuple[str, str]] = []

    monkeypatch.setattr(
        vrouter,
        "explain_medical_term",
        lambda term, context="", language=None: SimpleNamespace(
            explanation=(
                "पैरासिटामोल बुखार कम करने वाली दवा है।"
                if language == "hi"
                else "पॅरासिटामॉल ही ताप कमी करणारी गोळी आहे."
            )
        ),
    )

    async def fake_synth(text: str, lang: str) -> str:
        tts_calls.append((lang, text))
        return "FAKE_DEVANAGARI_MP3"

    monkeypatch.setattr(vrouter, "synthesize", fake_synth)

    r_hi = client.post(
        "/api/v1/assistant/query",
        json={"question": "पैरासिटामोल क्या है?", "language": "en"},
        headers={"X-Patient-Email": "alice@example.invalid"},
    )
    assert r_hi.status_code == 200
    assert r_hi.json()["language"] == "hi"
    assert r_hi.json()["audio_url_or_base64"] == "FAKE_DEVANAGARI_MP3"

    r_mr = client.post(
        "/api/v1/assistant/query",
        json={"question": "डोलो 650 म्हणजे काय?", "language": "en"},
        headers={"X-Patient-Email": "alice@example.invalid"},
    )
    assert r_mr.status_code == 200
    assert r_mr.json()["language"] == "mr"
    assert r_mr.json()["audio_url_or_base64"] == "FAKE_DEVANAGARI_MP3"
    assert [lang for lang, _ in tts_calls] == ["hi", "mr"]


def test_marathi_checkup_date_query_retrieves_date_from_records(
    client, db_session, monkeypatch
):
    from app.models.document import Document
    from app.models.document_page import DocumentPage
    from app.models.patient import Patient
    from app.models.retrieval import DocumentChunk
    from app.services.voice import router as vrouter

    patient = Patient(name="Mr Date", email="mr.date@example.invalid", patient_code="HP-MR01")
    db_session.add(patient)
    db_session.flush()
    doc = Document(
        patient_id=patient.id,
        original_filename="rx_sample.pdf",
        storage_key="rx-sample-date-key",
        mime_type="application/pdf",
        document_type="prescription",
        processing_status="completed",
        page_count=1,
        checksum="chk-mr-date-1",
    )
    db_session.add(doc)
    db_session.flush()
    page = DocumentPage(
        document_id=doc.id,
        page_number=1,
        extracted_text="Date 02-11-2026\nReview date 09-11-2026",
        extraction_method="embedded_pdf",
        processing_status="completed",
    )
    db_session.add(page)
    db_session.add(
        DocumentChunk(
            document_id=doc.id,
            patient_id=patient.id,
            page_number=1,
            chunk_index=0,
            chunk_text="Date 02-11-2026\nReview date 09-11-2026",
        )
    )
    db_session.commit()

    monkeypatch.setattr(vrouter, "_call_groq_text", lambda *a, **kw: None)

    async def fake_synth(text: str, lang: str) -> str:
        return f"AUDIO_{lang}"

    monkeypatch.setattr(vrouter, "synthesize", fake_synth)

    res = client.post(
        "/api/v1/assistant/query",
        json={"question": "माझ्या तपासणीची तारीख सांगा", "language": "en"},
        headers={"X-Patient-Email": "mr.date@example.invalid"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "rag"
    assert body["language"] == "mr"
    assert body["insufficient_evidence"] is False
    assert "02-11-2026" in body["answer"]
    assert body["audio_url_or_base64"] == "AUDIO_mr"
    assert body["conversation_id"]

    # Saved conversation appears in /retrieval/conversations and survives reloads.
    convs = client.get(
        "/api/v1/retrieval/conversations",
        headers={"X-Patient-Email": "mr.date@example.invalid"},
    )
    assert convs.status_code == 200
    assert any(c["id"] == body["conversation_id"] for c in convs.json())

    detail = client.get(
        f"/api/v1/retrieval/conversations/{body['conversation_id']}",
        headers={"X-Patient-Email": "mr.date@example.invalid"},
    )
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 2
