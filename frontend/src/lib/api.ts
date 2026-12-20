import { z } from "zod";
import type { DocumentDetail, DocumentSummary, HealthStatus } from "../types/document";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api/v1";
const USER_EMAIL_KEY = "hp_user_email";
export const DEFAULT_PATIENT_EMAIL = "demo.patient@example.invalid";

export function getCurrentUserEmail(): string {
  try {
    return localStorage.getItem(USER_EMAIL_KEY) || DEFAULT_PATIENT_EMAIL;
  } catch {
    return DEFAULT_PATIENT_EMAIL;
  }
}

export function setCurrentUserEmail(email: string): void {
  try {
    localStorage.setItem(USER_EMAIL_KEY, email.trim().toLowerCase() || DEFAULT_PATIENT_EMAIL);
  } catch {
    // Ignore storage errors in restricted contexts.
  }
}

export function authHeaders(): Record<string, string> {
  return { "X-Patient-Email": getCurrentUserEmail() };
}

export interface ShareGrant {
  id: string;
  recipient_email: string;
  token: string;
  document_ids: string[];
  document_names: string[];
  expires_at: string;
  revoked_at: string | null;
  is_active: boolean;
  created_at: string;
}

export interface SharedWithMeItem {
  grant_id: string;
  token: string;
  owner_name: string;
  owner_email: string;
  expires_at: string;
  document_ids: string[];
  document_names: string[];
}

export interface SharedLinkDetail {
  grant_id: string;
  token: string;
  owner_name: string;
  recipient_email: string;
  expires_at: string;
  documents: DocumentDetail[];
}

export interface ExplainTermResult {
  term: string;
  explanation: string;
  model: string;
  uncertainty_noted: boolean;
}

export type OcrEngine = "paddleocr" | "deepseek" | "hybrid";

export const ALLOWED_EXTENSIONS = [".pdf", ".jpg", ".jpeg", ".png"];
export const MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024;

export const uploadFileSchema = z.custom<File>(
  (val) => val instanceof File,
  "Please choose a file to upload."
).refine(
  (file) => {
    const name = file.name.toLowerCase();
    return ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext));
  },
  "Only PDF, JPG, JPEG, and PNG files are supported."
).refine(
  (file) => file.size > 0,
  "The selected file is empty."
).refine(
  (file) => file.size <= MAX_FILE_SIZE_BYTES,
  "File exceeds the 15 MB upload limit."
);

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {
      // Keep generic fallback message if response is not JSON.
    }
    throw new ApiError(message, res.status);
  }
  return (await res.json()) as T;
}

export function getPreviewUrl(documentId: string, pageNumber?: number): string {
  const viewer = encodeURIComponent(getCurrentUserEmail());
  const base = `${API_BASE}/documents/${documentId}/preview?viewer=${viewer}`;
  return pageNumber ? `${base}#page=${pageNumber}` : base;
}

export function getSharedPreviewUrl(
  token: string,
  documentId: string,
  pageNumber?: number
): string {
  const viewer = encodeURIComponent(getCurrentUserEmail());
  const base = `${API_BASE}/shares/link/${encodeURIComponent(token)}/documents/${documentId}/preview?viewer=${viewer}`;
  return pageNumber ? `${base}#page=${pageNumber}` : base;
}

export function getCropUrl(
  documentId: string,
  pageNumber: number,
  bbox: number[]
): string {
  const [x1, y1, x2, y2] = bbox;
  const viewer = encodeURIComponent(getCurrentUserEmail());
  return `${API_BASE}/documents/${documentId}/crop?page=${pageNumber}&x1=${x1}&y1=${y1}&x2=${x2}&y2=${y2}&viewer=${viewer}`;
}

export const api = {
  async health(): Promise<HealthStatus> {
    const res = await fetch(`${API_BASE}/health`);
    return handleResponse<HealthStatus>(res);
  },

  async listDocuments(): Promise<DocumentSummary[]> {
    const res = await fetch(`${API_BASE}/documents`, { headers: authHeaders() });
    return handleResponse<DocumentSummary[]>(res);
  },

  async getDocument(documentId: string): Promise<DocumentDetail> {
    const res = await fetch(`${API_BASE}/documents/${documentId}`, { headers: authHeaders() });
    return handleResponse<DocumentDetail>(res);
  },

  uploadDocument(
    file: File,
    ocrEngine: OcrEngine = "paddleocr",
    onProgress?: (percent: number) => void
  ): Promise<DocumentDetail> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}/documents/upload`);
      xhr.setRequestHeader("X-Patient-Email", getCurrentUserEmail());

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      };

      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(JSON.parse(xhr.responseText) as DocumentDetail);
          } catch {
            reject(new ApiError("Invalid server response.", xhr.status));
          }
          return;
        }
        let message = `Upload failed (${xhr.status})`;
        try {
          const body = JSON.parse(xhr.responseText) as { detail?: string };
          if (body.detail) message = body.detail;
        } catch {
          // Keep fallback.
        }
        reject(new ApiError(message, xhr.status));
      };

      xhr.onerror = () => reject(new ApiError("Network error while uploading file.", 0));

      const form = new FormData();
      form.append("file", file);
      form.append("ocr_engine", ocrEngine);
      xhr.send(form);
    });
  },

  async deleteDocument(documentId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/documents/${documentId}`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    if (!res.ok) {
      let message = `Delete failed (${res.status})`;
      try {
        const body = (await res.json()) as { detail?: string };
        if (body.detail) message = body.detail;
      } catch {
        // Keep fallback.
      }
      throw new ApiError(message, res.status);
    }
  },

  async listShareGrants(): Promise<ShareGrant[]> {
    const res = await fetch(`${API_BASE}/shares`, { headers: authHeaders() });
    return handleResponse<ShareGrant[]>(res);
  },

  async createShareGrant(payload: {
    recipient_email: string;
    document_ids: string[];
    expires_in_hours: number;
  }): Promise<ShareGrant> {
    const res = await fetch(`${API_BASE}/shares`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(payload),
    });
    return handleResponse<ShareGrant>(res);
  },

  async revokeShareGrant(grantId: string): Promise<ShareGrant> {
    const res = await fetch(`${API_BASE}/shares/${grantId}/revoke`, {
      method: "POST",
      headers: authHeaders(),
    });
    return handleResponse<ShareGrant>(res);
  },

  async listSharedWithMe(): Promise<SharedWithMeItem[]> {
    const res = await fetch(`${API_BASE}/shares/shared-with-me`, { headers: authHeaders() });
    return handleResponse<SharedWithMeItem[]>(res);
  },

  async getSharedLink(token: string): Promise<SharedLinkDetail> {
    const res = await fetch(`${API_BASE}/shares/link/${encodeURIComponent(token)}`, {
      headers: authHeaders(),
    });
    return handleResponse<SharedLinkDetail>(res);
  },

  async correctFact(
    documentId: string,
    factId: string,
    correctedValue: string,
    note?: string
  ) {
    const res = await fetch(`${API_BASE}/documents/${documentId}/facts/${factId}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ corrected_value: correctedValue, note }),
    });
    return handleResponse(res);
  },

  async explainTerm(
    documentId: string,
    term: string,
    context: string = "",
    shareToken?: string
  ): Promise<ExplainTermResult> {
    const url = shareToken
      ? `${API_BASE}/shares/link/${encodeURIComponent(shareToken)}/documents/${documentId}/explain`
      : `${API_BASE}/documents/${documentId}/explain`;
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ term, context }),
    });
    return handleResponse<ExplainTermResult>(res);
  },
};
