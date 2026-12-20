"""Replaceable handwriting OCR providers, region cropping, and CER/WER metrics.

Cloud providers are strictly opt-in and refuse to transmit data unless
ALLOW_CLOUD_OCR=true is explicitly configured in the backend environment.
"""

import base64
import logging
import os
import time
from dataclasses import dataclass

import cv2
import httpx
import numpy as np

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CropMetadata:
    page_number: int
    page_width: int
    page_height: int
    normalized_bbox: list[float]
    crop_pixels: tuple[int, int, int, int]  # (x1, y1, x2, y2)


@dataclass(frozen=True)
class HandwritingCandidate:
    provider: str
    text: str
    confidence: float
    available: bool
    error: str | None = None
    metadata: CropMetadata | None = None
    elapsed_ms: int = 0


def crop_region(
    page_bgr: np.ndarray,
    normalized_bbox: list[float],
    page_number: int = 1,
    pad_px: int = 6,
    upscale: float = 2.0,
) -> tuple[np.ndarray, CropMetadata]:
    """Crop a normalized [x1, y1, x2, y2] region without mutating the source page."""
    h, w = page_bgr.shape[:2]
    nx1, ny1, nx2, ny2 = [max(0.0, min(1.0, float(v))) for v in normalized_bbox]
    x1 = max(0, int(nx1 * w) - pad_px)
    y1 = max(0, int(ny1 * h) - pad_px)
    x2 = min(w, int(nx2 * w) + pad_px)
    y2 = min(h, int(ny2 * h) + pad_px)

    if x2 <= x1 or y2 <= y1:
        raise ValueError("Bounding box produces an empty crop region.")

    crop = page_bgr[y1:y2, x1:x2].copy()
    if upscale > 1.0 and max(crop.shape[:2]) < 1200:
        crop = cv2.resize(crop, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_CUBIC)

    meta = CropMetadata(
        page_number=page_number,
        page_width=w,
        page_height=h,
        normalized_bbox=[round(nx1, 4), round(ny1, 4), round(nx2, 4), round(ny2, 4)],
        crop_pixels=(x1, y1, x2, y2),
    )
    return crop, meta


def _cloud_ocr_allowed() -> bool:
    env_val = os.getenv("ALLOW_CLOUD_OCR")
    if env_val is not None:
        return env_val.strip().lower() == "true"
    return bool(get_settings().allow_cloud_ocr)


class TrOCRProvider:
    """Optional lazy adapter for Microsoft TrOCR handwritten line recognition."""

    name = "trocr_handwritten"

    def __init__(self, model_id: str = "microsoft/trocr-base-handwritten") -> None:
        self.model_id = model_id
        self._processor = None
        self._model = None
        self._load_error: str | None = None

    def _load(self) -> bool:
        if self._model is not None:
            return True
        if self._load_error is not None:
            return False
        try:
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel  # type: ignore[import-not-found]

            self._processor = TrOCRProcessor.from_pretrained(self.model_id)
            self._model = VisionEncoderDecoderModel.from_pretrained(self.model_id)
            return True
        except Exception as exc:
            self._load_error = f"TrOCR unavailable (optional dependency): {exc}"
            return False

    def extract_line(self, crop_bgr: np.ndarray, metadata: CropMetadata | None = None) -> HandwritingCandidate:
        if not self._load() or self._processor is None or self._model is None:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=False,
                error=self._load_error or "TrOCR is not installed.",
                metadata=metadata,
            )
        try:
            from PIL import Image

            pil_img = Image.fromarray(cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB))
            pixels = self._processor(pil_img, return_tensors="pt").pixel_values
            ids = self._model.generate(pixels, max_new_tokens=64)
            text = self._processor.batch_decode(ids, skip_special_tokens=True)[0].strip()
            return HandwritingCandidate(
                provider=self.name,
                text=text,
                confidence=0.0,  # TrOCR greedy decode does not output calibrated field confidence.
                available=True,
                metadata=metadata,
            )
        except Exception as exc:
            logger.exception("TrOCR inference failed")
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=True,
                error=str(exc),
                metadata=metadata,
            )


