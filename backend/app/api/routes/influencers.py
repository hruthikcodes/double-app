import uuid

from fastapi import APIRouter, File, Query, Request, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import (
    AccountHolder,
    CurrentUser,
    DbSession,
    InfluencerOrAdmin,
    InfluencerUser,
    OptionalUser,
    client_ip,
)
from app.core import storage
from app.core.config import get_settings
from app.core.errors import AppError, forbidden, not_found
from app.core.rate_limit import limiter
from app.core.validators import normalize_handle
from app.models import InfluencerProfile, PortfolioImage
from app.models.enums import VerificationStatus
from app.schemas.influencer import (
    AudienceIn,
    HandleAvailability,
    InfluencerProfileIn,
    InfluencerProfileOut,
    InfluencerProfileUpdate,
    InstagramLoginIn,
    LoginPage,
)
from app.services import access, instagram_accounts
from app.services import influencers as svc

router = APIRouter(prefix="/influencers", tags=["influencers"])


@router.get("/handle-available", response_model=HandleAvailability)
def handle_available(
    user: CurrentUser, db: DbSession, handle: str = Query(max_length=40)
) -> HandleAvailability:
    try:
        normalized = normalize_handle(handle)
    except ValueError as exc:
        raise AppError(422, "validation_error", str(exc)) from exc
    mine = db.query(InfluencerProfile.id).filter(InfluencerProfile.user_id == user.id).scalar()
    return HandleAvailability(
        handle=normalized, available=svc.handle_available(db, normalized, exclude=mine)
    )


@router.post("/me", response_model=InfluencerProfileOut, status_code=status.HTTP_201_CREATED)
def create_profile(
    body: InfluencerProfileIn, request: Request, user: InfluencerUser, db: DbSession
) -> InfluencerProfileOut:
    profile = svc.create_profile(db, user, body, client_ip(request))
    db.commit()
    return svc.profile_out(db, profile)


@router.get("/me", response_model=InfluencerProfileOut)
def get_profile(user: InfluencerUser, db: DbSession) -> InfluencerProfileOut:
    return svc.profile_out(db, access.my_influencer_profile(db, user))


@router.patch("/me", response_model=InfluencerProfileOut)
def update_profile(
    body: InfluencerProfileUpdate, request: Request, user: InfluencerUser, db: DbSession
) -> InfluencerProfileOut:
    profile = access.my_influencer_profile(db, user, lock=True)
    svc.update_profile(db, profile, body, user, client_ip(request))
    db.commit()
    return svc.profile_out(db, profile)


@router.post("/me/instagram/start", response_model=LoginPage)
@limiter.limit("10/minute")
def start_instagram(
    request: Request, user: InfluencerUser, _: AccountHolder, db: DbSession
) -> LoginPage:
    return LoginPage(url=instagram_accounts.start(db, user))


@router.post("/me/instagram", response_model=InfluencerProfileOut)
@limiter.limit("10/minute")
def connect_instagram(
    request: Request,
    body: InstagramLoginIn,
    user: InfluencerUser,
    _: AccountHolder,
    db: DbSession,
) -> InfluencerProfileOut:
    """They're back from logging in on instagram.com."""
    profile = instagram_accounts.finish(db, user, body.code, body.state, client_ip(request))
    db.commit()
    return svc.profile_out(db, profile)


@router.delete("/me/instagram", response_model=InfluencerProfileOut)
def disconnect_instagram(
    request: Request, user: InfluencerUser, db: DbSession
) -> InfluencerProfileOut:
    profile = access.my_influencer_profile(db, user, lock=True)
    instagram_accounts.disconnect(db, profile, user, client_ip(request))
    db.commit()
    return svc.profile_out(db, profile)


@router.put("/me/audience", response_model=InfluencerProfileOut)
def set_audience(
    body: AudienceIn, request: Request, user: InfluencerUser, db: DbSession
) -> InfluencerProfileOut:
    profile = access.my_influencer_profile(db, user, lock=True)
    svc.set_audience(db, profile, body, user, client_ip(request))
    db.commit()
    db.refresh(profile)
    return svc.profile_out(db, profile)


@router.post("/me/insights", response_model=InfluencerProfileOut)
def upload_insights(
    user: InfluencerUser, db: DbSession, file: UploadFile = File(...)
) -> InfluencerProfileOut:
    profile = access.my_influencer_profile(db, user, lock=True)
    data = file.file.read(get_settings().max_upload_bytes + 1)
    svc.upload_insights(db, profile, data, user)
    db.commit()
    return svc.profile_out(db, profile)


@router.post("/me/portfolio", response_model=InfluencerProfileOut)
def add_portfolio(
    user: InfluencerUser, db: DbSession, files: list[UploadFile] = File(...)
) -> InfluencerProfileOut:
    """Designers: add samples of their work."""
    profile = access.my_influencer_profile(db, user, lock=True)
    limit = get_settings().max_upload_bytes
    images = [f.file.read(limit + 1) for f in files[: svc.PORTFOLIO_MAX + 1] if f.filename]
    svc.add_portfolio(db, profile, images, user)
    db.commit()
    return svc.profile_out(db, profile)


@router.delete("/me/portfolio/{image_id}", response_model=InfluencerProfileOut)
def remove_portfolio_image(
    image_id: uuid.UUID, user: InfluencerUser, db: DbSession
) -> InfluencerProfileOut:
    profile = access.my_influencer_profile(db, user, lock=True)
    svc.remove_portfolio_image(db, profile, image_id, user)
    db.commit()
    return svc.profile_out(db, profile)


@router.get("/{profile_id}/portfolio/{image_id}")
def get_portfolio_image(
    profile_id: uuid.UUID, image_id: uuid.UUID, user: OptionalUser, db: DbSession
) -> FileResponse:
    """A verified designer's work is public; before that only they and the team can see it."""
    image = db.get(PortfolioImage, image_id)
    profile = db.get(InfluencerProfile, profile_id)
    if image is None or profile is None or image.influencer_id != profile.id:
        raise not_found("Image")
    public = profile.is_designer and profile.verification_status == VerificationStatus.verified
    if not public and (user is None or not (access.is_admin(user) or profile.user_id == user.id)):
        raise not_found("Image")
    path = storage.resolve(image.path)
    return FileResponse(
        path,
        media_type=storage.MEDIA_TYPES.get(path.suffix.lstrip("."), "application/octet-stream"),
        headers={
            "Cache-Control": "private, max-age=3600" if public else "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )


@router.get("/{profile_id}/insights")
def get_insights(profile_id: uuid.UUID, user: InfluencerOrAdmin, db: DbSession) -> FileResponse:
    profile = db.get(InfluencerProfile, profile_id)
    if profile is None:
        raise not_found("Profile")
    if not access.is_admin(user) and profile.user_id != user.id:
        raise forbidden("You can only view your own insights screenshot.")
    if not profile.insights_screenshot_path:
        raise not_found("Screenshot")
    path = storage.resolve(profile.insights_screenshot_path)
    return FileResponse(
        path,
        media_type=storage.MEDIA_TYPES.get(path.suffix.lstrip("."), "application/octet-stream"),
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )
