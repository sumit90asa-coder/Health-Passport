import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TimelinePage } from "../src/pages/TimelinePage";
import { timelineApi } from "../src/lib/timelineApi";

vi.mock("../src/lib/timelineApi", () => ({
  timelineApi: {
    list: vi.fn(),
    reviewDate: vi.fn(),
  },
}));

describe("TimelinePage", () => {
  it("renders dated events separately from Date needs review with source page links", async () => {
    vi.mocked(timelineApi.list).mockResolvedValueOnce({
      dated_events: [
        {
          id: "ev-1",
          patient_id: "p-1",
          document_id: "doc-lab",
          source_page_id: "pg-2",
          source_page_number: 2,
          original_filename: "older_lab.pdf",
          document_type: "lab_report",
          upload_date: "2026-12-20T00:00:00Z",
          event_type: "lab_specimen",
          event_title: "Lab specimen collected",
          event_description: "Documented results: 13.4 g/dL",
          clinical_event_date: "2026-07-10",
          corrected_date: null,
          effective_date: "2026-07-10",
          original_date_text: "2026-07-10",
          date_type: "specimen_date",
          date_confidence: 0.95,
          date_review_status: "verified",
          is_duplicate_candidate: false,
          duplicate_of_document_id: null,
          created_at: "2026-12-20T00:00:00Z",
          updated_at: "2026-12-20T00:00:00Z",
        },
      ],
      needs_review_events: [
        {
          id: "ev-2",
          patient_id: "p-1",
          document_id: "doc-undated",
          source_page_id: "pg-1",
          source_page_number: 1,
          original_filename: "undated_rx.pdf",
          document_type: "prescription",
          upload_date: "2026-12-20T00:00:00Z",
          event_type: "undated_document",
          event_title: "Document date needs review",
          event_description: "Medications: Metformin",
          clinical_event_date: null,
          corrected_date: null,
          effective_date: null,
          original_date_text: null,
          date_type: "unknown",
          date_confidence: 0.0,
          date_review_status: "needs_review",
          is_duplicate_candidate: false,
          duplicate_of_document_id: null,
          created_at: "2026-12-20T00:00:00Z",
          updated_at: "2026-12-20T00:00:00Z",
        },
      ],
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <TimelinePage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(await screen.findByText("Lab specimen collected")).toBeInTheDocument();
    expect(screen.getByText(/Date needs review \(1\)/)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Open older_lab.pdf \(page 2\)/ })
    ).toHaveAttribute("href", "/?doc=doc-lab&page=2");
  });
});
