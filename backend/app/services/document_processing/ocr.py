import logging
from dataclasses import dataclass
from typing import Protocol

import numpy as np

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


class DisabledOCRProvider:
    name = "disabled"

    def extract_text(self, image: np.ndarray) -> OCRResult:
        return OCRResult(
            text="",
            engine=self.name,
            available=False,
            error="OCR is disabled by configuration.",
        )
