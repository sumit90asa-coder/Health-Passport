"""Benchmark and privacy/contract tests for multi-engine handwriting OCR."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.services.document_processing.handwriting import (
    AwsTextractProvider,
    GoogleVisionProvider,
    HandwritingCandidate,
    TrOCRProvider,
    character_error_rate,
    crop_region,
    generate_candidates,
    word_error_rate,
)
from tests.fixtures_factory import make_png_image


def test_cer_and_wer_metrics_exact_and_dd1289_errors():
    assert character_error_rate("Tr. Belladonna 15 ml", "Tr. Belladonna 15 ml") == 0.0
    assert word_error_rate("Tr. Belladonna 15 ml", "Tr. Belladonna 15 ml") == 0.0

    # Real measured PaddleOCR error example from DD 1289 handwritten prescription.
    cer = character_error_rate("Tr. Belladonna 15 ml", "Tr Bsellidanno 15 me")
    wer = word_error_rate("Tr. Belladonna 15 ml", "Tr Bsellidanno 15 me")
    assert 0.2 < cer < 0.6
    assert wer == 0.75


def test_crop_region_preserves_metadata_and_does_not_mutate_source():
    page = np.full((200, 400, 3), 255, dtype=np.uint8)
    page[40:80, 100:300] = 0
    snapshot = page.copy()

    crop, meta = crop_region(page, [0.25, 0.2, 0.75, 0.4], page_number=2, upscale=2.0)
    assert np.array_equal(page, snapshot)
    assert meta.page_number == 2
    assert meta.page_width == 400
    assert meta.page_height == 200
    assert crop.shape[0] > 0 and crop.shape[1] > 0

    with pytest.raises(ValueError):
        crop_region(page, [0.5, 0.5, 0.5, 0.5], pad_px=0)


def test_cloud_providers_blocked_by_default_without_opt_in(monkeypatch):
    monkeypatch.setenv("ALLOW_CLOUD_OCR", "false")
    crop = np.zeros((40, 120, 3), dtype=np.uint8)

    gcv = GoogleVisionProvider(api_key="fake-key").extract_line(crop)
    assert gcv.available is False
    assert "ALLOW_CLOUD_OCR" in (gcv.error or "")

    tex = AwsTextractProvider(region_name="us-east-1").extract_line(crop)
    assert tex.available is False
    assert "ALLOW_CLOUD_OCR" in (tex.error or "")


def test_trocr_provider_unavailable_without_optional_transformers():
    crop = np.zeros((40, 120, 3), dtype=np.uint8)
    res = TrOCRProvider().extract_line(crop)
    assert res.provider == "trocr_handwritten"
    if not res.available:
        assert res.error is not None


def test_generate_candidates_preserves_all_readings_without_voting():
    class FakeProvider:
        def __init__(self, name: str, text: str) -> None:
            self.name = name
            self.text = text

        def extract_line(self, crop_bgr, metadata=None):
            return HandwritingCandidate(
                provider=self.name,
                text=self.text,
                confidence=0.8,
                available=True,
                metadata=metadata,
            )

    page = np.full((100, 300, 3), 255, dtype=np.uint8)
    crop, meta = crop_region(page, [0.1, 0.1, 0.9, 0.5])
    candidates = generate_candidates(
        crop,
        meta,
        [FakeProvider("paddleocr", "23 Jan 99"), FakeProvider("trocr_handwritten", "28 Jan 99")],
    )
    assert [(c.provider, c.text) for c in candidates] == [
        ("paddleocr", "23 Jan 99"),
        ("trocr_handwritten", "28 Jan 99"),
    ]


def test_crop_endpoint_ownership_and_real_png_output(client: TestClient):
    png = make_png_image(["PRESCRIPTION", "Tab. Demo 500mg"])
    upload = client.post(
        "/api/v1/documents/upload",
        headers={"X-Patient-Email": "owner@example.invalid"},
        files={"file": ("rx.png", png, "image/png")},
    )
    assert upload.status_code == 201
    doc_id = upload.json()["id"]

    res = client.get(
        f"/api/v1/documents/{doc_id}/crop?page=1&x1=0.0&y1=0.0&x2=0.5&y2=0.3",
        headers={"X-Patient-Email": "owner@example.invalid"},
    )
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/png"
    assert res.content.startswith(b"\x89PNG\r\n\x1a\n")

    # Another patient cannot fetch crops from someone else's document.
    blocked = client.get(
        f"/api/v1/documents/{doc_id}/crop?page=1&x1=0.0&y1=0.0&x2=0.5&y2=0.3",
        headers={"X-Patient-Email": "intruder@example.invalid"},
    )
    assert blocked.status_code == 404
