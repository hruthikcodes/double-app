import uuid

from fastapi import APIRouter, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import DbSession, InfluencerUser, OwnerOrAdmin
from app.core import clock, csv_files
from app.core.csv_files import rupees, text_cell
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

    def row(r: Redemption) -> list[str]:
        at = clock.to_ist(r.created_at)
        counts = r.status == RedemptionStatus.verified
        return [
            at.strftime("%Y-%m-%d"),
            at.strftime("%H:%M"),
            text_cell(r.deal.campaign.title),
            f"@{r.deal.influencer.handle}",
            text_cell(r.branch.name),
            r.code.code,
            text_cell(r.bill_number),
            rupees(r.bill_amount_paise),
            rupees(r.commission_paise if counts else 0),
            rupees(r.double_fee_paise if counts else 0),
            r.status.value,
            clock.to_ist(r.verified_at).strftime("%Y-%m-%d %H:%M") if r.verified_at else "",
        ]

    return csv_files.download(
        business.name,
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
        ],
        map(row, db.scalars(stmt)),
    )


@router.get("/influencer", response_model=InfluencerReport)
def influencer_report(user: InfluencerUser, db: DbSession) -> InfluencerReport:
    return reports.influencer_report(db, access.my_influencer_profile(db, user))
