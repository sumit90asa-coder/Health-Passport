import { ApiError, authHeaders } from "./api";
import type { TimelineEvent, TimelineFilters, TimelineResponse } from "../types/timeline";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api/v1";

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {
      // Keep fallback message.
    }
    throw new ApiError(message, res.status);
  }
  return (await res.json()) as T;
}

export const timelineApi = {
  async list(filters: TimelineFilters = {}): Promise<TimelineResponse> {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value) params.set(key, value);
    });
    const qs = params.toString();
    const res = await fetch(`${API_BASE}/timeline${qs ? `?${qs}` : ""}`, {
      headers: authHeaders(),
    });
    return parseJson<TimelineResponse>(res);
  },

  async reviewDate(eventId: string, correctedDate: string): Promise<TimelineEvent> {
    const res = await fetch(`${API_BASE}/timeline/${eventId}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ corrected_date: correctedDate }),
    });
    return parseJson<TimelineEvent>(res);
  },
};
