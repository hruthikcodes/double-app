"""NextBanyan's invoices to businesses for per-bill fees (BRIEF §7.9).

Drafts get a temporary number. The sequential, gap-free number `NXB-YYYY-NNNN` is assigned when an
invoice is issued. Each verified redemption can be on at most one live invoice (`invoice_id`);
voiding an invoice releases its bills so they can be invoiced again.
"""

import secrets
import uuid
from collections import defaultdict

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError, not_found
from app.models import Business, Campaign, Invoice, InvoiceCounter, Redemption, User
from app.models.enums import InvoiceStatus, RedemptionStatus
from app.schemas.finance import InvoiceCreate, InvoiceListItem, InvoiceOut, lines_from_json
from app.services import audit, notifications, platform_settings

TAX_NOTE = (
    "Tax is not configured yet. Set the invoice tax rate with your accountant before charging GST."
)


def _rupees(paise: int) -> str:
    whole, frac = divmod(paise, 100)
    return f"₹{whole:,}" + (f".{frac:02d}" if frac else "")


def _next_number(db: Session, year: int) -> str:
    db.execute(
        insert(InvoiceCounter)
        .values(year=year, last_number=0, created_at=clock.now(), updated_at=clock.now())
        .on_conflict_do_nothing(index_elements=["year"])
    )
    counter = db.scalar(select(InvoiceCounter).where(InvoiceCounter.year == year).with_for_update())
    assert counter is not None
    counter.last_number += 1
    return f"NXB-{year}-{counter.last_number:04d}"


def get_invoice(db: Session, invoice_id: uuid.UUID) -> Invoice:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise not_found("Invoice")
    return invoice


def generate(db: Session, admin: User, data: InvoiceCreate, ip: str | None) -> Invoice:
    business = db.get(Business, data.business_id)
    if business is None:
        raise not_found("Business")
    stmt = (
        select(Redemption)
        .join(Campaign, Campaign.id == Redemption.campaign_id)
        .where(
            Campaign.business_id == business.id,
            Redemption.status == RedemptionStatus.verified,
            Redemption.invoice_id.is_(None),
        )
        .order_by(Redemption.verified_at, Redemption.created_at)
        .with_for_update(of=Redemption)
    )
    if data.period is not None:
        start, end = clock.period_bounds(data.period)
        stmt = stmt.where(Redemption.verified_at >= start, Redemption.verified_at < end)
    if data.campaign_id is not None:
        campaign = db.get(Campaign, data.campaign_id)
        if campaign is None or campaign.business_id != business.id:
            raise AppError(422, "validation_error", "That campaign isn't this business's.")
        stmt = stmt.where(Redemption.campaign_id == data.campaign_id)
    redemptions = list(db.scalars(stmt))

    by_campaign: dict[uuid.UUID, list[Redemption]] = defaultdict(list)
    for r in redemptions:
        by_campaign[r.campaign_id].append(r)
    campaigns = {
        c.id: c for c in db.scalars(select(Campaign).where(Campaign.id.in_(by_campaign.keys())))
    }
    lines = []
    for cid, rows in sorted(by_campaign.items(), key=lambda kv: campaigns[kv[0]].created_at):
        c = campaigns[cid]
        amount = sum(r.double_fee_paise for r in rows)
        lines.append(
            {
                "campaign_id": str(cid),
                "campaign_title": c.title,
                "verified_bills": len(rows),
                "fee_per_bill_paise": c.double_fee_per_bill_paise,
                "amount_paise": amount,
                "capped": amount < len(rows) * c.double_fee_per_bill_paise,
            }
        )
    subtotal = sum(line["amount_paise"] for line in lines)
    if subtotal <= 0:
        raise AppError(
            422,
            "nothing_to_invoice",
            "There are no un-invoiced NextBanyan fees for this choice "
            "(bills may be pending, already invoiced, capped or on a subscription plan).",
        )
    tax_bps = platform_settings.get(db, "invoice_tax_bps")
    tax = (subtotal * tax_bps + 5000) // 10000
    invoice = Invoice(
        business_id=business.id,
        campaign_id=data.campaign_id,
        number=f"DRAFT-{secrets.token_hex(4).upper()}",
        period=data.period,
        line_items=lines,
        subtotal_paise=subtotal,
        tax_bps=tax_bps,
        tax_paise=tax,
        total_paise=subtotal + tax,
        status=InvoiceStatus.draft,
        notes=data.notes,
        created_by_user_id=admin.id,
    )
    db.add(invoice)
    db.flush()
    for r in redemptions:
        r.invoice_id = invoice.id
    audit.record(
        db,
        actor_id=admin.id,
        action="invoice.created",
        entity_type="invoice",
        entity_id=invoice.id,
        data={
            "business_id": str(business.id),
            "period": data.period,
            "total_paise": subtotal + tax,
        },
        ip=ip,
    )
    return invoice


