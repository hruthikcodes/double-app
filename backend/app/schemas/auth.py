import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints

from app.core.validators import normalize_indian_phone
from app.models.enums import (
    AccountType,
    BusinessCategory,
    BusinessStatus,
    Role,
    VerificationStatus,
)
from app.schemas.common import ORMModel
from app.schemas.updates import UpdatesOut

Password = Annotated[str, Field(min_length=8, max_length=128)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
OptionalPhone = Annotated[
    str | None, AfterValidator(lambda v: normalize_indian_phone(v) if v else None)
]


def _lower(v: str) -> str:
    return v.strip().lower()


Email = Annotated[EmailStr, AfterValidator(_lower)]


class SignupIn(BaseModel):
    email: Email
    password: Password
    full_name: Name
    role: Literal["business_owner", "influencer"]
    phone: OptionalPhone = None


class LoginIn(BaseModel):
    email: Email
    password: Annotated[str, Field(min_length=1, max_length=128)]


class ChangePasswordIn(BaseModel):
    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Password


class ForgotPasswordIn(BaseModel):
    email: Email


class ResetPasswordIn(BaseModel):
    token: Annotated[str, Field(min_length=10, max_length=200)]
    new_password: Password


class UpdateAccountIn(BaseModel):
    full_name: Name | None = None
    phone: OptionalPhone = None


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class BusinessBrief(ORMModel):
    id: uuid.UUID
    name: str
    category: BusinessCategory
    status: BusinessStatus
    branch_count: int = 0


class InfluencerBrief(ORMModel):
    id: uuid.UUID
    handle: str
    display_name: str
    account_type: AccountType
    verification_status: VerificationStatus
    submitted_at: datetime | None
    has_audience: bool = False


class StaffBranchBrief(BaseModel):
    id: uuid.UUID
    name: str
    business_id: uuid.UUID
    business_name: str
    locality_name: str


class OpenedBy(BaseModel):
    """The admin who has this account open, and until when."""

    name: str
    until: datetime


class MeOut(BaseModel):
    user: UserOut
    business: BusinessBrief | None = None
    influencer: InfluencerBrief | None = None
    staff_branches: list[StaffBranchBrief] = []
    unread_notifications: int = 0
    updates: UpdatesOut = UpdatesOut()
    opened_by: OpenedBy | None = None
