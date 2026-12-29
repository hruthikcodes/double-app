"""Invoices for Launch Campaigns: finished work, earned bonuses and NextBanyan's fee.

- An invoice charges for each verified post (or approved design) and each earned bonus once:
  `launch_bookings.base_invoice_id` / `bonus_invoice_id` say which invoice did. A campaign can have
  several invoices, for example one part-way and one at the end.
- The fee on each invoice is the fee on everything invoiced so far minus the fee already charged, so
  the invoices always add up to exactly what the campaign owes, whatever the rounding.
- Brands usually pay in advance, so an invoice is marked paid by itself as soon as the payments
  recorded on the campaign cover it, oldest invoice first. Nobody marks these paid by hand.

Numbering, issuing and voiding are shared with the other invoices in `services/invoices.py`.
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Invoice, LaunchBooking, LaunchCampaign, LaunchLedgerEntry
from app.models.enums import (
    BOOKING_DELIVERED,
    AccountType,
    BonusStatus,
    InvoiceStatus,
    LedgerKind,
)
from app.services import audit
from app.services.launch_fees import fee_for
from app.services.launch_templates import ACCOUNT_TYPE_LABELS

LIVE = (InvoiceStatus.draft, InvoiceStatus.issued, InvoiceStatus.paid)


def tax_on(paise: int, tax_bps: int) -> int:
    return (paise * tax_bps + 5000) // 10000


def lock_campaign(db: Session, campaign_id: uuid.UUID) -> None:
    """One money change at a time per campaign."""
    db.execute(
        select(LaunchCampaign.id)
        .where(LaunchCampaign.id == campaign_id)
        .with_for_update(key_share=True)
    )


@dataclass(frozen=True)
class Invoiced:
    subtotal_paise: int
    tax_paise: int


def invoiced(db: Session, campaign_id: uuid.UUID) -> Invoiced:
    """What live invoices (drafts included) charge for this campaign."""
    subtotal, tax = db.execute(
        select(
            func.coalesce(func.sum(Invoice.subtotal_paise), 0),
            func.coalesce(func.sum(Invoice.tax_paise), 0),
        ).where(Invoice.launch_campaign_id == campaign_id, Invoice.status.in_(LIVE))
    ).one()
    return Invoiced(int(subtotal), int(tax))


def net_funding(db: Session, campaign_id: uuid.UUID) -> tuple[int, int]:
    """(paid by the brand minus refunds, refunds)."""
    sums = dict(
        db.execute(
            select(LaunchLedgerEntry.kind, func.sum(LaunchLedgerEntry.amount_paise))
            .where(LaunchLedgerEntry.campaign_id == campaign_id)
            .group_by(LaunchLedgerEntry.kind)
        ).all()
    )
    refunded = int(sums.get(LedgerKind.refund, 0) or 0)
    return int(sums.get(LedgerKind.funding, 0) or 0) - refunded, refunded


def _work_label(account_type: AccountType) -> str:
    what = "approved designs" if account_type == AccountType.designer else "verified posts"
    return f"{ACCOUNT_TYPE_LABELS[account_type]}: {what}"


@dataclass(frozen=True)
class Draft:
    lines: list[dict[str, object]]
    subtotal_paise: int
    base_ids: list[uuid.UUID]
    bonus_ids: list[uuid.UUID]


def build(db: Session, campaign: LaunchCampaign) -> Draft:
    """The next invoice for this campaign: everything finished that isn't on an invoice yet."""
    lock_campaign(db, campaign.id)
    delivered = list(
        db.scalars(
            select(LaunchBooking)
            .where(
                LaunchBooking.campaign_id == campaign.id,
                LaunchBooking.status.in_(BOOKING_DELIVERED),
            )
            .order_by(LaunchBooking.delivery_verified_at)
        )
    )
    base = [b for b in delivered if b.base_invoice_id is None]
    earned = [b for b in delivered if b.bonus_status == BonusStatus.earned]
    bonus = [b for b in earned if b.bonus_invoice_id is None]
    new_work = sum(b.base_paise for b in base) + sum(b.bonus_paise for b in bonus)
    if new_work <= 0:
        raise AppError(
            422,
            "nothing_to_invoice",
            "There's no finished work to invoice yet: posts must be verified first, and what's "
            "already on an invoice isn't charged again.",
        )
    old_work = sum(b.base_paise for b in delivered if b.base_invoice_id is not None) + sum(
        b.bonus_paise for b in earned if b.bonus_invoice_id is not None
    )
    old_fee = invoiced(db, campaign.id).subtotal_paise - old_work
    fee = fee_for(old_work + new_work, campaign.fee_bps) - old_fee

    lines: list[dict[str, object]] = []
    for (account_type, unit), quantity in Counter(
        (b.line.account_type, b.base_paise) for b in base
    ).items():
        lines.append(_line("work", _work_label(account_type), quantity, unit))
    for (account_type, unit), quantity in Counter(
        (b.line.account_type, b.bonus_paise) for b in bonus
    ).items():
        lines.append(
            _line("bonus", f"{ACCOUNT_TYPE_LABELS[account_type]}: bonuses earned", quantity, unit)
        )
    if fee:
        lines.append(
            {
                "kind": "fee",
                "description": f"NextBanyan fee ({campaign.fee_bps / 100:g}% of the total)",
                "amount_paise": fee,
            }
        )
    return Draft(lines, new_work + fee, [b.id for b in base], [b.id for b in bonus])


