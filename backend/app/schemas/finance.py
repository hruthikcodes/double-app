import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.models.enums import InvoiceStatus

Period = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]


class PayoutIn(BaseModel):
    business_id: uuid.UUID | None = None  # required for admins
    influencer_id: uuid.UUID
    period: Period
    amount_paise: Annotated[int, Field(gt=0, le=10_000_000_000)]
    reference: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    paid_at: AwareDatetime | None = None
    note: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=500)] = None


class PayoutOut(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    business_name: str
    influencer_id: uuid.UUID
    influencer_handle: str
    influencer_name: str
    period: str
    amount_paise: int
    reference: str
    paid_at: datetime
    recorded_by_name: str | None
    influencer_confirmed_at: datetime | None
    note: str | None
    created_at: datetime


class InfluencerBalance(BaseModel):
    influencer_id: uuid.UUID
    handle: str
    display_name: str
    earned_paise: int
    paid_paise: int
    confirmed_paise: int
    outstanding_paise: int


class StatementRow(BaseModel):
    influencer_id: uuid.UUID
    handle: str
    display_name: str
    verified_bills: int
    sales_paise: int
    commission_paise: int
    paid_for_period_paise: int


class Statement(BaseModel):
    business_id: uuid.UUID
    business_name: str
    period: str
    rows: list[StatementRow]
    verified_bills: int
    sales_paise: int
    commission_paise: int
    paid_for_period_paise: int
    payouts: list[PayoutOut]
    balances: list[InfluencerBalance]


class InvoiceCreate(BaseModel):
    business_id: uuid.UUID
    period: Period | None = None
    campaign_id: uuid.UUID | None = None
    notes: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=1000)] = None

    @model_validator(mode="after")
    def _scope(self) -> "InvoiceCreate":
        if self.period is None and self.campaign_id is None:
            raise ValueError("Choose a month, a campaign, or both.")
        return self


class InvoiceLine(BaseModel):
    campaign_id: uuid.UUID
    campaign_title: str
    verified_bills: int
    fee_per_bill_paise: int
    amount_paise: int
    capped: bool


class InvoiceOut(BaseModel):
    id: uuid.UUID
    number: str
    business_id: uuid.UUID
    business_name: str
    business_gstin: str | None
    campaign_id: uuid.UUID | None
    period: str | None
    line_items: list[InvoiceLine]
    subtotal_paise: int
    tax_bps: int
    tax_paise: int
    total_paise: int
    status: InvoiceStatus
    issued_at: datetime | None
    paid_at: datetime | None
    voided_at: datetime | None
    notes: str | None
    tax_note: str
    created_at: datetime


class InvoiceListItem(BaseModel):
    id: uuid.UUID
    number: str
    business_id: uuid.UUID
    business_name: str
    period: str | None
    campaign_id: uuid.UUID | None
    total_paise: int
    status: InvoiceStatus
    issued_at: datetime | None
    paid_at: datetime | None
    created_at: datetime


def lines_from_json(raw: list[Any]) -> list[InvoiceLine]:
    return [InvoiceLine.model_validate(item) for item in raw]
