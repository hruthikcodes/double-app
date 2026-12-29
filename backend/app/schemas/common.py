import re
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import ColumnElement, Select, func, or_, select, true
from sqlalchemy.orm import Session


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


@dataclass(frozen=True)
class PageParams:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def page_params(
    page: int = Query(1, ge=1, le=10_000),
    page_size: int = Query(20, ge=1, le=100),
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


def paginate(db: Session, stmt: Select[Any], params: PageParams) -> tuple[list[Any], int]:
    """Run `stmt` for one page and count all matching rows. Returns (rows, total)."""
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = list(db.scalars(stmt.limit(params.page_size).offset(params.offset)).unique())
    return rows, total


Search = Annotated[str | None, Query(max_length=100)]


def mentions(q: str | None, *columns: Any) -> ColumnElement[bool]:
    """Whether one of the columns contains what someone searched for: "@" in front is fine, % and _
    are ordinary characters, and without a search everything matches."""
    words = (q or "").strip().lstrip("@")
    if not words:
        return true()
    tries = [words]
    digits = re.sub(r"[\s()+-]", "", words)
    number = digits[-10:]  # "+91 98765 43210": we keep mobile numbers as ten digits
    if digits.isdecimal() and number != words:
        tries.append(number)
    return or_(*(c.icontains(t, autoescape=True) for c in columns for t in tries))


class Message(BaseModel):
    message: str
