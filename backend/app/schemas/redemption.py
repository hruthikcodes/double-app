import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.models.enums import CodeStatus, PricingPlan, RedemptionStatus

CodeText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=20)]
BillNumber = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class RedeemBranch(BaseModel):
    id: uuid.UUID
    name: str
    business_id: uuid.UUID
    business_name: str
    locality_name: str


class LookupIn(BaseModel):
    branch_id: uuid.UUID
    code: CodeText


class LookupOut(BaseModel):
    code: str
    code_status: CodeStatus
    issued_at: datetime
    expires_at: datetime
    business_name: str
    campaign_title: str
    offer_text: str
    terms: str | None
    influencer_handle: str
    influencer_name: str
    min_bill_paise: int | None
    commission_bps: int


class RedeemIn(BaseModel):
    branch_id: uuid.UUID
    code: CodeText
    bill_number: BillNumber
    bill_amount_paise: Annotated[int, Field(gt=0, le=10_000_000_000)]


class RedemptionOut(BaseModel):
    id: uuid.UUID
    code: str
    deal_id: uuid.UUID
    campaign_id: uuid.UUID
    campaign_title: str
    business_name: str
    branch_id: uuid.UUID
    branch_name: str
    influencer_handle: str
    redeemed_by_name: str | None
    bill_number: str
    bill_amount_paise: int
    commission_bps: int
    commission_paise: int
    double_fee_paise: int
    pricing_plan: PricingPlan
    status: RedemptionStatus
    flag_reasons: list[str]
    code_issued_at: datetime
    created_at: datetime
    verified_at: datetime | None
    refunded_at: datetime | None
    rejected_at: datetime | None
    refund_deadline: datetime
    can_refund: bool
    notes: str | None


class RefundIn(BaseModel):
    note: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=500)] = None


class ReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    note: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=500)] = None


class VerifyResult(BaseModel):
    verified: int
    expired_codes: int
    campaigns_recomputed: int
    launch_offers_expired: int = 0
    launch_bonuses_decided: int = 0
    launch_reminders_sent: int = 0
