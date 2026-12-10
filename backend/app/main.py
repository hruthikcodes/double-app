"""FastAPI application factory."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from app.api.routes import health
from app.core.config import get_settings
from app.core.errors import AppError, install_error_handlers


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    app = FastAPI(
        title="Double API",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    app.include_router(health.router)

    if settings.docs_mode != "off":

        @app.get("/api/openapi.json", include_in_schema=False)
        def openapi_json() -> JSONResponse:
            if settings.docs_mode != "public":
                raise AppError(404, "not_found", "Not found.")
            return JSONResponse(app.openapi())

        @app.get("/api/docs", include_in_schema=False)
        def docs() -> HTMLResponse:
            if settings.docs_mode != "public":
                raise AppError(404, "not_found", "Not found.")
            return get_swagger_ui_html(openapi_url="/api/openapi.json", title="Double API docs")

    return app


app = create_app()
