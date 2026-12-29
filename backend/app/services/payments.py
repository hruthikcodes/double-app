"""Online payments: a brand pays an invoice, or pays in advance for a Launch Campaign.

We open a payment page at Razorpay (`razorpay.create_link`) and send the person there. What happened
is only ever taken from Razorpay's API, never from the address they come back to or from what a
webhook says: both just tell us to look. Three things make us look: the person coming back, the
webhook, and the hourly job for when both fail. Money is booked once, whoever looks first, because
the campaign or invoice and then the payment are locked while booking.

Money for a Launch Campaign goes on the campaign's ledger, which marks its invoices paid; a per-bill
invoice is marked paid directly. If the invoice was paid or voided in the meantime, nothing is
booked and admins are asked to refund it.
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import session_factory
from app.core.errors import AppError, conflict, forbidden, not_found
from app.models import Business, Invoice, LaunchCampaign, OnlinePayment, User
from app.models.enums import InvoiceStatus, LedgerKind, PaymentStatus
from app.schemas.launch import LedgerIn
from app.services import (
    access,
    audit,
    invoices,
    launch_campaigns,
    launch_invoices,
    notifications,
    razorpay,
)
from app.services.launch_fees import rupees
from app.services.updates import site_url

log = logging.getLogger("double.payments")

LINK_LIFETIME = timedelta(hours=1)
REUSE_WITH_LEFT = timedelta(minutes=10)  # an open page is offered again while it lasts this long
WATCH_FOR = timedelta(days=2)  # how long the hourly job keeps asking about a page
MIN_PAISE = 100  # Razorpay's minimum
TEST_PAISE = 1000


def pay_invoice(db: Session, user: User, invoice_id: uuid.UUID, ip: str | None) -> OnlinePayment:
    invoice = invoices.get_invoice(db, invoice_id, lock=True)
    access.business_for(db, user, invoice.business_id)
    _require_live()
    due = invoices.amount_due(db, invoice)
    if due < MIN_PAISE:
        raise conflict("There's nothing left to pay on this invoice.", code="nothing_due")
    return _open_page(
        db,
        user,
        amount_paise=due,
        description=f"NextBanyan invoice {invoice.number}",
        invoice_id=invoice.id,
        launch_campaign_id=invoice.launch_campaign_id,
        ip=ip,
    )


def pay_campaign(
    db: Session, user: User, campaign_id: uuid.UUID, amount_paise: int, ip: str | None
) -> OnlinePayment:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    _require_live()
    limit = launch_campaigns.payable_paise(db, campaign)
    if amount_paise > limit:
        raise conflict(
            f"You can pay up to {rupees(limit)} for this campaign now."
            if limit
            else "This campaign is fully paid.",
            code="too_much",
        )
    return _open_page(
        db,
        user,
        amount_paise=amount_paise,
        description=f"NextBanyan launch campaign: {campaign.title}",
        launch_campaign_id=campaign.id,
        ip=ip,
    )


def pay_test(db: Session, admin: User, ip: str | None) -> OnlinePayment:
    """Try the whole journey with test keys; no real money moves and nothing is booked."""
    if not razorpay.enabled() or not razorpay.is_test():
        raise conflict("Test payments work only while the test keys are set.", code="not_test_mode")
    return _open_page(
        db, admin, amount_paise=TEST_PAISE, description="NextBanyan test payment", ip=ip
    )


def _require_live() -> None:
    if not razorpay.takes_payments():
        raise conflict("Online payment isn't switched on yet.", code="online_payment_off")


def _open_page(
    db: Session,
    user: User,
    *,
    amount_paise: int,
    description: str,
    ip: str | None,
    invoice_id: uuid.UUID | None = None,
    launch_campaign_id: uuid.UUID | None = None,
) -> OnlinePayment:
    """The caller holds the lock on the invoice or campaign, so there's one open page for each."""
    now = clock.now()
    is_test = invoice_id is None and launch_campaign_id is None
    if not is_test:
        for earlier in db.scalars(
            select(OnlinePayment).where(
                OnlinePayment.invoice_id == invoice_id,
                OnlinePayment.launch_campaign_id == launch_campaign_id,
                OnlinePayment.status == PaymentStatus.open,
            )
        ).all():
            if (
                earlier.amount_paise == amount_paise
                and earlier.expires_at > now + REUSE_WITH_LEFT
                and earlier.started_by_user_id == user.id
            ):
                return earlier
            _close(db, earlier)
    payment = OnlinePayment(
        id=uuid.uuid4(),
        invoice_id=invoice_id,
        launch_campaign_id=launch_campaign_id,
        is_test=is_test,
        amount_paise=amount_paise,
        expires_at=now + LINK_LIFETIME,
        started_by_user_id=user.id,
    )
    link = razorpay.create_link(
        reference=payment.id.hex,
        amount_paise=amount_paise,
        description=description,
        name=user.full_name,
        email=user.email,
        phone=user.phone,
        return_to=site_url(f"/payments/{payment.id}"),
        expires_at=payment.expires_at,
    )
    payment.link_id, payment.link_url = link.id, link.url
    db.add(payment)
    audit.record(
        db,
        actor_id=user.id,
        action="payment.started",
        entity_type="online_payment",
        entity_id=payment.id,
        data={"amount_paise": amount_paise, "for": description},
        ip=ip,
    )
    return payment


