"""Audit trail for everything people and jobs do. Call `record()` inside the same transaction as
the change (it does not commit). `services/activity.py` turns the rows into sentences for the team;
a new action needs a line there."""

import uuid
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from app.core import acting
from app.models import AuditLog

ON_BEHALF_OF = "on_behalf_of"  # in `data`: whose account an admin had opened


def changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """What an edit changed, for `data`: {"phone": {"old": …, "new": …}}. Long texts are cut."""

    def short(value: Any) -> Any:
        return value[:117] + "…" if isinstance(value, str) and len(value) > 118 else value

    return {
        field: {"old": short(before[field]), "new": short(after[field])}
        for field in before
        if before[field] != after[field]
    }


def record(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str | None,
    data: dict[str, Any] | None = None,
    ip: str | None = None,
) -> AuditLog:
    data = data or {}
    opened = acting.current(db)
    if opened is not None and actor_id is not None:
        data = {**data, ON_BEHALF_OF: actor_id}
        actor_id = opened.admin_id
    row = AuditLog(
        actor_user_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        data=jsonable_encoder(data),
        ip=ip,
    )
    db.add(row)
    return row
