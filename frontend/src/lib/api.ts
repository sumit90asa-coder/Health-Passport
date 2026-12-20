import { z } from "zod";
import type { DocumentDetail, DocumentSummary, HealthStatus } from "../types/document";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api/v1";
const USER_EMAIL_KEY = "hp_user_email";
const SESSION_TOKEN_KEY = "hp_session_token";
export const DEFAULT_PATIENT_EMAIL = "demo.patient@example.invalid";

export function getSessionToken(): string | null {
  try {
    return localStorage.getItem(SESSION_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setSessionToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(SESSION_TOKEN_KEY, token);
    } else {
      localStorage.removeItem(SESSION_TOKEN_KEY);
    }
  } catch {
    // Ignore storage errors in restricted contexts.
  }
}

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

export function getAuthCacheKey(): string {
  const token = getSessionToken();
  return token ? `session:${token.slice(0, 12)}` : `demo:${getCurrentUserEmail()}`;
}

export function authHeaders(): Record<string, string> {
  const token = getSessionToken();
  if (token) {
    return { Authorization: `Bearer ${token}` };
  }
  return { "X-Patient-Email": getCurrentUserEmail() };
}

export interface PatientProfile {
  id: string;
  patient_code: string;
  name: string;
  email: string;
  date_of_birth: string | null;
  phone: string | null;
  blood_group: string | null;
  allergies: string | null;
  emergency_contact: string | null;
  created_at: string;
  is_authenticated_session: boolean;
}

export interface AuthSessionResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: PatientProfile;
}

export interface SessionInfo {
  id: string;
  user_agent: string | null;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
  is_active: boolean;
  is_current: boolean;
}

export interface RegisterPayload {
  name: string;
  email: string;
  password: string;
  date_of_birth?: string;
  phone?: string;
  blood_group?: string;
  allergies?: string;
  emergency_contact?: string;
}

export interface UpdateProfilePayload {
  name?: string;
  date_of_birth?: string;
  phone?: string;
  blood_group?: string;
  allergies?: string;
  emergency_contact?: string;
}

export type ShareAccessMode = "restricted" | "anyone";

export interface ShareGrant {
  id: string;
  access_mode: ShareAccessMode;
  recipient_email: string | null;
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
  access_mode: ShareAccessMode;
  token: string;
  owner_name: string;
  recipient_email: string | null;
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
    if (res.status === 401 && getSessionToken()) {
      setSessionToken(null);
    }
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

function viewerQueryParam(): string {
  const token = getSessionToken();
  if (token) return `session_token=${encodeURIComponent(token)}`;
  return `viewer=${encodeURIComponent(getCurrentUserEmail())}`;
}

export function getPreviewUrl(documentId: string, pageNumber?: number): string {
  const base = `${API_BASE}/documents/${documentId}/preview?${viewerQueryParam()}`;
  return pageNumber ? `${base}#page=${pageNumber}` : base;
}

export function getSharedPreviewUrl(
  token: string,
  documentId: string,
  pageNumber?: number
): string {
  const base = `${API_BASE}/shares/link/${encodeURIComponent(token)}/documents/${documentId}/preview?${viewerQueryParam()}`;
  return pageNumber ? `${base}#page=${pageNumber}` : base;
}

export function getCropUrl(
  documentId: string,
  pageNumber: number,
  bbox: number[]
): string {
  const [x1, y1, x2, y2] = bbox;
  return `${API_BASE}/documents/${documentId}/crop?page=${pageNumber}&x1=${x1}&y1=${y1}&x2=${x2}&y2=${y2}&${viewerQueryParam()}`;
}

export const authApi = {
  async register(payload: RegisterPayload): Promise<AuthSessionResponse> {
    const res = await fetch(`${API_BASE}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await handleResponse<AuthSessionResponse>(res);
    setSessionToken(data.access_token);
    setCurrentUserEmail(data.user.email);
    return data;
  },

  async login(email: string, password: string): Promise<AuthSessionResponse> {
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const data = await handleResponse<AuthSessionResponse>(res);
    setSessionToken(data.access_token);
    setCurrentUserEmail(data.user.email);
    return data;
  },

  async logout(): Promise<void> {
    try {
      await fetch(`${API_BASE}/auth/logout`, {
        method: "POST",
        headers: authHeaders(),
      });
    } finally {
      setSessionToken(null);
      setCurrentUserEmail(DEFAULT_PATIENT_EMAIL);
    }
  },

  async getMe(): Promise<PatientProfile> {
    const res = await fetch(`${API_BASE}/auth/me`, { headers: authHeaders() });
    return handleResponse<PatientProfile>(res);
  },

  async updateMe(payload: UpdateProfilePayload): Promise<PatientProfile> {
    const res = await fetch(`${API_BASE}/auth/me`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(payload),
    });
    return handleResponse<PatientProfile>(res);
  },

  async listSessions(): Promise<SessionInfo[]> {
    const res = await fetch(`${API_BASE}/auth/sessions`, { headers: authHeaders() });
    return handleResponse<SessionInfo[]>(res);
  },

  async revokeSession(sessionId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/auth/sessions/${encodeURIComponent(sessionId)}`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    await handleResponse<{ status: string }>(res);
  },
};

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
      const headers = authHeaders();
      Object.entries(headers).forEach(([k, v]) => xhr.setRequestHeader(k, v));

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
    access_mode: ShareAccessMode;
    recipient_email?: string;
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
    shareToken?: string,
    language?: "en" | "hi" | "mr" | "sd" | "kn"
  ): Promise<ExplainTermResult> {
    const url = shareToken
      ? `${API_BASE}/shares/link/${encodeURIComponent(shareToken)}/documents/${documentId}/explain`
      : `${API_BASE}/documents/${documentId}/explain`;
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ term, context, language: language ?? null }),
    });
    return handleResponse<ExplainTermResult>(res);
  },
};
