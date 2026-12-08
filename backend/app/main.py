"""
Main FastAPI application entry point for BriefReady.

Configures CORS for the React frontend and mounts modular API routers.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routes.analyze import router as analyze_router
from app.routes.brief import router as brief_router
from app.routes.clarifications import router as clarifications_router
from app.routes.health import router as health_router
from app.routes.auth import initialize_database, router as auth_router


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        initialize_database(settings.app_env)
        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Backend API for BriefReady — transforming vague client requests "
            "into structured, evidence-backed project briefs."
        ),
        lifespan=lifespan,
    )

    # Allow the React development server (and configured origins) to call the API
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register API routes under /api
    app.include_router(health_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(analyze_router, prefix="/api")
    app.include_router(clarifications_router, prefix="/api")
    app.include_router(brief_router, prefix="/api")

    @app.get("/")
    def root() -> dict:
        """Simple root endpoint pointing developers to API docs and health check."""
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "health_endpoint": "/api/health",
            "docs_url": "/docs",
        }

    return app


app = create_app()

