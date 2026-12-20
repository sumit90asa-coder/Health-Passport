from app.services.document_processing.validator import (
    DocumentValidationError,
    validate_upload,
)
from tests.fixtures_factory import (
    SAMPLE_LAB_REPORT_PAGE_1,
    make_jpeg_image,
    make_pdf,
    make_png_image,
)
import pytest


def test_valid_pdf_accepted():
    data = make_pdf([SAMPLE_LAB_REPORT_PAGE_1])
    validated = validate_upload("lab_report.pdf", data, max_bytes=5 * 1024 * 1024)
    assert validated.detected_mime == "application/pdf"
    assert validated.canonical_ext == ".pdf"
    assert validated.page_count == 1


def test_valid_images_accepted():
    png = make_png_image(["SYNTHETIC SCAN"])
    assert validate_upload("scan.png", png, 5 * 1024 * 1024).detected_mime == "image/png"

    jpg = make_jpeg_image()
    assert validate_upload("photo.jpg", jpg, 5 * 1024 * 1024).detected_mime == "image/jpeg"


def test_empty_file_rejected():
    with pytest.raises(DocumentValidationError) as exc:
        validate_upload("empty.pdf", b"", 1024)
    assert exc.value.code == "empty_file"


def test_oversized_file_rejected():
    data = make_pdf(["Synthetic"])
    with pytest.raises(DocumentValidationError) as exc:
        validate_upload("big.pdf", data, max_bytes=10)
    assert exc.value.code == "file_too_large"
    assert exc.value.status_code == 413


def test_unsupported_extension_and_mime_mismatch_rejected():
    with pytest.raises(DocumentValidationError) as exc:
        validate_upload("notes.txt", b"hello world", 1024)
    assert exc.value.code == "unsupported_extension"

    # PNG bytes disguised with .pdf extension must be rejected.
    png = make_png_image(["fake pdf"])
    with pytest.raises(DocumentValidationError) as exc2:
        validate_upload("disguised.pdf", png, 5 * 1024 * 1024)
    assert exc2.value.code == "mime_mismatch"


def test_corrupted_pdf_rejected():
    with pytest.raises(DocumentValidationError) as exc:
        validate_upload("broken.pdf", b"%PDF-1.4\nnot really a valid pdf", 1024 * 1024)
    assert exc.value.code == "corrupted_pdf"
    assert exc.value.status_code == 422
