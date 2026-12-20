"""Phase 2 Personalised Medical Timeline tests (all 15 required scenarios)."""

import uuid
from datetime import date

from fastapi.testclient import TestClient

from app.services.timeline.date_parser import parse_clinical_date
from tests.fixtures_factory import make_pdf


def test_date_parser_iso_unambiguous_ambiguous_partial_and_missing():
    assert parse_clinical_date("2026-11-10").normalized_date == date(2026, 11, 10)
    assert parse_clinical_date("2026-11-10").review_status == "verified"

    assert parse_clinical_date("20-12-2026").normalized_date == date(2026, 12, 20)
    assert parse_clinical_date("20-12-2026").review_status == "verified"

    assert parse_clinical_date("12/20/2026").normalized_date == date(2026, 12, 20)
    assert parse_clinical_date("12/20/2026").review_status == "verified"

    ambiguous = parse_clinical_date("04/05/2026")
    assert ambiguous.normalized_date is None
    assert ambiguous.review_status == "needs_review"
    assert ambiguous.original_text == "04/05/2026"

    partial = parse_clinical_date("2026-11")
    assert partial.normalized_date is None
    assert partial.review_status == "needs_review"

    missing = parse_clinical_date(None)
    assert missing.normalized_date is None
    assert missing.review_status == "needs_review"


def test_mandatory_out_of_order_upload_scenario(client: TestClient):
    # Upload in deliberately wrong chronological order:
    # 1) Prescription (2026-11-20)
    # 2) Discharge summary (admission 2026-09-01, discharge 2026-09-03)
    # 3) Lab report uploaded LAST with oldest specimen date (2026-07-10)
    # 4) Undated prescription (must appear under "Date needs review")
    rx_pdf = make_pdf(["PRESCRIPTION\nPrescribing Date: 2026-11-20\nAmoxicillin 500 mg Take 1 capsule twice daily\n"])
    dc_pdf = make_pdf(["DISCHARGE SUMMARY\nAdmission Date: 2026-09-01\nDischarge Date: 2026-09-03\nEvent: Observation.\nFollow-up: Review in 2 weeks.\n"])
    lab_pdf = make_pdf(["LABORATORY REPORT\nSpecimen Date: 2026-07-10\nReport Date: 2026-07-11\nHaemoglobin 13.4 g/dL 12.0-16.0 g/dL\n"])
    undated_pdf = make_pdf(["PRESCRIPTION\nTab. Metformin 500mg\n1 tab twice daily after meals\n"])

    r_rx = client.post("/api/v1/documents/upload", files={"file": ("rx.pdf", rx_pdf, "application/pdf")})
    r_dc = client.post("/api/v1/documents/upload", files={"file": ("dc.pdf", dc_pdf, "application/pdf")})
    r_lab = client.post("/api/v1/documents/upload", files={"file": ("lab.pdf", lab_pdf, "application/pdf")})
    r_undated = client.post("/api/v1/documents/upload", files={"file": ("undated.pdf", undated_pdf, "application/pdf")})
    assert all(r.status_code == 201 for r in (r_rx, r_dc, r_lab, r_undated))

    tl = client.get("/api/v1/timeline")
    assert tl.status_code == 200
    body = tl.json()
    dated = body["dated_events"]
    needs_review = body["needs_review_events"]

    # Chronological order newest clinical event date first, regardless of upload order.
    dates = [e["effective_date"] for e in dated]
    assert dates == sorted(dates, reverse=True)
    assert dates == ["2026-11-20", "2026-09-03", "2026-09-01", "2026-07-11", "2026-07-10"]

    # Upload date stays distinct from clinical event date.
    lab_ev = [e for e in dated if e["event_type"] == "lab_specimen"][0]
    assert lab_ev["clinical_event_date"] == "2026-07-10"
    assert lab_ev["upload_date"] is not None
    assert lab_ev["source_page_number"] == 1
    assert lab_ev["document_id"] == r_lab.json()["id"]

    # Undated document never uses upload_date; appears under needs_review_events.
    assert len(needs_review) == 1
    assert needs_review[0]["document_id"] == r_undated.json()["id"]
    assert needs_review[0]["clinical_event_date"] is None
    assert needs_review[0]["event_type"] == "undated_document"


