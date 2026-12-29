"""All money across the platform, for the NextBanyan team."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.models.enums import PaymentStatus
from app.schemas.common import Page
from app.schemas.records import Reason

MoneyKind = Literal[
    "received",  # a brand paid us for a Launch Campaign
    "returned",  # we paid some of that back
    "invoice",  # a business paid our invoice for per-bill fees
    "page",  # we paid a page for a Launch Campaign
    "creator",  # a business paid a creator itself: only recorded here
]


class MoneyMovement(BaseModel):
    id: uuid.UUID
    kind: MoneyKind
    at: datetime
    amount_paise: int
    business_id: uuid.UUID
    business_name: str
    handle: str | None  # who got it, when it's a creator or page
    about: str  # the campaign, invoice number or month
    reference: str | None
    confirmed_at: datetime | None  # by whoever got it
    link: str


class MoneyPage(Page[MoneyMovement]):
    totals: dict[MoneyKind, int]


class UndoIn(BaseModel):
    reason: Reason


class OwedRow(BaseModel):
    """What one business still has to pay, or be billed for."""

    business_id: uuid.UUID
    business_name: str
    commission_paise: int  # to creators
    invoices_paise: int  # to us
    unbilled_fees_paise: int  # verified bills that aren't on an invoice yet


class OnlinePaymentRow(BaseModel):
    id: uuid.UUID
    created_at: datetime
    status: PaymentStatus
    amount_paise: int
    is_test: bool
    paid_by: str
    about: str
    link: str | None
    payment_id: str | None  # to find it at Razorpay
    method: str | None
    paid_at: datetime | None
    problem: str | None
    refunded_at: datetime | None
    refund_reference: str | None


class RefundDoneIn(BaseModel):
    reference: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
