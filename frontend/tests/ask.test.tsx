import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AskPage } from "../src/pages/AskPage";
import { AuraHero } from "../src/components/AuraHero";
import { PassportModal } from "../src/components/PassportModal";
import { assistantApi, retrievalApi } from "../src/lib/retrievalApi";

vi.mock("../src/lib/retrievalApi", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/lib/retrievalApi")>();
  return {
    ...actual,
    retrievalApi: {
      listConversations: vi.fn(),
      getConversation: vi.fn(),
      ask: vi.fn(),
      deleteConversation: vi.fn(),
    },
    assistantApi: {
      query: vi.fn(),
      voice: vi.fn(),
    },
  };
});

describe("Health Passport UI extensions", () => {
  it("renders AuraHero overview and triggers upload callback", async () => {
    const onStartUpload = vi.fn();
    render(
      <MemoryRouter>
        <AuraHero documentCount={3} onStartUpload={onStartUpload} />
      </MemoryRouter>
    );

    expect(screen.getByText(/clarity for/i)).toBeInTheDocument();
    expect(screen.getByText("3 records organized")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Upload a record/i }));
    expect(onStartUpload).toHaveBeenCalledTimes(1);
  });

  it("renders PassportModal status details and closes cleanly", async () => {
    const onClose = vi.fn();
    render(
      <PassportModal
        open={true}
        onClose={onClose}
        isHealthError={false}
        health={{ status: "ok", database: "ok", environment: "development" }}
      />
    );

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("development")).toBeInTheDocument();
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByLabelText("Full name *")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Continue to workspace" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders AskPage conversations and submits questions with citations", async () => {
    vi.mocked(retrievalApi.listConversations).mockResolvedValue([]);
    vi.mocked(assistantApi.query).mockResolvedValue({
      route: "rag",
      language: "en",
      transcript: "What was my latest haemoglobin result?",
      answer: "Haemoglobin 13.4 g/dL",
      citations: [
        {
          document_id: "doc-1",
          document_name: "lab.pdf",
          page_number: 1,
          chunk_id: "chunk-1",
          supporting_text: "Haemoglobin 13.4 g/dL 12.0-16.0 g/dL",
        },
      ],
      insufficient_evidence: false,
      audio_url_or_base64: null,
      detected_language: null,
    });
    vi.mocked(retrievalApi.getConversation).mockResolvedValue({
      id: "conv-1",
      title: "What was my latest haemoglobin result?",
      created_at: "2026-12-20T00:00:00Z",
      updated_at: "2026-12-20T00:00:00Z",
      messages: [
        {
          id: "m-1",
          role: "user",
          content: "What was my latest haemoglobin result?",
          citations: [],
          insufficient_evidence: false,
          created_at: "2026-12-20T00:00:00Z",
        },
        {
          id: "m-2",
          role: "assistant",
          content: "Haemoglobin 13.4 g/dL",
          citations: [
            {
              document_id: "doc-1",
              document_name: "lab.pdf",
              page_number: 1,
              chunk_id: "chunk-1",
              supporting_text: "Haemoglobin 13.4 g/dL 12.0-16.0 g/dL",
            },
          ],
          insufficient_evidence: false,
          created_at: "2026-12-20T00:00:00Z",
        },
      ],
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <AskPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByRole("heading", { name: "ask your records." })).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "What was my latest haemoglobin result?" })
    );

    expect(await screen.findByText("Haemoglobin 13.4 g/dL")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /lab\.pdf · Page 1/ })).toHaveAttribute(
      "href",
      "/?doc=doc-1&page=1"
    );
  });
});
