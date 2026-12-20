import json
from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from api.main import create_app
from api.router import get_pipeline
from rag_core.pipeline import RagPipeline
from rag_core.schemas import IngestDocumentRequest
from rag_core.store import RagStore

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "sample_records.json"


class FakeLLM:
    """Deterministic embedder & LLM stub for fast offline tests."""

    def _vec(self, text: str) -> list[float]:
        t = text.lower()
        return [
            float("metformin" in t or "hba1c" in t or "sugar" in t or "glucose" in t),
            float("penicillin" in t or "allergy" in t or "allergies" in t),
            float("amlodipine" in t or "bp" in t or "salt" in t),
            float("cardiology" in t or "breath" in t),
        ]

    async def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        return [self._vec(t) for t in texts]

    async def generate_json(self, system_prompt: str, user_prompt: str, response_schema: dict) -> dict:
        # Return S1 as verified and inject a fake S99 to verify server-side citation stripping
        return {
            "answer": "Metformin 500mg and HbA1c 7.4% were found [S1].",
            "not_found": False,
            "uncertainty_or_conflicts": "OCR prescription confidence is below 0.8.",
            "claims": [
                {"statement": "Matched medical record", "citation_ids": ["S1", "S99"]},
                {"statement": "Hallucinated source only", "citation_ids": ["S99"]},
            ],
        }


@pytest.fixture()
def client(tmp_path):
    store = RagStore(str(tmp_path / "test_rag.db"))
    pipeline = RagPipeline(store=store, llm=FakeLLM())
    app = create_app()
    app.dependency_overrides[get_pipeline] = lambda: pipeline
    with TestClient(app) as tc:
        yield tc
    store.close()


def _load_samples() -> list[dict]:
    return json.loads(FIXTURES.read_text(encoding="utf-8"))


def test_ingest_query_and_citation_verification(client: TestClient) -> None:
    for doc in _load_samples():
        resp = client.post("/rag/ingest", json=doc)
        assert resp.status_code == 200
        assert resp.json()["chunks_indexed"] >= 1

    res = client.post(
        "/rag/query",
        json={
            "patient_id": "patient-001",
            "query": "What is my sugar medicine and HbA1c?",
            "mode": "simple",
            "access_scope": {"is_owner": True},
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["not_found"] is False
    # S99 must be stripped; only S1 survives
    assert [c["citation_id"] for c in body["citations"]] == ["S1"]
    assert len(body["claims"]) == 1
    assert body["claims"][0]["citation_ids"] == ["S1"]


def test_access_scope_blocks_unshared_documents(client: TestClient) -> None:
    for doc in _load_samples():
        client.post("/rag/ingest", json=doc)

    # Share ONLY the lab report; prescription (Metformin/Penicillin) must never be retrieved
    res = client.post(
        "/rag/query",
        json={
            "patient_id": "patient-001",
            "query": "Any penicillin allergy?",
            "access_scope": {
                "is_owner": False,
                "allowed_document_ids": ["doc-lab-002"],
            },
        },
    )
    assert res.status_code == 200
    body = res.json()
    for cit in body["citations"]:
        assert cit["document_id"] == "doc-lab-002"

    # Non-owner without allowed_document_ids must fail closed with zero records
    denied = client.post(
        "/rag/query",
        json={
            "patient_id": "patient-001",
            "query": "HbA1c",
            "access_scope": {"is_owner": False, "allowed_document_ids": None},
        },
    )
    assert denied.status_code == 200
    assert denied.json()["not_found"] is True
    assert denied.json()["citations"] == []


def test_delete_document_removes_chunks(client: TestClient) -> None:
    doc = IngestDocumentRequest(**_load_samples()[1])
    client.post("/rag/ingest", json=doc.model_dump())

    del_res = client.delete(f"/rag/documents/{doc.document_id}", params={"patient_id": doc.patient_id})
    assert del_res.status_code == 200

    res = client.post(
        "/rag/query",
        json={"patient_id": doc.patient_id, "query": "HbA1c", "access_scope": {"is_owner": True}},
    )
    assert res.status_code == 200
    assert res.json()["not_found"] is True
