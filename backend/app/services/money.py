"""All money across the platform in one list, who still owes what, and taking back a payment that
was recorded by mistake. For the NextBanyan team.

Nothing is stored here: Launch Campaign payments are on the campaign's ledger, payouts to pages and
creators in their own tables, and per-bill fees on invoices.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta

from sqlalchemy import (
    ColumnElement,
    DateTime,
    String,
    Subquery,
    Uuid,
    case,
    cast,
    func,
    literal,
    null,
    or_,
    select,
    union_all,
)
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import conflict, not_found
from app.models import (
    Business,
    Campaign,
    InfluencerPayout,
    InfluencerProfile,
    Invoice,
    LaunchBooking,
    LaunchCampaign,
    LaunchLedgerEntry,
    LaunchPayout,
    OnlinePayment,
    Redemption,
    User,
)
from app.models.enums import (
    InvoiceStatus,
    LedgerKind,
    PaymentStatus,
    PayoutKind,
    RedemptionStatus,
)
from app.schemas.common import PageParams
from app.schemas.money import MoneyKind, MoneyMovement, MoneyPage, OnlinePaymentRow, OwedRow
from app.services import (
    access,
    audit,
    invoices,
    launch_bookings,
    launch_invoices,
    notifications,
    reports,
)
from app.services.launch_fees import rupees

NEVER = cast(null(), DateTime(timezone=True))
NOBODY = cast(null(), Uuid())


def _movements() -> Subquery:
    ledger = select(
        case((LaunchLedgerEntry.kind == LedgerKind.funding, "received"), else_="returned").label(
            "kind"
        ),
        LaunchLedgerEntry.id.label("id"),
        LaunchLedgerEntry.received_at.label("at"),
        LaunchLedgerEntry.amount_paise.label("amount_paise"),
        LaunchCampaign.business_id.label("business_id"),
        NOBODY.label("influencer_id"),
        LaunchCampaign.title.label("about"),
        LaunchCampaign.id.label("target_id"),
        LaunchLedgerEntry.reference.label("reference"),
        NEVER.label("confirmed_at"),
    ).join(LaunchCampaign, LaunchCampaign.id == LaunchLedgerEntry.campaign_id)
    # A Launch Campaign's invoice is paid from its ledger, which is already in the list.
    fees = select(
        literal("invoice"),
        Invoice.id,
        Invoice.paid_at,
        Invoice.total_paise,
        Invoice.business_id,
        NOBODY,
        Invoice.number,
        Invoice.id,
        cast(null(), String),
        NEVER,
    ).where(Invoice.status == InvoiceStatus.paid, Invoice.launch_campaign_id.is_(None))
    pages = (
        select(
            literal("page"),
            LaunchPayout.id,
            LaunchPayout.paid_at,
            LaunchPayout.amount_paise,
            LaunchCampaign.business_id,
            LaunchBooking.influencer_id,
            case(
                (LaunchPayout.kind == PayoutKind.bonus, LaunchCampaign.title + " (bonus)"),
                else_=LaunchCampaign.title,
            ),
            LaunchBooking.id,
            LaunchPayout.reference,
            LaunchPayout.confirmed_at,
        )
        .join(LaunchBooking, LaunchBooking.id == LaunchPayout.booking_id)
        .join(LaunchCampaign, LaunchCampaign.id == LaunchBooking.campaign_id)
    )
    creators = select(
        literal("creator"),
        InfluencerPayout.id,
        InfluencerPayout.paid_at,
        InfluencerPayout.amount_paise,
        InfluencerPayout.business_id,
        InfluencerPayout.influencer_id,
        InfluencerPayout.period,
        InfluencerPayout.business_id,
        InfluencerPayout.reference,
        InfluencerPayout.influencer_confirmed_at,
    )
    return union_all(ledger, fees, pages, creators).subquery("movements")


LINKS: dict[MoneyKind, str] = {
    "received": "/admin/launch/{}",
    "returned": "/admin/launch/{}",
    "invoice": "/admin/invoices/{}",
    "page": "/admin/launch/bookings/{}",
    "creator": "/admin/businesses/{}",
}


def movements(
    db: Session,
    params: PageParams,
    kind: MoneyKind | None,
    q: str | None,
    start: date | None,
    end: date | None,
) -> MoneyPage:
    m = _movements()
    stmt = (
        select(m, Business.name.label("business_name"), InfluencerProfile.handle)
        .join(Business, Business.id == m.c.business_id)
        .outerjoin(InfluencerProfile, InfluencerProfile.id == m.c.influencer_id)
    )
    if q and (words := q.strip().lstrip("@")):
        columns = (Business.name, InfluencerProfile.handle, m.c.about, m.c.reference)
        stmt = stmt.where(or_(*(c.icontains(words, autoescape=True) for c in columns)))
    if start is not None:
        stmt = stmt.where(m.c.at >= clock.ist_midnight(start))
    if end is not None:
        stmt = stmt.where(m.c.at < clock.ist_midnight(end + timedelta(days=1)))
    found = stmt.subquery("found")
    sums = db.execute(
        select(found.c.kind, func.count(), func.sum(found.c.amount_paise)).group_by(found.c.kind)
    ).all()
    if kind is not None:
        stmt = stmt.where(m.c.kind == kind)
    rows = db.execute(
        stmt.order_by(m.c.at.desc(), m.c.id).limit(params.page_size).offset(params.offset)
    ).mappings()
    return MoneyPage(
        items=[
            MoneyMovement(**{**row, "link": LINKS[row["kind"]].format(row["target_id"])})
            for row in rows
        ],
        total=sum(n for k, n, _ in sums if kind is None or k == kind),
        page=params.page,
        page_size=params.page_size,
        totals={k: int(total) for k, _, total in sums},
    )


def owed(db: Session) -> list[OwedRow]:
    """Businesses that still have something to pay, the most first."""
    commission: dict[uuid.UUID, int] = defaultdict(int)
    paid = reports.payout_sums(db)
    for (business_id, influencer_id), earned in reports.earned_commission(db).items():
        # A creator who got too much doesn't make up for one who got too little.
        got = paid.get((business_id, influencer_id), (0, 0))[0]
        commission[business_id] += max(0, earned - got)
    due: dict[uuid.UUID, int] = defaultdict(int)
    for invoice in db.scalars(select(Invoice).where(Invoice.status == InvoiceStatus.issued)):
        due[invoice.business_id] += invoices.amount_due(db, invoice)
    unbilled = {
        business_id: int(fees)
        for business_id, fees in db.execute(
            select(Campaign.business_id, func.sum(Redemption.double_fee_paise))
            .join(Redemption, Redemption.campaign_id == Campaign.id)
            .where(Redemption.status == RedemptionStatus.verified, Redemption.invoice_id.is_(None))
            .group_by(Campaign.business_id)
        )
    }
    ids = {i for sums in (commission, due, unbilled) for i, paise in sums.items() if paise > 0}
    rows = [
        OwedRow(
            business_id=business_id,
            business_name=name,
            commission_paise=commission.get(business_id, 0),
            invoices_paise=due.get(business_id, 0),
            unbilled_fees_paise=unbilled.get(business_id, 0),
        )
        for business_id, name in db.execute(
            select(Business.id, Business.name).where(Business.id.in_(ids))
        )
    ]
    rows.sort(key=lambda r: (-(r.commission_paise + r.invoices_paise), r.business_name))
    return rows


# ---- recorded by mistake ---------------------------------------------------------------------


def _reload[T](db: Session, model: type[T], id_: uuid.UUID) -> T:
    """Locked, and as it is now. Someone else may have removed it a moment ago."""
    row = db.get(model, id_, populate_existing=True, with_for_update=True)
    if row is None:
        raise not_found("Payment")
    return row


def _not_paid_online(db: Session, *where: ColumnElement[bool]) -> None:
    """Razorpay really received this money, so it's no mistake."""
    paid = OnlinePayment.status == PaymentStatus.paid
    booked = select(OnlinePayment.id).where(paid, OnlinePayment.problem.is_(None), *where)
    if db.scalar(booked.limit(1)) is not None:
        raise conflict(
            "This was paid online, so the money did arrive. To give it back, refund it at Razorpay "
            "and record that on the campaign.",
            code="paid_online",
        )


