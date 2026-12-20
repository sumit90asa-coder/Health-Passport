# Health Passport — OCR & Medical Document Extraction Repair Report

Date: 2026-12-20

## 1. Root Causes Identified
See [ocr-audit.md](ocr-audit.md) for the full trace of the uploaded DD 1289 and WhatsApp prescriptions:
1. Destructive `adaptiveThreshold` binarization shredded thin handwriting and small form labels.
2. Discarded PaddleOCR bounding boxes and per-line confidence destroyed row reading order and prevented region highlighting.
3. Date extraction only matched numeric formats, missing `27-Apr-2020`, `23 Jan 99`, and glued timestamps (`27-Apr-202004:37PM`), and lacked context filtering against `EXP DATE:`, `EDITION OF`, and `DOB:`.
4. `extracted_facts` had no `bounding_box`, `extraction_engine`, or manual correction history columns/API.

## 2. Models & Libraries Selected
- **PaddleOCR 2.10.0 (`PP-OCRv3`, Apache-2.0)**: primary local printed + layout engine with `det_limit_side_len=1600`, `det_db_unclip_ratio=1.8`, multi-pass variant selection (`enhanced_bgr` vs `clahe_bgr`), bounding boxes, and per-line confidence.
- **TrOCR (`trocr-base-handwritten`, MIT)**: evaluated, **not** force-installed due to ~2.6 GB PyTorch+weights download and 10–30s CPU latency per page. Kept as a clean replaceable `HandwritingOCRProvider` protocol hook.

## 3. Database Changes
- Migration `0003_bbox_corrections` (applied live on PostgreSQL 16.16): added `bounding_box`, `extraction_engine`, `corrected_value`, `corrected_by`, `corrected_at`, and `correction_history` to `extracted_facts`.

## 4. API & Frontend Changes
- `PATCH /api/v1/documents/{document_id}/facts/{fact_id}/review` — explicit manual correction preserving original `extracted_value`, `original_wording`, and immutable `correction_history` (owner-scoped, rejects blank values with `400` and cross-patient edits with `404`).
- `PreviewPane.tsx`: overlays the normalized `bounding_box` rectangle on the original image preview when a fact is selected.
- `FactsPanel.tsx`: displays review status, source page, engine, confidence, evidence snippet, inline **Correct value** form, original extraction comparison, and edit count/reviewer.

## 5. Verification Results
- **Backend pytest**: **54 passed, 0 failed** (after updating rotated-scan test for 2-pass variant OCR).
- **Frontend Vitest**: **5 passed, 0 failed** (5.57s).
- **Frontend build (`tsc -b && vite build`)**: passed (0 errors, 1648 modules, 9.44s).
- **PostgreSQL 16.16 migration**: `0003_bbox_corrections (head)` applied cleanly.

## 6. Remaining Limitations
- Messy cursive handwriting (`23 Jan 99` on DD 1289, `Date:` on noisy scans when OCR skips the label) still requires human review; the app surfaces `Needs review` + `Not found` instead of guessing.
- `app/core/auth.py` remains dev-only header auth; processing runs synchronously in-request.
- All changes are local and uncommitted per your Git instructions.
