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
    language?: "en" | "hi" | "mr" | "sd" | "kn"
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

export interface AssistantLanguageOption {
  code: string;
  label: string;
  bcp47: string;
}

export const ASSISTANT_LANGUAGES: AssistantLanguageOption[] = [
  { code: "en", label: "English", bcp47: "en-IN" },
  { code: "hi", label: "हिन्दी", bcp47: "hi-IN" },
  { code: "mr", label: "मराठी", bcp47: "mr-IN" },
  { code: "sd", label: "سنڌي", bcp47: "sd-IN" },
  { code: "kn", label: "ಕನ್ನಡ", bcp47: "kn-IN" },
  { code: "hinglish", label: "Hinglish", bcp47: "hi-IN" },
];

export function getLanguageMeta(code: string): AssistantLanguageOption {
  return (
    ASSISTANT_LANGUAGES.find((l) => l.code === code) ?? {
      code,
      label: code.toUpperCase(),
      bcp47: "en-IN",
    }
  );
}

export interface AssistantResponse {
  conversation_id?: string | null;
  route: "explain" | "rag" | string;
  language: string;
  transcript: string;
  answer: string;
  citations: CitationItem[];
  insufficient_evidence: boolean;
  audio_url_or_base64: string | null;
  detected_language: string | null;
}

export class AssistantError extends ApiError {
  code: string;
  constructor(code: string, message: string, status: number) {
    super(message, status);
    this.code = code;
  }
}

async function parseAssistantResponse(res: Response): Promise<AssistantResponse> {
  if (!res.ok) {
    let code = "assistant_error";
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as {
        detail?: string | { code?: string; message?: string };
      };
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (body.detail && typeof body.detail === "object") {
        if (body.detail.code) code = body.detail.code;
        if (body.detail.message) message = body.detail.message;
      }
    } catch {
      // Keep fallback.
    }
    throw new AssistantError(code, message, res.status);
  }
  return (await res.json()) as AssistantResponse;
}

export const assistantApi = {
  async query(
    question: string,
    language: string,
    documentId?: string,
    shareToken?: string,
    conversationId?: string
  ): Promise<AssistantResponse> {
    const res = await fetch(`${API_BASE}/assistant/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({
        question,
        language,
        document_id: documentId ?? null,
        share_token: shareToken ?? null,
        conversation_id: conversationId ?? null,
      }),
    });
    return parseAssistantResponse(res);
  },

  async voice(
    audioBlob: Blob,
    language: string,
    documentId?: string,
    shareToken?: string,
    conversationId?: string
  ): Promise<AssistantResponse> {
    const ext = audioBlob.type.includes("mp4")
      ? "mp4"
      : audioBlob.type.includes("ogg")
        ? "ogg"
        : audioBlob.type.includes("wav")
          ? "wav"
          : "webm";
    const form = new FormData();
    form.append("audio", audioBlob, `recording.${ext}`);
    form.append("language", language);
    if (documentId) form.append("document_id", documentId);
    if (shareToken) form.append("share_token", shareToken);
    if (conversationId) form.append("conversation_id", conversationId);
    const res = await fetch(`${API_BASE}/assistant/voice`, {
      method: "POST",
      headers: authHeaders(),
      body: form,
    });
    return parseAssistantResponse(res);
  },
};