def _removed(db: Session, people: Iterable[uuid.UUID], what: str, reason: str, link: str) -> None:
    for user_id in people:
        title = f"{what} was recorded by mistake"
        notifications.notify(db, user_id, "payment_removed", title, reason, link)


def _undo_ledger(
    db: Session, admin: User, kind: LedgerKind, id_: uuid.UUID, reason: str, ip: str | None
) -> None:
    found = db.get(LaunchLedgerEntry, id_)
    campaign = db.get(LaunchCampaign, found.campaign_id) if found else None
    if found is None or campaign is None or found.kind != kind:
        raise not_found("Payment")
    access.lock_row(db, campaign)
    entry = _reload(db, LaunchLedgerEntry, id_)
    amount, reference = entry.amount_paise, entry.reference
    if kind == LedgerKind.funding:
        _not_paid_online(
            db,
            OnlinePayment.launch_campaign_id == campaign.id,
            or_(OnlinePayment.payment_id == reference, OnlinePayment.link_id == reference),
        )
        if launch_invoices.net_funding(db, campaign.id)[0] < amount:
            raise conflict(
                "Part of this money was paid back to the brand. Undo that first.",
                code="paid_back",
            )
    db.delete(entry)
    launch_invoices.unsettle(db, campaign.id)
    launch_invoices.settle(db, campaign.id, clock.now())
    audit.record(
        db,
        actor_id=admin.id,
        action=f"launch.{kind.value}_removed",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        data={"amount_paise": amount, "reference": reference, "reason": reason},
        ip=ip,
    )
    what = "payment" if kind == LedgerKind.funding else "refund"
    _removed(
        db,
        launch_bookings.brand_recipients(campaign),
        f"{rupees(amount)} {what} for {campaign.title}",
        reason,
        f"/app/launch/{campaign.id}",
    )


