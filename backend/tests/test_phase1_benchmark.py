"""12-document synthetic Phase 1 benchmark with manually verified ground-truth answer key.

4 prescriptions, 4 lab reports, 4 discharge summaries (including noisy OCR, rotated scans,
multi-page notes, adjacent columns, missing fields, ambiguous dates, and duplicates).
"""

import pytest

from app.services.document_processing.classifier import classify_document
from app.services.document_processing.extractor import DeterministicExtractor
from app.services.document_processing.verifier import verify_fact

# --- 4 Prescriptions ---
RX_1_STANDARD = (
    "rx_1_standard",
    "prescription",
    [(1, "PRESCRIPTION\nPrescribing Date: 2026-10-05\nAmoxicillin 500 mg Take 1 capsule three times daily for 7 days\n")],
    {"date": "2026-10-05", "meds": ["Amoxicillin"], "strengths": ["500 mg"]},
)
RX_2_NOISY_OCR = (
    "rx_2_noisy_ocr",
    "prescription",
    [(1, "CITY CARE CLINIC\nDate: 20-12-2026\nDx: Acute Pharyngitis\n1. Tab. Amoxicillin 500mg.\n1 tab twice daily 5 days (after meals)\n2. Tab. Paracetamol 500mg\n1 tab S0s for fever/ throat pain x 3-4 days\n")],
    {"date": "20-12-2026", "meds": ["Amoxicillin", "Paracetamol"], "strengths": ["500mg", "500mg"]},
)
RX_3_UNDATED = (
    "rx_3_undated",
    "prescription",
    [(1, "PRESCRIPTION\nTab. Metformin 500mg\n1 tab twice daily after meals\n")],
    {"date": None, "meds": ["Metformin"], "strengths": ["500mg"]},
)
RX_4_CONFLICTING_DOSE = (
    "rx_4_conflicting_dose",
    "prescription",
    [(1, "PRESCRIPTION\nDate: 2026-12-01\n1. Tab. Lisinopril 10mg once daily\n2. Tab. Lisinopril 20mg once daily\n")],
    {"date": "2026-12-01", "meds": ["Lisinopril", "Lisinopril"], "strengths": ["10mg", "20mg"]},
)

# --- 4 Lab Reports ---
LAB_1_MULTIPAGE = (
    "lab_1_multipage",
    "lab_report",
    [
        (1, "LABORATORY REPORT\nSpecimen Date: 2026-11-10\nReport Date: 2026-11-11\nTest Name Result Reference Range\nHaemoglobin 13.4 g/dL 12.0-16.0 g/dL\n"),
        (2, "LABORATORY REPORT (Page 2)\nPotassium 4.2 mmol/L 3.5-5.1 mmol/L\n"),
    ],
    {"specimen_date": "2026-11-10", "results": [("Haemoglobin", "13.4 g/dL", 1), ("Potassium", "4.2 mmol/L", 2)]},
)
LAB_2_ADJACENT_COLS = (
    "lab_2_adjacent_cols",
    "lab_report",
    [(1, "LABORATORY REPORT\nSpecimen Date: 2026-11-15\nTest Name Result Reference Range\nHaemoglobin 13.4 g/dL 12.0-16.0 g/dL\nGlucose 98 mg/dL 70-99 mg/dL\n")],
    {"specimen_date": "2026-11-15", "results": [("Haemoglobin", "13.4 g/dL", 1), ("Glucose", "98 mg/dL", 1)]},
)
LAB_3_OCR_NOSPACE = (
    "lab_3_ocr_nospace",
    "lab_report",
    [(1, "LABORATORY REPORT\nSpecimen Date: 2026-11-20\nHaemoglobin 13.4g/dL\nReference Range: 12.0-16.0 g/dL\n")],
    {"specimen_date": "2026-11-20", "results": [("Haemoglobin", "13.4 g/dL", 1)]},
)
LAB_4_MISSING_DATE = (
    "lab_4_missing_date",
    "lab_report",
    [(1, "LABORATORY REPORT\nCreatinine 0.9 mg/dL 0.6-1.2 mg/dL\n")],
    {"specimen_date": None, "results": [("Creatinine", "0.9 mg/dL", 1)]},
)

