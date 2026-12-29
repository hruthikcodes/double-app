"""Paying online: each route opens a Razorpay page to send the person to. They come back to
/payments/<id>, which asks here how it went."""

import uuid

from fastapi import APIRouter, Request

from app.api.deps import AdminUser, CurrentUser, DbSession, OwnerUser, client_ip
from app.core.rate_limit import limiter
from app.models import OnlinePayment
from app.models.enums import PaymentStatus
from app.schemas.finance import OnlinePaymentOut, PayPage
from app.schemas.launch import PayAdvanceIn
from app.services import payments as svc

router = APIRouter(tags=["payments"])


def _out(payment: OnlinePayment) -> OnlinePaymentOut:
    return OnlinePaymentOut(
        id=payment.id,
        status=payment.status,
        amount_paise=payment.amount_paise,
        is_test=payment.is_test,
        invoice_id=payment.invoice_id,
        launch_campaign_id=payment.launch_campaign_id,
        page_url=payment.link_url if payment.status == PaymentStatus.open else None,
        is_refund_due=payment.problem is not None and payment.refunded_at is None,
        refunded_at=payment.refunded_at,
    )


@router.post("/invoices/{invoice_id}/pay", response_model=PayPage)
@limiter.limit("10/minute")
def pay_invoice(
    request: Request, invoice_id: uuid.UUID, owner: OwnerUser, db: DbSession
) -> PayPage:
    payment = svc.pay_invoice(db, owner, invoice_id, client_ip(request))
    db.commit()
    return PayPage(url=payment.link_url)


@router.post("/launch/campaigns/{campaign_id}/pay", response_model=PayPage)
@limiter.limit("10/minute")
def pay_campaign(
    request: Request, campaign_id: uuid.UUID, body: PayAdvanceIn, owner: OwnerUser, db: DbSession
) -> PayPage:
    payment = svc.pay_campaign(db, owner, campaign_id, body.amount_paise, client_ip(request))
    db.commit()
    return PayPage(url=payment.link_url)


@router.post("/admin/connections/razorpay/test", response_model=PayPage)
@limiter.limit("10/minute")
def pay_test(request: Request, admin: AdminUser, db: DbSession) -> PayPage:
    payment = svc.pay_test(db, admin, client_ip(request))
    db.commit()
    return PayPage(url=payment.link_url)


@router.post("/payments/{payment_id}/check", response_model=OnlinePaymentOut)
@limiter.limit("60/minute")
def check_payment(
    request: Request, payment_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> OnlinePaymentOut:
    payment = svc.sync(db, svc.payment_for(db, user, payment_id))
    db.commit()
    return _out(payment)
