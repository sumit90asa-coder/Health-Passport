# Phase 1 Audit Report — Health Passport

Date: 2026-12-20

Scope: Audited the existing `health-passport/` backend, frontend, database schema, storage, processing pipeline, and tests before starting Phase 2.

## Classification Summary

| Area | Status | Findings |
|---|---|---|
| Upload validation (`validator.py`) | Working | Validates empty file, max size (15 MB), extension allowlist, magic-byte MIME detection, extension/MIME mismatch, encrypted/corrupted PDFs, and unreadable images. Uses `fitz` import (deprecation warning; harmless for now). |
| Private storage (`storage.py`) | Working | Saves files under UUID keys outside frontend public directories. Path traversal (`..`, `/`, `\`) is rejected by `_resolve_safe`. `storage_key` is never returned by API schemas. |
| PDF extraction & OCR fallback (`pdf_extractor.py`, `ocr.py`) | Working | Embedded PDF text extracted per page via PyMuPDF first; sparse pages fall back to Pillow/OpenCV preprocessing + PaddleOCR 2.10.0. Live OCR verified on clean PNG and cursive clinic prescription image. |
| Image preprocessing (`image_preprocess.py`) | Working | EXIF transpose, grayscale denoising, small-angle deskew, adaptive thresholding. |
| Document classification (`classifier.py`) | Working (fixed previously) | Uncommitted fix in repo expanded signals for `Tab.`, `500mg` (no space), `after meals`, `SOS`/`S0s`, and `Dx:`. Verified against real noisy prescription image (`Unclassified 25%` → `prescription 100%`). |
| Structured extraction (`extractor.py`) | Partially working | Deterministic fallback handles standard + noisy numbered prescriptions, lab results, and discharge summaries. No live external LLM provider is wired yet (intentional until credentials exist). |
| Evidence verification (`verifier.py`) | **Broken → Fixed** | **Bug found**: OCR values without a space before the unit (e.g. `Haemoglobin 13.4g/dL`) caused a false `value_mismatch` against normalized `13.4 g/dL`. Fixed via whitespace-compact fallback comparison (`_compact`). |
| Duplicate upload detection (`documents.py`) | **Missing** | Composite index `ix_documents_patient_checksum` exists in `documents` table, but upload endpoint did not detect or surface duplicate uploads. Addressed in Phase 2 (`duplicate_of_document_id` / duplicate flag on timeline). |
| Human review correction & audit trail | **Missing** | `ExtractedFact` stores `original_wording` and `review_status`, with no explicit correction API/UI yet. Phase 2 implements explicit human date review preserving original date, corrected date, status, and timestamp. |
| Authentication (`core/auth.py`) | **Security issue (dev-only)** | Accepts `X-Patient-Email` header without password/JWT verification. Explicitly documented as development-only; **must** be replaced before multi-user/production deployment or Phase 4 sharing grants. |
| Concurrent patient creation (`core/auth.py`) | Working (fixed previously) | Uncommitted `IntegrityError` rollback + re-query fix resolved concurrent `UniqueViolation` on PostgreSQL 16. |
| Frontend preview & evidence jump | Working | Displays original PDF/image preview, page navigation, extracted text with `<mark>` highlighting, and clickable facts jumping to source page. Verified via Vitest and Playwright E2E on PostgreSQL 16. |

## Minor / Non-Blocking Observations
- `fitz` emits a PyMuPDF deprecation warning suggesting `import pymupdf`.
- `upload_document` reads file bytes into memory before checking `max_upload_bytes`.
- Processing runs synchronously in the upload request (`shortcut:` comment present).
