import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.document import Document
from app.services.document_processing.pipeline import process_document
from app.services.storage import PrivateStorage
from tests.fixtures_factory import (
    SAMPLE_LAB_REPORT_PAGE_1,
    SAMPLE_LAB_REPORT_PAGE_2,
    make_pdf,
)


def test_health_endpoint(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"


def test_full_lab_report_upload_and_evidence_flow(
    client: TestClient, temp_storage: PrivateStorage
):
    pdf_bytes = make_pdf([SAMPLE_LAB_REPORT_PAGE_1, SAMPLE_LAB_REPORT_PAGE_2])
    upload = client.post(
        "/api/v1/documents/upload",
        files={"file": ("synthetic_lab.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    doc = upload.json()

    # Private storage key must never be leaked in API responses.
    assert "storage_key" not in doc
    assert doc["document_type"] == "lab_report"
    assert doc["page_count"] == 2
    assert doc["processing_status"] in ("completed", "reviewing")

    doc_id = doc["id"]
    pages_res = client.get(f"/api/v1/documents/{doc_id}/pages")
    assert pages_res.status_code == 200
    pages = pages_res.json()
    assert len(pages) == 2
    assert pages[0]["page_number"] == 1
    assert pages[1]["page_number"] == 2

    facts_res = client.get(f"/api/v1/documents/{doc_id}/facts")
    assert facts_res.status_code == 200
    facts = facts_res.json()
    haemoglobin = [
        f for f in facts if f["field_name"] == "lab_result" and f["extracted_value"] == "13.4 g/dL"
    ]
    assert len(haemoglobin) == 1
    assert haemoglobin[0]["page_number"] == 1
    assert "13.4 g/dL" in haemoglobin[0]["supporting_quote"]
    assert haemoglobin[0]["verification_status"] == "verified"

    preview_res = client.get(f"/api/v1/documents/{doc_id}/preview")
    assert preview_res.status_code == 200
    assert preview_res.headers["content-type"] == "application/pdf"
    assert preview_res.content.startswith(b"%PDF-")

    # Stored privately inside temp_storage, not in any frontend directory.
    stored_files = list(temp_storage.base_dir.iterdir())
    assert len(stored_files) == 1


def test_ownership_isolation_blocks_other_patient(client: TestClient):
    pdf_bytes = make_pdf([SAMPLE_LAB_REPORT_PAGE_1])
    upload = client.post(
        "/api/v1/documents/upload",
        headers={"X-Patient-Email": "alice@example.invalid"},
        files={"file": ("alice_lab.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 201
    doc_id = upload.json()["id"]

    # Bob must not see or access Alice's document, facts, pages, or preview.
    bob_headers = {"X-Patient-Email": "bob@example.invalid"}
    assert client.get("/api/v1/documents", headers=bob_headers).json() == []
    assert client.get(f"/api/v1/documents/{doc_id}", headers=bob_headers).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_id}/facts", headers=bob_headers).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_id}/pages", headers=bob_headers).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_id}/preview", headers=bob_headers).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=bob_headers).status_code == 404


def test_failed_processing_recovery(
    client: TestClient, db_session: Session, temp_storage: PrivateStorage
):
    pdf_bytes = make_pdf([SAMPLE_LAB_REPORT_PAGE_1])
    upload = client.post(
        "/api/v1/documents/upload",
        files={"file": ("retry_lab.pdf", pdf_bytes, "application/pdf")},
    )
    doc_id = uuid.UUID(upload.json()["id"])
    doc = db_session.query(Document).filter(Document.id == doc_id).first()
    assert doc is not None

    with patch(
        "app.services.document_processing.pipeline.extract_pages_from_pdf",
        side_effect=RuntimeError("simulated extractor failure"),
    ):
        failed = process_document(db_session, doc.id, temp_storage)
    assert failed.processing_status == "failed"
    assert failed.processing_error is not None

    # Reprocessing recovers cleanly to a working state.
    recovered = process_document(db_session, doc.id, temp_storage)
    assert recovered.processing_status in ("completed", "reviewing")