def _close(db: Session, payment: OnlinePayment) -> None:
    """Replace a page that's out of date, unless it was paid just now."""
    sync(db, payment)
    if payment.status == PaymentStatus.paid:
        db.commit()
        raise conflict("Your last payment just arrived. Reload the page.", code="just_paid")
    if payment.status == PaymentStatus.open:
        razorpay.cancel_link(payment.link_id)
        payment.status = PaymentStatus.cancelled


def sync(db: Session, payment: OnlinePayment) -> OnlinePayment:
    """Asks Razorpay what happened and books the money, once. The caller commits."""
    if payment.status == PaymentStatus.paid:
        return payment
    link = razorpay.fetch_link(payment.link_id)
    if payment.launch_campaign_id is not None:
        launch_invoices.lock_campaign(db, payment.launch_campaign_id)
    elif payment.invoice_id is not None:
        invoices.get_invoice(db, payment.invoice_id, lock=True)
    db.refresh(payment, with_for_update=True)
    if payment.status == PaymentStatus.paid:
        return payment
    if link.status == "paid":
        _paid(db, payment, link)
    elif link.status in ("cancelled", "expired"):
        payment.status = PaymentStatus(link.status)
    return payment


def _paid(db: Session, payment: OnlinePayment, link: razorpay.Link) -> None:
    payment.status = PaymentStatus.paid
    payment.paid_at = clock.now()
    payment.payment_id = link.payment_id
    payment.method = link.method
    payment.problem = _book(db, payment, link)
    audit.record(
        db,
        actor_id=None,
        action="payment.received",
        entity_type="online_payment",
        entity_id=payment.id,
        data={
            "amount_paise": link.paid_paise,
            "reference": link.payment_id,
            "test": payment.is_test,
            "problem": payment.problem,
        },
    )
    if payment.problem:
        notifications.notify_admins(
            db,
            "payment_problem",
            f"Refund needed: {rupees(link.paid_paise)} paid online",
            f"{payment.problem} Refund payment {link.payment_id} in the Razorpay dashboard.",
            f"/admin/invoices/{payment.invoice_id}" if payment.invoice_id else None,
        )


def _book(db: Session, payment: OnlinePayment, link: razorpay.Link) -> str | None:
    """Puts the money where it belongs. Returns why it couldn't, if so."""
    if payment.is_test:
        return None
    expected = (payment.id.hex, "INR", payment.amount_paise)
    if (link.reference, link.currency, link.paid_paise) != expected:
        return "The amount or reference at Razorpay isn't what we asked for."
    payer = db.get(User, payment.started_by_user_id)
    assert payer is not None and payment.paid_at is not None
    reference = link.payment_id or link.id
    if payment.launch_campaign_id is not None:
        campaign = db.get(LaunchCampaign, payment.launch_campaign_id)
        assert campaign is not None
        launch_campaigns.record_entry(
            db,
            campaign,
            LedgerIn(
                kind=LedgerKind.funding,
                amount_paise=payment.amount_paise,
                reference=reference,
                received_at=payment.paid_at,
                note="Paid online",
            ),
            payer,
            None,
        )
        business, link_to = campaign.business, f"/admin/launch/{campaign.id}"
        what = campaign.title
    else:
        assert payment.invoice_id is not None
        invoice = db.get(Invoice, payment.invoice_id)
        assert invoice is not None
        if invoice.status != InvoiceStatus.issued:
            return f"Invoice {invoice.number} was already {invoice.status.value}."
        invoices.paid_online(db, invoice, reference)
        found = db.get(Business, invoice.business_id)
        assert found is not None
        business, link_to = found, f"/admin/invoices/{invoice.id}"
        what = f"invoice {invoice.number}"
    notifications.notify_admins(
        db,
        "payment_received",
        f"{business.name} paid {rupees(payment.amount_paise)} online",
        f"For {what}. Ref {reference}",
        link_to,
    )
    return None


def payment_for(db: Session, user: User, payment_id: uuid.UUID) -> OnlinePayment:
    payment = db.get(OnlinePayment, payment_id)
    if payment is None:
        raise not_found("Payment")
    if not access.is_admin(user) and payment.started_by_user_id != user.id:
        raise forbidden("This payment isn't yours.")
    return payment


def sync_link(link_id: str) -> None:
    """For the webhook, after it was answered. The hourly job tries again if this fails."""
    with session_factory()() as db:
        payment = db.scalar(select(OnlinePayment).where(OnlinePayment.link_id == link_id))
        if payment is not None:
            _sync_quietly(db, payment)


def check_open(db: Session, now: datetime) -> int:
    """Hourly: asks about every page that may have been paid without us hearing of it."""
    if not razorpay.enabled():
        return 0
    waiting = db.scalars(
        select(OnlinePayment.id)
        .where(
            OnlinePayment.status.in_([PaymentStatus.open, PaymentStatus.expired]),
            OnlinePayment.created_at > now - WATCH_FOR,
        )
        .order_by(OnlinePayment.created_at)
    ).all()
    found = 0
    for payment_id in waiting:
        payment = db.get(OnlinePayment, payment_id)
        if payment is not None and _sync_quietly(db, payment) == PaymentStatus.paid:
            found += 1
    return found


def _sync_quietly(db: Session, payment: OnlinePayment) -> PaymentStatus | None:
    try:
        status = sync(db, payment).status
        db.commit()
        return status
    except AppError as exc:
        db.rollback()
        log.warning("Couldn't check payment: %s", exc.message)
        return None
