from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.db import check_db

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> JSONResponse:
    db_ok = check_db()
    return JSONResponse(
        {"status": "ok" if db_ok else "degraded", "db": "ok" if db_ok else "error"},
        status_code=200 if db_ok else 503,
    )