def _line(kind: str, description: str, quantity: int, unit: int) -> dict[str, object]:
    return {
        "kind": kind,
        "description": description,
        "quantity": quantity,
        "unit_paise": unit,
        "amount_paise": quantity * unit,
    }


def _stamp(db: Session, column: str, ids: list[uuid.UUID], invoice_id: uuid.UUID | None) -> None:
    if ids:
        db.execute(
            update(LaunchBooking)
            .where(LaunchBooking.id.in_(ids))
            .values({column: invoice_id})
            .execution_options(synchronize_session="fetch")
        )


def attach(db: Session, draft: Draft, invoice: Invoice) -> None:
    _stamp(db, "base_invoice_id", draft.base_ids, invoice.id)
    _stamp(db, "bonus_invoice_id", draft.bonus_ids, invoice.id)


def release(db: Session, invoice: Invoice) -> None:
    """A voided invoice gives its work back, so it can go on the next one."""
    for column in (LaunchBooking.base_invoice_id, LaunchBooking.bonus_invoice_id):
        db.execute(
            update(LaunchBooking)
            .where(column == invoice.id)
            .values({column: None})
            .execution_options(synchronize_session="fetch")
        )


def settle(db: Session, campaign_id: uuid.UUID, now: datetime) -> list[Invoice]:
    """Mark issued invoices paid, oldest first, while the brand's payments cover them."""
    lock_campaign(db, campaign_id)
    db.flush()
    paid_total = db.scalar(
        select(func.coalesce(func.sum(Invoice.total_paise), 0)).where(
            Invoice.launch_campaign_id == campaign_id, Invoice.status == InvoiceStatus.paid
        )
    )
    available = net_funding(db, campaign_id)[0] - int(paid_total or 0)
    settled: list[Invoice] = []
    for invoice in db.scalars(
        select(Invoice)
        .where(Invoice.launch_campaign_id == campaign_id, Invoice.status == InvoiceStatus.issued)
        .order_by(Invoice.issued_at, Invoice.number)
    ):
        if invoice.total_paise > available:
            break
        available -= invoice.total_paise
        invoice.status = InvoiceStatus.paid
        invoice.paid_at = now
        settled.append(invoice)
        audit.record(
            db,
            actor_id=None,
            action="invoice.paid",
            entity_type="invoice",
            entity_id=invoice.id,
            data={"number": invoice.number, "from": "campaign payments"},
        )
    return settled


def unsettle(db: Session, campaign_id: uuid.UUID) -> None:
    """A payment on the campaign turned out to be a mistake: the invoices it covered are open
    again, newest first."""
    lock_campaign(db, campaign_id)
    db.flush()
    paid = db.scalars(
        select(Invoice)
        .where(Invoice.launch_campaign_id == campaign_id, Invoice.status == InvoiceStatus.paid)
        .order_by(Invoice.issued_at.desc(), Invoice.number.desc())
    ).all()
    short = sum(i.total_paise for i in paid) - net_funding(db, campaign_id)[0]
    for invoice in paid:
        if short <= 0:
            break
        short -= invoice.total_paise
        invoice.status = InvoiceStatus.issued
        invoice.paid_at = None
        audit.record(
            db,
            actor_id=None,
            action="invoice.unpaid",
            entity_type="invoice",
            entity_id=invoice.id,
            data={"number": invoice.number, "reason": "a payment on the campaign was removed"},
        )


def amount_due(db: Session, invoice: Invoice) -> int:
    """What the brand still has to pay for this invoice, after its campaign payments."""
    if invoice.status != InvoiceStatus.issued or invoice.launch_campaign_id is None:
        return 0
    earlier = db.scalar(
        select(func.coalesce(func.sum(Invoice.total_paise), 0)).where(
            Invoice.launch_campaign_id == invoice.launch_campaign_id,
            or_(
                Invoice.status == InvoiceStatus.paid,
                (Invoice.status == InvoiceStatus.issued) & (Invoice.issued_at < invoice.issued_at),
            ),
        )
    )
    covered = max(0, net_funding(db, invoice.launch_campaign_id)[0] - int(earlier or 0))
    return max(0, invoice.total_paise - covered)


def titles(db: Session, invoices: list[Invoice]) -> dict[uuid.UUID, str]:
    ids = {i.launch_campaign_id for i in invoices if i.launch_campaign_id is not None}
    if not ids:
        return {}
    return dict(
        db.execute(
            select(LaunchCampaign.id, LaunchCampaign.title).where(LaunchCampaign.id.in_(ids))
        ).all()
    )
