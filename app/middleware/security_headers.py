"""Adds defensive HTTP headers to every response."""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.config import get_settings

_DOC_PATHS = ("/docs", "/redoc", "/openapi.json")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        h = response.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        if not request.url.path.startswith(_DOC_PATHS):
            # Pure JSON API: nothing should ever be loaded or framed. Swagger UI is exempt.
            h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
            h["Cache-Control"] = "no-store"
        if get_settings().environment == "prod":
            h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response
