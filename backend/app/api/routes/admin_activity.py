"""Admin only: what everyone did."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import AdminUser, DbSession
from app.core import clock, csv_files
from app.schemas.activity import ActivityEntry, Area
from app.schemas.common import Page, PageParams, page_params
from app.services import activity as svc

router = APIRouter(prefix="/admin/activity", tags=["admin: activity"])

DOWNLOAD_AT_MOST = 5_000


def _filters(
    area: Area | None = None,
    by: svc.By | None = None,
    user_id: uuid.UUID | None = None,
    business_id: uuid.UUID | None = None,
    creator_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    start: date | None = None,
    end: date | None = None,
) -> svc.Filters:
    return svc.Filters(area, by, user_id, business_id, creator_id, q, start, end)


Filters = Annotated[svc.Filters, Depends(_filters)]


@router.get("", response_model=Page[ActivityEntry])
def list_activity(
    _: AdminUser, db: DbSession, filters: Filters, params: PageParams = Depends(page_params)
) -> Page[ActivityEntry]:
    items, total = svc.find(db, filters, params)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/download.csv", response_class=Response)
def download(_: AdminUser, db: DbSession, filters: Filters) -> Response:
    """The latest ones first, `DOWNLOAD_AT_MOST` of them."""
    entries, _total = svc.find(db, filters, PageParams(page=1, page_size=DOWNLOAD_AT_MOST))
    text = csv_files.text_cell

    def details(entry: ActivityEntry) -> str:
        return "; ".join(
            f"{d.label}: {d.old} → {d.value}" if d.old is not None else f"{d.label}: {d.value}"
            for d in entry.details
        )

    return csv_files.download(
        "activity",
        ["Date (IST)", "Time (IST)", "Who", "In the account of", "What", "Details", "IP address"],
        (
            [
                f"{clock.to_ist(e.created_at):%Y-%m-%d}",
                f"{clock.to_ist(e.created_at):%H:%M:%S}",
                text(e.who),
                text(e.for_name),
                text(e.text),
                text(details(e)),
                e.ip or "",
            ]
            for e in entries
        ),
    )
