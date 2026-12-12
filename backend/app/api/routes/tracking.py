"""Tracking links: /r/<code> counts the click and sends the visitor on to the brand's page.

Nginx and the Vite dev server forward /r/* here, so links stay short: PUBLIC_BASE_URL/r/<code>.
"""

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from app.api.deps import DbSession, client_ip
from app.core.config import get_settings
from app.services import launch_tracking

router = APIRouter(tags=["tracking"])

VISITOR_MAX_AGE = 365 * 24 * 3600


@router.get("/r/{code}", include_in_schema=False)
def follow_link(code: str, request: Request, db: DbSession) -> RedirectResponse:
    booking = launch_tracking.booking_for_code(db, code)
    if booking is None:
        return RedirectResponse(get_settings().public_base_url, status_code=302)
    visitor = request.cookies.get(launch_tracking.VISITOR_COOKIE)
    launch_tracking.record_click(
        db,
        booking,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        visitor_id=visitor,
    )
    db.commit()
    response = RedirectResponse(launch_tracking.destination(booking), status_code=302)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    if not visitor:
        settings = get_settings()
        response.set_cookie(
            launch_tracking.VISITOR_COOKIE,
            launch_tracking.new_visitor_id(),
            max_age=VISITOR_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
            path="/",
        )
    return response
