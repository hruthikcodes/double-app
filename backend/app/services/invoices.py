"""NextBanyan's invoices to businesses: per-bill fees (BRIEF §7.9) and Launch Campaigns.

Drafts get a temporary number. The sequential, gap-free number `NXB-YYYY-NNNN` is assigned when an
invoice is issued. Each verified redemption can be on at most one live invoice (`invoice_id`);
voiding an invoice releases its bills so they can be invoiced again. What goes on a Launch Campaign
invoice, and when it counts as paid, lives in `services/launch_invoices.py`.
"""

import secrets
import uuid
from collections import defaultdict

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError, not_found
from app.models import (
    Business,
    Campaign,
    Invoice,
    InvoiceCounter,
    LaunchCampaign,
    Redemption,
    User,
)
from app.models.enums import InvoiceStatus, RedemptionStatus
from app.schemas.finance import (
    InvoiceCreate,
    InvoiceListItem,
    InvoiceOut,
    launch_lines_from_json,
    lines_from_json,
)
from app.services import audit, launch_invoices, notifications, platform_settings, razorpay
from app.services.launch_fees import rupees

TAX_NOTE = (
    "Tax is not configured yet. Set the invoice tax rate with your accountant before charging GST."
)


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


def get_invoice(db: Session, invoice_id: uuid.UUID, *, lock: bool = False) -> Invoice:
    """`lock` makes simultaneous changes to one invoice wait for each other. A Launch Campaign's
    invoices are locked after the campaign itself, like everything else that belongs to it."""
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise not_found("Invoice")
    if lock:
        if invoice.launch_campaign_id is not None:
            launch_invoices.lock_campaign(db, invoice.launch_campaign_id)
        db.refresh(invoice, with_for_update={"key_share": True})
    return invoice


def _create(
    db: Session,
    admin: User,
    data: InvoiceCreate,
    ip: str | None,
    *,
    business_id: uuid.UUID,
    lines: list[dict[str, object]],
    subtotal: int,
) -> Invoice:
    tax_bps = platform_settings.get(db, "invoice_tax_bps")
    tax = launch_invoices.tax_on(subtotal, tax_bps)
    invoice = Invoice(
        business_id=business_id,
        campaign_id=data.campaign_id,
        launch_campaign_id=data.launch_campaign_id,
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
    audit.record(
        db,
        actor_id=admin.id,
        action="invoice.created",
        entity_type="invoice",
        entity_id=invoice.id,
        data={
            "business_id": str(business_id),
            "period": data.period,
            "launch_campaign_id": str(data.launch_campaign_id) if data.launch_campaign_id else None,
            "total_paise": invoice.total_paise,
        },
        ip=ip,
    )
    return invoice


def _generate_launch(db: Session, admin: User, data: InvoiceCreate, ip: str | None) -> Invoice:
    campaign = db.get(LaunchCampaign, data.launch_campaign_id)
    if campaign is None:
        raise not_found("Launch campaign")
    if data.business_id is not None and data.business_id != campaign.business_id:
        raise AppError(422, "validation_error", "That campaign isn't this business's.")
    draft = launch_invoices.build(db, campaign)
    invoice = _create(
        db,
        admin,
        data,
        ip,
        business_id=campaign.business_id,
        lines=draft.lines,
        subtotal=draft.subtotal_paise,
    )
    launch_invoices.attach(db, draft, invoice)
    return invoice


def generate(db: Session, admin: User, data: InvoiceCreate, ip: str | None) -> Invoice:
    if data.launch_campaign_id is not None:
        return _generate_launch(db, admin, data, ip)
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
    lines: list[dict[str, object]] = []
    subtotal = 0
    for cid, rows in sorted(by_campaign.items(), key=lambda kv: campaigns[kv[0]].created_at):
        c = campaigns[cid]
        amount = sum(r.double_fee_paise for r in rows)
        subtotal += amount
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
    if subtotal <= 0:
        raise AppError(
            422,
            "nothing_to_invoice",
            "There are no un-invoiced NextBanyan fees for this choice "
            "(bills may be pending, already invoiced, capped or on a subscription plan).",
        )
    invoice = _create(db, admin, data, ip, business_id=business.id, lines=lines, subtotal=subtotal)
    for r in redemptions:
        r.invoice_id = invoice.id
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
        f"Invoice {invoice.number} from NextBanyan: {rupees(invoice.total_paise)}",
        "Finished work in your launch campaign. Open it to view or print."
        if invoice.launch_campaign_id is not None
        else "NextBanyan's fees for verified bills. Open it to view or print.",
        f"/app/invoices/{invoice.id}",
    )
    if invoice.launch_campaign_id is not None:
        launch_invoices.settle(db, invoice.launch_campaign_id, now)
    return invoice


