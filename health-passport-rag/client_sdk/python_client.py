import httpx


class RagClient:
    """Drop-in async client for the main Health Passport backend."""

    def __init__(self, base_url: str = "http://localhost:8001", service_key: str = "") -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {"X-RAG-Service-Key": service_key} if service_key else {}

    async def ingest_document(self, document_detail: dict) -> dict:
        payload = {
            "document_id": str(document_detail["id"]),
            "patient_id": str(document_detail["patient_id"]),
            "original_filename": document_detail["original_filename"],
            "document_type": document_detail.get("document_type", "unknown"),
            "upload_date": str(document_detail["upload_date"]),
            "classification_confidence": document_detail.get("classification_confidence"),
            "pages": [
                {
                    "page_number": p["page_number"],
                    "extracted_text": p.get("extracted_text", ""),
                    "extraction_method": p.get("extraction_method", "unknown"),
                }
                for p in document_detail.get("pages", [])
            ],
            "facts": [
                {
                    "field_name": f["field_name"],
                    "extracted_value": f.get("extracted_value"),
                    "original_wording": f.get("original_wording", ""),
                    "supporting_quote": f.get("supporting_quote", ""),
                    "page_number": f.get("page_number", 1),
                    "confidence": f.get("confidence", 1.0),
                    "verification_status": f.get("verification_status", "unverified"),
                }
                for f in document_detail.get("facts", [])
            ],
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{self._base_url}/rag/ingest", json=payload, headers=self._headers)
            resp.raise_for_status()
            return resp.json()

    async def query(self, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{self._base_url}/rag/query", json=payload, headers=self._headers)
            resp.raise_for_status()
            return resp.json()

    async def delete_document(self, document_id: str, patient_id: str) -> dict:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.delete(
                f"{self._base_url}/rag/documents/{document_id}",
                params={"patient_id": patient_id},
                headers=self._headers,
            )
            resp.raise_for_status()
            return resp.json()
