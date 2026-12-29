import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Area = Literal[
    "accounts",
    "businesses",
    "creators",
    "local",
    "bills",
    "launch",
    "money",
    "enquiries",
    "platform",
]


class ActivityDetail(BaseModel):
    label: str
    value: str
    old: str | None = None  # when it's a change


class ActivityEntry(BaseModel):
    """`who` and `text` make a sentence: "Raj" + "accepted the deal of @foodieraj in Dinner"."""

    id: uuid.UUID
    created_at: datetime
    who: str
    for_name: str | None  # an admin did it in this person's account
    actor_id: uuid.UUID | None
    by_team: bool
    text: str
    link: str | None  # to what it's about
    area: Area
    details: list[ActivityDetail]
    ip: str | None
