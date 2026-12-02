"""Reject oversized request bodies early (based on Content-Length)."""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import get_settings


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > get_settings().max_request_body_bytes:
            return JSONResponse(
                {"detail": "Request body too large", "code": "payload_too_large"}, status_code=413
            )
        return await call_next(request)
