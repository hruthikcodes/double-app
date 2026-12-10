import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.models.enums import CodeStatus


class OfferBranch(BaseModel):
    name: str
    address: str
    locality_name: str
    city_name: str


class OfferInfluencer(BaseModel):
    handle: str
    display_name: str
    avatar_url: str | None
    platform: str


class OfferBusiness(BaseModel):
    name: str
    category: str
    logo_url: str | None


class OfferOut(BaseModel):
    """Everything the public offer page shows. No commission or money details."""

    slug: str
    title: str
    offer_text: str
    terms: str | None
    business: OfferBusiness
    branches: list[OfferBranch]
    influencer: OfferInfluencer
    starts_at: datetime
    ends_at: datetime
    code_expiry_hours: int
    require_phone: bool
    min_bill_paise: int | None
    available: bool
    unavailable_reason: str | None
    message: str | None


class IssueCodeIn(BaseModel):
    phone: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=20)] = None


class IssuedCodeOut(BaseModel):
    code: str
    status: CodeStatus
    issued_at: datetime
    expires_at: datetime
    redeemed_at: datetime | None = None


class CodeStatusOut(BaseModel):
    code: str
    status: CodeStatus
    expires_at: datetime
    redeemed_at: datetime | None


class OfferCodeRef(BaseModel):
    id: uuid.UUID
    code: str
