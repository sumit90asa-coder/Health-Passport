from dataclasses import dataclass

import fitz  # PyMuPDF

from app.services.document_processing.image_preprocess import preprocess_image_for_ocr
from app.services.document_processing.ocr import OCRProvider


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str
    extraction_method: str  # embedded_pdf | paddleocr | ocr_unavailable | ocr_failed
    needs_review: bool = False
    warning: str | None = None


def extract_pages_from_pdf(
    pdf_bytes: bytes,
    ocr_provider: OCRProvider,
    min_embedded_chars: int = 40,
) -> list[ExtractedPage]:
    """Extract embedded text per page first; fall back to OCR only on sparse/scanned pages."""
    pages: list[ExtractedPage] = []
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        for idx in range(doc.page_count):
            page = doc[idx]
            page_num = idx + 1
            embedded = (page.get_text("text") or "").strip()
            if len(embedded) >= min_embedded_chars:
                pages.append(
                    ExtractedPage(
                        page_number=page_num,
                        text=embedded,
                        extraction_method="embedded_pdf",
                    )
                )
                continue

            # Render sparse page to PNG and run OCR fallback.
            pixmap = page.get_pixmap(dpi=200)
            processed = preprocess_image_for_ocr(pixmap.tobytes("png"))
            result = ocr_provider.extract_text(processed)
            if not result.available:
                pages.append(
                    ExtractedPage(
                        page_number=page_num,
                        text=embedded,
                        extraction_method="ocr_unavailable",
                        needs_review=True,
                        warning=result.error or "OCR engine unavailable for scanned page.",
                    )
                )
            elif result.error:
                pages.append(
                    ExtractedPage(
                        page_number=page_num,
                        text=embedded,
                        extraction_method="ocr_failed",
                        needs_review=True,
                        warning=result.error,
                    )
                )
            else:
                text = result.text or embedded
                pages.append(
                    ExtractedPage(
                        page_number=page_num,
                        text=text,
                        extraction_method=result.engine,
                        needs_review=len(text) < min_embedded_chars,
                        warning=None if len(text) >= min_embedded_chars else "Low OCR text yield.",
                    )
                )
    finally:
        doc.close()
    return pages


def extract_page_from_image(
    image_bytes: bytes,
    ocr_provider: OCRProvider,
    min_chars: int = 10,
) -> list[ExtractedPage]:
    processed = preprocess_image_for_ocr(image_bytes)
    result = ocr_provider.extract_text(processed)
    if not result.available:
        return [
            ExtractedPage(
                page_number=1,
                text="",
                extraction_method="ocr_unavailable",
                needs_review=True,
                warning=result.error or "OCR engine unavailable for image.",
            )
        ]
    if result.error:
        return [
            ExtractedPage(
                page_number=1,
                text="",
                extraction_method="ocr_failed",
                needs_review=True,
                warning=result.error,
            )
        ]
    return [
        ExtractedPage(
            page_number=1,
            text=result.text,
            extraction_method=result.engine,
            needs_review=len(result.text.strip()) < min_chars,
            warning=None if len(result.text.strip()) >= min_chars else "Low OCR text yield.",
        )
    ]
