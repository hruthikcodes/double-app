from datetime import timedelta

from sqlalchemy.orm import Session

from app.core import clock
from app.models.enums import Role
from app.services import notifications
from tests.conftest import ClientFor, MakeUser


def test_notifications_list_and_read(
    client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    me, other = make_user(Role.influencer), make_user(Role.influencer)
    for i in range(3):
        notifications.notify(db, me.id, "test", f"Hello {i}")
        clock.advance(timedelta(seconds=1))  # distinct timestamps on coarse (Windows) clocks
    foreign = notifications.notify(db, other.id, "test", "Not yours")
    db.commit()

    c = client_for(me)
    assert c.get("/api/v1/notifications/unread-count").json() == {"count": 3}
    page = c.get("/api/v1/notifications", params={"page_size": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert page["items"][0]["title"] == "Hello 2"  # newest first

    first_id = page["items"][0]["id"]
    assert c.post("/api/v1/notifications/read", json={"ids": [first_id]}).json() == {"count": 2}
    # Marking someone else's notification does nothing.
    assert c.post("/api/v1/notifications/read", json={"ids": [str(foreign.id)]}).json() == {
        "count": 2
    }
    assert client_for(other).get("/api/v1/notifications/unread-count").json() == {"count": 1}
    assert c.post("/api/v1/notifications/read", json={}).json() == {"count": 0}
    unread = c.get("/api/v1/notifications", params={"unread_only": True}).json()
    assert unread["total"] == 0
    assert c.get("/api/v1/auth/me").json()["unread_notifications"] == 0
