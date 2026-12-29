"""Invoices as the business owner sees them (admins manage them under /admin/invoices)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import DbSession, OwnerOrAdmin
from app.core.errors import forbidden
from app.models import Invoice
from app.models.enums import InvoiceStatus, Role
from app.schemas.common import Page, PageParams, page_params, paginate
from app.schemas.finance import InvoiceListItem, InvoiceOut
from app.services import access
from app.services import invoices as svc

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("", response_model=Page[InvoiceListItem])
def my_invoices(
    user: OwnerOrAdmin,
    db: DbSession,
    params: PageParams = Depends(page_params),
    launch_campaign_id: uuid.UUID | None = None,
) -> Page[InvoiceListItem]:
    business = access.my_business(db, user)
    stmt = (
        select(Invoice)
        .where(Invoice.business_id == business.id, Invoice.status != InvoiceStatus.draft)
        .order_by(Invoice.issued_at.desc())
    )
    if launch_campaign_id is not None:
        stmt = stmt.where(Invoice.launch_campaign_id == launch_campaign_id)
    rows, total = paginate(db, stmt, params)
    return Page(
        items=svc.list_items(db, [(i, business.name) for i in rows]),
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession) -> InvoiceOut:
    invoice = svc.get_invoice(db, invoice_id)
    if user.role != Role.admin:
        access.business_for(db, user, invoice.business_id)
        if invoice.status == InvoiceStatus.draft:
            raise forbidden("This invoice hasn't been issued yet.")
    return svc.invoice_out(db, invoice)
