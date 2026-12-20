# Phase 1 Test Report — Health Passport

Date: 2026-12-20

## Summary
- **Backend pytest (`pytest -v`)**: **43 passed, 0 failed, 0 skipped** (15.64s)
- **Warnings**: 103 (third-party deprecation warnings from `paddle`, `protobuf`, `astor`, and `starlette.testclient`)
- **Phase 1 Gate**: **PASSED**

## Test Categories Executed
1. **Upload validation (`test_upload_validation.py`, 6 tests)**: valid PDF, valid PNG/JPG, empty file rejection, oversized file rejection (413), unsupported extension & MIME mismatch (415), corrupted PDF (422).
2. **Processing pipeline (`test_processing_pipeline.py`, 6 tests)**: embedded PDF skips OCR, scanned PDF triggers OCR fallback, rotated scan preprocessing + OCR, classification of all 3 document types + low-confidence unknown, structured extraction + missing date stays `null`, `PaddleOCRProvider` initialization.
3. **Uncertain / noisy documents (`test_uncertain_documents.py`, 7 tests)**: noisy clinic prescription OCR (`Tab.`, `500mg`, `S0s` preserved verbatim & flagged `needs_review`), undated prescription, ambiguous mixed document, sparse blurry OCR, lab no-space unit (`13.4g/dL`), discharge summary hedged wording (`"possible pneumonia"`), conflicting duplicate doses.
4. **Evidence verification (`test_evidence_verification.py`, 4 tests)**: verified quote & lab row, wrong-row lab result rejection (`row_mismatch`), missing quote (`quote_not_found`), missing value (`missing_value`).
5. **12-document synthetic benchmark (`test_phase1_benchmark.py`, 12 tests)**:
   - 4 prescriptions (`rx_1_standard`, `rx_2_noisy_ocr`, `rx_3_undated`, `rx_4_conflicting_dose`)
   - 4 lab reports (`lab_1_multipage`, `lab_2_adjacent_cols`, `lab_3_ocr_nospace`, `lab_4_missing_date`)
   - 4 discharge summaries (`dc_1_standard`, `dc_2_multipage`, `dc_3_uncertain_missing`, `dc_4_ambiguous_date`)
   - **Measured on this synthetic 12-document set**: Classification **12/12**, expected extracted fields **12/12**, evidence verification on all non-null facts **100% verified** (including `13.4g/dL` after the `_compact` verifier fix). Note: this is a small deterministic synthetic suite, not a statistical benchmark on unseen clinical documents.
6. **Security (`test_security.py`, 4 tests)** + **API integration (`test_api_integration.py`, 4 tests)**:
   - Path traversal (`../`, `..\\`, nested paths) blocked with `ValueError`.
   - Filename sanitization strips directory traversal and header-injection characters.
   - Renamed executable (`MZ...` as `malware.pdf`) rejected with `415`.
   - Invalid UUID returns `422` (not `500`).
   - Cross-patient ownership isolation returns `404` on list/detail/facts/pages/preview/delete.
   - `storage_key` never exposed in API responses.
   - Failed processing recovery verified via simulated extractor exception and reprocessing.

## Bug Fixed During Phase 1 Audit
- **`verifier.py`**: OCR spacing variance (`"13.4g/dL"` in quote vs normalized `"13.4 g/dL"` extracted value) previously triggered a false `value_mismatch`. Fixed by adding whitespace-compact fallback comparison (`_compact`).

## Known Limitations
- `app/core/auth.py` remains dev-only header authentication (must be replaced before multi-user production or Phase 4 sharing).
- Extraction uses deterministic fallback until an external LLM provider credential is configured.
- Processing runs synchronously inside the upload request.
