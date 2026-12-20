import numpy as np

from app.services.document_processing.classifier import classify_document
from app.services.document_processing.extractor import DeterministicExtractor
from app.services.document_processing.image_preprocess import preprocess_image_for_ocr
import pytest

from app.services.document_processing.ocr import (
    DeepSeekOCRProvider,
    OCRResult,
    PaddleOCRProvider,
    get_ocr_provider,
)
from app.services.document_processing.pdf_extractor import (
    extract_page_from_image,
    extract_pages_from_pdf,
)
from tests.fixtures_factory import (
    SAMPLE_DISCHARGE_SUMMARY,
    SAMPLE_LAB_REPORT_PAGE_1,
    SAMPLE_LAB_REPORT_PAGE_2,
    SAMPLE_PRESCRIPTION,
    make_blank_scanned_pdf,
    make_pdf,
    make_png_image,
)


class StubOCRProvider:
    name = "stub_ocr"

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def extract_text(self, image: np.ndarray) -> OCRResult:
        self.calls += 1
        return OCRResult(text=self.text, engine=self.name, available=True)


def test_embedded_pdf_skips_ocr():
    pdf = make_pdf([SAMPLE_LAB_REPORT_PAGE_1, SAMPLE_LAB_REPORT_PAGE_2])
    stub = StubOCRProvider("should not be used")
    pages = extract_pages_from_pdf(pdf, ocr_provider=stub, min_embedded_chars=40)

    assert len(pages) == 2
    assert stub.calls == 0
    assert pages[0].extraction_method == "embedded_pdf"
    assert pages[1].page_number == 2
    assert "Potassium 4.2 mmol/L" in pages[1].text


def test_scanned_pdf_triggers_ocr_fallback():
    pdf = make_blank_scanned_pdf(page_count=1)
    stub = StubOCRProvider(SAMPLE_LAB_REPORT_PAGE_1)
    pages = extract_pages_from_pdf(pdf, ocr_provider=stub, min_embedded_chars=40)

    assert stub.calls == 1
    assert pages[0].extraction_method == "stub_ocr"
    assert "Haemoglobin 13.4 g/dL" in pages[0].text


def test_rotated_scan_image_preprocessing_and_ocr():
    rotated_png = make_png_image(["LABORATORY REPORT", "Haemoglobin 13.4 g/dL"], rotate_deg=7.5)
    processed = preprocess_image_for_ocr(rotated_png)
    assert processed.ndim == 3
    assert processed.shape[2] == 3
    assert processed.size > 0

    stub = StubOCRProvider("LABORATORY REPORT\nHaemoglobin 13.4 g/dL")
    pages = extract_page_from_image(rotated_png, ocr_provider=stub)
    # Multi-pass OCR evaluates both enhanced_bgr and clahe_bgr variants.
    assert stub.calls == 2
    assert pages[0].page_number == 1
    assert pages[0].extraction_method == "stub_ocr"


def test_classification_all_three_types_and_low_confidence():
    assert classify_document(SAMPLE_LAB_REPORT_PAGE_1).document_type == "lab_report"
    assert classify_document(SAMPLE_PRESCRIPTION).document_type == "prescription"
    assert classify_document(SAMPLE_DISCHARGE_SUMMARY).document_type == "discharge_summary"

    unknown = classify_document("Random brief note without medical keywords.")
    assert unknown.document_type == "unknown"
    assert unknown.needs_review is True


def test_structured_extraction_and_missing_fields():
    extractor = DeterministicExtractor()

    lab = extractor.extract(
        "lab_report",
        [(1, SAMPLE_LAB_REPORT_PAGE_1), (2, SAMPLE_LAB_REPORT_PAGE_2)],
    )
    haemoglobin = [
        f for f in lab.facts if f.field_name == "lab_result" and f.test_name == "Haemoglobin"
    ]
    assert len(haemoglobin) == 1
    assert haemoglobin[0].extracted_value == "13.4 g/dL"
    assert haemoglobin[0].page_number == 1

    potassium = [
        f for f in lab.facts if f.field_name == "lab_result" and f.test_name == "Potassium"
    ]
    assert len(potassium) == 1
    assert potassium[0].page_number == 2

    # Missing dates stay None rather than being fabricated.
    undated_rx = extractor.extract(
        "prescription",
        [(1, "PRESCRIPTION\nMetformin 500 mg Take 1 tablet twice daily")],
    )
    date_facts = [f for f in undated_rx.facts if f.field_name == "prescribing_date"]
    assert len(date_facts) == 1
    assert date_facts[0].extracted_value is None


