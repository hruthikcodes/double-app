from fastapi import APIRouter, Request, Response, status

from app.api.deps import ACCESS_COOKIE, REFRESH_COOKIE, CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import limiter
from app.schemas.auth import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    MeOut,
    ResetPasswordIn,
    SignupIn,
    UpdateAccountIn,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

ACCESS_PATH = "/api"
REFRESH_PATH = "/api/v1/auth"


def set_session_cookies(response: Response, access: str, refresh: str) -> None:
    s = get_settings()
    common = {
        "httponly": True,
        "secure": s.cookie_secure,
        "samesite": "lax",
        "domain": s.cookie_domain,
    }
    response.set_cookie(
        ACCESS_COOKIE, access, max_age=s.access_token_minutes * 60, path=ACCESS_PATH, **common
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=s.refresh_token_days * 86400,
        path=REFRESH_PATH,
        **common,
    )


def clear_session_cookies(response: Response) -> None:
    s = get_settings()
    for name, path in ((ACCESS_COOKIE, ACCESS_PATH), (REFRESH_COOKIE, REFRESH_PATH)):
        response.delete_cookie(
            name,
            path=path,
            domain=s.cookie_domain,
            secure=s.cookie_secure,
            httponly=True,
            samesite="lax",
        )


def _ua(request: Request) -> str | None:
    return request.headers.get("user-agent")


@router.post("/signup", response_model=MeOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute;30/hour")
def signup(request: Request, response: Response, body: SignupIn, db: DbSession) -> MeOut:
    user = auth_service.signup(db, body)
    user.last_login_at = None
    access, refresh, _ = auth_service.issue_tokens(db, user, user_agent=_ua(request))
    db.commit()
    set_session_cookies(response, access, refresh)
    return auth_service.build_me(db, user)


@router.post("/login", response_model=MeOut)
@limiter.limit("10/minute;100/hour")
def login(request: Request, response: Response, body: LoginIn, db: DbSession) -> MeOut:
    user = auth_service.authenticate(db, body.email, body.password)
    access, refresh, _ = auth_service.issue_tokens(db, user, user_agent=_ua(request))
    db.commit()
    set_session_cookies(response, access, refresh)
    return auth_service.build_me(db, user)


@router.post("/refresh", response_model=MeOut)
@limiter.limit("60/minute")
def refresh(request: Request, response: Response, db: DbSession) -> MeOut:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise AppError(401, "unauthorized", "Please log in to continue.")
    user, access, new_refresh = auth_service.rotate_refresh(db, raw, _ua(request))
    set_session_cookies(response, access, new_refresh)
    return auth_service.build_me(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DbSession) -> Response:
    auth_service.logout(db, request.cookies.get(REFRESH_COOKIE))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookies(response)
    return response


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser, db: DbSession) -> MeOut:
    return auth_service.build_me(db, user)


@router.patch("/me", response_model=MeOut)
def update_me(body: UpdateAccountIn, user: CurrentUser, db: DbSession) -> MeOut:
    if body.full_name is not None:
        user.full_name = body.full_name
    if "phone" in body.model_fields_set:
        user.phone = body.phone
    db.commit()
    return auth_service.build_me(db, user)


@router.post("/change-password", response_model=MeOut)
@limiter.limit("10/minute")
def change_password(
    request: Request,
    response: Response,
    body: ChangePasswordIn,
    user: CurrentUser,
    db: DbSession,
) -> MeOut:
    auth_service.change_password(db, user, body.current_password, body.new_password)
    # All other sessions are signed out; this one gets fresh tokens.
    access, refresh, _ = auth_service.issue_tokens(db, user, user_agent=_ua(request))
    db.commit()
    set_session_cookies(response, access, refresh)
    return auth_service.build_me(db, user)


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("5/minute;20/hour")
def forgot_password(request: Request, body: ForgotPasswordIn, db: DbSession) -> dict[str, str]:
    auth_service.request_password_reset(db, body.email)
    return {
        "message": "If an account exists for that email, a reset link has been prepared. "
        "Email isn't set up yet, so the NextBanyan team will send it to you."
    }


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("10/minute")
def reset_password(request: Request, body: ResetPasswordIn, db: DbSession) -> Response:
    auth_service.reset_password(db, body.token, body.new_password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