class GoogleVisionProvider:
    """Opt-in Google Cloud Vision DOCUMENT_TEXT_DETECTION adapter."""

    name = "google_cloud_vision"

    def __init__(self, api_key: str | None = None, timeout_s: float = 15.0) -> None:
        settings = get_settings()
        self.api_key = (
            api_key
            if api_key is not None
            else (os.getenv("GOOGLE_VISION_API_KEY") or settings.google_vision_api_key or "")
        )
        self.timeout_s = timeout_s

    def extract_line(self, crop_bgr: np.ndarray, metadata: CropMetadata | None = None) -> HandwritingCandidate:
        if not _cloud_ocr_allowed():
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=False,
                error="Cloud OCR disabled (set ALLOW_CLOUD_OCR=true to opt in).",
                metadata=metadata,
            )
        if not self.api_key:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=False,
                error="GOOGLE_VISION_API_KEY is not configured.",
                metadata=metadata,
            )
        ok, buf = cv2.imencode(".png", crop_bgr)
        if not ok:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=True,
                error="Could not encode crop image.",
                metadata=metadata,
            )
        payload = {
            "requests": [
                {
                    "image": {"content": base64.b64encode(buf.tobytes()).decode("ascii")},
                    "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
                }
            ]
        }
        t0 = time.perf_counter()
        try:
            res = httpx.post(
                "https://vision.googleapis.com/v1/images:annotate",
                params={"key": self.api_key},
                json=payload,
                timeout=self.timeout_s,
            )
            res.raise_for_status()
            data = res.json()
            text = (
                data.get("responses", [{}])[0]
                .get("fullTextAnnotation", {})
                .get("text", "")
                .strip()
            )
            return HandwritingCandidate(
                provider=self.name,
                text=text,
                confidence=0.0,
                available=True,
                metadata=metadata,
                elapsed_ms=int((time.perf_counter() - t0) * 1000),
            )
        except Exception as exc:
            if isinstance(exc, httpx.HTTPStatusError):
                reason = ""
                try:
                    err = exc.response.json().get("error", {})
                    reason = (err.get("message") or err.get("status") or "").strip()
                except Exception:
                    reason = ""
                detail = f"HTTP {exc.response.status_code}" + (f" ({reason[:120]})" if reason else "")
            else:
                detail = type(exc).__name__
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=True,
                error=f"Google Vision request failed: {detail}",
                metadata=metadata,
                elapsed_ms=int((time.perf_counter() - t0) * 1000),
            )


class AwsTextractProvider:
    """Opt-in AWS Textract detect_document_text adapter (lazy boto3 import)."""

    name = "aws_textract"

    def __init__(self, region_name: str | None = None) -> None:
        self.region_name = region_name or os.getenv("AWS_REGION", "")

    def extract_line(self, crop_bgr: np.ndarray, metadata: CropMetadata | None = None) -> HandwritingCandidate:
        if not _cloud_ocr_allowed():
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=False,
                error="Cloud OCR disabled (set ALLOW_CLOUD_OCR=true to opt in).",
                metadata=metadata,
            )
        if not self.region_name:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=False,
                error="AWS_REGION is not configured.",
                metadata=metadata,
            )
        try:
            import boto3  # type: ignore[import-not-found]
        except Exception as exc:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=False,
                error=f"boto3 unavailable: {exc}",
                metadata=metadata,
            )
        ok, buf = cv2.imencode(".png", crop_bgr)
        if not ok:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=True,
                error="Could not encode crop image.",
                metadata=metadata,
            )
        try:
            client = boto3.client("textract", region_name=self.region_name)
            resp = client.detect_document_text(Document={"Bytes": buf.tobytes()})
            lines = [b["Text"] for b in resp.get("Blocks", []) if b.get("BlockType") == "LINE"]
            return HandwritingCandidate(
                provider=self.name,
                text="\n".join(lines).strip(),
                confidence=0.0,
                available=True,
                metadata=metadata,
            )
        except Exception as exc:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=True,
                error=f"AWS Textract request failed: {type(exc).__name__}",
                metadata=metadata,
            )


