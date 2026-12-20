# Phase 2 Test Report — Personalised Medical Timeline

Date: 2026-12-20

## Summary
- **Alembic migration**: `0001_initial_schema -> 0002_timeline_events (head)` passed on live **PostgreSQL 16.16** (`PostgresqlImpl`).
- **Backfill verified on live PostgreSQL 16.16**:
  - `Gemini_Generated_Image.png` → `[('prescription', '2026-12-20', 'verified')]`
  - `sample_discharge_summary.pdf` → `[('undated_document', 'None', 'needs_review')]`
- **Backend pytest (`pytest -v`)**: **48 passed, 0 failed, 0 skipped** (28.73s — 43 Phase 1 + 5 Phase 2 timeline test suites).
- **Frontend Vitest (`npm test`)**: **5 passed, 0 failed** (10.18s — 4 Phase 1 + 1 Phase 2 `TimelinePage`).
- **Frontend TypeScript & production build (`tsc -b && vite build`)**: fixed `tsconfig.json` to exclude `tests/e2e` (Playwright Node types).

## Phase 2 Test Coverage (`backend/tests/test_timeline.py`)
1. `test_date_parser_iso_unambiguous_ambiguous_partial_and_missing`: ISO (`2026-11-10`), unambiguous DD-MM-YYYY (`20-12-2026`), unambiguous MM/DD/YYYY (`12/20/2026`), ambiguous (`04/05/2026` → `None`, `needs_review`), partial (`2026-11` → `None`, `needs_review`), missing (`None` → `needs_review`).
2. `test_mandatory_out_of_order_upload_scenario`: uploads Prescription (`2026-11-20`), Discharge summary (`2026-09-01`, `2026-09-03`), Lab report uploaded LAST (`2026-07-10` specimen, `2026-07-11` report), and undated prescription. Asserts chronological order `["2026-11-20", "2026-09-03", "2026-09-01", "2026-07-11", "2026-07-10"]`, distinct `upload_date`, exact `source_page_number`, and undated document under `needs_review_events`.
3. `test_duplicate_upload_flagged_without_merging`: uploading identical PDF bytes flags the second upload with `is_duplicate_candidate = True`, `duplicate_of_document_id = first.id`, and `date_review_status = "needs_review"` without deleting or merging.
4. `test_human_date_review_preserves_original_and_updates_timeline`: ambiguous `04/05/2026` corrected via `PATCH /api/v1/timeline/{event_id}/review` preserves `original_date_text = "04/05/2026"` and `clinical_event_date = None`, sets `corrected_date = "2026-05-04"`, `effective_date = "2026-05-04"`, and `date_review_status = "corrected"`.
5. `test_timeline_filtering_and_ownership_isolation`: cross-patient `404`/empty isolation, `document_type` + `date_from`/`date_to` filters, and `422` on invalid UUID.

## Known Limitations
- Duplicate detection currently matches exact SHA-256 `checksum` within the same patient (near-duplicate/re-scanned PDF content similarity is future work).
- `dev-only` identity in `app/core/auth.py` must be replaced before Phase 4 sharing grants.
- `PATCH /api/v1/timeline/{event_id}/review` stores one `corrected_date` per event (multi-revision audit log table deferred).
