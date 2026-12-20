import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UploadDropzone } from "../src/components/UploadDropzone";
import { StatusBadge } from "../src/components/StatusBadge";
import { DocumentList } from "../src/features/documents/DocumentList";
import { FactsPanel } from "../src/features/documents/FactsPanel";
import type { DocumentSummary, ExtractedFact } from "../src/types/document";

const sampleDoc: DocumentSummary = {
  id: "doc-1",
  patient_id: "pat-1",
  original_filename: "synthetic_lab.pdf",
  mime_type: "application/pdf",
  document_type: "lab_report",
  classification_confidence: 0.9,
  upload_date: "2026-12-20T00:00:00Z",
  processing_status: "completed",
  processing_error: null,
  page_count: 2,
  checksum: "abc",
  created_at: "2026-12-20T00:00:00Z",
};

const sampleFact: ExtractedFact = {
  id: "fact-1",
  document_id: "doc-1",
  patient_id: "pat-1",
  page_id: "page-2",
  page_number: 2,
  field_name: "lab_result",
  extracted_value: "4.2 mmol/L",
  original_wording: "Potassium 4.2 mmol/L 3.5-5.1 mmol/L",
  supporting_quote: "Potassium 4.2 mmol/L 3.5-5.1 mmol/L",
  confidence: 0.82,
  verification_status: "verified",
  review_status: "verified",
  created_at: "2026-12-20T00:00:00Z",
};

describe("Health Passport frontend", () => {
  it("rejects unsupported file extension with a clear validation message", async () => {
    const onUpload = vi.fn();
    render(
      <UploadDropzone
        onUpload={onUpload}
        isUploading={false}
        progress={0}
        serverError={null}
      />
    );

    const user = userEvent.setup({ applyAccept: false });
    const input = screen.getByLabelText("Choose medical document file");
    const badFile = new File(["hello"], "notes.txt", { type: "text/plain" });
    await user.upload(input, badFile);

    expect(onUpload).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /PDF, JPG, JPEG, and PNG/i
    );
  });

  it("renders status badges accurately", () => {
    const { rerender } = render(<StatusBadge status="extracting" />);
    expect(screen.getByText("Extracting")).toBeInTheDocument();

    rerender(<StatusBadge status="reviewing" />);
    expect(screen.getByText("Needs review")).toBeInTheDocument();

    rerender(<StatusBadge status="failed" />);
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });

  it("renders empty, error, and populated states in DocumentList", async () => {
    const onSelect = vi.fn();
    const { rerender } = render(
      <DocumentList
        documents={[]}
        selectedId={undefined}
        onSelect={onSelect}
        onDelete={vi.fn()}
        isLoading={false}
        isError={false}
      />
    );
    expect(screen.getByText("No documents yet")).toBeInTheDocument();

    rerender(
      <DocumentList
        documents={[]}
        selectedId={undefined}
        onSelect={onSelect}
        onDelete={vi.fn()}
        isLoading={false}
        isError={true}
      />
    );
    expect(screen.getByRole("alert")).toBeInTheDocument();

    rerender(
      <DocumentList
        documents={[sampleDoc]}
        selectedId="doc-1"
        onSelect={onSelect}
        onDelete={vi.fn()}
        isLoading={false}
        isError={false}
      />
    );
    await userEvent.click(screen.getByText("synthetic_lab.pdf"));
    expect(onSelect).toHaveBeenCalledWith("doc-1");
  });

  it("displays extracted facts with quote and page navigation callback", async () => {
    const onSelectFact = vi.fn();
    render(
      <FactsPanel
        facts={[sampleFact]}
        activeFactId={null}
        onSelectFact={onSelectFact}
      />
    );

    expect(screen.getByText("4.2 mmol/L")).toBeInTheDocument();
    expect(screen.getByText(/Page 2/)).toBeInTheDocument();
    expect(screen.getByText(/Potassium 4.2 mmol\/L/)).toBeInTheDocument();

    await userEvent.click(screen.getByText("4.2 mmol/L"));
    expect(onSelectFact).toHaveBeenCalledWith(sampleFact);
  });

  it("passes the selected OCR engine when uploading a valid document", async () => {
    const onUpload = vi.fn();
    render(
      <UploadDropzone
        onUpload={onUpload}
        isUploading={false}
        progress={0}
        serverError={null}
      />
    );

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("OCR model"), "deepseek");
    const file = new File(["%PDF-1.4"], "report.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Choose medical document file"), file);

    expect(onUpload).toHaveBeenCalledWith(file, "deepseek");
  });
});
