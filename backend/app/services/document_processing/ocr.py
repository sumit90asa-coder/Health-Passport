import html
import io
import logging
import re
import tempfile
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import httpx
import numpy as np
from PIL import Image

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OCRLine:
    """Single reconstructed line with normalized [x1, y1, x2, y2] bbox in [0..1]."""

    text: str
    bbox: list[float] | None = None
    confidence: float = 0.0
    engine: str = "unknown"


@dataclass(frozen=True)
class OCRResult:
    text: str
    engine: str
    available: bool = True
    error: str | None = None
    lines: list[OCRLine] = field(default_factory=list)
    mean_confidence: float = 0.0
    variant: str = "default"


class OCRProvider(Protocol):
    name: str

    def extract_text(self, image: np.ndarray) -> OCRResult: ...


class HandwritingOCRProvider(Protocol):
    """Replaceable specialist hook for cropped handwritten lines (e.g. TrOCR).

    Evaluated in docs/ocr-audit.md: TrOCR adds ~2.6 GB PyTorch+weights and 10-30s CPU/page.
    """

    name: str

    def extract_line(self, line_crop: np.ndarray) -> OCRResult: ...


def _reconstruct_lines(
    raw_result: list,
    img_width: int,
    img_height: int,
    engine: str,
) -> tuple[str, list[OCRLine], float]:
    """Group PaddleOCR boxes into reading-order horizontal lines with normalized bboxes."""
    items: list[tuple[float, float, float, float, float, float, str, float]] = []
    w = max(float(img_width), 1.0)
    h = max(float(img_height), 1.0)

    for block in raw_result or []:
        for entry in block or []:
            if len(entry) < 2 or not isinstance(entry[1], (list, tuple)) or not entry[1]:
                continue
            box = entry[0]
            text = str(entry[1][0]).strip()
            score = float(entry[1][1]) if len(entry[1]) > 1 else 0.0
            if not text or not box or len(box) < 4:
                continue
            ys = [float(pt[1]) for pt in box]
            xs = [float(pt[0]) for pt in box]
            x1, x2 = min(xs), max(xs)
            y1, y2 = min(ys), max(ys)
            y_center = (y1 + y2) / 2.0
            height = max(y2 - y1, 1.0)
            items.append((y_center, x1, y1, x2, y2, height, text, score))

    if not items:
        return "", [], 0.0

    heights = sorted(it[5] for it in items)
    median_h = heights[len(heights) // 2]
    row_tol = max(median_h * 0.55, 6.0)

    items.sort(key=lambda it: it[0])
    rows: list[list[tuple[float, float, float, float, float, float, str, float]]] = []
    for it in items:
        if rows and abs(it[0] - rows[-1][0][0]) <= row_tol:
            rows[-1].append(it)
        else:
            rows.append([it])

    ocr_lines: list[OCRLine] = []
    for row in rows:
        row.sort(key=lambda it: it[1])
        line_text = " ".join(it[6] for it in row)
        rx1 = max(0.0, min(1.0, min(it[1] for it in row) / w))
        ry1 = max(0.0, min(1.0, min(it[2] for it in row) / h))
        rx2 = max(0.0, min(1.0, max(it[3] for it in row) / w))
        ry2 = max(0.0, min(1.0, max(it[4] for it in row) / h))
        avg_score = sum(it[7] for it in row) / len(row)
        ocr_lines.append(
            OCRLine(
                text=line_text,
                bbox=[round(rx1, 4), round(ry1, 4), round(rx2, 4), round(ry2, 4)],
                confidence=round(avg_score, 3),
                engine=engine,
            )
        )

    full_text = "\n".join(line.text for line in ocr_lines).strip()
    mean_conf = round(sum(line.confidence for line in ocr_lines) / len(ocr_lines), 3)
    return full_text, ocr_lines, mean_conf


def select_best_variant_result(candidates: list[OCRResult]) -> OCRResult:
    """Pick the strongest available OCR pass using text yield weighted by mean confidence."""
    usable = [c for c in candidates if c.available and not c.error and c.text.strip()]
    if not usable:
        return candidates[0]
    return max(usable, key=lambda c: len(c.text.strip()) * (0.5 + 0.5 * c.mean_confidence))


class PaddleOCRProvider:
    """Lazy wrapper around PaddleOCR preserving bounding boxes and per-line confidence."""

    name = "paddleocr"

    def __init__(self, lang: str = "en") -> None:
        self.lang = lang
        self._engine = None
        self._import_error: str | None = None

    def _load(self) -> bool:
        if self._engine is not None:
            return True
        if self._import_error is not None:
            return False
        try:
            # Import torch before paddleocr on Windows so torch's shm.dll loads cleanly.
            try:
                import torch  # noqa: F401
            except ImportError:
                pass
            from paddleocr import PaddleOCR  # type: ignore[import-not-found]

            self._engine = PaddleOCR(
                use_angle_cls=True,
                lang=self.lang,
                show_log=False,
                det_limit_side_len=1600,
                det_db_unclip_ratio=1.8,
            )
            return True
        except Exception as exc:
            self._import_error = f"PaddleOCR unavailable: {exc}"
            logger.warning("PaddleOCR could not be initialized; OCR pages will require review.")
            return False

    def extract_text(self, image: np.ndarray) -> OCRResult:
        if not self._load() or self._engine is None:
            return OCRResult(
                text="",
                engine=self.name,
                available=False,
                error=self._import_error or "PaddleOCR is not installed.",
            )
        try:
            h, w = image.shape[:2]
            raw = self._engine.ocr(image, cls=True)
            full_text, lines, mean_conf = _reconstruct_lines(raw, w, h, self.name)
            return OCRResult(
                text=full_text,
                engine=self.name,
                available=True,
                lines=lines,
                mean_confidence=mean_conf,
            )
        except Exception as exc:
            logger.exception("PaddleOCR extraction failed")
            return OCRResult(text="", engine=self.name, available=True, error=str(exc))


def _clean_deepseek_text(raw: str) -> str:
    """Strip DeepSeek-OCR grounding tags and convert HTML tables into readable lines."""
    text = re.sub(r"<\|ref\|>.*?<\|/ref\|>", "", raw, flags=re.DOTALL)
    text = re.sub(r"<\|det\|>.*?<\|/det\|>", "", text, flags=re.DOTALL)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"</t[dh]>\s*<t[dh][^>]*>", " | ", text, flags=re.IGNORECASE)
    text = re.sub(r"</tr>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</?(?:table|thead|tbody|tr|th|td)[^>]*>", "", text, flags=re.IGNORECASE)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    # Strip markdown bold/headings so extractors and date parsers see clean field labels/values.
    lines = [re.sub(r"^#{1,6}\s+", "", line).replace("**", "") for line in lines]
    # Strip markdown bold/headings so extractors and date parsers see clean field labels/values.
    lines = [re.sub(r"^#{1,6}\s+", "", line).replace("**", "") for line in lines]
    # Strip markdown bold/headings so extractors and date parsers see clean field labels/values.
    lines = [re.sub(r"^#{1,6}\s+", "", line).replace("**", "") for line in lines]
    # Collapse consecutive empty lines so the UI stays compact.
    cleaned: list[str] = []
    for line in lines:
        if line or (cleaned and cleaned[-1] != ""):
            cleaned.append(line)
    return "\n".join(cleaned).strip()