def test_paddleocr_provider_fails_cleanly_if_not_installed():
    provider = PaddleOCRProvider()
    result = provider.extract_text(np.zeros((20, 20), dtype=np.uint8))
    if not result.available:
        assert result.error is not None
        assert result.text == ""


def test_get_ocr_provider_switches_between_paddleocr_and_deepseek():
    assert isinstance(get_ocr_provider("paddleocr"), PaddleOCRProvider)
    assert isinstance(get_ocr_provider("deepseek"), DeepSeekOCRProvider)
    with pytest.raises(ValueError, match="Unsupported OCR engine"):
        get_ocr_provider("unknown-engine")


def test_remote_deepseek_ocr_provider(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"text": "Potassium 4.2 mmol/L"}

    monkeypatch.setattr(
        "app.services.document_processing.ocr.httpx.post",
        lambda *args, **kwargs: FakeResponse(),
    )
    provider = DeepSeekOCRProvider(api_url="https://demo.trycloudflare.com/")
    result = provider.extract_text(np.zeros((20, 20, 3), dtype=np.uint8))
    assert result.available is True
    assert result.text == "Potassium 4.2 mmol/L"

    def fail(*args, **kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr("app.services.document_processing.ocr.httpx.post", fail)
    failed = provider.extract_text(np.zeros((20, 20, 3), dtype=np.uint8))
    assert failed.available is False
    assert "Remote DeepSeek-OCR unavailable" in (failed.error or "")


def test_clean_deepseek_text_and_table_prescription_extraction():
    from app.services.document_processing.ocr import _clean_deepseek_text

    raw = (
        "<|ref|>text<|/ref|><|det|>[[0,0,10,10]]<|/det|>\nID: 268 - DEMO PATIENT (M)\n"
        "<|ref|>table<|/ref|><|det|>[[0,10,10,20]]<|/det|>\n"
        "<table><tr><td>Medicinal Name</td><td>Dosage</td><td>Duration</td></tr>"
        "<tr><td>1) TAB. DEMO MEDICINE 1</td><td>1 Morning<br/>(Before Food)</td><td>10 Days</td></tr></table>\n"
        "Follow Up: 12-05-2020\n"
    )
    cleaned = _clean_deepseek_text(raw)
    assert "<|ref|>" not in cleaned
    assert "1) TAB. DEMO MEDICINE 1 | 1 Morning (Before Food) | 10 Days" in cleaned

    extractor = DeterministicExtractor()
    out = extractor.extract("prescription", [(1, cleaned)])
    by_field = {(f.field_name, f.extracted_value) for f in out.facts}
    assert ("patient_identifier", "268 - DEMO PATIENT (M)") in by_field
    assert ("medication_name", "TAB. DEMO MEDICINE 1") in by_field
    assert ("dosage_directions", "1 Morning (Before Food) (10 Days)") in by_field
    assert ("follow_up", "12-05-2020") in by_field


def test_hybrid_ocr_deduplicates_near_identical_lines():
    from app.services.document_processing.ocr import HybridOCRProvider

    provider = HybridOCRProvider()
    provider._deepseek.extract_text = lambda img: OCRResult(
        text="Dr. S. Rao, MBBS\nReg. No. 00000\nSunrise Clinic, Main Road. Phone 00000 00000",
        engine="deepseek",
        available=True,
    )
    provider._paddle.extract_text = lambda img: OCRResult(
        text="Reg.No.00000\nSunrise Clinic Main Road.Phone ooooo ooooo\nTAB. PARACETAMOL 650 mg 1-1-1",
        engine="paddleocr",
        available=True,
    )
    res = provider.extract_text(np.zeros((20, 20, 3), dtype=np.uint8))
    assert res.text.count("00000") == 3  # Only DeepSeek's 3 occurrences; Reg.No.00000 was deduplicated.
    assert "Reg.No.00000" not in res.text
    assert "Sunrise Clinic Main Road" not in res.text
    assert "TAB. PARACETAMOL 650 mg 1-1-1" in res.text