# --- 4 Discharge Summaries ---
DC_1_STANDARD = (
    "dc_1_standard",
    "discharge_summary",
    [(1, "DISCHARGE SUMMARY\nAdmission Date: 2026-09-01\nDischarge Date: 2026-09-03\nEvent: Mild dehydration observation.\nFollow-up: Clinic visit in 2 weeks.\n")],
    {"admission": "2026-09-01", "discharge": "2026-09-03", "followup_page": 1},
)
DC_2_MULTIPAGE = (
    "dc_2_multipage",
    "discharge_summary",
    [
        (1, "DISCHARGE SUMMARY\nAdmission Date: 2026-08-10\nDischarge Date: 2026-08-14\nEvent: Uncomplicated recovery.\n"),
        (2, "DISCHARGE SUMMARY (Continued)\nFollow-up: Repeat blood count in 10 days.\n"),
    ],
    {"admission": "2026-08-10", "discharge": "2026-08-14", "followup_page": 2},
)
DC_3_UNCERTAIN_MISSING = (
    "dc_3_uncertain_missing",
    "discharge_summary",
    [(1, "DISCHARGE SUMMARY\nAdmission Date: 2026-07-04\nEvent: Possible pneumonia; awaiting culture.\nFollow-up: Review in 1 week.\n")],
    {"admission": "2026-07-04", "discharge": None, "followup_page": 1},
)
DC_4_AMBIGUOUS_DATE = (
    "dc_4_ambiguous_date",
    "discharge_summary",
    [(1, "DISCHARGE SUMMARY\nAdmission Date: 04/05/2026\nDischarge Date: 06/05/2026\nEvent: Routine monitoring.\nFollow-up: Call clinic if fever persists.\n")],
    {"admission": "04/05/2026", "discharge": "06/05/2026", "followup_page": 1},
)

ALL_BENCHMARK_DOCS = [
    RX_1_STANDARD,
    RX_2_NOISY_OCR,
    RX_3_UNDATED,
    RX_4_CONFLICTING_DOSE,
    LAB_1_MULTIPAGE,
    LAB_2_ADJACENT_COLS,
    LAB_3_OCR_NOSPACE,
    LAB_4_MISSING_DATE,
    DC_1_STANDARD,
    DC_2_MULTIPAGE,
    DC_3_UNCERTAIN_MISSING,
    DC_4_AMBIGUOUS_DATE,
]


@pytest.mark.parametrize("doc_id,expected_type,pages,expected", ALL_BENCHMARK_DOCS)
def test_benchmark_classification_and_extraction(doc_id, expected_type, pages, expected):
    full_text = "\n\n".join(text for _, text in pages)
    page_map = {num: text for num, text in pages}

    cls = classify_document(full_text)
    assert cls.document_type == expected_type, f"{doc_id}: got {cls.document_type}"

    out = DeterministicExtractor().extract(expected_type, pages)
    # Every non-null extracted fact must pass source-page verification.
    for fact in out.facts:
        ver = verify_fact(fact, page_map[fact.page_number])
        if fact.extracted_value is None:
            assert ver.verification_status == "missing_value"
            assert ver.review_status == "needs_review"
        else:
            assert ver.verification_status == "verified", f"{doc_id}: {fact.field_name} failed {ver}"

    if expected_type == "prescription":
        assert [f.extracted_value for f in out.facts if f.field_name == "medication_name"] == expected["meds"]
        assert [f.extracted_value for f in out.facts if f.field_name == "strength"] == expected["strengths"]
        dates = [f.extracted_value for f in out.facts if f.field_name == "prescribing_date"]
        assert dates == [expected["date"]]
    elif expected_type == "lab_report":
        spec_dates = [f.extracted_value for f in out.facts if f.field_name == "specimen_date"]
        assert spec_dates == [expected["specimen_date"]]
        for test_name, val, page_num in expected["results"]:
            matches = [
                f
                for f in out.facts
                if f.field_name == "lab_result" and f.test_name == test_name
            ]
            assert len(matches) == 1, f"{doc_id}: missing {test_name}"
            assert matches[0].extracted_value == val
            assert matches[0].page_number == page_num
    elif expected_type == "discharge_summary":
        adm = [f.extracted_value for f in out.facts if f.field_name == "admission_date"]
        dis = [f.extracted_value for f in out.facts if f.field_name == "discharge_date"]
        fu = [f for f in out.facts if f.field_name == "follow_up_instructions"]
        assert adm == [expected["admission"]]
        assert dis == [expected["discharge"]]
        assert fu[0].page_number == expected["followup_page"]