class DeepSeekOCRProvider:
    """Lazy GPU or remote HTTP wrapper around deepseek-ai/DeepSeek-OCR."""

    name = "deepseek"

    def __init__(self, model_name: str = "deepseek-ai/DeepSeek-OCR", api_url: str = "") -> None:
        self.model_name = model_name
        self.api_url = api_url.strip().rstrip("/")
        self._model = None
        self._tokenizer = None
        self._load_error: str | None = None

    def _load(self) -> bool:
        if self._model is not None and self._tokenizer is not None:
            return True
        if self._load_error is not None:
            return False
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer

            if not torch.cuda.is_available():
                self._load_error = "DeepSeek-OCR requires a CUDA GPU, but CUDA is not available."
                logger.warning(self._load_error)
                return False

            # Prefer flash_attention_2 if installed; otherwise use eager (DeepseekOCRForCausalLM does not support sdpa).
            attn_impl = "eager"
            try:
                import flash_attn  # noqa: F401  # type: ignore[import-not-found]

                attn_impl = "flash_attention_2"
            except ImportError:
                pass

            dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name, trust_remote_code=True)
            self._model = (
                AutoModel.from_pretrained(
                    self.model_name,
                    _attn_implementation=attn_impl,
                    trust_remote_code=True,
                    use_safetensors=True,
                )
                .eval()
                .cuda()
                .to(dtype)
            )
            return True
        except Exception as exc:
            self._load_error = f"DeepSeek-OCR unavailable: {exc}"
            logger.warning("DeepSeek-OCR could not be initialized: %s", exc)
            return False

    def _extract_remote(self, image: np.ndarray) -> OCRResult:
        try:
            buf = io.BytesIO()
            Image.fromarray(image).save(buf, format="PNG")
            res = httpx.post(
                f"{self.api_url}/ocr",
                files={"file": ("page.png", buf.getvalue(), "image/png")},
                timeout=120.0,
            )
            res.raise_for_status()
            text = _clean_deepseek_text(str(res.json().get("text", "")))
            return OCRResult(text=text, engine=self.name, available=True)
        except Exception as exc:
            logger.warning("Remote DeepSeek-OCR request failed: %s", exc)
            return OCRResult(
                text="",
                engine=self.name,
                available=False,
                error=f"Remote DeepSeek-OCR unavailable: {exc}",
            )

    def extract_text(self, image: np.ndarray) -> OCRResult:
        if self.api_url:
            return self._extract_remote(image)
        if not self._load() or self._model is None or self._tokenizer is None:
            return OCRResult(
                text="",
                engine=self.name,
                available=False,
                error=self._load_error or "DeepSeek-OCR could not be loaded.",
            )
        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                img_path = str(Path(tmp_dir) / "page.png")
                Image.fromarray(image).save(img_path)
                prompt = "<image>\n<|grounding|>Convert the document to markdown. "
                res = self._model.infer(
                    self._tokenizer,
                    prompt=prompt,
                    image_file=img_path,
                    output_path=tmp_dir,
                    base_size=1024,
                    image_size=640,
                    crop_mode=True,
                    save_results=True,
                    eval_mode=True,
                )
                text = res.strip() if isinstance(res, str) else ""
                if not text:
                    mmd = Path(tmp_dir) / "result.mmd"
                    if mmd.exists():
                        text = mmd.read_text(encoding="utf-8").strip()
                return OCRResult(text=_clean_deepseek_text(text), engine=self.name, available=True)
        except Exception as exc:
            logger.exception("DeepSeek-OCR extraction failed")
            return OCRResult(text="", engine=self.name, available=True, error=str(exc))


