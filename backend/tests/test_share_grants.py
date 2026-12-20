from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.share_grant import ShareGrant
from tests.fixtures_factory import SAMPLE_LAB_REPORT_PAGE_1, SAMPLE_LAB_REPORT_PAGE_2, make_pdf


def test_selective_time_limited_sharing_and_revocation(
    client: TestClient, db_session: Session
):
    patient_headers = {"X-Patient-Email": "alice@example.invalid"}
    clinician_headers = {"X-Patient-Email": "dr.rao@clinic.example"}
    stranger_headers = {"X-Patient-Email": "uninvited@clinic.example"}

    # Patient uploads two records: one to share, one to keep private.
    shared_upload = client.post(
        "/api/v1/documents/upload",
        headers=patient_headers,
        files={"file": ("shared_lab.pdf", make_pdf([SAMPLE_LAB_REPORT_PAGE_1]), "application/pdf")},
    )
    private_upload = client.post(
        "/api/v1/documents/upload",
        headers=patient_headers,
        files={"file": ("private_rx.pdf", make_pdf([SAMPLE_LAB_REPORT_PAGE_2]), "application/pdf")},
    )
    assert shared_upload.status_code == 201
    assert private_upload.status_code == 201
    shared_id = shared_upload.json()["id"]
    private_id = private_upload.json()["id"]

    # Create a selective 24h share grant for only shared_lab.pdf.
    grant_res = client.post(
        "/api/v1/shares",
        headers=patient_headers,
        json={
            "recipient_email": "dr.rao@clinic.example",
            "document_ids": [shared_id],
            "expires_in_hours": 24,
        },
    )
    assert grant_res.status_code == 201, grant_res.text
    grant = grant_res.json()
    token = grant["token"]
    assert grant["is_active"] is True
    assert grant["document_ids"] == [shared_id]

    # Authorized clinician sees only the shared record.
    shared_list = client.get("/api/v1/shares/shared-with-me", headers=clinician_headers)
    assert shared_list.status_code == 200
    assert len(shared_list.json()) == 1
    assert shared_list.json()[0]["document_ids"] == [shared_id]

    link_res = client.get(f"/api/v1/shares/link/{token}", headers=clinician_headers)
    assert link_res.status_code == 200
    assert [d["id"] for d in link_res.json()["documents"]] == [shared_id]

    preview_ok = client.get(
        f"/api/v1/shares/link/{token}/documents/{shared_id}/preview",
        headers=clinician_headers,
    )
    assert preview_ok.status_code == 200

    # Private document is blocked even via the active share token.
    preview_private = client.get(
        f"/api/v1/shares/link/{token}/documents/{private_id}/preview",
        headers=clinician_headers,
    )
    assert preview_private.status_code == 404

    # Uninvited clinician is blocked everywhere.
    assert client.get(f"/api/v1/shares/link/{token}", headers=stranger_headers).status_code == 403
    assert (
        client.get(
            f"/api/v1/shares/link/{token}/documents/{shared_id}/preview",
            headers=stranger_headers,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/shares/shared-with-me", headers=stranger_headers).json() == []

    # Revoke the grant mid-session and verify immediate lockout on previously opened URLs.
    revoke_res = client.post(f"/api/v1/shares/{grant['id']}/revoke", headers=patient_headers)
    assert revoke_res.status_code == 200
    assert revoke_res.json()["is_active"] is False

    assert client.get(f"/api/v1/shares/link/{token}", headers=clinician_headers).status_code == 403
    assert (
        client.get(
            f"/api/v1/shares/link/{token}/documents/{shared_id}/preview",
            headers=clinician_headers,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/shares/shared-with-me", headers=clinician_headers).json() == []

    # Expired grants are also blocked.
    expired_grant = client.post(
        "/api/v1/shares",
        headers=patient_headers,
        json={
            "recipient_email": "dr.rao@clinic.example",
            "document_ids": [shared_id],
            "expires_in_hours": 1,
        },
    ).json()
    row = db_session.query(ShareGrant).filter(ShareGrant.token == expired_grant["token"]).first()
    assert row is not None
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    assert (
        client.get(f"/api/v1/shares/link/{expired_grant['token']}", headers=clinician_headers).status_code
        == 403
    )


def test_anyone_with_link_sharing_and_revocation(client: TestClient):
    patient_headers = {"X-Patient-Email": "alice@example.invalid"}
    anyone_else_headers = {"X-Patient-Email": "random.viewer@clinic.example"}

    shared_upload = client.post(
        "/api/v1/documents/upload",
        headers=patient_headers,
        files={"file": ("shared_lab.pdf", make_pdf([SAMPLE_LAB_REPORT_PAGE_1]), "application/pdf")},
    )
    private_upload = client.post(
        "/api/v1/documents/upload",
        headers=patient_headers,
        files={"file": ("private_rx.pdf", make_pdf([SAMPLE_LAB_REPORT_PAGE_2]), "application/pdf")},
    )
    assert shared_upload.status_code == 201
    assert private_upload.status_code == 201
    shared_id = shared_upload.json()["id"]
    private_id = private_upload.json()["id"]

    # Restricted mode still requires a recipient email.
    invalid_restricted = client.post(
        "/api/v1/shares",
        headers=patient_headers,
        json={"access_mode": "restricted", "document_ids": [shared_id], "expires_in_hours": 24},
    )
    assert invalid_restricted.status_code == 422

    # Anyone with the link succeeds without recipient_email.
    grant_res = client.post(
        "/api/v1/shares",
        headers=patient_headers,
        json={"access_mode": "anyone", "document_ids": [shared_id], "expires_in_hours": 24},
    )
    assert grant_res.status_code == 201, grant_res.text
    grant = grant_res.json()
    token = grant["token"]
    assert grant["access_mode"] == "anyone"
    assert grant["recipient_email"] is None

    # Uninvited viewer can open the link and preview only the selected doc.
    link_res = client.get(f"/api/v1/shares/link/{token}", headers=anyone_else_headers)
    assert link_res.status_code == 200
    assert link_res.json()["access_mode"] == "anyone"
    assert link_res.json()["recipient_email"] is None
    assert [d["id"] for d in link_res.json()["documents"]] == [shared_id]

    assert (
        client.get(
            f"/api/v1/shares/link/{token}/documents/{shared_id}/preview",
            headers=anyone_else_headers,
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/shares/link/{token}/documents/{private_id}/preview",
            headers=anyone_else_headers,
        ).status_code
        == 404
    )

    # Anyone links do not spam other users' "Shared with me" inbox.
    assert client.get("/api/v1/shares/shared-with-me", headers=anyone_else_headers).json() == []

    # Revocation immediately blocks access.
    assert client.post(f"/api/v1/shares/{grant['id']}/revoke", headers=patient_headers).status_code == 200
    assert client.get(f"/api/v1/shares/link/{token}", headers=anyone_else_headers).status_code == 403
    assert (
        client.get(
            f"/api/v1/shares/link/{token}/documents/{shared_id}/preview",
            headers=anyone_else_headers,
        ).status_code
        == 403
    )
