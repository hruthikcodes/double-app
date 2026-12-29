import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.models.enums import BusinessCategory, BusinessStatus, PricingPlan
from app.schemas.auth import Email, Name, OptionalPhone, Password
from app.schemas.common import ORMModel
from app.schemas.geo import LocalityOut

_GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def _gstin(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    v = value.strip().upper()
    if not _GSTIN_RE.match(v):
        raise ValueError("GSTIN should look like 36AABCU9603R1ZM (15 characters).")
    return v


def _url(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    v = value.strip()
    if not re.match(r"^https?://[^\s]+$", v):
        raise ValueError("Enter a full link starting with https://")
    return v


Gstin = Annotated[str | None, AfterValidator(_gstin)]
Url = Annotated[str | None, Field(max_length=500), AfterValidator(_url)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
LongText = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=2000)]


class BusinessIn(BaseModel):
    name: ShortText
    category: BusinessCategory
    description: LongText = None
    logo_url: Url = None
    gstin: Gstin = None


class BusinessUpdate(BaseModel):
    name: ShortText | None = None
    category: BusinessCategory | None = None
    description: LongText = None
    logo_url: Url = None
    gstin: Gstin = None


class BranchIn(BaseModel):
    name: ShortText
    address: Address
    locality_id: uuid.UUID


class BranchUpdate(BaseModel):
    name: ShortText | None = None
    address: Address | None = None
    locality_id: uuid.UUID | None = None
    is_active: bool | None = None


class BranchOut(ORMModel):
    id: uuid.UUID
    business_id: uuid.UUID
    name: str
    address: str
    locality: LocalityOut
    pricing_plan: PricingPlan
    is_active: bool
    created_at: datetime


class BusinessOut(ORMModel):
    id: uuid.UUID
    owner_user_id: uuid.UUID
    name: str
    category: BusinessCategory
    description: str | None
    logo_url: str | None
    gstin: str | None
    status: BusinessStatus
    created_at: datetime
    branches: list[BranchOut]


class StaffIn(BaseModel):
    email: Email
    full_name: Name
    password: Password
    branch_ids: list[uuid.UUID] = Field(min_length=1)


class StaffUpdate(BaseModel):
    full_name: Name | None = None
    branch_ids: list[uuid.UUID] | None = Field(default=None, min_length=1)
    is_active: bool | None = None
    password: Password | None = None


class StaffOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    last_login_at: datetime | None
    branch_ids: list[uuid.UUID]


class AdminBusinessCreate(BaseModel):
    """For managed campaigns: the NextBanyan team sets up a business that contacted them."""

    owner_email: Email
    owner_name: Name
    owner_phone: OptionalPhone = None
    business: BusinessIn
    branch: BranchIn


class AdminBusinessCreated(BaseModel):
    business: BusinessOut
    owner_email: str
    temporary_password: str


class AdminBusinessListItem(BaseModel):
    id: uuid.UUID
    name: str
    category: BusinessCategory
    status: BusinessStatus
    owner_email: str
    owner_name: str
    branch_count: int
    campaign_count: int
    created_at: datetime


class BusinessStatusUpdate(BaseModel):
    status: BusinessStatus


class PricingPlanUpdate(BaseModel):
    pricing_plan: PricingPlan
