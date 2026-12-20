# Health Passport — Database Schema (Phase 0 & Phase 1)

Initial migration: `backend/alembic/versions/0001_initial_schema.py`

## Tables

### `patients`
| Column | Type | Constraints |
|---|---|---|
| `id` | `UUID` | Primary key |
| `name` | `VARCHAR(200)` | Not null |
| `email` | `VARCHAR(320)` | Not null, unique, indexed |
| `created_at` | `TIMESTAMPTZ` | Not null |

### `documents`
| Column | Type | Constraints |
|---|---|---|
| `id` | `UUID` | Primary key |
| `patient_id` | `UUID` | FK → `patients.id` (`ON DELETE CASCADE`), indexed |
| `original_filename` | `VARCHAR(255)` | Not null (sanitized) |
| `storage_key` | `VARCHAR(255)` | Not null, unique (never exposed in API) |
| `mime_type` | `VARCHAR(100)` | Not null (magic-byte detected) |
| `document_type` | `VARCHAR(50)` | Not null (`prescription`, `lab_report`, `discharge_summary`, `unknown`) |
| `classification_confidence` | `FLOAT` | Nullable |
| `upload_date` | `TIMESTAMPTZ` | Not null |
| `processing_status` | `VARCHAR(32)` | Not null, indexed (`uploaded`, `validating`, `extracting`, `classifying`, `reviewing`, `completed`, `failed`) |
| `processing_error` | `TEXT` | Nullable |
| `page_count` | `INTEGER` | Not null |
| `checksum` | `VARCHAR(64)` | Not null (SHA-256) |
| `created_at` | `TIMESTAMPTZ` | Not null |

Composite indexes: `(patient_id, created_at)`, `(patient_id, checksum)`.

### `document_pages`
| Column | Type | Constraints |
|---|---|---|
| `id` | `UUID` | Primary key |
| `document_id` | `UUID` | FK → `documents.id` (`ON DELETE CASCADE`), indexed |
| `page_number` | `INTEGER` | Not null |
| `extracted_text` | `TEXT` | Not null |
| `extraction_method` | `VARCHAR(32)` | Not null (`embedded_pdf`, `paddleocr`, `ocr_unavailable`, `ocr_failed`, etc.) |
| `processing_status` | `VARCHAR(32)` | Not null |

Unique constraint: `(document_id, page_number)`.

### `extracted_facts`
| Column | Type | Constraints |
|---|---|---|
| `id` | `UUID` | Primary key |
| `document_id` | `UUID` | FK → `documents.id` (`ON DELETE CASCADE`), indexed |
| `patient_id` | `UUID` | FK → `patients.id` (`ON DELETE CASCADE`), indexed |
| `page_id` | `UUID` | FK → `document_pages.id` (`ON DELETE CASCADE`), indexed |
| `field_name` | `VARCHAR(80)` | Not null |
| `extracted_value` | `TEXT` | Nullable (unknown fields stay `NULL`) |
| `original_wording` | `TEXT` | Not null |
| `supporting_quote` | `TEXT` | Not null |
| `confidence` | `FLOAT` | Not null |
| `verification_status` | `VARCHAR(32)` | Not null (`verified`, `quote_not_found`, `value_mismatch`, `unit_mismatch`, `row_mismatch`, `missing_value`) |
| `review_status` | `VARCHAR(32)` | Not null (`verified`, `needs_review`) |
| `created_at` | `TIMESTAMPTZ` | Not null |

Composite index: `(document_id, field_name)`.

## Deferred Tables

Sharing grants, clinicians, timeline views, explanations, and retrieval audit logs are intentionally deferred to their respective implementation phases.
