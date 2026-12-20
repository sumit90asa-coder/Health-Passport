export interface AccessScope {
  is_owner: boolean;
  allowed_document_ids?: string[] | null;
  allowed_document_types?: string[] | null;
  date_from?: string | null;
  date_to?: string | null;
}

export interface QueryRequest {
  patient_id: string;
  query: string;
  mode?: "simple" | "clinical";
  response_language?: string | null;
  top_k?: number;
  access_scope: AccessScope;
}

export interface Citation {
  citation_id: string;
  document_id: string;
  original_filename: string;
  document_type: string;
  upload_date: string;
  page_number: number;
  quote: string;
  confidence: number | null;
}

export interface QueryClaim {
  statement: string;
  citation_ids: string[];
}

export interface QueryResponse {
  answer: string;
  claims: QueryClaim[];
  citations: Citation[];
  not_found: boolean;
  uncertainty_or_conflicts: string | null;
}

export async function queryMedicalRecords(
  baseUrl: string,
  payload: QueryRequest,
  serviceKey?: string
): Promise<QueryResponse> {
  const res = await fetch(`${baseUrl}/rag/query`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(serviceKey ? { "X-RAG-Service-Key": serviceKey } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(`RAG query failed (${res.status}): ${await res.text()}`);
  }
  return res.json();
}