def paid_online(db: Session, invoice: Invoice, reference: str) -> None:
    """A per-bill invoice was paid at Razorpay. The caller locked it and checked it's issued."""
    invoice.status = InvoiceStatus.paid
    invoice.paid_at = clock.now()
    audit.record(
        db,
        actor_id=None,
        action="invoice.paid",
        entity_type="invoice",
        entity_id=invoice.id,
        data={"number": invoice.number, "from": "online payment", "reference": reference},
    )
    business = db.get(Business, invoice.business_id)
    assert business is not None
    notifications.notify(
        db,
        business.owner_user_id,
        "invoice_paid",
        f"NextBanyan received {rupees(invoice.total_paise)}",
        f"Invoice {invoice.number} is paid. Ref {reference}",
        f"/app/invoices/{invoice.id}",
    )


def amount_due(db: Session, invoice: Invoice) -> int:
    if invoice.launch_campaign_id is not None:
        return launch_invoices.amount_due(db, invoice)
    return invoice.total_paise if invoice.status == InvoiceStatus.issued else 0


def mark_paid(db: Session, admin: User, invoice: Invoice, ip: str | None) -> Invoice:
    if invoice.launch_campaign_id is not None:
        raise AppError(
            409,
            "paid_from_campaign",
            "Record the brand's payment on the campaign instead. This invoice is marked paid by "
            "itself once the campaign's payments cover it.",
        )
    _transition(db, admin, invoice, {InvoiceStatus.issued}, InvoiceStatus.paid, ip)
    invoice.paid_at = clock.now()
    return invoice


def void(db: Session, admin: User, invoice: Invoice, ip: str | None) -> Invoice:
    allowed = {InvoiceStatus.draft, InvoiceStatus.issued}
    if invoice.launch_campaign_id is not None:
        # The brand's money is recorded on the campaign, not on the invoice, so it isn't lost.
        allowed.add(InvoiceStatus.paid)
        launch_invoices.release(db, invoice)
    _transition(db, admin, invoice, allowed, InvoiceStatus.void, ip)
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
    launch = invoice.launch_campaign_id is not None
    due = amount_due(db, invoice)
    return InvoiceOut(
        id=invoice.id,
        number=invoice.number,
        kind="launch" if launch else "fees",
        business_id=business.id,
        business_name=business.name,
        business_gstin=business.gstin,
        campaign_id=invoice.campaign_id,
        launch_campaign_id=invoice.launch_campaign_id,
        launch_campaign_title=launch_invoices.titles(db, [invoice]).get(
            invoice.launch_campaign_id or invoice.id
        ),
        period=invoice.period,
        line_items=[] if launch else lines_from_json(invoice.line_items),
        launch_lines=launch_lines_from_json(invoice.line_items) if launch else [],
        amount_due_paise=due,
        can_pay_online=due > 0 and razorpay.takes_payments(),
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


def list_items(db: Session, rows: list[tuple[Invoice, str]]) -> list[InvoiceListItem]:
    """(invoice, business name) → rows for a list page."""
    titles = launch_invoices.titles(db, [invoice for invoice, _ in rows])
    return [
        InvoiceListItem(
            id=invoice.id,
            number=invoice.number,
            business_id=invoice.business_id,
            business_name=business_name,
            period=invoice.period,
            campaign_id=invoice.campaign_id,
            launch_campaign_id=invoice.launch_campaign_id,
            launch_campaign_title=titles.get(invoice.launch_campaign_id or invoice.id),
            total_paise=invoice.total_paise,
            status=invoice.status,
            issued_at=invoice.issued_at,
            paid_at=invoice.paid_at,
            created_at=invoice.created_at,
        )
        for invoice, business_name in rows
    ]
