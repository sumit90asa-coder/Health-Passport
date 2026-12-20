import { ApiError, authHeaders } from "./api";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api/v1";

export interface CitationItem {
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_id: string;
  supporting_text: string;
}

export interface RetrievalMessage {
  id: string;
  role: "user" | "assistant" | string;
  content: string;
  citations: CitationItem[];
  insufficient_evidence: boolean;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: RetrievalMessage[];
}

export interface AskResponse {
  conversation_id: string;
  answer: string;
  citations: CitationItem[];
  insufficient_evidence: boolean;
}

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {
      // Keep fallback.
    }
    throw new ApiError(message, res.status);
  }
  return (await res.json()) as T;
}

export const retrievalApi = {
  async ask(
    question: string,
    conversationId?: string,
    language?: "en" | "hi" | "mr"
  ): Promise<AskResponse> {
    const res = await fetch(`${API_BASE}/retrieval/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({
        question,
        conversation_id: conversationId ?? null,
        language: language ?? null,
      }),
    });
    return parseJson<AskResponse>(res);
  },

  async listConversations(): Promise<ConversationSummary[]> {
    const res = await fetch(`${API_BASE}/retrieval/conversations`, { headers: authHeaders() });
    return parseJson<ConversationSummary[]>(res);
  },

  async getConversation(id: string): Promise<ConversationDetail> {
    const res = await fetch(`${API_BASE}/retrieval/conversations/${id}`, {
      headers: authHeaders(),
    });
    return parseJson<ConversationDetail>(res);
  },

  async deleteConversation(id: string): Promise<void> {
    const res = await fetch(`${API_BASE}/retrieval/conversations/${id}`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    if (!res.ok) throw new ApiError(`Delete failed (${res.status})`, res.status);
  },
};
