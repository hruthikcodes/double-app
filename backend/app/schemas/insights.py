"""How NextBanyan is doing and how much each feature is used, for the team."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel

Unit = Literal["count", "money"]


class Figure(BaseModel):
    key: str
    label: str
    group: Literal["people", "local", "launch"]
    unit: Unit
    now: int
    before: int  # the same number of days just before
    series: list[int]  # one for each of `Insights.buckets`


class TopRow(BaseModel):
    id: uuid.UUID
    name: str
    count: int
    paise: int | None = None


class FeatureUse(BaseModel):
    key: str
    label: str
    now: int
    before: int
    people: int  # how many different people used it in the period
    last_used_at: datetime | None  # ever


class Insights(BaseModel):
    start: date
    end: date
    days: int
    bucket: Literal["day", "week", "month"]
    buckets: list[date]  # when each one starts
    figures: list[Figure]
    top_businesses: list[TopRow]  # by sales on verified bills
    top_creators: list[TopRow]
    top_pages: list[TopRow]  # by valid clicks on tracking links
    features: list[FeatureUse]


class JobOut(BaseModel):
    """The hourly job: codes run out, bills get verified, offers expire, bonuses are decided."""

    started_at: datetime | None  # the last run
    finished_at: datetime | None
    error: str | None
    result: dict[str, Any]


class BackupOut(BaseModel):
    last_at: datetime | None
    size_bytes: int | None
    kept: int


class SystemOut(BaseModel):
    problems: list[str]
    running_since: datetime
    job: JobOut
    backup: BackupOut | None  # None when we can't look into the backup folder
    disk_free_bytes: int
    disk_total_bytes: int
    memory_free_bytes: int | None
    memory_total_bytes: int | None
    database_bytes: int
    uploads: int  # pictures kept
