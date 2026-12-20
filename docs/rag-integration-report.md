# Health Passport — RAG Integration Report (Phase 5)

Date: 2026-12-20

## 1. Reused from `health-passport-rag`
- `rag_core/chunker.py` (`_split_text`): imported directly by `backend/app/services/retrieval/indexer.py` for page-preserving 900-char / 150-overlap chunking (with fallback if standalone folder is absent).
- Citation-verification & insufficient-evidence principles from `rag_core/pipeline.py` (never fabricate citations; sparse-page structured facts fallback chunk).
- Original `health-passport-rag/` folder was preserved untouched.

## 2. Why `rag_core/store.py` & `AccessScope` Were Not Copied
- `health-passport-rag`'s standalone SQLite store would duplicate `health-passport`'s PostgreSQL 16 database.
- `rag_core/schemas.py`'s `AccessScope` accepted `is_owner` and `allowed_document_ids` from the request body — replaced with backend-only `get_authorized_document_ids()` derived from authenticated identity + active `document_grants`.

## 3. New Files & Migration
- Migration: `backend/alembic/versions/0005_retrieval_and_grants.py` (`document_chunks`, `document_grants`, `retrieval_conversations`, `retrieval_messages`). Applied live on PostgreSQL 16.16 (`0005_retrieval_grants (head)`).
- Backend: `app/models/retrieval.py`, `app/schemas/retrieval.py`, `app/services/retrieval/{access,indexer,engine}.py`, `app/api/v1/retrieval.py`.
- Frontend: `src/lib/retrievalApi.ts`, `src/pages/AskPage.tsx` (plus `Ask` nav tab in `AppLayout.tsx` and `/ask` route in `App.tsx`).
- Tests: `backend/tests/test_retrieval_privacy.py`.

## 4. API Endpoints
- `POST /api/v1/retrieval/ask`
- `GET /api/v1/retrieval/conversations`
- `GET /api/v1/retrieval/conversations/{conversation_id}`
- `DELETE /api/v1/retrieval/conversations/{conversation_id}`
- `POST /api/v1/retrieval/documents/{document_id}/index`
- `GET /api/v1/retrieval/documents/{document_id}/index-status`
- `POST /api/v1/retrieval/grants`
- `POST /api/v1/retrieval/grants/{grant_id}/revoke`
