"""Tests for multi-pass OCR bbox reconstruction, context-aware dates, and manual fact review."""

from fastapi.testclient import TestClient

from app.services.document_processing.date_classifier import extract_context_dates
from app.services.document_processing.extractor import DeterministicExtractor
from app.services.document_processing.ocr import (
    OCRResult,
    _reconstruct_lines,
    select_best_variant_result,
)
from tests.fixtures_factory import SAMPLE_LAB_REPORT_PAGE_1, make_pdf


def test_reconstruct_lines_preserves_reading_order_and_normalized_bboxes():
    raw = [
        [
            [[[10, 100], [120, 100], [120, 130], [10, 130]], ("MEDICAL", 0.96)],
            [[[140, 102], [260, 102], [260, 128], [140, 128]], ("FACILITY", 0.92)],
            [[[10, 20], [120, 20], [120, 50], [10, 50]], ("PRESCRIPTION", 0.98)],
        ]
    ]
    text, lines, mean_conf = _reconstruct_lines(raw, img_width=1000, img_height=500, engine="paddleocr")
    assert text == "PRESCRIPTION\nMEDICAL FACILITY"
    assert len(lines) == 2
    assert lines[0].bbox == [0.01, 0.04, 0.12, 0.1]
    assert lines[1].bbox == [0.01, 0.2, 0.26, 0.26]
    assert 0.9 <= mean_conf <= 1.0


def test_select_best_variant_result_prefers_higher_confidence_yield():
    low = OCRResult(text="DD FORN", engine="paddleocr", mean_confidence=0.40)
    high = OCRResult(text="DOD PRESCRIPTION Date: 27-Apr-2020", engine="paddleocr", mean_confidence=0.91)
    assert select_best_variant_result([low, high]).text == high.text


def test_context_aware_date_classifier_ignores_expiry_edition_and_dob():
    sample = """DOD PRESCRIPTION
Date:27-Apr-202004:37PM
DOB: 1995-03-04
MFGR: Wyeth EXP DATE: 12/02
EDITION OF 1 JAN 80 MAY BE USED FOR
FollowUp:12-05-2020
"""
    dates = extract_context_dates([(1, sample)], "prescription")
    date_map = {d.date_type: d.raw_text for d in dates}
    assert date_map == {
        "prescribing_date": "27-Apr-2020",
        "follow_up_date": "12-05-2020",
    }

    out = DeterministicExtractor().extract("prescription", [(1, sample)])
    rx_dates = [f.extracted_value for f in out.facts if f.field_name == "prescribing_date"]
    fu_dates = [f.extracted_value for f in out.facts if f.field_name == "follow_up_date"]
    assert rx_dates == ["27-Apr-2020"]
    assert fu_dates == ["12-05-2020"]


def test_manual_fact_correction_preserves_original_and_history(client: TestClient):
    pdf = make_pdf([SAMPLE_LAB_REPORT_PAGE_1])
    upload = client.post(
        "/api/v1/documents/upload",
        files={"file": ("corr_lab.pdf", pdf, "application/pdf")},
    )
    assert upload.status_code == 201
    doc = upload.json()
    hb = [f for f in doc["facts"] if f["field_name"] == "lab_result" and f["extracted_value"] == "13.4 g/dL"][0]

    # First edit.
    res1 = client.patch(
        f"/api/v1/documents/{doc['id']}/facts/{hb['id']}/review",
        json={"corrected_value": "13.5 g/dL", "note": "Verified on paper copy"},
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["extracted_value"] == "13.4 g/dL"
    assert body1["corrected_value"] == "13.5 g/dL"
    assert len(body1["correction_history"]) == 1
    assert body1["correction_history"][0]["previous_value"] == "13.4 g/dL"

    # Second edit appends to history without losing first edit.
    res2 = client.patch(
        f"/api/v1/documents/{doc['id']}/facts/{hb['id']}/review",
        json={"corrected_value": "13.6 g/dL"},
    )
    assert res2.status_code == 200
    assert len(res2.json()["correction_history"]) == 2
    assert res2.json()["correction_history"][1]["previous_value"] == "13.5 g/dL"

    # Cross-patient edit is blocked (404) and blank value is rejected (400).
    assert (
        client.patch(
            f"/api/v1/documents/{doc['id']}/facts/{hb['id']}/review",
            headers={"X-Patient-Email": "other@example.invalid"},
            json={"corrected_value": "99.9 g/dL"},
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/documents/{doc['id']}/facts/{hb['id']}/review",
            json={"corrected_value": "   "},
        ).status_code
        == 400
    )
