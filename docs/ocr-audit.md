# Health Passport — OCR & Medical Document Extraction Audit

Date: 2026-12-20

## 1. End-to-End Trace of Failing Uploaded Prescriptions

### Sample A: `WhatsApp Image 2026-12-20 at 12.41.37 PM _1_.jpeg` (DD Form 1289)
- **Storage**: Saved unmodified under private UUID key `storage/ecabdf2e05ef43ed8eccfa2dfaacd0ba.jpg` (good — original preserved).
- **Stage 1 (`image_preprocess.py`)**: Prior version ran `cv2.adaptiveThreshold` binarization, destroying thin cursive ink and small form text (`FORM` → `FORN`, `MEDICAL FACILITY` → `MEDCAL FACTY`, `DATE` → `UATE`). Removed binarization and added upscaling + BGR deskew + low-contrast CLAHE.
- **Stage 2 (`ocr.py`)**: Prior version discarded PaddleOCR bounding boxes and confidence scores, emitting one fragmented box per line. Added `_reconstruct_lines()` to group horizontal rows, but still discarded bounding boxes (`bbox`) and per-line confidence so downstream verification/UI could not highlight exact regions.
- **Stage 3 (`extractor.py`)**:
  - `_DATE_RE` only supported numeric dates (`YYYY-MM-DD`, `DD/MM/YYYY`), missing month-name dates like `23 Jan 99`, `1 NOV 71`, and `27-Apr-2020`.
  - No distinction existed between **clinical prescription date** vs printed form/metadata dates (`EDITION OF 1 JAN 80`, `EXP DATE: 12/02`, `DOB`).
- **Stage 4 (`verifier.py` / `extracted_facts`)**:
  - No `bounding_box` or `extraction_engine` stored on `extracted_facts`.
  - No `corrected_value` / `corrected_by` / `corrected_at` / `correction_history` columns or API endpoint for manual fact correction.
- **Stage 5 (Frontend `FactsPanel.tsx` / `PreviewPane.tsx`)**:
  - Could highlight supporting quotes inside the extracted text `<pre>`, but could **not** highlight a bounding box on the original image or edit/correct a fact with preserved history.

### Sample B: `WhatsApp Image 2026-12-20 at 12.41.37 PM.jpeg` (Printed + Noisy Scan)
- PaddleOCR cleanly extracted `Date:27-Apr-202004:37PM`, `Medicine Name Dosage Duration`, `1)TAB.DEMO MEDICINE1 1 Morning,1 Night 10Days`, and `FollowUp:12-05-2020`.
- Root cause of missing date: `_DATE_RE` failed on `27-Apr-2020` (month abbreviation + glued timestamp `202004:37PM`).

## 2. Files Responsible
- `backend/app/services/document_processing/image_preprocess.py`
- `backend/app/services/document_processing/ocr.py`
- `backend/app/services/document_processing/pdf_extractor.py`
- `backend/app/services/document_processing/extractor.py`
- `backend/app/services/document_processing/verifier.py`
- `backend/app/models/extracted_fact.py`
- `backend/app/schemas/document.py`
- `backend/app/api/v1/documents.py`
- `frontend/src/features/documents/FactsPanel.tsx`
- `frontend/src/features/documents/PreviewPane.tsx`

## 3. Handwriting Engine Evaluation (TrOCR vs PaddleOCR)
| Engine | License | Approx. Size / RAM | CPU Latency | Fit for Local Prototype |
|---|---|---|---|---|
| **PaddleOCR 2.10.0 (`PP-OCRv3`, installed)** | Apache-2.0 | ~150 MB models / ~500 MB RAM | ~1–4s / page | Strong for printed forms, tables, mixed docs; moderate on neat handwriting; weak on messy cursive. |
| **Microsoft TrOCR (`trocr-base-handwritten`)** | MIT | ~1.3 GB PyTorch + ~1.3 GB weights / ~2.5–3.5 GB RAM | ~10–30s / page (line-crop only) | Good single-line handwriting specialist, **not** a full-page detector. Heavyweight for CPU-only Windows without GPU. |

**Decision**: Keep **PaddleOCR 2.10.0** as the primary local printed+layout engine, add **multi-pass variant comparison** (`enhanced_bgr` vs `original_bgr` vs `clahe_bgr`) preserving bounding boxes & per-line confidence, and define a clean replaceable `HandwritingOCRProvider` interface hook (optional lazy TrOCR adapter, not force-installed here due to ~2.6 GB download + RAM overhead on CPU-only environments). Cursive handwriting regions with low OCR confidence are explicitly flagged `needs_review` with bounding boxes instead of guessed.

## 4. Features That Must Remain Unchanged
- Private UUID file storage (`storage/`) outside frontend public directories.
- Upload magic-byte validation, size limits, corrupted/encrypted PDF rejection.
- Ownership isolation (`patient_id`) on every document and timeline endpoint.
- Phase 2 chronological timeline (`timeline_events`), date-review workflow, and duplicate detection.
- Existing REST routes under `/api/v1/documents` and `/api/v1/timeline`.
