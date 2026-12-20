"""Synthetic medical document generators for Phase 1 testing (no real patient data)."""

from io import BytesIO

import fitz  # PyMuPDF
from PIL import Image, ImageDraw


def make_pdf(pages: list[str]) -> bytes:
    doc = fitz.open()
    try:
        for text in pages:
            page = doc.new_page(width=595, height=842)
            page.insert_text((50, 70), text, fontsize=11)
        return doc.tobytes()
    finally:
        doc.close()


def make_blank_scanned_pdf(page_count: int = 1) -> bytes:
    """Create a PDF with image-like content and zero embedded text to trigger OCR fallback."""
    doc = fitz.open()
    try:
        for _ in range(page_count):
            page = doc.new_page(width=400, height=300)
            page.draw_rect(fitz.Rect(20, 20, 380, 280), color=(0, 0, 0), width=1)
        return doc.tobytes()
    finally:
        doc.close()


def make_png_image(text_lines: list[str], rotate_deg: float = 0.0) -> bytes:
    img = Image.new("RGB", (900, 400), color="white")
    draw = ImageDraw.Draw(img)
    y = 40
    for line in text_lines:
        draw.text((40, y), line, fill="black")
        y += 32
    if rotate_deg:
        img = img.rotate(rotate_deg, expand=True, fillcolor="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_jpeg_image() -> bytes:
    img = Image.new("RGB", (400, 200), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 30), "SYNTHETIC RX DEMO", fill="black")
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


SAMPLE_LAB_REPORT_PAGE_1 = """LABORATORY REPORT
Patient: Alex Rivera (Synthetic)
Specimen Date: 2026-11-10
Report Date: 2026-11-11
Test Name Result Reference Range
Haemoglobin 13.4 g/dL 12.0-16.0 g/dL
Glucose 98 mg/dL 70-99 mg/dL
"""

SAMPLE_LAB_REPORT_PAGE_2 = """LABORATORY REPORT (Continued)
Potassium 4.2 mmol/L 3.5-5.1 mmol/L
Creatinine 0.9 mg/dL 0.6-1.2 mg/dL
"""

SAMPLE_PRESCRIPTION = """PRESCRIPTION
Patient: Alex Rivera (Synthetic)
Prescribing Date: 2026-10-05
Rx:
Amoxicillin 500 mg Take 1 capsule three times daily for 7 days
Refills: 0
"""

SAMPLE_DISCHARGE_SUMMARY = """DISCHARGE SUMMARY
Patient: Alex Rivera (Synthetic)
Admission Date: 2026-09-01
Discharge Date: 2026-09-03
Event: Uncomplicated observation for mild dehydration.
Follow-up: Schedule clinic follow-up in 2 weeks for repeat blood work.
"""

SAMPLE_ADJACENT_COLUMNS_LAB = """LABORATORY REPORT
Test Name Result Reference Range
Haemoglobin 13.4 g/dL 12.0-16.0 g/dL
Glucose 98 mg/dL 70-99 mg/dL
"""
