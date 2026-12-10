"""Public offer pages: no account needed (BRIEF §7.5)."""

from fastapi import APIRouter, Request, status

from app.api.deps import DbSession, client_ip
from app.core.rate_limit import limiter
from app.schemas.offer import CodeStatusOut, IssueCodeIn, IssuedCodeOut, OfferOut
from app.services import codes

router = APIRouter(prefix="/offers", tags=["offers"])


@router.get("/{slug}", response_model=OfferOut)
@limiter.limit("60/minute")
def get_offer(slug: str, request: Request, db: DbSession) -> OfferOut:
    return codes.offer_out(db, codes.deal_for_slug(db, slug))


@router.post("/{slug}/codes", response_model=IssuedCodeOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute;30/hour")
def issue_code(slug: str, body: IssueCodeIn, request: Request, db: DbSession) -> IssuedCodeOut:
    deal = codes.deal_for_slug(db, slug)
    code = codes.issue_code(
        db,
        deal,
        phone=body.phone,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    return IssuedCodeOut(
        code=code.code, status=code.status, issued_at=code.issued_at, expires_at=code.expires_at
    )


@router.get("/{slug}/codes/{code}", response_model=CodeStatusOut)
@limiter.limit("30/minute")
def code_status(slug: str, code: str, request: Request, db: DbSession) -> CodeStatusOut:
    found = codes.public_code_status(db, codes.deal_for_slug(db, slug), code)
    return CodeStatusOut(
        code=found.code,
        status=codes.effective_status(found),
        expires_at=found.expires_at,
        redeemed_at=found.redeemed_at,
    )
