export type ProcessingStatus =
  | "uploaded"
  | "validating"
  | "extracting"
  | "classifying"
  | "reviewing"
  | "completed"
  | "failed";

export type DocumentType =
  | "prescription"
  | "lab_report"
  | "discharge_summary"
  | "unknown";

export interface DocumentSummary {
  id: string;
  patient_id: string;
  original_filename: string;
  mime_type: string;
  document_type: DocumentType;
  classification_confidence: number | null;
  upload_date: string;
  processing_status: ProcessingStatus;
  processing_error: string | null;
  page_count: number;
  checksum: string;
  created_at: string;
}

export interface DocumentPage {
  id: string;
  document_id: string;
  page_number: number;
  extracted_text: string;
  extraction_method: string;
  processing_status: string;
}

export interface ExtractedFact {
  id: string;
  document_id: string;
  patient_id: string;
  page_id: string;
  page_number: number;
  field_name: string;
  extracted_value: string | null;
  original_wording: string;
  supporting_quote: string;
  confidence: number;
  verification_status: string;
  review_status: string;
  created_at: string;
}

export interface DocumentDetail extends DocumentSummary {
  pages: DocumentPage[];
  facts: ExtractedFact[];
}

export interface HealthStatus {
  status: string;
  database: string;
  environment: string;
}
