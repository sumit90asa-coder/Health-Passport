import type { DocumentType } from "./document";

export interface TimelineEvent {
  id: string;
  patient_id: string;
  document_id: string;
  source_page_id: string | null;
  source_page_number: number | null;
  original_filename: string;
  document_type: DocumentType;
  upload_date: string;
  event_type: string;
  event_title: string;
  event_description: string;
  clinical_event_date: string | null;
  corrected_date: string | null;
  effective_date: string | null;
  original_date_text: string | null;
  date_type: string;
  date_confidence: number;
  date_review_status: "verified" | "needs_review" | "corrected" | string;
  is_duplicate_candidate: boolean;
  duplicate_of_document_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface TimelineResponse {
  dated_events: TimelineEvent[];
  needs_review_events: TimelineEvent[];
}

export interface TimelineFilters {
  date_from?: string;
  date_to?: string;
  event_type?: string;
  document_type?: string;
  review_status?: string;
}
