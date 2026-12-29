"""Codes and bills, for the NextBanyan team."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.models.enums import CodeStatus, RedemptionStatus
from app.schemas.redemption import BillNumber

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class CodeOut(BaseModel):
    id: uuid.UUID
    code: str
    status: CodeStatus
    issued_at: datetime
    expires_at: datetime
    redeemed_at: datetime | None
    deal_id: uuid.UUID
    campaign_id: uuid.UUID
    campaign_title: str
    business_name: str
    influencer_handle: str
    bill_amount_paise: int | None  # once it's used
    bill_status: RedemptionStatus | None


class ReasonIn(BaseModel):
    reason: Reason


class BillCorrection(BaseModel):
    """What was typed wrong at the counter. The code and commission rate stay as they were."""

    bill_number: BillNumber | None = None
    bill_amount_paise: Annotated[int | None, Field(gt=0, le=10_000_000_000)] = None
    reason: Reason
