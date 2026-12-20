# Health Passport — Intelligent Record Retrieval (RAG)

Standalone, contract-first RAG service for the **AI-Powered Digital Health Passport**.
Matches the schemas of `Health-Passport` (`DocumentDetailResponse`, `DocumentPage`, `ExtractedFact`) so teammates can integrate via HTTP or by mounting `api.router`.

## Quick Start (Local Python)

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1   # Windows PowerShell
pip install -r requirements.txt
cp .env.example .env          # Add GEMINI_API_KEY
uvicorn api.main:app --reload --port 8001
```

Health check: `http://localhost:8001/rag/health`
Swagger docs: `http://localhost:8001/docs`

## Quick Start (Docker)

```bash
cp .env.example .env
docker compose up --build
```

## Running Tests

```bash
pytest -v
```

## How Teammates Integrate This

### Option A: Standalone Microservice (Recommended)
1. Run this service on port `8001`.
2. Copy `client_sdk/python_client.py` (for backend ingestion after Phase 1 OCR) or `client_sdk/ts_client.ts` (for frontend/Node queries).
3. When Document Processing finishes a document, call `POST /rag/ingest`.
4. When a patient or shared clinician searches records, call `POST /rag/query` with `access_scope` (`is_owner: true` or `is_owner: false` + `allowed_document_ids`).
5. When a document is deleted in the main app, call `DELETE /rag/documents/{document_id}?patient_id=...`.

### Option B: Mount Directly in `Health-Passport` FastAPI App
```python
from api.router import router as rag_router
app.include_router(rag_router, prefix="/api/v1")
```

## API Contracts

- `POST /rag/ingest` — Indexes document pages & extracted facts (idempotent per `document_id`).
- `POST /rag/query` — Hybrid search (Vector + FTS5 BM25 + Extracted Facts) scoped strictly by `patient_id` and `access_scope`, returning grounded answers, `claims`, verified `citations[]` (with `document_id`, `page_number`, `quote`), `not_found`, and `uncertainty_or_conflicts`.
- `DELETE /rag/documents/{document_id}?patient_id=...` — Removes a document's chunks & facts.
- `GET /rag/health` — Liveness probe.
