import html
import io
import logging
import re
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import httpx
import numpy as np
from PIL import Image

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OCRResult:
    text: str
    engine: str
    available: bool = True
    error: str | None = None


class OCRProvider(Protocol):
    name: str

    def extract_text(self, image: np.ndarray) -> OCRResult: ...


class PaddleOCRProvider:
    """Lazy wrapper around PaddleOCR so the engine stays replaceable and optional."""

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
            from paddleocr import PaddleOCR  # type: ignore[import-not-found]

            self._engine = PaddleOCR(use_angle_cls=True, lang=self.lang, show_log=False)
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
            raw = self._engine.ocr(image, cls=True)
            lines: list[str] = []
            for block in raw or []:
                for item in block or []:
                    if len(item) >= 2 and isinstance(item[1], (list, tuple)) and item[1]:
                        lines.append(str(item[1][0]))
            return OCRResult(text="\n".join(lines).strip(), engine=self.name, available=True)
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


@lru_cache(maxsize=4)
def _cached_provider(engine: str, lang: str, deepseek_model: str, deepseek_api_url: str) -> OCRProvider:
    if engine == "paddleocr":
        return PaddleOCRProvider(lang=lang)
    if engine == "deepseek":
        return DeepSeekOCRProvider(model_name=deepseek_model, api_url=deepseek_api_url)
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