class DisabledOCRProvider:
    name = "disabled"

    def extract_text(self, image: np.ndarray) -> OCRResult:
        return OCRResult(
            text="",
            engine=self.name,
            available=False,
            error="OCR is disabled by configuration.",
        )


class HybridOCRProvider:
    """Combines DeepSeek-OCR (layout/tables) with PaddleOCR (literal lines/numbers)."""

    name = "hybrid"

    def __init__(self, lang: str = "en", model_name: str = "deepseek-ai/DeepSeek-OCR", api_url: str = "") -> None:
        self._paddle = PaddleOCRProvider(lang=lang)
        self._deepseek = DeepSeekOCRProvider(model_name=model_name, api_url=api_url)

    def extract_text(self, image: np.ndarray) -> OCRResult:
        ds_res = self._deepseek.extract_text(image)
        pd_res = self._paddle.extract_text(image)

        if not ds_res.available and not pd_res.available:
            return OCRResult(
                text="",
                engine=self.name,
                available=False,
                error=ds_res.error or pd_res.error or "Both OCR engines unavailable.",
            )

        base_text = ds_res.text if ds_res.available and ds_res.text.strip() else pd_res.text
        if ds_res.available and pd_res.available and ds_res.text.strip() and pd_res.text.strip():
            ds_lines = [re.sub(r"\s+", " ", ln).strip().lower() for ln in ds_res.text.splitlines() if ln.strip()]
            ds_alnum = re.sub(r"[^a-z0-9]+", "", ds_res.text.lower())

            def _is_duplicate(line: str) -> bool:
                norm = re.sub(r"\s+", " ", line).strip().lower()
                alnum = re.sub(r"[^a-z0-9]+", "", norm)
                if not alnum or (len(alnum) >= 4 and alnum in ds_alnum):
                    return True
                return any(SequenceMatcher(None, norm, d).ratio() >= 0.65 for d in ds_lines)

            extra = [
                line.strip()
                for line in pd_res.text.splitlines()
                if line.strip() and not _is_duplicate(line)
            ]
            if extra:
                base_text = f"{ds_res.text.rstrip()}\n\n" + "\n".join(extra)

        return OCRResult(
            text=base_text.strip(),
            engine=self.name,
            available=True,
            lines=pd_res.lines,
            mean_confidence=pd_res.mean_confidence,
        )


@lru_cache(maxsize=6)
def _cached_provider(engine: str, lang: str, deepseek_model: str, deepseek_api_url: str) -> OCRProvider:
    if engine == "paddleocr":
        return PaddleOCRProvider(lang=lang)
    if engine == "deepseek":
        return DeepSeekOCRProvider(model_name=deepseek_model, api_url=deepseek_api_url)
    if engine == "hybrid":
        return HybridOCRProvider(lang=lang, model_name=deepseek_model, api_url=deepseek_api_url)
    raise ValueError(f"Unsupported OCR engine: {engine}")


def get_ocr_provider(engine: str | None = None) -> OCRProvider:
    """Return the configured or requested OCR provider, keeping loaded models cached."""
    settings = get_settings()
    if not settings.ocr_enabled:
        return DisabledOCRProvider()
    selected = (engine or settings.ocr_engine).strip().lower()
    return _cached_provider(
        selected,
        settings.ocr_lang,
        settings.deepseek_ocr_model,
        settings.deepseek_ocr_api_url,
    )
