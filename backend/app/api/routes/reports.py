import csv
import io
import unicodedata
import uuid

from fastapi import APIRouter, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import DbSession, InfluencerUser, OwnerOrAdmin
from app.core import clock
from app.core.errors import AppError
from app.models import Business, Campaign, Deal, Redemption
from app.models.enums import RedemptionStatus
from app.schemas.report import BusinessReport, InfluencerReport
from app.services import access, reports

router = APIRouter(prefix="/reports", tags=["reports"])


def _scope(
    db: DbSession, user: OwnerOrAdmin, business_id: uuid.UUID | None, campaign_id: uuid.UUID | None
) -> tuple[Business, Campaign | None]:
    campaign = access.campaign_for(db, user, campaign_id) if campaign_id else None
    if campaign is not None and business_id is None:
        business_id = campaign.business_id
    business = access.resolve_business(db, user, business_id)
    if campaign is not None and campaign.business_id != business.id:
        raise AppError(422, "validation_error", "That campaign isn't this business's.")
    return business, campaign


@router.get("/business", response_model=BusinessReport)
def business_report(
    user: OwnerOrAdmin,
    db: DbSession,
    business_id: uuid.UUID | None = None,
    campaign_id: uuid.UUID | None = None,
) -> BusinessReport:
    business, campaign = _scope(db, user, business_id, campaign_id)
    return reports.business_report(db, business, campaign)


def _rupees(paise: int) -> str:
    return f"{paise / 100:.2f}"


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _text_cell(value: str) -> str:
    """Free text typed by users: a leading ' stops Excel/Sheets running it as a formula."""
    return f"'{value}" if value.startswith(_FORMULA_START) else value


@router.get("/business/redemptions.csv", response_class=Response)
def redemptions_csv(
    user: OwnerOrAdmin,
    db: DbSession,
    business_id: uuid.UUID | None = None,
    campaign_id: uuid.UUID | None = None,
    status: RedemptionStatus | None = None,
) -> Response:
    business, campaign = _scope(db, user, business_id, campaign_id)
    stmt = (
        select(Redemption)
        .join(Campaign, Campaign.id == Redemption.campaign_id)
        .where(Campaign.business_id == business.id)
        .order_by(Redemption.created_at)
        .options(
            selectinload(Redemption.code),
            selectinload(Redemption.branch),
            selectinload(Redemption.deal).selectinload(Deal.campaign),
            selectinload(Redemption.deal).selectinload(Deal.influencer),
        )
    )
    if campaign is not None:
        stmt = stmt.where(Redemption.campaign_id == campaign.id)
    if status is not None:
        stmt = stmt.where(Redemption.status == status)
    out = io.StringIO()
    out.write("﻿")  # BOM so Excel reads ₹ and accents correctly
    writer = csv.writer(out)
    writer.writerow(
        [
            "Date (IST)",
            "Time (IST)",
            "Campaign",
            "Influencer",
            "Branch",
            "Code",
            "Bill number",
            "Bill amount (INR)",
            "Commission (INR)",
            "NextBanyan fee (INR)",
            "Status",
            "Verified at (IST)",
        ]
    )
    for r in db.scalars(stmt):
        at = clock.to_ist(r.created_at)
        counts = r.status == RedemptionStatus.verified
        writer.writerow(
            [
                at.strftime("%Y-%m-%d"),
                at.strftime("%H:%M"),
                _text_cell(r.deal.campaign.title),
                f"@{r.deal.influencer.handle}",
                _text_cell(r.branch.name),
                r.code.code,
                _text_cell(r.bill_number),
                _rupees(r.bill_amount_paise),
                _rupees(r.commission_paise if counts else 0),
                _rupees(r.double_fee_paise if counts else 0),
                r.status.value,
                clock.to_ist(r.verified_at).strftime("%Y-%m-%d %H:%M") if r.verified_at else "",
            ]
        )
    return Response(
        content=out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{_csv_name(business.name)}"'},
    )


def _csv_name(business_name: str) -> str:
    """ASCII-only download name: "Café Mocha" → nextbanyan-cafe-mocha-20261210.csv."""
    ascii_name = unicodedata.normalize("NFKD", business_name).encode("ascii", "ignore").decode()
    slug = "-".join("".join(c if c.isalnum() else " " for c in ascii_name.lower()).split())
    return f"nextbanyan-{slug or 'business'}-{clock.to_ist(clock.now()):%Y%m%d}.csv"


@router.get("/influencer", response_model=InfluencerReport)
def influencer_report(user: InfluencerUser, db: DbSession) -> InfluencerReport:
    return reports.influencer_report(db, access.my_influencer_profile(db, user))
