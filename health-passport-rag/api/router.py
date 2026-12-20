import hmac
from functools import lru_cache
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from rag_core.config import get_settings
from rag_core.gemini import GeminiClient, GeminiError
from rag_core.pipeline import RagPipeline
from rag_core.schemas import IngestDocumentRequest, IngestResponse, QueryRequest, QueryResponse
from rag_core.store import RagStore

router = APIRouter(prefix="/rag", tags=["intelligent-record-retrieval"])


@lru_cache(maxsize=1)
def get_store() -> RagStore:
    return RagStore(get_settings().rag_db_path)


def get_pipeline() -> RagPipeline:
    settings = get_settings()
    llm = GeminiClient(
        api_key=settings.gemini_api_key,
        chat_model=settings.gemini_chat_model,
        embed_model=settings.gemini_embed_model,
    )
    return RagPipeline(store=get_store(), llm=llm)


def verify_service_key(x_rag_service_key: str = Header(default="")) -> None:
    expected = get_settings().rag_service_key
    if expected and not hmac.compare_digest(x_rag_service_key, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid service key")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "health-passport-rag"}


@router.post("/ingest", response_model=IngestResponse, dependencies=[Depends(verify_service_key)])
async def ingest_document(
    payload: IngestDocumentRequest, pipeline: RagPipeline = Depends(get_pipeline)
) -> IngestResponse:
    try:
        return await pipeline.ingest(payload)
    except GeminiError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/query", response_model=QueryResponse, dependencies=[Depends(verify_service_key)])
async def query_records(
    payload: QueryRequest, pipeline: RagPipeline = Depends(get_pipeline)
) -> QueryResponse:
    try:
        return await pipeline.query(payload)
    except GeminiError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.delete("/documents/{document_id}", dependencies=[Depends(verify_service_key)])
def delete_document(
    document_id: str,
    patient_id: str = Query(..., min_length=1),
    pipeline: RagPipeline = Depends(get_pipeline),
) -> dict[str, bool]:
    deleted = pipeline.delete(document_id=document_id, patient_id=patient_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not indexed")
    return {"deleted": True}
