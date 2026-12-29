"""Who is really there when an admin has opened someone's account.

The request then runs as that person, with exactly their screens and rights, so an admin can do
whatever they can. `api/deps.py` notes the admin here, and `services/audit.py` records them as the
one who did it.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

_KEY = "acting"


@dataclass(frozen=True)
class Acting:
    admin_id: uuid.UUID
    admin_name: str
    until: datetime


def begin(db: Session, acting: Acting) -> None:
    """A session lives as long as one request, so this never reaches anybody else's."""
    db.info[_KEY] = acting


def current(db: Session) -> Acting | None:
    acting: Acting | None = db.info.get(_KEY)
    return acting
