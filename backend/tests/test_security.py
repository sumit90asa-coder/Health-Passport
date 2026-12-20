"""Phase 1 security regression tests."""

import pytest
from fastapi.testclient import TestClient

from app.services.storage import PrivateStorage, sanitize_original_filename


def test_path_traversal_blocked(temp_storage: PrivateStorage):
    for bad_key in ("../secret.pdf", "..\\secret.pdf", "sub/file.pdf", "sub\\file.pdf"):
        with pytest.raises(ValueError):
            temp_storage.resolve_path(bad_key)


def test_filename_sanitization_strips_traversal():
    assert sanitize_original_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_original_filename('evil"\r\n.pdf') == "evil_.pdf"


def test_renamed_executable_rejected(client: TestClient):
    fake_exe = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 64
    res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("malware.pdf", fake_exe, "application/pdf")},
    )
    assert res.status_code == 415


def test_invalid_uuid_returns_422_not_500(client: TestClient):
    res = client.get("/api/v1/documents/not-a-uuid")
    assert res.status_code == 422
