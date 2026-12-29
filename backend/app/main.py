"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api.deps import get_optional_user
from app.api.router import api_router
from app.api.routes import health
from app.core.config import get_settings
from app.core.db import session_factory
from app.core.errors import AppError, install_error_handlers
from app.core.rate_limit import limiter, rate_limit_handler
from app.jobs import deliver
from app.models.enums import Role


def _docs_allowed(request: Request) -> bool:
    mode = get_settings().docs_mode
    if mode == "public":
        return True
    if mode == "off":
        return False
    with session_factory()() as db:
        user = get_optional_user(request, db)
        return user is not None and user.role == Role.admin


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    stop_updates = deliver.start()
    yield
    if stop_updates is not None:
        stop_updates()


# The browser refuses these files if they ever differ from the ones checked here (`integrity`).
SWAGGER = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.36.0"
DOCS_PAGE = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NextBanyan API docs</title>
<link rel="stylesheet" href="{SWAGGER}/swagger-ui.css" crossorigin="anonymous"
  integrity="sha384-z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc">
</head>
<body>
<div id="swagger-ui"></div>
<script src="{SWAGGER}/swagger-ui-bundle.js" crossorigin="anonymous"
  integrity="sha384-fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+"></script>
<script>SwaggerUIBundle({{ url: "/api/openapi.json", dom_id: "#swagger-ui" }});</script>
</body>
</html>"""


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    app = FastAPI(
        title="NextBanyan API",
        version="0.1.0",
        description="Local influencer promotions with one-time codes and verified sales.",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=_lifespan,
    )
    install_error_handlers(app)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    app.include_router(health.router)
    app.include_router(api_router)

    @app.get("/api/openapi.json", include_in_schema=False)
    def openapi_json(request: Request) -> JSONResponse:
        if not _docs_allowed(request):
            raise AppError(404, "not_found", "Not found.")
        return JSONResponse(app.openapi())

    @app.get("/api/docs", include_in_schema=False)
    def docs(request: Request) -> HTMLResponse:
        if not _docs_allowed(request):
            raise AppError(404, "not_found", "Not found.")
        return HTMLResponse(DOCS_PAGE)

    return app


app = create_app()
