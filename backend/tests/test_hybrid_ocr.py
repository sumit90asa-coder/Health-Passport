"""Tests for hybrid OCR: Gemini Vision opt-in gate, crop-only pass, and no-voting disagreement."""

from unittest.mock import MagicMock, patch

import numpy as np

from app.services.document_processing.handwriting import (
    GeminiVisionProvider,
    HandwritingCandidate,
    compare_candidates,
    select_low_confidence_lines,
)
from app.services.document_processing.ocr import OCRLine


def test_gemini_vision_blocked_by_default_without_opt_in(monkeypatch):
    monkeypatch.setenv("ALLOW_CLOUD_OCR", "false")
    crop = np.zeros((40, 120, 3), dtype=np.uint8)
    res = GeminiVisionProvider(api_key="fake-key").extract_line(crop)
    assert res.available is False
    assert "ALLOW_CLOUD_OCR" in (res.error or "")


def test_gemini_vision_crop_only_when_opted_in(monkeypatch):
    monkeypatch.setenv("ALLOW_CLOUD_OCR", "true")
    crop = np.full((40, 120, 3), 255, dtype=np.uint8)

    fake_resp = MagicMock()
    fake_resp.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": "23 Jan 99"}]}}]
    }
    fake_resp.raise_for_status.return_value = None

    with patch("app.services.document_processing.handwriting.httpx.post", return_value=fake_resp) as post:
        res = GeminiVisionProvider(api_key="test-key").extract_line(crop)
        assert post.call_count == 1
        assert res.available is True
        assert res.provider == "gemini_vision"
        assert res.text == "23 Jan 99"
        # VLM outputs must NOT claim calibrated probability confidence.
        assert res.confidence == 0.0


def test_compare_candidates_flags_disagreement_without_majority_voting():
    cands = [
        HandwritingCandidate(provider="paddleocr", text="399", confidence=0.55, available=True),
        HandwritingCandidate(provider="gemini_vision", text="23 Jan 99", confidence=0.0, available=True),
        HandwritingCandidate(provider="trocr_handwritten", text="23 Jan 99", confidence=0.0, available=True),
    ]
    out = compare_candidates(cands)
    # Even 2-vs-1 disagreement MUST stay needs_review — never majority-voted to verified.
    assert out["status"] == "disagreement"
    assert out["review_status"] == "needs_review"
    assert len(out["candidates"]) == 3


def test_compare_candidates_handles_unreadable():
    cands = [
        HandwritingCandidate(provider="gemini_vision", text="UNREADABLE", confidence=0.0, available=True),
    ]
    out = compare_candidates(cands)
    assert out["status"] == "unreadable"
    assert out["review_status"] == "needs_review"


def test_select_low_confidence_lines_orders_lowest_first():
    lines = [
        OCRLine(text="PRINTED OK", bbox=[0.0, 0.0, 0.5, 0.1], confidence=0.98, engine="paddleocr"),
        OCRLine(text="399", bbox=[0.5, 0.2, 0.8, 0.25], confidence=0.45, engine="paddleocr"),
        OCRLine(text="Tr Bsellidanno", bbox=[0.1, 0.3, 0.6, 0.35], confidence=0.62, engine="paddleocr"),
    ]
    selected = select_low_confidence_lines(lines, threshold=0.80)
    assert [ln.text for ln in selected] == ["399", "Tr Bsellidanno"]


def test_gemini_vision_timeout_and_invalid_key_reported_honestly(monkeypatch):
    import httpx

    monkeypatch.setenv("ALLOW_CLOUD_OCR", "true")
    crop = np.full((40, 120, 3), 255, dtype=np.uint8)

    with patch(
        "app.services.document_processing.handwriting.httpx.post",
        side_effect=httpx.TimeoutException("timed out"),
    ):
        res = GeminiVisionProvider(api_key="bad-key").extract_line(crop)
        assert res.available is True
        assert res.text == ""
        assert "TimeoutException" in (res.error or "")

    # Missing key reported explicitly instead of pretending a second engine ran.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    missing = GeminiVisionProvider(api_key="").extract_line(crop)
    assert missing.available is False
    assert "GEMINI_API_KEY" in (missing.error or "")
