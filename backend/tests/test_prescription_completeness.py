"""Tests for tabular multi-row prescription completeness, follow-up dates, and review flagging."""

from app.services.document_processing.extractor import DeterministicExtractor
from app.services.document_processing.verifier import verify_fact

TABULAR_SAMPLE_RX = """Date:27-Apr-202004:37PM
Medicine Name Dosage Duration
1)TAB.DEMO MEDICINE1 1 Morning,1 Night 10Days
(BeforeFood) Tot:20Tab
2)CAP.DEMOMEDICINE2 1 Moming,1 Night 10Days
Before Food) Tot:20Cap
3TAB.DEMO MEDICINE3 1 Moming1 At,1 Eve,1Night 10Days
After Food Tot:40Tab
4TAB.DEMO MEDICINE4 1/2Moming1/2 Night 10Days
(After Food) Tot:10 Tab
Advice Given:
AVOID OILY AND SPICY FOOD
FollowUp:12-05-2020 CHOICE TO PRINT CHART ON Rx
"""


def test_tabular_prescription_extracts_all_rows_dates_and_instructions():
    out = DeterministicExtractor().extract("prescription", [(1, TABULAR_SAMPLE_RX)])
    meds = [f.extracted_value for f in out.facts if f.field_name == "medication_name"]
    durations = [f.extracted_value for f in out.facts if f.field_name == "duration"]
    instructions = [f.extracted_value for f in out.facts if f.field_name == "instructions"]
    rx_dates = [f.extracted_value for f in out.facts if f.field_name == "prescribing_date"]
    fu_dates = [f.extracted_value for f in out.facts if f.field_name == "follow_up_date"]
    advice = [f.extracted_value for f in out.facts if f.field_name == "additional_instructions"]

    assert len(meds) == 4
    assert rx_dates == ["27-Apr-2020"]
    assert fu_dates == ["12-05-2020"]
    assert durations == ["10Days", "10Days", "10Days", "10Days"]
    assert len(instructions) == 4
    assert advice == ["AVOID OILY AND SPICY FOOD"]

    # Every extracted fact must verify verbatim against the page text.
    for fact in out.facts:
        ver = verify_fact(fact, TABULAR_SAMPLE_RX)
        assert ver.verification_status == "verified", f"{fact.field_name} failed: {ver}"

    # Rows containing OCR typo "Moming" must be flagged needs_review instead of silently accepted.
    moming_facts = [
        f
        for f in out.facts
        if f.field_name == "medication_name" and "Moming" in f.original_wording
    ]
    assert len(moming_facts) >= 1
    assert verify_fact(moming_facts[0], TABULAR_SAMPLE_RX).review_status == "needs_review"


def test_independent_prescription_different_durations_not_merged():
    text = """PRESCRIPTION
Date: 15-Nov-2026
1) TAB. AZITHROMYCIN 1 Once daily 3Days
(After Food)
2) CAP. OMEPRAZOLE 1 Morning 14Days
(Before Food)
FollowUp: 29-11-2026
"""
    out = DeterministicExtractor().extract("prescription", [(1, text)])
    meds = [f.extracted_value for f in out.facts if f.field_name == "medication_name"]
    durations = [f.extracted_value for f in out.facts if f.field_name == "duration"]
    assert meds == ["TAB. AZITHROMYCIN", "CAP. OMEPRAZOLE"]
    assert durations == ["3Days", "14Days"]
    assert [f.extracted_value for f in out.facts if f.field_name == "follow_up_date"] == ["29-11-2026"]


def test_missing_dosage_not_fabricated():
    text = """PRESCRIPTION
Date: 01-12-2026
1) TAB. CETIRIZINE
"""
    out = DeterministicExtractor().extract("prescription", [(1, text)])
    assert [f.extracted_value for f in out.facts if f.field_name == "medication_name"] == ["TAB. CETIRIZINE"]
    assert [f for f in out.facts if f.field_name == "dosage_directions"] == []