def _transition(
    db: Session,
    admin: User,
    invoice: Invoice,
    allowed: set[InvoiceStatus],
    target: InvoiceStatus,
    ip: str | None,
) -> None:
    if invoice.status not in allowed:
        raise AppError(
            409,
            "invalid_transition",
            f"A {invoice.status.value} invoice can't be marked {target.value}.",
        )
    old = invoice.status
    invoice.status = target
    audit.record(
        db,
        actor_id=admin.id,
        action=f"invoice.{target.value}",
        entity_type="invoice",
        entity_id=invoice.id,
        data={"old": old.value, "number": invoice.number, "total_paise": invoice.total_paise},
        ip=ip,
    )


def issue(db: Session, admin: User, invoice: Invoice, ip: str | None) -> Invoice:
    now = clock.now()
    if invoice.status == InvoiceStatus.draft:
        invoice.number = _next_number(db, clock.to_ist(now).year)
    _transition(db, admin, invoice, {InvoiceStatus.draft}, InvoiceStatus.issued, ip)
    invoice.issued_at = now
    business = db.get(Business, invoice.business_id)
    assert business is not None
    notifications.notify(
        db,
        business.owner_user_id,
        "invoice_issued",
        f"Invoice {invoice.number} from NextBanyan: {_rupees(invoice.total_paise)}",
        "NextBanyan's fees for verified bills. Open it to view or print.",
        f"/app/invoices/{invoice.id}",
    )
    return invoice


def mark_paid(db: Session, admin: User, invoice: Invoice, ip: str | None) -> Invoice:
    _transition(db, admin, invoice, {InvoiceStatus.issued}, InvoiceStatus.paid, ip)
    invoice.paid_at = clock.now()
    return invoice


def void(db: Session, admin: User, invoice: Invoice, ip: str | None) -> Invoice:
    _transition(
        db, admin, invoice, {InvoiceStatus.draft, InvoiceStatus.issued}, InvoiceStatus.void, ip
    )
    invoice.voided_at = clock.now()
    db.execute(
        update(Redemption)
        .where(Redemption.invoice_id == invoice.id)
        .values(invoice_id=None)
        .execution_options(synchronize_session=False)
    )
    return invoice


def invoice_out(db: Session, invoice: Invoice) -> InvoiceOut:
    business = db.get(Business, invoice.business_id)
    assert business is not None
    return InvoiceOut(
        id=invoice.id,
        number=invoice.number,
        business_id=business.id,
        business_name=business.name,
        business_gstin=business.gstin,
        campaign_id=invoice.campaign_id,
        period=invoice.period,
        line_items=lines_from_json(invoice.line_items),
        subtotal_paise=invoice.subtotal_paise,
        tax_bps=invoice.tax_bps,
        tax_paise=invoice.tax_paise,
        total_paise=invoice.total_paise,
        status=invoice.status,
        issued_at=invoice.issued_at,
        paid_at=invoice.paid_at,
        voided_at=invoice.voided_at,
        notes=invoice.notes,
        tax_note=TAX_NOTE if invoice.tax_bps == 0 else "Tax rate as configured by NextBanyan.",
        created_at=invoice.created_at,
    )


def list_item(invoice: Invoice, business_name: str) -> InvoiceListItem:
    return InvoiceListItem(
        id=invoice.id,
        number=invoice.number,
        business_id=invoice.business_id,
        business_name=business_name,
        period=invoice.period,
        campaign_id=invoice.campaign_id,
        total_paise=invoice.total_paise,
        status=invoice.status,
        issued_at=invoice.issued_at,
        paid_at=invoice.paid_at,
        created_at=invoice.created_at,
    )
