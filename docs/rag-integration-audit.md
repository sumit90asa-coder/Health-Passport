# Health Passport — RAG Integration Audit (Phase 5)

Date: 2026-12-20

## 1. Existing Projects Inspected
- **`health-passport-rag`** (found at `health-passport/health-passport-rag/`):
  - `rag_core/chunker.py` — clean page-preserving `_split_text(size=900, overlap=150)` preferring newline/word boundaries + metadata prefixing. **Reused directly.**
  - `rag_core/gemini.py` — minimal async `httpx` Gemini REST client for embeddings & structured JSON. **Adapted as optional cloud backend when opted in.**
  - `rag_core/pipeline.py` — `SYSTEM_PROMPT`, `RESPONSE_SCHEMA`, and `_verify_and_hydrate()` stripping hallucinated citation IDs. **Rules and citation verification reused.**
  - `rag_core/store.py` — standalone SQLite/vector store. **NOT copied verbatim** (would duplicate `health-passport`'s PostgreSQL 16 database and break single-source-of-truth authorization).
  - `rag_core/schemas.py` — `AccessScope` accepted `is_owner` and `allowed_document_ids` from the **request body** (security gap: client must never dictate authorization). **Fixed**: backend derives authorized document IDs exclusively from authenticated identity + active `document_grants`.
- **`health-passport`**:
  - PostgreSQL 16.16 (no `pgvector` extension installed), SQLAlchemy 2, Alembic (`0004_candidate_readings` head), FastAPI, React 18 + Vite + Tailwind CSS.
  - Existing `Document`, `DocumentPage`, `ExtractedFact` (with `bounding_box`), `TimelineEvent`, and `/?doc=<id>&page=<num>` preview deep linking.

## 2. Integration Architecture
- **Migration `0005_retrieval_grants`**: adds `document_chunks`, `document_grants`, `retrieval_conversations`, and `retrieval_messages` to PostgreSQL.
- **Original `health-passport-rag/` folder**: preserved untouched.
- **Zero-leakage pre-retrieval auth** (`app/services/retrieval/access.py`): every retrieval call, preview, crop, and conversation read computes `get_authorized_document_ids()` on the backend from:
  1. Owned documents (`Document.patient_id == own_patient.id`), **plus**
  2. Active `DocumentGrant` rows (`recipient_email == user_email`, `revoked_at IS NULL`, `expires_at > now`).
- **Offline grounded answering**: deterministic lexical + verified `ExtractedFact` ranking over **only** pre-filtered `document_chunks` so retrieval works with zero API keys, zero external PHI leakage, and zero hallucination. Exact insufficient-evidence response: `"Insufficient evidence in the records currently available to you."`

## 3. Remaining Security Note
- `app/core/auth.py` uses development-only `X-Patient-Email` identity. Replace with verified JWT/session tokens before production or multi-user deployment.
