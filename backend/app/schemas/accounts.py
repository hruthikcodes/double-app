"""What admins see and do about people's accounts."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.models.enums import BusinessStatus, Role, VerificationStatus
from app.schemas.auth import Email, Name, OptionalPhone
from app.schemas.common import ORMModel

OwnPassword = Annotated[str | None, Field(max_length=128)]  # the admin's, for what matters most


class AccountListItem(ORMModel):
    id: uuid.UUID
    full_name: str
    email: str
    phone: str | None
    role: Role
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    belongs_to: str | None = None  # their business, @handle or the business they work for


class DeviceOut(BaseModel):
    """A device that's logged in to an account."""

    name: str
    since: datetime
    last_used_at: datetime


class AccountBusiness(ORMModel):
    id: uuid.UUID
    name: str
    status: BusinessStatus


class AccountCreator(ORMModel):
    id: uuid.UUID
    handle: str
    verification_status: VerificationStatus


class AccountBranch(BaseModel):
    id: uuid.UUID
    name: str
    business_id: uuid.UUID
    business_name: str


class AccountOut(AccountListItem):
    is_you: bool
    email_confirmed: bool
    email_updates: bool
    whatsapp_updates: bool
    login_paused_until: datetime | None  # after too many wrong passwords
    devices: list[DeviceOut]
    business: AccountBusiness | None
    creator: AccountCreator | None
    branches: list[AccountBranch]


class AccountIn(BaseModel):
    role: Role
    full_name: Name
    email: Email
    phone: OptionalPhone = None
    branch_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)  # for staff
    your_password: OwnPassword = None  # to add another admin


class AccountCreated(BaseModel):
    account: AccountOut
    temporary_password: str  # shown once


class AccountUpdate(BaseModel):
    full_name: Name | None = None
    phone: OptionalPhone = None
    email: Email | None = None
    your_password: OwnPassword = None  # to change the email


class AccountStatus(BaseModel):
    is_active: bool
    reason: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=300)] = None


class ConfirmIn(BaseModel):
    your_password: OwnPassword = None


class PasswordLink(BaseModel):
    url: str
    expires_at: datetime


class MessageIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class AnnouncementIn(MessageIn):
    """A message to everyone, or to everyone with one role."""

    role: Literal[Role.business_owner, Role.business_staff, Role.influencer] | None = None
    your_password: OwnPassword = None


class AnnouncementOut(BaseModel):
    people: int  # who got it