def _undo_page(db: Session, admin: User, id_: uuid.UUID, reason: str, ip: str | None) -> None:
    found = db.get(LaunchPayout, id_)
    if found is None:
        raise not_found("Payment")
    booking = access.booking_for(db, admin, found.booking_id, lock=True)
    payout = _reload(db, LaunchPayout, id_)
    audit.record(
        db,
        actor_id=admin.id,
        action="launch_booking.payment_removed",
        entity_type="launch_booking",
        entity_id=booking.id,
        data={
            "kind": payout.kind,
            "amount_paise": payout.amount_paise,
            "reference": payout.reference,
            "reason": reason,
        },
        ip=ip,
    )
    _removed(
        db,
        [booking.influencer.user_id],
        f"{rupees(payout.amount_paise)} paid to you for {booking.campaign.title}",
        f"{reason}. We still owe you this, and we'll pay it.",
        f"/app/offers/{booking.id}",
    )
    db.delete(payout)


def _undo_creator(db: Session, admin: User, id_: uuid.UUID, reason: str, ip: str | None) -> None:
    payout = _reload(db, InfluencerPayout, id_)
    business = db.get(Business, payout.business_id)
    page = db.get(InfluencerProfile, payout.influencer_id)
    assert business is not None and page is not None
    audit.record(
        db,
        actor_id=admin.id,
        action="payout.removed",
        entity_type="payout",
        entity_id=payout.id,
        data={
            "business_id": str(business.id),
            "influencer_id": str(page.id),
            "business": business.name,
            "page": f"@{page.handle}",
            "amount_paise": payout.amount_paise,
            "period": payout.period,
            "reference": payout.reference,
            "reason": reason,
        },
        ip=ip,
    )
    what = f"{rupees(payout.amount_paise)} from {business.name} to @{page.handle}"
    _removed(db, [page.user_id], what, reason, "/app/earnings")
    _removed(db, [business.owner_user_id], what, reason, "/app/payments")
    db.delete(payout)


