from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image, UnidentifiedImageError

ALLOWED_MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


class DocumentValidationError(Exception):
    def __init__(self, message: str, code: str = "invalid_document", status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedDocument:
    detected_mime: str
    canonical_ext: str
    page_count: int


def detect_mime_from_bytes(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return None


def validate_upload(
    filename: str | None,
    data: bytes,
    max_bytes: int,
) -> ValidatedDocument:
    if not data:
        raise DocumentValidationError("Uploaded file is empty.", code="empty_file")

    if len(data) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise DocumentValidationError(
            f"File exceeds the {limit_mb} MB upload limit.",
            code="file_too_large",
            status_code=413,
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_MIME_BY_EXT:
        raise DocumentValidationError(
            "Unsupported file extension. Upload PDF, JPG, JPEG, or PNG files.",
            code="unsupported_extension",
            status_code=415,
        )

    detected_mime = detect_mime_from_bytes(data)
    if detected_mime is None:
        raise DocumentValidationError(
            "File content does not match a supported PDF, JPEG, or PNG format.",
            code="unsupported_content",
            status_code=415,
        )

    expected_mime = ALLOWED_MIME_BY_EXT[ext]
    if detected_mime != expected_mime:
        raise DocumentValidationError(
            f"File extension ({ext}) does not match actual file type ({detected_mime}).",
            code="mime_mismatch",
            status_code=415,
        )

    if detected_mime == "application/pdf":
        page_count = _validate_pdf(data)
        return ValidatedDocument(detected_mime=detected_mime, canonical_ext=".pdf", page_count=page_count)

    _validate_image(data)
    canonical_ext = ".png" if detected_mime == "image/png" else ".jpg"
    return ValidatedDocument(detected_mime=detected_mime, canonical_ext=canonical_ext, page_count=1)


def _validate_pdf(data: bytes) -> int:
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise DocumentValidationError(
            "The uploaded PDF could not be opened or is corrupted.",
            code="corrupted_pdf",
            status_code=422,
        ) from exc

    try:
        if doc.is_encrypted:
            raise DocumentValidationError(
                "Password-protected PDFs are not supported.",
                code="encrypted_pdf",
                status_code=422,
            )
        page_count = doc.page_count
        if page_count <= 0:
            raise DocumentValidationError(
                "The uploaded PDF contains no pages.",
                code="empty_pdf",
                status_code=422,
            )
        # Touch first page to catch truncated/broken PDF streams early.
        _ = doc[0].rect
        return page_count
    except DocumentValidationError:
        raise
    except Exception as exc:
        raise DocumentValidationError(
            "The uploaded PDF appears corrupted or unreadable.",
            code="corrupted_pdf",
            status_code=422,
        ) from exc
    finally:
        doc.close()


def _validate_image(data: bytes) -> None:
    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise DocumentValidationError(
            "The uploaded image could not be decoded or is corrupted.",
            code="corrupted_image",
            status_code=422,
        ) from exc
