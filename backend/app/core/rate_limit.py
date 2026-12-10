"""slowapi limiter. Storage is per-process memory, so with N Uvicorn workers the effective limit is
up to N× the configured value; the most important limits (code issuing) are also enforced in the
database, and Nginx adds a shared per-IP limit in production."""

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import get_settings
from app.core.errors import error_body

limiter = Limiter(
    key_func=get_remote_address,
    enabled=get_settings().rate_limit_enabled,
    storage_uri="memory://",
    headers_enabled=False,
)


def rate_limit_handler(_: Request, exc: Exception) -> JSONResponse:
    detail = str(exc.detail) if isinstance(exc, RateLimitExceeded) else ""
    return JSONResponse(
        error_body(
            "rate_limited",
            "Too many attempts. Please wait a little and try again.",
            {"limit": detail} if detail else None,
        ),
        status_code=429,
        headers={"Retry-After": "60"},
    )
