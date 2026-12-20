from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.router import get_store, router
from rag_core.config import get_settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    get_store().close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Health Passport RAG Service", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