def test_duplicate_upload_flagged_without_merging(client: TestClient):
    lab_pdf = make_pdf(["LABORATORY REPORT\nSpecimen Date: 2026-08-01\nGlucose 95 mg/dL 70-99 mg/dL\n"])
    first = client.post("/api/v1/documents/upload", files={"file": ("lab_a.pdf", lab_pdf, "application/pdf")})
    second = client.post("/api/v1/documents/upload", files={"file": ("lab_b.pdf", lab_pdf, "application/pdf")})
    assert first.status_code == 201 and second.status_code == 201

    second_events = client.get(f"/api/v1/timeline/documents/{second.json()['id']}").json()
    assert len(second_events) == 1
    assert second_events[0]["is_duplicate_candidate"] is True
    assert second_events[0]["duplicate_of_document_id"] == first.json()["id"]
    assert second_events[0]["date_review_status"] == "needs_review"


def test_human_date_review_preserves_original_and_updates_timeline(client: TestClient):
    dc_pdf = make_pdf(["DISCHARGE SUMMARY\nAdmission Date: 04/05/2026\nEvent: Checkup.\nFollow-up: Next month.\n"])
    upload = client.post("/api/v1/documents/upload", files={"file": ("ambig.pdf", dc_pdf, "application/pdf")})
    assert upload.status_code == 201

    review_list = client.get("/api/v1/timeline/review-required").json()
    adm_event = [e for e in review_list if e["event_type"] == "hospital_admission"][0]
    assert adm_event["clinical_event_date"] is None
    assert adm_event["original_date_text"] == "04/05/2026"

    patch = client.patch(
        f"/api/v1/timeline/{adm_event['id']}/review",
        json={"corrected_date": "2026-05-04"},
    )
    assert patch.status_code == 200
    updated = patch.json()
    assert updated["original_date_text"] == "04/05/2026"
    assert updated["clinical_event_date"] is None
    assert updated["corrected_date"] == "2026-05-04"
    assert updated["effective_date"] == "2026-05-04"
    assert updated["date_review_status"] == "corrected"


def test_timeline_filtering_and_ownership_isolation(client: TestClient):
    alice = {"X-Patient-Email": "alice.tl@example.invalid"}
    bob = {"X-Patient-Email": "bob.tl@example.invalid"}

    lab_pdf = make_pdf(["LABORATORY REPORT\nSpecimen Date: 2026-06-15\nGlucose 90 mg/dL 70-99 mg/dL\n"])
    rx_pdf = make_pdf(["PRESCRIPTION\nPrescribing Date: 2026-10-01\nTab. Aspirin 75mg once daily\n"])
    r_lab = client.post("/api/v1/documents/upload", headers=alice, files={"file": ("a_lab.pdf", lab_pdf, "application/pdf")})
    client.post("/api/v1/documents/upload", headers=alice, files={"file": ("a_rx.pdf", rx_pdf, "application/pdf")})

    # Bob sees nothing and gets 404 on Alice's document/event IDs.
    assert client.get("/api/v1/timeline", headers=bob).json() == {
        "dated_events": [],
        "needs_review_events": [],
    }
    assert client.get(f"/api/v1/timeline/documents/{r_lab.json()['id']}", headers=bob).status_code == 404
    alice_ev_id = client.get(f"/api/v1/timeline/documents/{r_lab.json()['id']}", headers=alice).json()[0]["id"]
    assert client.get(f"/api/v1/timeline/{alice_ev_id}", headers=bob).status_code == 404

    # Date range + document_type filters work.
    filtered = client.get(
        "/api/v1/timeline?document_type=lab_report&date_from=2026-06-01&date_to=2026-06-30",
        headers=alice,
    ).json()
    assert len(filtered["dated_events"]) == 1
    assert filtered["dated_events"][0]["event_type"] == "lab_specimen"
    assert filtered["needs_review_events"] == []

    # Invalid event UUID returns 422.
    assert client.get("/api/v1/timeline/not-a-uuid", headers=alice).status_code == 422
    assert client.get(f"/api/v1/timeline/{uuid.uuid4()}", headers=alice).status_code == 404
