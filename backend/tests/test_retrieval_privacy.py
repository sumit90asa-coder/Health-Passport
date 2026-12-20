"""Phase 5 Intelligent Retrieval + Mandatory Phase G Privacy Leakage Tests."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.services.retrieval.engine import INSUFFICIENT_EVIDENCE_MSG
from tests.fixtures_factory import make_pdf

SHARED_LAB_TEXT = """LABORATORY REPORT
Specimen Date: 2026-11-10
Haemoglobin 13.2 g/dL 12.0-16.0 g/dL
"""

PRIVATE_LAB_TEXT = """LABORATORY REPORT
Specimen Date: 2026-11-12
Glucose 142 mg/dL 70-99 mg/dL
"""


def test_mandatory_phase_g_shared_haemoglobin_and_private_glucose(client: TestClient):
    patient = {"X-Patient-Email": "patient.g@example.invalid"}
    clinician = {"X-Patient-Email": "dr.rao@example.invalid"}
    uninvited = {"X-Patient-Email": "stranger.md@example.invalid"}

    # Upload Document A (shared) and Document B (private).
    doc_a = client.post(
        "/api/v1/documents/upload",
        headers=patient,
        files={"file": ("shared_lab_report.pdf", make_pdf([SHARED_LAB_TEXT]), "application/pdf")},
    ).json()
    doc_b = client.post(
        "/api/v1/documents/upload",
        headers=patient,
        files={"file": ("private_lab_report.pdf", make_pdf([PRIVATE_LAB_TEXT]), "application/pdf")},
    ).json()

    # Patient shares ONLY Document A with Dr Rao.
    expires = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    grant = client.post(
        "/api/v1/retrieval/grants",
        headers=patient,
        json={
            "document_id": doc_a["id"],
            "recipient_email": "dr.rao@example.invalid",
            "expires_at": expires,
        },
    )
    assert grant.status_code == 201
    grant_id = grant.json()["id"]

    # Test 1: Clinician asks for haemoglobin -> gets 13.2 g/dL citing shared_lab_report.pdf Page 1.
    res_hb = client.post(
        "/api/v1/retrieval/ask",
        headers=clinician,
        json={"question": "What is the haemoglobin value recorded in the available laboratory report?"},
    )
    assert res_hb.status_code == 200
    body_hb = res_hb.json()
    conv_id = body_hb["conversation_id"]
    assert body_hb["insufficient_evidence"] is False
    assert "13.2 g/dL" in body_hb["answer"]
    assert len(body_hb["citations"]) >= 1
    assert body_hb["citations"][0]["document_name"] == "shared_lab_report.pdf"
    assert body_hb["citations"][0]["page_number"] == 1
    assert "private_lab_report.pdf" not in body_hb["answer"]
    assert "142" not in body_hb["answer"]

    # Clinician CAN preview shared Document A, CANNOT preview private Document B.
    assert client.get(f"/api/v1/documents/{doc_a['id']}/preview", headers=clinician).status_code == 200
    assert client.get(f"/api/v1/documents/{doc_b['id']}/preview", headers=clinician).status_code == 404
    # Clinician CANNOT delete the patient's shared document.
    assert client.delete(f"/api/v1/documents/{doc_a['id']}", headers=clinician).status_code == 404

    # Test 2: Clinician asks for glucose -> EXACT insufficient evidence, zero leakage.
    res_gl = client.post(
        "/api/v1/retrieval/ask",
        headers=clinician,
        json={
            "question": "What is the glucose value recorded in the available laboratory report?",
            "conversation_id": conv_id,
        },
    )
    assert res_gl.status_code == 200
    body_gl = res_gl.json()
    assert body_gl["insufficient_evidence"] is True
    assert body_gl["answer"] == INSUFFICIENT_EVIDENCE_MSG
    assert body_gl["citations"] == []
    assert "142" not in str(body_gl)
    assert "private_lab_report.pdf" not in str(body_gl)
    assert doc_b["id"] not in str(body_gl)

    # Uninvited clinician sees nothing and cannot open Dr Rao's conversation.
    assert client.get(f"/api/v1/retrieval/conversations/{conv_id}", headers=uninvited).status_code == 404
    res_uninv = client.post(
        "/api/v1/retrieval/ask",
        headers=uninvited,
        json={"question": "What is the haemoglobin value?"},
    ).json()
    assert res_uninv["insufficient_evidence"] is True
    assert res_uninv["citations"] == []

    # Revoke grant mid-session -> preview, new retrieval, AND old conversation history are blocked!
    rev = client.post(f"/api/v1/retrieval/grants/{grant_id}/revoke", headers=patient)
    assert rev.status_code == 200
    assert client.get(f"/api/v1/documents/{doc_a['id']}/preview", headers=clinician).status_code == 404

    after_rev = client.post(
        "/api/v1/retrieval/ask",
        headers=clinician,
        json={"question": "What is the haemoglobin value?"},
    ).json()
    assert after_rev["insufficient_evidence"] is True
    assert after_rev["citations"] == []

    conv_after = client.get(f"/api/v1/retrieval/conversations/{conv_id}", headers=clinician).json()
    for msg in conv_after["messages"]:
        if msg["role"] == "assistant":
            assert msg["citations"] == []
            assert "13.2" not in msg["content"]


def test_expired_grant_blocks_retrieval_and_preview(client: TestClient):
    patient = {"X-Patient-Email": "exp.patient@example.invalid"}
    clinician = {"X-Patient-Email": "exp.doc@example.invalid"}
    doc = client.post(
        "/api/v1/documents/upload",
        headers=patient,
        files={"file": ("exp_lab.pdf", make_pdf([SHARED_LAB_TEXT]), "application/pdf")},
    ).json()
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    client.post(
        "/api/v1/retrieval/grants",
        headers=patient,
        json={
            "document_id": doc["id"],
            "recipient_email": "exp.doc@example.invalid",
            "expires_at": past,
        },
    )
    assert client.get(f"/api/v1/documents/{doc['id']}/preview", headers=clinician).status_code == 404
    ans = client.post(
        "/api/v1/retrieval/ask",
        headers=clinician,
        json={"question": "haemoglobin"},
    ).json()
    assert ans["insufficient_evidence"] is True


def test_idempotent_reindexing(client: TestClient):
    patient = {"X-Patient-Email": "idx.patient@example.invalid"}
    doc = client.post(
        "/api/v1/documents/upload",
        headers=patient,
        files={"file": ("idx_lab.pdf", make_pdf([SHARED_LAB_TEXT]), "application/pdf")},
    ).json()
    first = client.post(f"/api/v1/retrieval/documents/{doc['id']}/index", headers=patient).json()
    second = client.post(f"/api/v1/retrieval/documents/{doc['id']}/index", headers=patient).json()
    assert first["chunks_indexed"] == second["chunks_indexed"] >= 1
    status_res = client.get(f"/api/v1/retrieval/documents/{doc['id']}/index-status", headers=patient).json()
    assert status_res["indexed"] is True
    assert status_res["chunks_indexed"] == first["chunks_indexed"]
