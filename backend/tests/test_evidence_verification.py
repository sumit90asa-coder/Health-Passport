from app.schemas.extraction import CandidateFact
from app.services.document_processing.verifier import verify_fact
from tests.fixtures_factory import SAMPLE_ADJACENT_COLUMNS_LAB


def test_verified_quote_and_lab_row():
    fact = CandidateFact(
        field_name="lab_result",
        extracted_value="13.4 g/dL",
        original_wording="Haemoglobin 13.4 g/dL 12.0-16.0 g/dL",
        supporting_quote="Haemoglobin 13.4 g/dL 12.0-16.0 g/dL",
        page_number=1,
        confidence=0.85,
        test_name="Haemoglobin",
        unit="g/dL",
    )
    res = verify_fact(fact, SAMPLE_ADJACENT_COLUMNS_LAB)
    assert res.verification_status == "verified"
    assert res.review_status == "verified"


def test_wrong_row_lab_result_rejected():
    # Glucose row contains 98 mg/dL, NOT 13.4 g/dL from the Haemoglobin row above it.
    fact = CandidateFact(
        field_name="lab_result",
        extracted_value="13.4 g/dL",
        original_wording="Haemoglobin 13.4 g/dL 12.0-16.0 g/dL",
        supporting_quote="Haemoglobin 13.4 g/dL 12.0-16.0 g/dL",
        page_number=1,
        confidence=0.90,
        test_name="Glucose",
        unit="g/dL",
    )
    res = verify_fact(fact, SAMPLE_ADJACENT_COLUMNS_LAB)
    assert res.verification_status == "row_mismatch"
    assert res.review_status == "needs_review"


def test_missing_quote_flagged_for_review():
    fact = CandidateFact(
        field_name="lab_result",
        extracted_value="99.9 g/dL",
        supporting_quote="Haemoglobin 99.9 g/dL",
        page_number=1,
        confidence=0.95,
        test_name="Haemoglobin",
        unit="g/dL",
    )
    res = verify_fact(fact, SAMPLE_ADJACENT_COLUMNS_LAB)
    assert res.verification_status == "quote_not_found"
    assert res.review_status == "needs_review"


def test_missing_value_flagged_for_review():
    fact = CandidateFact(
        field_name="prescribing_date",
        extracted_value=None,
        supporting_quote="",
        page_number=1,
        confidence=0.0,
    )
    res = verify_fact(fact, "PRESCRIPTION\nAmoxicillin 500 mg")
    assert res.verification_status == "missing_value"
    assert res.review_status == "needs_review"
