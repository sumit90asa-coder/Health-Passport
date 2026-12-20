# Health Passport — README

Evidence-driven digital health passport prototype for the **Visionexa 26 Hackathon**.
This repository currently implements **Phase 0 (Project Foundation)**, **Phase 1 (Intelligent Document Processing)**, and **Phase 2 (Personalised Medical Timeline)**.

> **Synthetic data only.** Do not upload real patient documents or connect external AI providers to real PHI. This system understands and organizes documents; it does **not** provide medical diagnoses or treatment recommendations.

## Implemented Features (Phase 0, 1 & 2)

- **Phase 2 — Personalised Medical Timeline**: conservative date parser (ISO, unambiguous DD-MM/MM-DD, ambiguous & partial dates flagged `needs_review`), `timeline_events` table (`0002_timeline_events`), chronological ordering by clinical event date (keeping `upload_date` separate), separate **"Date needs review"** section, checksum-based duplicate flagging, explicit human date-correction endpoint preserving original wording, filters (`date_from`, `date_to`, `event_type`, `document_type`, `review_status`), and clickable source-document page links (`/?doc=<id>&page=<num>`).

- Private upload of PDF, JPG/JPEG, and PNG medical documents with extension, magic-byte MIME, size, emptiness, and corruption checks.
- Private file storage outside frontend public directories with randomized storage keys and path-traversal protection.
- Page-preserving embedded PDF text extraction via PyMuPDF with per-page OCR fallback hook (`PaddleOCRProvider` behind replaceable `OCRProvider`).
- Image preprocessing via Pillow (EXIF orientation) and OpenCV (denoising, small-angle deskew, adaptive thresholding).
- Document classification (`prescription`, `lab_report`, `discharge_summary`, `unknown`) with confidence and review flagging.
- Structured extraction behind a replaceable `LLMExtractionProvider` with a deterministic fallback (`DeterministicExtractor`) that leaves missing fields `null`.
- Source verification service checking verbatim quote presence on the cited page, value/unit preservation, and exact lab-table row matching.
- Explicit processing statuses (`uploaded`, `validating`, `extracting`, `classifying`, `reviewing`, `completed`, `failed`).
- Responsive React workspace with upload progress, document list, source preview, page navigation, quote highlighting, and clickable evidence facts.

## Tech Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Zod, Lucide React
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Uvicorn
- **Database**: PostgreSQL (primary, via Docker Compose or local install)
- **Document Intelligence**: PyMuPDF, Pillow, OpenCV, optional PaddleOCR
- **Testing**: Pytest, HTTPX, Vitest, React Testing Library

## Prerequisites

- Python 3.12+
- Node.js 20+ and npm
- Docker & Docker Compose (recommended for PostgreSQL), or a running PostgreSQL 16+ instance

## Quick Start (Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- Health check: `http://localhost:8000/api/v1/health`

## Local Development (Without Docker)

### 1. Environment
```bash
cp .env.example .env
```
Ensure `DATABASE_URL` points to your running PostgreSQL database (or, for quick local smoke testing without PostgreSQL installed, `sqlite:///./health_passport_dev.db`).

### 2. Backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api` to `http://localhost:8000`.

## Running Tests

### Backend (Pytest)
```bash
cd backend
.venv\Scripts\pytest -v
```

### Frontend (Vitest + TypeScript check + production build)
```bash
cd frontend
npm test
npm run build
```

## Security Controls & Future Work

**Implemented now:**
- Private storage outside frontend public directories, safe filenames, randomized UUID keys, path traversal checks.
- Magic-byte MIME validation matching extension, file size limits, corrupted PDF/image rejection.
- Ownership scoping (`patient_id`) on every document endpoint; `storage_key` never exposed.
- Restricted CORS origins, environment-based config, safe error responses, no document text in logs.

**Remaining for later phases:**
- Replace dev-only identity (`app/core/auth.py` `X-Patient-Email` header) with real authenticated sessions/JWTs.
- Selective, time-limited clinician sharing grants (Phase 4).
- Human reviewer correction workflow preserving original extraction alongside edited value.
- Background job queue for heavy OCR/multi-page batches.
