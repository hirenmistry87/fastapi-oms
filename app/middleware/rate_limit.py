"""In-memory sliding-window rate limiter (per client IP).

Good enough for a single process and for demos. Behind several workers/instances use a
shared store (Redis) or let the gateway/CDN do it - see README.
"""
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import get_settings

WINDOW_SECONDS = 60
_AUTH_PATHS = ("/auth/login", "/auth/register", "/auth/refresh")


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._calls = 0

    def _limit_for(self, path: str) -> tuple[str, int]:
        s = get_settings()
        if path.endswith(_AUTH_PATHS):
            return "auth", s.auth_rate_limit_per_minute  # brute-force protection
        return "global", s.rate_limit_per_minute

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path == "/health":
            return await call_next(request)

        bucket, limit = self._limit_for(path)
        client = request.client.host if request.client else "unknown"
        key = f"{client}:{bucket}"
        now = time.monotonic()

        hits = self._hits[key]
        while hits and now - hits[0] > WINDOW_SECONDS:
            hits.popleft()

        self._calls += 1
        if self._calls % 1000 == 0:  # opportunistic cleanup of idle clients
            for k in [k for k, v in self._hits.items() if not v or now - v[-1] > WINDOW_SECONDS]:
                self._hits.pop(k, None)

        if len(hits) >= limit:
            retry_after = max(1, int(WINDOW_SECONDS - (now - hits[0])))
            return JSONResponse(
                {"detail": "Too many requests", "code": "rate_limited"},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        hits.append(now)
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, limit - len(hits)))
        return response
