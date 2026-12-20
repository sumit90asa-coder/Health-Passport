import hashlib
import re
import uuid
from pathlib import Path

from app.core.config import get_settings

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}


def sanitize_original_filename(filename: str | None) -> str:
    if not filename:
        return "document"
    # Strip any directory components supplied by the client.
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", base).strip(" ._")
    return (cleaned[:200] or "document")


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class PrivateStorage:
    """Stores original medical files outside frontend public directories."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or get_settings().storage_path).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes, extension: str) -> str:
        ext = extension.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError(f"Unsupported extension: {ext}")
        storage_key = f"{uuid.uuid4().hex}{ext}"
        target = self._resolve_safe(storage_key)
        target.write_bytes(data)
        return storage_key

    def resolve_path(self, storage_key: str) -> Path:
        return self._resolve_safe(storage_key)

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe(storage_key)
        if target.exists() and target.is_file():
            target.unlink()

    def _resolve_safe(self, storage_key: str) -> Path:
        # Reject any path traversal or nested paths.
        if "/" in storage_key or "\\" in storage_key or ".." in storage_key:
            raise ValueError("Invalid storage key")
        resolved = (self.base_dir / storage_key).resolve()
        if self.base_dir not in resolved.parents:
            raise ValueError("Storage path escapes base directory")
        return resolved