def _undo_invoice(db: Session, admin: User, id_: uuid.UUID, reason: str, ip: str | None) -> None:
    invoice = _reload(db, Invoice, id_)
    if invoice.status != InvoiceStatus.paid or invoice.launch_campaign_id is not None:
        raise not_found("Payment")
    _not_paid_online(db, OnlinePayment.invoice_id == invoice.id)
    invoice.status = InvoiceStatus.issued
    invoice.paid_at = None
    audit.record(
        db,
        actor_id=admin.id,
        action="invoice.unpaid",
        entity_type="invoice",
        entity_id=invoice.id,
        data={"number": invoice.number, "total_paise": invoice.total_paise, "reason": reason},
        ip=ip,
    )
    business = db.get(Business, invoice.business_id)
    assert business is not None
    _removed(
        db,
        [business.owner_user_id],
        f"The payment for invoice {invoice.number}",
        reason,
        f"/app/invoices/{invoice.id}",
    )


def undo(
    db: Session, admin: User, kind: MoneyKind, id_: uuid.UUID, reason: str, ip: str | None
) -> None:
    """Takes a payment off the books, for when someone typed it wrong. What it paid for is due
    again, both sides are told, and the activity log keeps what was there."""
    match kind:
        case "received":
            _undo_ledger(db, admin, LedgerKind.funding, id_, reason, ip)
        case "returned":
            _undo_ledger(db, admin, LedgerKind.refund, id_, reason, ip)
        case "page":
            _undo_page(db, admin, id_, reason, ip)
        case "creator":
            _undo_creator(db, admin, id_, reason, ip)
        case "invoice":
            _undo_invoice(db, admin, id_, reason, ip)


# ---- online payments -------------------------------------------------------------------------

REFUND_DUE = OnlinePayment.problem.is_not(None) & OnlinePayment.refunded_at.is_(None)


def refunds_due(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(OnlinePayment).where(REFUND_DUE)) or 0


def online_payments(
    db: Session, params: PageParams, refund_due: bool
) -> tuple[list[OnlinePaymentRow], int]:
    where = [REFUND_DUE] if refund_due else []
    total = db.scalar(select(func.count()).select_from(OnlinePayment).where(*where)) or 0
    rows = db.execute(
        select(OnlinePayment, User.full_name, Invoice.number, LaunchCampaign.title)
        .join(User, User.id == OnlinePayment.started_by_user_id)
        .outerjoin(Invoice, Invoice.id == OnlinePayment.invoice_id)
        .outerjoin(LaunchCampaign, LaunchCampaign.id == OnlinePayment.launch_campaign_id)
        .where(*where)
        .order_by(OnlinePayment.created_at.desc())
        .limit(params.page_size)
        .offset(params.offset)
    ).all()
    return [_online_row(p, name, number, title) for p, name, number, title in rows], total


def _online_row(
    p: OnlinePayment, paid_by: str, number: str | None, title: str | None
) -> OnlinePaymentRow:
    if number is not None:
        about, link = f"Invoice {number}", f"/admin/invoices/{p.invoice_id}"
    elif title is not None:
        about, link = title, f"/admin/launch/{p.launch_campaign_id}"
    else:
        about, link = "Test payment", None
    return OnlinePaymentRow(
        id=p.id,
        created_at=p.created_at,
        status=p.status,
        amount_paise=p.amount_paise,
        is_test=p.is_test,
        paid_by=paid_by,
        about=about,
        link=link,
        payment_id=p.payment_id,
        method=p.method,
        paid_at=p.paid_at,
        problem=p.problem,
        refunded_at=p.refunded_at,
        refund_reference=p.refund_reference,
    )


def refund_done(
    db: Session, admin: User, payment_id: uuid.UUID, reference: str, ip: str | None
) -> None:
    """An admin sent the money back in the Razorpay dashboard: we can't do that from here."""
    payment = db.get(OnlinePayment, payment_id)
    if payment is None:
        raise not_found("Payment")
    access.lock_row(db, payment)
    if payment.problem is None:
        raise conflict("This payment was booked, so there's nothing to refund.", code="booked")
    if payment.refunded_at is not None:
        raise conflict("This refund is already recorded.", code="already_refunded")
    payment.refunded_at = clock.now()
    payment.refund_reference = reference
    audit.record(
        db,
        actor_id=admin.id,
        action="payment.refunded",
        entity_type="online_payment",
        entity_id=payment.id,
        data={"amount_paise": payment.amount_paise, "reference": reference},
        ip=ip,
    )
