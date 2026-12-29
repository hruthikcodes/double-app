import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, EmailStr, StringConstraints

from app.models.enums import LeadStatus

Short = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=120)]


class SettingOut(BaseModel):
    key: str
    value: int
    default: int
    minimum: int
    maximum: int
    label: str
    help: str


class ConnectionOut(BaseModel):
    """An outside service the platform can use."""

    key: str
    is_on: bool
    is_test: bool = False  # set up with test keys, which move no real money
    problem: str | None = None  # the last error, until it works again


class SettingsUpdate(BaseModel):
    values: dict[str, int]


class AuditEntry(BaseModel):
    id: uuid.UUID
    created_at: datetime
    actor_name: str | None
    actor_email: str | None
    action: str
    entity_type: str
    entity_id: str | None
    data: dict[str, Any]
    ip: str | None


class LeadIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    email: EmailStr
    phone: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=20)] = None
    business_name: Short = None
    city: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=80)] = None
    message: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=2000)] = None


class LeadOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    phone: str | None
    business_name: str | None
    city: str | None
    message: str | None
    status: LeadStatus
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class LeadUpdate(BaseModel):
    status: LeadStatus | None = None
    notes: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=2000)] = None
