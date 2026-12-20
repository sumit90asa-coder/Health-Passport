"""Tests covering noisy, ambiguous, incomplete, and OCR-suspect medical documents."""

from app.services.document_processing.classifier import classify_document
from app.services.document_processing.extractor import DeterministicExtractor
from app.services.document_processing.verifier import verify_fact

# Mirrors real PaddleOCR output from a handwritten-style clinic prescription photo
# where stylized "Rx" was missed and "SOS" was OCR'd as "S0s".
NOISY_CLINIC_RX_OCR = """CITY CARE CLINIC
Date: 20-12-2026
Patient Name: John Doe Age: 28 Sex: M
C/o: Sore throat x 2 days, difficulty swallowing, mild fever
Dx: Acute Pharyngitis
1. Tab. Amoxicillin 500mg.
1 tab twice daily 5 days (after meals)
2. Tab. Paracetamol 500mg
1 tab S0s for fever/ throat pain x 3-4 days
3. Warm saline gargles
3 times a day x 5 days
"""


def test_noisy_clinic_prescription_classified_and_extracted():
    cls = classify_document(NOISY_CLINIC_RX_OCR)
    assert cls.document_type == "prescription"
    assert cls.confidence >= 0.6

    out = DeterministicExtractor().extract("prescription", [(1, NOISY_CLINIC_RX_OCR)])
    names = [f.extracted_value for f in out.facts if f.field_name == "medication_name"]
    strengths = [f.extracted_value for f in out.facts if f.field_name == "strength"]
    dates = [f.extracted_value for f in out.facts if f.field_name == "prescribing_date"]
    assert "Amoxicillin" in names
    assert "Paracetamol" in names
    assert strengths == ["500mg", "500mg"]
    assert dates == ["20-12-2026"]

    # OCR suspect typo "S0s" must be preserved verbatim and flagged needs_review.
    para_dir = [
        f
        for f in out.facts
        if f.field_name == "dosage_directions" and f.extracted_value and "S0s" in f.extracted_value
    ]
    assert len(para_dir) == 1
    verified = verify_fact(para_dir[0], NOISY_CLINIC_RX_OCR)
    assert verified.verification_status == "verified"
    assert verified.review_status == "needs_review"


def test_undated_prescription_leaves_date_null_and_needs_review():
    text = "PRESCRIPTION\nTab. Metformin 500mg\n1 tab twice daily after meals"
    out = DeterministicExtractor().extract("prescription", [(1, text)])
    date_facts = [f for f in out.facts if f.field_name == "prescribing_date"]
    assert len(date_facts) == 1
    assert date_facts[0].extracted_value is None
    assert verify_fact(date_facts[0], text).review_status == "needs_review"


def test_ambiguous_mixed_document_flagged_for_review():
    mixed = """LABORATORY REPORT AND PRESCRIPTION
Specimen Date: 2026-10-01
Reference Range: 12.0-16.0 g/dL
Haemoglobin 13.1 g/dL
Rx: Tab. Iron 100mg twice daily after meals
"""
    cls = classify_document(mixed)
    assert cls.needs_review is True


def test_sparse_blurry_ocr_text_stays_unknown():
    cls = classify_document("... 12 mg ...")
    assert cls.document_type == "unknown"
    assert cls.needs_review is True


def test_lab_ocr_no_space_before_unit_preserved():
    text = "LABORATORY REPORT\nHaemoglobin 13.4g/dL\nReference Range: 12.0-16.0 g/dL"
    cls = classify_document(text)
    assert cls.document_type == "lab_report"

    out = DeterministicExtractor().extract("lab_report", [(1, text)])
    hb = [f for f in out.facts if f.field_name == "lab_result" and f.test_name == "Haemoglobin"]
    assert len(hb) == 1
    assert hb[0].extracted_value == "13.4 g/dL"


def test_discharge_summary_preserves_uncertainty_and_missing_date():
    text = """DISCHARGE SUMMARY
Admission Date: 2026-08-10
Event: Evaluation for possible pneumonia; findings remain inconclusive.
Follow-up: Review chest X-ray in 2 weeks.
"""
    out = DeterministicExtractor().extract("discharge_summary", [(1, text)])
    events = [f for f in out.facts if f.field_name == "documented_event"]
    assert len(events) == 1
    assert "possible pneumonia" in (events[0].extracted_value or "")

    discharge_dates = [f for f in out.facts if f.field_name == "discharge_date"]
    assert len(discharge_dates) == 1
    assert discharge_dates[0].extracted_value is None


def test_conflicting_doses_same_encounter_both_preserved():
    text = """PRESCRIPTION
Date: 2026-12-01
1. Tab. Lisinopril 10mg once daily
2. Tab. Lisinopril 20mg once daily
"""
    out = DeterministicExtractor().extract("prescription", [(1, text)])
    strengths = [f.extracted_value for f in out.facts if f.field_name == "strength"]
    assert strengths == ["10mg", "20mg"]


def test_lab_reported_on_date_extracted():
    text = """PATHOLOGY & BIOCHEMISTRY REPORT
Collected On: 19-12-2026, 08:15 AM (Fasting)
Reported On: 20-12-2026, 11:30 AM
HbA1c 5.9 % 4.0-5.6 %
"""
    out = DeterministicExtractor().extract("lab_report", [(1, text)])
    spec = [f.extracted_value for f in out.facts if f.field_name == "specimen_date"]
    rep = [f.extracted_value for f in out.facts if f.field_name == "report_date"]
    assert spec == ["19-12-2026"]
    assert rep == ["20-12-2026"]


def test_discharge_summary_with_embedded_meds_not_misclassified_as_prescription():
    text = """DISCHARGE SUMMARY
Date of Admission: 18-12-2026 (10:30 AM)
Date of Discharge: 20-12-2026 (11:45 AM)
1. FINAL DIAGNOSIS: Acute Pharyngitis
Discharge Medications:
1. Tab. Amoxicillin 500mg twice daily after meals
2. Tab. Paracetamol 500mg SOS
Follow-up: Clinic visit in 5 days
"""
    cls = classify_document(text)
    assert cls.document_type == "discharge_summary"

    out = DeterministicExtractor().extract("discharge_summary", [(1, text)])
    adm = [f.extracted_value for f in out.facts if f.field_name == "admission_date"]
    dis = [f.extracted_value for f in out.facts if f.field_name == "discharge_date"]
    assert adm == ["18-12-2026"]
    assert dis == ["20-12-2026"]

