"""Admin only: money across the platform."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.api.deps import AdminUser, DbSession, client_ip
from app.schemas.common import Page, PageParams, page_params
from app.schemas.money import (
    MoneyKind,
    MoneyPage,
    OnlinePaymentRow,
    OwedRow,
    RefundDoneIn,
    UndoIn,
)
from app.services import money as svc

router = APIRouter(prefix="/admin/money", tags=["admin: money"])


@router.get("", response_model=MoneyPage)
def list_money(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    kind: MoneyKind | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    start: date | None = None,
    end: date | None = None,
) -> MoneyPage:
    """Everything that was paid. `totals` count every kind, whatever `kind` asks for."""
    return svc.movements(db, params, kind, q, start, end)


@router.post("/{kind}/{payment_id}/undo", status_code=status.HTTP_204_NO_CONTENT)
def undo(
    kind: MoneyKind,
    payment_id: uuid.UUID,
    body: UndoIn,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> Response:
    """For a payment that was recorded by mistake."""
    svc.undo(db, admin, kind, payment_id, body.reason, client_ip(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/owed", response_model=list[OwedRow])
def owed(_: AdminUser, db: DbSession) -> list[OwedRow]:
    return svc.owed(db)


@router.get("/online", response_model=Page[OnlinePaymentRow])
def online_payments(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    refund_due: bool = False,
) -> Page[OnlinePaymentRow]:
    items, total = svc.online_payments(db, params, refund_due)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.post("/online/{payment_id}/refunded", status_code=status.HTTP_204_NO_CONTENT)
def refund_done(
    payment_id: uuid.UUID, body: RefundDoneIn, request: Request, admin: AdminUser, db: DbSession
) -> Response:
    svc.refund_done(db, admin, payment_id, body.reference, client_ip(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
