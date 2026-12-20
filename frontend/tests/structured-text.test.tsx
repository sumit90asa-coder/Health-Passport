import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PreviewPane } from "../src/features/documents/PreviewPane";
import { StructuredExtractedText } from "../src/features/documents/StructuredExtractedText";
import { cleanMinorOcrTypos, parseMedicationSchedule } from "../src/lib/textFormat";
import type { DocumentDetail } from "../src/types/document";

const sampleLabDetail: DocumentDetail = {
  id: "doc-lab-1",
  patient_id: "pat-1",
  original_filename: "lab.pdf",
  mime_type: "application/pdf",
  document_type: "lab_report",
  classification_confidence: 0.95,
  upload_date: "2026-12-20T00:00:00Z",
  processing_status: "completed",
  processing_error: null,
  page_count: 1,
  checksum: "xyz",
  created_at: "2026-12-20T00:00:00Z",
  pages: [
    {
      id: "p-1",
      document_id: "doc-lab-1",
      page_number: 1,
      extraction_method: "embedded_pdf",
      processing_status: "completed",
      extracted_text: [
        "LABORATORY REPORT",
        "Patient: Alex Rivera (Synthetic)",
        "Specimen Date: 2026-11-10",
        "Test Name Result Reference Range",
        "Haemoglobin 13.4 g/dL 12.0-16.0 g/dL",
        "Glucose 98 mg/dL 70-99 mg/dL",
      ].join("\n"),
    },
  ],
  facts: [],
};

describe("StructuredExtractedText & PreviewPane", () => {
  it("formats lab report text into clinical sections with highlighted quote", async () => {
    render(
      <PreviewPane
        document={sampleLabDetail}
        activePage={1}
        highlightQuote="Haemoglobin 13.4 g/dL 12.0-16.0 g/dL"
        onPageChange={vi.fn()}
      />
    );

    expect(screen.getByText("Extracted text (page 1)")).toBeInTheDocument();
    expect(screen.getByText("Document Heading")).toBeInTheDocument();
    expect(screen.getByText("Patient & Record Info")).toBeInTheDocument();
    expect(screen.getByText("Clinical Dates")).toBeInTheDocument();
    expect(screen.getByText("Laboratory Results (2)")).toBeInTheDocument();
    expect(screen.getByText("Alex Rivera (Synthetic)")).toBeInTheDocument();

    const mark = document.querySelector("mark");
    expect(mark).not.toBeNull();
    expect(mark?.textContent).toContain("Haemoglobin 13.4 g/dL");

    // Toggle to Raw text and verify verbatim pre text still highlights
    await userEvent.click(screen.getByRole("button", { name: "Raw text" }));
    const rawPre = document.querySelector("pre");
    expect(rawPre).not.toBeNull();
    expect(rawPre?.textContent).toContain("LABORATORY REPORT");
    expect(document.querySelector("mark")?.textContent).toContain("Haemoglobin 13.4 g/dL");
  });

  it("formats prescription medications and discharge follow-up sections", () => {
    const rxAndDischarge = [
      "DISCHARGE SUMMARY",
      "Patient: Alex Rivera (Synthetic)",
      "Discharge Date: 2026-09-03",
      "Dx: Mild dehydration",
      "Rx:",
      "1. Tab. Amoxicillin 500mg",
      "1 tab twice daily 5 days (after meals)",
      "Follow-up: Clinic visit in 2 weeks.",
    ].join("\n");

    render(
      <StructuredExtractedText
        text={rxAndDischarge}
        highlightQuote="Follow-up: Clinic visit in 2 weeks."
      />
    );

    expect(screen.getByText("Clinical Assessment & Events")).toBeInTheDocument();
    expect(screen.getByText("Medications & Regimen (1)")).toBeInTheDocument();
    expect(screen.getByText("Follow-up & Advice")).toBeInTheDocument();
    expect(screen.getByText("1. Tab. Amoxicillin 500mg")).toBeInTheDocument();
    expect(screen.getByText("1 tab twice daily 5 days (after meals)")).toBeInTheDocument();
    expect(document.querySelector("mark")?.textContent).toContain("Clinic visit in 2 weeks.");
  });

  it("formats interleaved two-column prescription OCR into structured clinical sections", () => {
    const twoColRx = [
      "SAMPLE:A MADE-UP PATIENT, NOT MEDICAL ADVICE",
      "Dr. S. Rao, MBBS, MD (General Medicine)",
      "Reg.No.00000",
      "Patient's name Sameer Khan Age 41 Sex Male",
      "Patient ID2603-0088 Date 02-11-2026",
      "Vitals",
      "Rx",
      "Weight 72 kg,BP 124/80",
      "mmHg,pulse 96/min,",
      "temperature 100.6F Medicine Dose How When Days Qty",
      "Complaints TAB.PARACETAMOL 1 1-1-1 After 3 9",
      "Fever, cold and body 650 mg tablet food tablets",
      "Findings mg tablet food tablets",
      "Throat red, chest clear",
      "Diagnosis",
      "Viral fever",
      "Tests advised",
      "None today",
      "Advice",
      "Drink plenty of water. Rest for 2 days.",
      "Review date 09-11-2026,if the fever continues",
    ].join("\n");

    render(<StructuredExtractedText text={twoColRx} highlightQuote={null} />);

    expect(screen.getByText("Prescriber & Clinic")).toBeInTheDocument();
    expect(screen.getByText("Sameer Khan")).toBeInTheDocument();
    expect(screen.getByText("Vitals & Measurements")).toBeInTheDocument();
    expect(screen.getByText("124/80")).toBeInTheDocument();
    expect(screen.getByText("Medications & Regimen (1)")).toBeInTheDocument();
    expect(screen.getByText("TAB. PARACETAMOL 1 1-1-1 After 3 9")).toBeInTheDocument();
    expect(screen.getByText("Viral fever")).toBeInTheDocument();
    expect(screen.getByText("None today")).toBeInTheDocument();
    expect(screen.getByText("Follow-up & Advice")).toBeInTheDocument();
  });

  it("cleans minor OCR typos and spacing without altering clinical numbers or units", () => {
    expect(cleanMinorOcrTypos("1 Morning,1 Night (BeforeFood) 10Days")).toBe(
      "1 Morning, 1 Night (Before Food) 10 Days"
    );
    expect(cleanMinorOcrTypos("1 Moming, Siguature, 09-11-2026,if fever")).toBe(
      "1 Morning, Signature, 09-11-2026, if fever"
    );
    expect(cleanMinorOcrTypos("TAB.CETIRIZINE10 4.2 mmol/L 12.0-16.0 g/dL")).toBe(
      "TAB. CETIRIZINE 10 4.2 mmol/L 12.0-16.0 g/dL"
    );
  });

  it("extracts medication timing slots (Morning, Afternoon, Evening, Night) and ignores dates", () => {
    expect(parseMedicationSchedule("TAB.PARACETAMOL 1 1-1-1 After 3 9 650 mg tablet food tablets")).toEqual({
      times: ["Morning", "Afternoon", "Night"],
      meal: "After food",
    });
    expect(parseMedicationSchedule("TAB.CETIRIZINE10 1 0-0-1 After food")).toEqual({
      times: ["Night"],
      meal: "After food",
    });
    expect(parseMedicationSchedule("1 Morning, 1 Aft, 1 Eve, 1 Night (Before Food)")).toEqual({
      times: ["Morning", "Afternoon", "Evening", "Night"],
      meal: "Before food",
    });
    expect(parseMedicationSchedule("Review date 09-11-2026")).toEqual({
      times: [],
      meal: null,
    });
  });
});
