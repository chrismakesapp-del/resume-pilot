from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401
from app.api.v1.chatgpt import callback_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.services.seed import seed_global_defaults

settings = get_settings()
configure_logging("DEBUG" if settings.debug else "INFO")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_global_defaults(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="ResumePilot AI API",
        version="1.0.0",
        description="Production API for AI-powered factual resume tailoring, Chrome extension integration, and job application management.",
        lifespan=lifespan,
    )

    allow_origins = [o for o in settings.cors_origin_list if "*" not in o]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins or ["http://localhost:3000"],
        allow_origin_regex=r"^chrome-extension://[a-z]{32}$",
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    app.include_router(callback_router)

    @app.get("/health", tags=["system"])
    def health():
        return {
            "status": "ok",
            "service": "resumepilot-api",
            "llm_provider": settings.llm_provider,
            "storage_provider": settings.storage_provider,
        }

    return app


app = create_app()
