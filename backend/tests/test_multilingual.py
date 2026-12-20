from fastapi.testclient import TestClient

from app.services.explainer import resolve_explanation_script_rule
from tests.fixtures_factory import SAMPLE_LAB_REPORT_PAGE_1, SAMPLE_PRESCRIPTION, make_pdf


def test_explainer_language_and_script_rules():
    assert "English" in resolve_explanation_script_rule("Paracetamol 650 mg")
    assert "Hindi (Devanagari script)" in resolve_explanation_script_rule(
        "Paracetamol 650 mg", language="hi"
    )
    assert "Marathi (Devanagari script)" in resolve_explanation_script_rule(
        "Paracetamol 650 mg", language="mr"
    )
    assert "Marathi" in resolve_explanation_script_rule("0-0-1 म्हणजे काय?")
    assert "Hindi (Devanagari script)" in resolve_explanation_script_rule("0-0-1 क्या होता है?")
    assert "Hinglish" in resolve_explanation_script_rule("0-0-1 kya hota hai")


def test_multilingual_retrieval_queries_and_localized_insufficient_evidence(client: TestClient):
    # Localized insufficient evidence when no matching records exist
    empty_hi = client.post(
        "/api/v1/retrieval/ask",
        json={"question": "मेरा पिछला हीमोग्लोबिन परिणाम क्या था?", "language": "hi"},
    )
    assert empty_hi.status_code == 200
    assert empty_hi.json()["insufficient_evidence"] is True
    assert "पर्याप्त प्रमाण नहीं मिला" in empty_hi.json()["answer"]

    empty_mr = client.post(
        "/api/v1/retrieval/ask",
        json={"question": "माझा शेवटचा हिमोग्लोबिन रिपोर्ट काय होता?", "language": "mr"},
    )
    assert empty_mr.status_code == 200
    assert empty_mr.json()["insufficient_evidence"] is True
    assert "पुरेसा पुरावा सापडला नाही" in empty_mr.json()["answer"]

    # Upload a lab report and a prescription
    up_lab = client.post(
        "/api/v1/documents/upload",
        files={"file": ("lab_hi_mr.pdf", make_pdf([SAMPLE_LAB_REPORT_PAGE_1]), "application/pdf")},
    )
    up_rx = client.post(
        "/api/v1/documents/upload",
        files={"file": ("rx_hi_mr.pdf", make_pdf([SAMPLE_PRESCRIPTION]), "application/pdf")},
    )
    assert up_lab.status_code == 201
    assert up_rx.status_code == 201

    # Query lab value in Hindi Devanagari
    ask_hi_lab = client.post(
        "/api/v1/retrieval/ask",
        json={"question": "मेरा पिछला हीमोग्लोबिन परिणाम क्या था?", "language": "hi"},
    )
    assert ask_hi_lab.status_code == 200
    body_hi = ask_hi_lab.json()
    assert body_hi["insufficient_evidence"] is False
    assert "13.4" in body_hi["answer"]
    assert body_hi["citations"][0]["document_name"] == "lab_hi_mr.pdf"

    # Query prescribed medicines in Marathi Devanagari
    ask_mr_rx = client.post(
        "/api/v1/retrieval/ask",
        json={"question": "माझ्या प्रिस्क्रिप्शनमध्ये कोणती औषधे दिली आहेत?", "language": "mr"},
    )
    assert ask_mr_rx.status_code == 200
    body_mr = ask_mr_rx.json()
    assert body_mr["insufficient_evidence"] is False
    assert "amoxicillin" in body_mr["answer"].lower()
    assert body_mr["citations"][0]["document_name"] == "rx_hi_mr.pdf"
