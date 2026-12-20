import { z } from "zod";
import type { DocumentDetail, DocumentSummary, HealthStatus } from "../types/document";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api/v1";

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
  const base = `${API_BASE}/documents/${documentId}/preview`;
  return pageNumber ? `${base}#page=${pageNumber}` : base;
}

export function getCropUrl(
  documentId: string,
  pageNumber: number,
  bbox: number[]
): string {
  const [x1, y1, x2, y2] = bbox;
  return `${API_BASE}/documents/${documentId}/crop?page=${pageNumber}&x1=${x1}&y1=${y1}&x2=${x2}&y2=${y2}`;
}

export const api = {
  async health(): Promise<HealthStatus> {
    const res = await fetch(`${API_BASE}/health`);
    return handleResponse<HealthStatus>(res);
  },

  async listDocuments(): Promise<DocumentSummary[]> {
    const res = await fetch(`${API_BASE}/documents`);
    return handleResponse<DocumentSummary[]>(res);
  },

  async getDocument(documentId: string): Promise<DocumentDetail> {
    const res = await fetch(`${API_BASE}/documents/${documentId}`);
    return handleResponse<DocumentDetail>(res);
  },

  uploadDocument(file: File, onProgress?: (percent: number) => void): Promise<DocumentDetail> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}/documents/upload`);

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
      xhr.send(form);
    });
  },

  async deleteDocument(documentId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/documents/${documentId}`, {
      method: "DELETE",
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

  async correctFact(
    documentId: string,
    factId: string,
    correctedValue: string,
    note?: string
  ) {
    const res = await fetch(`${API_BASE}/documents/${documentId}/facts/${factId}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ corrected_value: correctedValue, note }),
    });
    return handleResponse(res);
  },
};