class GeminiVisionProvider:
    """Opt-in Gemini Vision adapter for low-confidence handwritten line crops only.

    Uses standard httpx (no extra SDK dependency). Strictly gated by ALLOW_CLOUD_OCR=true
    and GEMINI_API_KEY in backend env vars; never exposed to the frontend.
    """

    name = "gemini_vision"
    _PROMPT = (
        "Transcribe ONLY the clearly visible text in this cropped medical document line. "
        "Do NOT invent unclear medicine names, do NOT guess unreadable dates, do NOT fill "
        "missing dosages from medical knowledge, and do NOT replace characters from context. "
        "If the crop is unreadable, respond with exactly: UNREADABLE. "
        "Return ONLY the transcribed text."
    )

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout_s: float = 20.0,
    ) -> None:
        settings = get_settings()
        self.api_key = (
            api_key
            if api_key is not None
            else (os.getenv("GEMINI_API_KEY") or settings.gemini_api_key or "")
        )
        self.model = model or os.getenv("GEMINI_VISION_MODEL") or settings.gemini_vision_model
        self.timeout_s = timeout_s

    def extract_line(self, crop_bgr: np.ndarray, metadata: CropMetadata | None = None) -> HandwritingCandidate:
        if not _cloud_ocr_allowed():
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=False,
                error="Cloud OCR disabled (set ALLOW_CLOUD_OCR=true to opt in).",
                metadata=metadata,
            )
        if not self.api_key:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=False,
                error="GEMINI_API_KEY is not configured.",
                metadata=metadata,
            )
        ok, buf = cv2.imencode(".png", crop_bgr)
        if not ok:
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=True,
                error="Could not encode crop image.",
                metadata=metadata,
            )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": self._PROMPT},
                        {
                            "inline_data": {
                                "mime_type": "image/png",
                                "data": base64.b64encode(buf.tobytes()).decode("ascii"),
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 96},
        }
        t0 = time.perf_counter()
        try:
            res = httpx.post(
                url,
                params={"key": self.api_key},
                json=payload,
                timeout=self.timeout_s,
            )
            res.raise_for_status()
            data = res.json()
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            return HandwritingCandidate(
                provider=self.name,
                text=text,
                confidence=0.0,  # VLM text output is not a calibrated probability score.
                available=True,
                metadata=metadata,
                elapsed_ms=int((time.perf_counter() - t0) * 1000),
            )
        except Exception as exc:
            if isinstance(exc, httpx.HTTPStatusError):
                reason = ""
                try:
                    err = exc.response.json().get("error", {})
                    reason = (err.get("message") or err.get("status") or "").strip()
                except Exception:
                    reason = ""
                detail = f"HTTP {exc.response.status_code}" + (f" ({reason[:120]})" if reason else "")
            else:
                detail = type(exc).__name__
            return HandwritingCandidate(
                provider=self.name,
                text="",
                confidence=0.0,
                available=True,
                error=f"Gemini Vision request failed: {detail}",
                metadata=metadata,
                elapsed_ms=int((time.perf_counter() - t0) * 1000),
            )


def select_low_confidence_lines(lines: list, threshold: float = 0.80, max_regions: int = 3) -> list:
    """Select printed/handwritten OCR lines below threshold that carry a valid bounding box."""
    flagged = [
        ln
        for ln in lines
        if getattr(ln, "bbox", None)
        and len(ln.bbox) == 4
        and getattr(ln, "confidence", 1.0) < threshold
        and len(getattr(ln, "text", "").strip()) >= 2
    ]
    # Prioritize lowest-confidence lines while bounding cloud/compute cost.
    flagged.sort(key=lambda ln: ln.confidence)
    return flagged[:max_regions]


def compare_candidates(candidates: list[HandwritingCandidate]) -> dict:
    """Compare independent engine outputs without majority voting or guessing."""
    readable = [
        c
        for c in candidates
        if c.available and not c.error and c.text.strip() and c.text.strip().upper() != "UNREADABLE"
    ]
    serialized = [
        {
            "provider": c.provider,
            "text": c.text,
            "confidence": c.confidence,
            "available": c.available,
            "error": c.error,
            "elapsed_ms": c.elapsed_ms,
        }
        for c in candidates
    ]
    distinct = { " ".join(c.text.lower().split()) for c in readable }
    if not readable:
        return {"status": "unreadable", "review_status": "needs_review", "candidates": serialized}
    if len(distinct) > 1:
        return {"status": "disagreement", "review_status": "needs_review", "candidates": serialized}
    # Even single/agreeing readings from low-confidence regions stay needs_review for human check.
    return {"status": "needs_confirmation", "review_status": "needs_review", "candidates": serialized}


def generate_candidates(
    crop_bgr: np.ndarray,
    metadata: CropMetadata,
    providers: list,
) -> list[HandwritingCandidate]:
    """Run independent handwriting providers and preserve every raw candidate without majority voting."""
    return [provider.extract_line(crop_bgr, metadata=metadata) for provider in providers]


def _levenshtein(a: list[str] | str, b: list[str] | str) -> int:
    if len(a) < len(b):
        return _levenshtein(b, a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = curr
    return prev[-1]


def character_error_rate(reference: str, hypothesis: str) -> float:
    ref = reference.strip()
    if not ref:
        return 0.0 if not hypothesis.strip() else 1.0
    return round(_levenshtein(ref, hypothesis.strip()) / len(ref), 4)


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref_words = reference.strip().split()
    hyp_words = hypothesis.strip().split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return round(_levenshtein(ref_words, hyp_words) / len(ref_words), 4)
