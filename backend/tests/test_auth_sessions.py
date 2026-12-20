from fastapi.testclient import TestClient

from tests.fixtures_factory import SAMPLE_LAB_REPORT_PAGE_1, SAMPLE_PRESCRIPTION, make_pdf


def test_register_login_patient_id_and_per_user_isolation(client: TestClient):
    # Register User A
    reg_a = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Aarav Sharma",
            "email": "aarav@example.invalid",
            "password": "password123",
            "date_of_birth": "1994-05-12",
            "blood_group": "O+",
            "allergies": "Penicillin",
            "phone": "+91-90000-11111",
            "emergency_contact": "Meera Sharma",
        },
    )
    assert reg_a.status_code == 201, reg_a.text
    body_a = reg_a.json()
    token_a = body_a["access_token"]
    user_a = body_a["user"]
    assert user_a["patient_code"].startswith("HP-")
    assert len(user_a["patient_code"]) == 9
    assert user_a["blood_group"] == "O+"
    assert user_a["allergies"] == "Penicillin"
    assert user_a["is_authenticated_session"] is True

    # Duplicate email registration is blocked
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Duplicate Aarav",
            "email": "aarav@example.invalid",
            "password": "password123",
        },
    )
    assert dup.status_code == 409

    # Register User B
    reg_b = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Priya Nair",
            "email": "priya@example.invalid",
            "password": "secret456",
            "blood_group": "B+",
            "allergies": "None known",
        },
    )
    assert reg_b.status_code == 201
    body_b = reg_b.json()
    token_b = body_b["access_token"]
    user_b = body_b["user"]
    assert user_b["patient_code"].startswith("HP-")
    assert user_b["patient_code"] != user_a["patient_code"]
    assert user_b["id"] != user_a["id"]
    assert user_b["blood_group"] == "B+"

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A uploads a lab report; User B uploads a prescription
    doc_a = client.post(
        "/api/v1/documents/upload",
        headers=headers_a,
        files={"file": ("aarav_lab.pdf", make_pdf([SAMPLE_LAB_REPORT_PAGE_1]), "application/pdf")},
    )
    doc_b = client.post(
        "/api/v1/documents/upload",
        headers=headers_b,
        files={"file": ("priya_rx.pdf", make_pdf([SAMPLE_PRESCRIPTION]), "application/pdf")},
    )
    assert doc_a.status_code == 201
    assert doc_b.status_code == 201
    doc_a_id = doc_a.json()["id"]
    doc_b_id = doc_b.json()["id"]

    # Each user sees strictly their own documents, timeline, and profile details
    list_a = client.get("/api/v1/documents", headers=headers_a).json()
    list_b = client.get("/api/v1/documents", headers=headers_b).json()
    assert [d["original_filename"] for d in list_a] == ["aarav_lab.pdf"]
    assert [d["original_filename"] for d in list_b] == ["priya_rx.pdf"]

    assert client.get(f"/api/v1/documents/{doc_a_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_b_id}", headers=headers_a).status_code == 404

    # Preview works via query session_token for User A and rejects User B
    assert (
        client.get(f"/api/v1/documents/{doc_a_id}/preview?session_token={token_a}").status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/documents/{doc_a_id}/preview?session_token={token_b}").status_code
        == 404
    )

    # Profile updates stay strictly per-user
    patch_a = client.patch(
        "/api/v1/auth/me",
        headers=headers_a,
        json={"blood_group": "A+", "allergies": "Sulfa drugs"},
    )
    assert patch_a.status_code == 200
    assert patch_a.json()["blood_group"] == "A+"

    me_b = client.get("/api/v1/auth/me", headers=headers_b).json()
    assert me_b["blood_group"] == "B+"
    assert me_b["allergies"] == "None known"


def test_login_session_listing_revocation_and_logout(client: TestClient):
    client.post(
        "/api/v1/auth/register",
        json={
            "name": "Kabir Verma",
            "email": "kabir@example.invalid",
            "password": "mypassword",
        },
    )

    # Wrong password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "kabir@example.invalid", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # Two concurrent login sessions
    s1 = client.post(
        "/api/v1/auth/login",
        json={"email": "kabir@example.invalid", "password": "mypassword"},
        headers={"User-Agent": "DeviceOne/1.0"},
    ).json()["access_token"]
    s2 = client.post(
        "/api/v1/auth/login",
        json={"email": "kabir@example.invalid", "password": "mypassword"},
        headers={"User-Agent": "DeviceTwo/2.0"},
    ).json()["access_token"]

    sessions_res = client.get(
        "/api/v1/auth/sessions",
        headers={"Authorization": f"Bearer {s2}"},
    )
    assert sessions_res.status_code == 200
    sessions = sessions_res.json()
    assert len(sessions) >= 2
    other_sessions = [s for s in sessions if not s["is_current"] and s["is_active"]]
    assert len(other_sessions) >= 1

    # Revoke first session from second session
    rev = client.delete(
        f"/api/v1/auth/sessions/{other_sessions[0]['id']}",
        headers={"Authorization": f"Bearer {s2}"},
    )
    assert rev.status_code == 200
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {s1}"}).status_code
        == 401
    )

    # Logout revokes current session
    out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {s2}"})
    assert out.status_code == 200
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {s2}"}).status_code
        == 401
    )
