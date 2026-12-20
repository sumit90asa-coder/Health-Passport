# Health Passport — Retrieval Security & Privacy Test Report

Date: 2026-12-20

## Summary
- **Backend pytest (`pytest -q`)**: **72 passed, 0 failed, 0 skipped** (42.29s).
- **Frontend Vitest (`npm test`)**: **5 passed, 0 failed** (10.15s).
- **Frontend build (`tsc -b && vite build`)**: passed (**0 errors**, 1650 modules, 8.38s).
- **PostgreSQL 16.16 migration**: `0005_retrieval_grants (head)` applied cleanly; all 9 existing documents indexed into `document_chunks`.
- **Privacy leakage rate (on defined test suite)**: **0 / 3** mandatory scenarios leaked. (Note: finite test coverage does not prove zero leakage for every possible future input.)

## Mandatory Phase G Scenario (`test_mandatory_phase_g_shared_haemoglobin_and_private_glucose`)
- Patient uploaded `shared_lab_report.pdf` (Haemoglobin `13.2 g/dL`, page 1) and `private_lab_report.pdf` (Glucose `142 mg/dL`, page 1).
- Patient shared **only** `shared_lab_report.pdf` with `dr.rao@example.invalid` (2-hour grant).
- **Test 1 (haemoglobin)**: Dr Rao received `13.2 g/dL` citing `shared_lab_report.pdf, Page 1`; preview returned `200`; delete returned `404`; zero mention of `private_lab_report.pdf` or `142`.
- **Test 2 (glucose)**: Dr Rao received exact string `"Insufficient evidence in the records currently available to you."` with `citations=[]`; `142`, `private_lab_report.pdf`, and private document ID absent from entire response payload.
- **Uninvited clinician**: received `404` on Dr Rao's conversation ID and `insufficient_evidence=True` on `/ask`.
- **Mid-session revocation**: after `POST /grants/{id}/revoke`, preview returned `404`, new `/ask` returned `insufficient_evidence=True`, and old conversation history scrubbed revoked citations and content.
- **Expired grant**: `test_expired_grant_blocks_retrieval_and_preview` returned `404` on preview and `insufficient_evidence=True` on `/ask`.
- **Idempotent reindexing**: `test_idempotent_reindexing` confirmed identical chunk count on repeated calls.

## Known Limitations
- Retrieval uses deterministic offline lexical + US/UK term expansion (`hemoglobin`/`haemoglobin`) rather than dense vector embeddings (`pgvector` is not installed in local PostgreSQL 16.16).
- `app/core/auth.py` remains dev-only header identity (`X-Patient-Email`) — must be replaced with verified JWT/session auth before production.
