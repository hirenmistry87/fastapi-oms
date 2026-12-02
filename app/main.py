import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import configure_logging, request_id_ctx
from app.middleware.body_limit import BodySizeLimitMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_context import RequestContextMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware

logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    logger.info("Starting %s v%s (%s)", s.app_name, s.app_version, s.environment)
    yield
    logger.info("Shutting down")


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging(s.log_level)

    app = FastAPI(
        title=s.app_name,
        version=s.app_version,
        description="Order management demo: FastAPI + SQLAlchemy + SQLite + Alembic + JWT.",
        docs_url="/docs" if s.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if s.docs_enabled else None,
        lifespan=lifespan,
        # operationId = function name -> readable tool names for MCP/OpenAPI-based clients
        generate_unique_id_function=lambda route: route.name,
    )

    # Middleware: the LAST one added is the OUTERMOST (runs first on the way in).
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=s.allowed_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)

    @app.exception_handler(AppError)
    async def _app_error_handler(_: Request, exc: AppError):
        return JSONResponse(
            {"detail": exc.detail, "code": exc.code, "request_id": request_id_ctx.get()},
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.get("/health", tags=["meta"], summary="Liveness probe")
    def health():
        return {"status": "ok", "version": s.app_version}

    app.include_router(api_router, prefix=s.api_v1_prefix)
    return app


app = create_app()
