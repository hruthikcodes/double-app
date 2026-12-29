from fastapi import APIRouter, BackgroundTasks, Request, Response, status

from app.api.deps import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    AccountHolder,
    CurrentUser,
    DbSession,
    client_ip,
)
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import limiter
from app.models import User
from app.schemas.auth import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    MeOut,
    ResetPasswordIn,
    SignupIn,
    UpdateAccountIn,
)
from app.schemas.common import Message
from app.schemas.updates import ChatLink, LinkTokenIn, UpdatesIn
from app.services import auth as auth_service
from app.services import mailer, updates

router = APIRouter(prefix="/auth", tags=["auth"])

DEVICE_COOKIE = "double_device"
ACCESS_PATH = "/api"
REFRESH_PATH = "/api/v1/auth"


def set_access_cookie(response: Response, access: str, max_age: int) -> None:
    s = get_settings()
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        max_age=max_age,
        path=ACCESS_PATH,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        domain=s.cookie_domain,
    )


def set_session_cookies(response: Response, access: str, refresh: str) -> None:
    s = get_settings()
    set_access_cookie(response, access, s.access_token_minutes * 60)
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=s.refresh_token_days * 86400,
        path=REFRESH_PATH,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        domain=s.cookie_domain,
    )


def remember_device(response: Response, user: User) -> None:
    s = get_settings()
    response.set_cookie(
        DEVICE_COOKIE,
        auth_service.device_token(user),
        max_age=int(auth_service.KNOWN_DEVICE_FOR.total_seconds()),
        path=REFRESH_PATH,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        domain=s.cookie_domain,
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
def signup(
    request: Request,
    response: Response,
    body: SignupIn,
    db: DbSession,
    background: BackgroundTasks,
) -> MeOut:
    user = auth_service.signup(db, body, client_ip(request))
    user.last_login_at = None
    access, refresh, _ = auth_service.issue_tokens(db, user, user_agent=_ua(request))
    db.commit()
    if mailer.enabled():
        background.add_task(mailer.send_quietly, updates.confirmation_email(user))
    set_session_cookies(response, access, refresh)
    return auth_service.build_me(db, user)


@router.post("/login", response_model=MeOut)
@limiter.limit("10/minute;100/hour")
def login(request: Request, response: Response, body: LoginIn, db: DbSession) -> MeOut:
    user = auth_service.authenticate(
        db,
        body.email,
        body.password,
        device=request.cookies.get(DEVICE_COOKIE),
        ip=client_ip(request),
        user_agent=_ua(request),
    )
    access, refresh, _ = auth_service.issue_tokens(db, user, user_agent=_ua(request))
    db.commit()
    set_session_cookies(response, access, refresh)
    remember_device(response, user)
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
    auth_service.logout(db, request.cookies.get(REFRESH_COOKIE), client_ip(request))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookies(response)
    return response


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser, db: DbSession) -> MeOut:
    return auth_service.build_me(db, user)


@router.patch("/me", response_model=MeOut)
def update_me(body: UpdateAccountIn, request: Request, user: CurrentUser, db: DbSession) -> MeOut:
    values = body.model_dump(exclude_unset=True)
    if values.get("full_name", "") is None:
        del values["full_name"]
    auth_service.update_account(db, user, values, user, client_ip(request))
    db.commit()
    return auth_service.build_me(db, user)


@router.patch("/me/updates", response_model=MeOut)
def switch_updates(body: UpdatesIn, request: Request, user: AccountHolder, db: DbSession) -> MeOut:
    """Turn email or WhatsApp updates on or off."""
    updates.set_switches(
        db, user, email_on=body.email_on, whatsapp_on=body.whatsapp_on, ip=client_ip(request)
    )
    db.commit()
    return auth_service.build_me(db, user)


@router.post("/me/confirm-email", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("2/minute;6/hour")
def send_confirmation(request: Request, user: CurrentUser, background: BackgroundTasks) -> Message:
    if not mailer.enabled():
        raise AppError(409, "email_off", "Email updates aren't available yet.")
    if user.email_verified_at is None:
        background.add_task(mailer.send_quietly, updates.confirmation_email(user))
    return Message(message=f"We've sent a link to {user.email}. Open it to confirm your email.")


@router.post("/confirm-email", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("20/minute")
def confirm_email(request: Request, body: LinkTokenIn, db: DbSession) -> Response:
    updates.confirm_email(db, body.token)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/whatsapp", response_model=ChatLink)
@limiter.limit("10/minute")
def connect_whatsapp(request: Request, user: AccountHolder, db: DbSession) -> ChatLink:
    """A link that opens WhatsApp with a code. Sending that message links the number."""
    url = updates.start_whatsapp(db, user)
    db.commit()
    return ChatLink(url=url)


@router.delete("/me/whatsapp", response_model=MeOut)
def disconnect_whatsapp(request: Request, user: CurrentUser, db: DbSession) -> MeOut:
    updates.disconnect_whatsapp(db, user, client_ip(request))
    db.commit()
    return auth_service.build_me(db, user)


@router.post("/change-password", response_model=MeOut)
@limiter.limit("10/minute")
def change_password(
    request: Request,
    response: Response,
    body: ChangePasswordIn,
    user: AccountHolder,
    db: DbSession,
) -> MeOut:
    auth_service.change_password(
        db, user, body.current_password, body.new_password, client_ip(request)
    )
    # All other sessions are signed out; this one gets fresh tokens.
    access, refresh, _ = auth_service.issue_tokens(db, user, user_agent=_ua(request))
    db.commit()
    set_session_cookies(response, access, refresh)
    return auth_service.build_me(db, user)


@router.post("/forgot-password", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("5/minute;20/hour")
def forgot_password(
    request: Request, body: ForgotPasswordIn, db: DbSession, background: BackgroundTasks
) -> Message:
    email = auth_service.request_password_reset(db, body.email, client_ip(request))
    db.commit()
    if email is not None:
        background.add_task(mailer.send_quietly, email)
    if mailer.enabled():
        next_step = "we've sent it a link to choose a new password. Check your spam folder too."
    else:
        next_step = "the NextBanyan team will check it's you and send you a reset link."
    return Message(message=f"If an account exists for that email, {next_step}")


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("10/minute")
def reset_password(request: Request, body: ResetPasswordIn, db: DbSession) -> Response:
    auth_service.reset_password(db, body.token, body.new_password, client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
