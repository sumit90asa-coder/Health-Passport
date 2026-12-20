# Health Passport — Handwriting OCR Failure Analysis & Provider Evaluation

Date: 2026-12-20

## 1. Failure Analysis: DD Form 1289 Handwritten Prescription
File traced: `WhatsApp Image 2026-12-20 at 12.41.37 PM _1_.jpeg` (`storage/ecabdf2e05ef43ed8eccfa2dfaacd0ba.jpg`).

| Stage | Observed Result | Assessment |
|---|---|---|
| Storage | Original unmodified JPEG stored privately under UUID key | Working |
| Preprocessing | Removed destructive `adaptiveThreshold`; upscaled BGR + deskew + low-contrast CLAHE | Improved printed headers dramatically (`FORN` → readable lines, `MFGR: Wyeth EXP DATE: 12/02`, `LOT NO: P39K106`) |
| Region detection & order | `_reconstruct_lines()` groups boxes into horizontal rows with normalized `[x1, y1, x2, y2]` bboxes | Working |
| **Handwriting recognition** | `Tr. Belladonna 15 ml` → `Tr Bsellidanno 15 me`; `Amphogel good 120 ml` → `Amphoge goed 120 me`; `23 Jan 99` → `399` | **Primary bottleneck**: local PaddleOCR `PP-OCRv3` is trained primarily for printed text, not cursive medical prescriptions |
| Date classification | `EXP DATE: 12/02` and `EDITION OF 1 JAN 80` properly excluded from `prescribing_date` | Working |
| Review & uncertainty | Missing/unreadable `prescribing_date` stays `NULL` with `needs_review`; never fabricated | Working |

## 2. Provider Comparison (Evaluated Before Installation)

| Provider | Type / Opt-in | License | Size / RAM | CPU Latency | BBoxes | Privacy | Status in Repo |
|---|---|---|---|---|---|---|---|
| **PaddleOCR 2.10.0 (`PP-OCRv3`)** | Local (default) | Apache-2.0 | ~150 MB / ~500 MB RAM | ~1–4s / page | Yes | Stays local | **Installed & active** |
| **Microsoft TrOCR (`trocr-base-handwritten`)** | Local (optional) | MIT | ~2.6 GB (PyTorch + weights) / ~2.5–3.5 GB RAM | ~10–30s / page (line crops only) | No (crop-only) | Stays local | Adapter implemented (`TrOCRProvider`), lazy import, not force-installed |
| **Google Cloud Vision** | Cloud (opt-in) | Commercial API | N/A | ~0.5–1.5s / image | Yes | **External transfer** — gated by `ALLOW_CLOUD_OCR=true` | Adapter implemented (`GoogleVisionProvider`), disabled by default |
| **AWS Textract** | Cloud (opt-in) | Commercial API | N/A | ~1–2s / image | Yes | **External transfer** — gated by `ALLOW_CLOUD_OCR=true` | Adapter implemented (`AwsTextractProvider`), disabled by default |

## 3. Architecture Decision
- **Keep PaddleOCR 2.10.0** as the zero-cost, offline-safe default for printed forms, tables, and layout/line detection.
- **Crop-based multi-engine abstraction** (`app/services/document_processing/handwriting.py`): crops the exact line region from the **unmodified** original file (with optional 2× upscale), preserves page number + dimensions + normalized bbox, and runs configured `HandwritingOCRProvider` adapters independently — keeping all raw candidates rather than majority-voting proof.
- **Original crop UI** (`GET /api/v1/documents/{id}/crop` + `FactsPanel.tsx`): renders the exact original cropped image next to uncertain facts so a human reviewer verifies the actual ink rather than trusting OCR confidence alone.
- **Privacy gate**: Cloud providers refuse to execute unless `ALLOW_CLOUD_OCR=true` **and** credentials are set in backend environment variables (never exposed to React).
