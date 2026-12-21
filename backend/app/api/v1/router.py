from fastapi import APIRouter

from app.api.v1 import assistant, auth, documents, health, retrieval, shares, timeline
from app.voice_agent.routes import router as voice_agent_router
from app.voice_agent.twilio_adapter import twilio_router
from app.voice_agent.websocket import ws_router as voice_agent_ws_router

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(documents.router)
api_router.include_router(shares.router)
api_router.include_router(timeline.router)
api_router.include_router(retrieval.router)
api_router.include_router(assistant.router)
api_router.include_router(voice_agent_router)
api_router.include_router(voice_agent_ws_router)
api_router.include_router(twilio_router)
