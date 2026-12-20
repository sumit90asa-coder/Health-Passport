# Health Passport — Architecture (Phase 0 & Phase 1)

## Design Principle

Every extracted medical fact must remain traceable back to its original source:

`ExtractedFact → supporting_quote → DocumentPage (page_number) → Document → Patient`

The system never invents missing fields, never diagnoses, and never recommends treatment changes.

## Components

1. **Frontend (`frontend/`)** — React 18, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Zod, Lucide React.
   - Upload dropzone with client-side Zod validation and real upload progress via XHR.
   - Document list displaying real backend processing statuses (`uploaded`, `validating`, `extracting`, `classifying`, `reviewing`, `completed`, `failed`).
   - Split workspace showing original document preview (PDF iframe or image), page navigation, extracted page text with quote highlighting, and structured facts list.
   - Clicking any extracted fact jumps to its cited source page and highlights the supporting quote.

2. **Backend (`backend/`)** — Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic.
   - Versioned REST API under `/api/v1`.
   - Ownership isolation enforced on every document endpoint via `patient_id`.
   - Isolated development-only identity dependency (`app/core/auth.py`) clearly marked for replacement with real authentication.

3. **Private Storage (`storage/`)**
   - Files are saved outside frontend public directories under random UUID storage keys.
   - Original filenames are sanitized; storage keys are never returned in API responses.
   - Path traversal protection verifies every resolved path stays inside `STORAGE_DIR`.

4. **Document Processing Pipeline (`backend/app/services/document_processing/`)**
   - `validator.py`: checks empty files, size limits, extension, magic-byte MIME type, extension/MIME mismatch, encrypted/corrupted PDFs, and unreadable images.
   - `image_preprocess.py`: Pillow EXIF orientation fix + OpenCV grayscale denoising, small-angle deskew, and adaptive thresholding.
   - `ocr.py`: replaceable `OCRProvider` protocol with a lazy `PaddleOCRProvider`. When PaddleOCR is not installed or fails, pages are explicitly marked `ocr_unavailable` / `ocr_failed` and flagged for human review.
   - `pdf_extractor.py`: extracts embedded text per page via PyMuPDF first; falls back to OCR only on pages below `OCR_MIN_TEXT_CHARS`.
   - `classifier.py`: scores prescription, lab report, and discharge summary signals; marks low-confidence or ambiguous results for review.
   - `extractor.py`: replaceable `LLMExtractionProvider` protocol with a deterministic regex/line fallback (`DeterministicExtractor`). Missing fields remain `null` and are flagged `needs_review`.
   - `verifier.py`: verifies every fact's supporting quote exists verbatim on the cited page, value matches the quote, unit is preserved, and lab results belong to the exact test row (preventing adjacent-row mix-ups).
   - `pipeline.py`: orchestrates transitions, persistence, error capture, and reprocessing recovery.

## Technology Decisions

- **No Redis / Kubernetes / vector DB in Phase 0–1**: avoids speculative infrastructure before sharing, timeline, and retrieval phases.
- **PostgreSQL primary, SQLAlchemy `Uuid(as_uuid=True)`**: native `UUID` columns on PostgreSQL with portable local test execution on SQLite when Postgres is unavailable.
- **Lazy optional PaddleOCR**: keeps installs reliable while preserving a clean adapter boundary for OCR benchmarking.
