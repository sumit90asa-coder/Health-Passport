from fastapi.testclient import TestClient

from tests.fixtures_factory import SAMPLE_LAB_REPORT_PAGE_1, make_pdf


def test_explain_term_endpoint_and_ownership_isolation(client: TestClient, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    from app.core.config import get_settings

    get_settings.cache_clear()

    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": "Haemoglobin is the oxygen-carrying protein in red blood cells; the record notes a possible mild reduction at 13.4 g/dL."
                        }
                    }
                ]
            }

    monkeypatch.setattr("app.services.explainer.httpx.post", lambda *a, **kw: FakeResp())

    upload = client.post(
        "/api/v1/documents/upload",
        headers={"X-Patient-Email": "alice@example.invalid"},
        files={"file": ("lab.pdf", make_pdf([SAMPLE_LAB_REPORT_PAGE_1]), "application/pdf")},
    )
    assert upload.status_code == 201
    doc_id = upload.json()["id"]

    res = client.post(
        f"/api/v1/documents/{doc_id}/explain",
        headers={"X-Patient-Email": "alice@example.invalid"},
        json={"term": "Haemoglobin 13.4 g/dL", "context": "Possible mild reduction: 13.4 g/dL"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert "Haemoglobin" in body["explanation"]
    assert body["uncertainty_noted"] is True

    # Another patient is blocked.
    blocked = client.post(
        f"/api/v1/documents/{doc_id}/explain",
        headers={"X-Patient-Email": "stranger@example.invalid"},
        json={"term": "Haemoglobin"},
    )
    assert blocked.status_code == 404
    get_settings.cache_clear()
