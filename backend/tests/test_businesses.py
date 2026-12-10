from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Branch, User
from app.models.enums import Role
from tests.conftest import DEFAULT_PASSWORD, ClientFor, MakeUser
from tests.factories import locality, make_business

BUSINESS = {"name": "Café Mocha", "category": "cafe", "description": "Coffee and lunch"}


def test_owner_onboarding_flow(client_for: ClientFor, make_user: MakeUser, db: Session) -> None:
    c = client_for(make_user(Role.business_owner))
    assert c.get("/api/v1/businesses/me").json()["error"]["code"] == "no_business"

    res = c.post("/api/v1/businesses", json=BUSINESS)
    assert res.status_code == 201, res.text
    biz = res.json()
    assert biz["status"] == "active" and biz["branches"] == []
    assert c.post("/api/v1/businesses", json=BUSINESS).status_code == 409

    area = locality(db, "Chandanagar")
    res = c.post(
        f"/api/v1/businesses/{biz['id']}/branches",
        json={
            "name": "Chandanagar",
            "address": "Main Road, Chandanagar",
            "locality_id": str(area.id),
        },
    )
    assert res.status_code == 201, res.text
    branch = res.json()
    assert branch["pricing_plan"] == "per_bill"
    assert branch["locality"]["name"] == "Chandanagar"
    assert branch["locality"]["city"]["name"] == "Hyderabad"

    me = c.get("/api/v1/auth/me").json()
    assert me["business"]["name"] == "Café Mocha" and me["business"]["branch_count"] == 1
    assert c.get("/api/v1/businesses/me").json()["branches"][0]["id"] == branch["id"]


def test_business_validation(client_for: ClientFor, make_user: MakeUser) -> None:
    c = client_for(make_user(Role.business_owner))
    bad = c.post("/api/v1/businesses", json=BUSINESS | {"gstin": "123"})
    assert bad.status_code == 422 and "GSTIN" in bad.json()["error"]["message"]
    ok = c.post("/api/v1/businesses", json=BUSINESS | {"gstin": "36aabcu9603r1zm"})
    assert ok.status_code == 201 and ok.json()["gstin"] == "36AABCU9603R1ZM"
    biz_id = ok.json()["id"]
    bad_branch = c.post(
        f"/api/v1/businesses/{biz_id}/branches",
        json={"name": "X", "address": "Somewhere", "locality_id": biz_id},
    )
    assert bad_branch.status_code == 422


def test_only_owners_create_businesses(client_for: ClientFor, make_user: MakeUser) -> None:
    for role in (Role.influencer, Role.business_staff):
        assert (
            client_for(make_user(role)).post("/api/v1/businesses", json=BUSINESS).status_code == 403
        )
    assert client_for(None).post("/api/v1/businesses", json=BUSINESS).status_code == 401


def test_owner_cannot_touch_another_business(
    client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    other = make_user(Role.business_owner)
    biz, branch = make_business(db, other, "Other Café")
    c = client_for(make_user(Role.business_owner))
    area = locality(db, "Miyapur")
    assert c.get(f"/api/v1/businesses/{biz.id}").status_code == 403
    assert c.patch(f"/api/v1/businesses/{biz.id}", json={"name": "Mine now"}).status_code == 403
    assert (
        c.post(
            f"/api/v1/businesses/{biz.id}/branches",
            json={"name": "X", "address": "Somewhere", "locality_id": str(area.id)},
        ).status_code
        == 403
    )
    assert c.patch(f"/api/v1/branches/{branch.id}", json={"name": "X"}).status_code == 403
    assert c.get(f"/api/v1/businesses/{biz.id}/staff").status_code == 403
    admin = client_for(make_user(Role.admin))
    assert admin.get(f"/api/v1/businesses/{biz.id}").status_code == 200


def test_owner_cannot_change_pricing_plan_via_branch_update(
    client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    owner = make_user(Role.business_owner)
    _, branch = make_business(db, owner)
    c = client_for(owner)
    res = c.patch(f"/api/v1/branches/{branch.id}", json={"pricing_plan": "subscription"})
    assert res.status_code == 200 and res.json()["pricing_plan"] == "per_bill"
    assert (
        c.patch(
            f"/api/v1/admin/branches/{branch.id}/pricing-plan",
            json={"pricing_plan": "subscription"},
        ).status_code
        == 403
    )


def test_staff_management(
    client: TestClient, client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    owner = make_user(Role.business_owner)
    biz, branch = make_business(db, owner)
    _, foreign_branch = make_business(db, make_user(Role.business_owner), "Elsewhere")
    c = client_for(owner)

    body = {
        "email": "cashier@example.com",
        "full_name": "Sita",
        "password": "cashier-pass",
        "branch_ids": [str(foreign_branch.id)],
    }
    assert c.post(f"/api/v1/businesses/{biz.id}/staff", json=body).status_code == 422
    res = c.post(f"/api/v1/businesses/{biz.id}/staff", json=body | {"branch_ids": [str(branch.id)]})
    assert res.status_code == 201, res.text
    staff = res.json()
    assert staff["branch_ids"] == [str(branch.id)]
    dup = c.post(f"/api/v1/businesses/{biz.id}/staff", json=body | {"branch_ids": [str(branch.id)]})
    assert dup.status_code == 409

    listed = c.get(f"/api/v1/businesses/{biz.id}/staff").json()
    assert [s["email"] for s in listed] == ["cashier@example.com"]

    login = client.post(
        "/api/v1/auth/login", json={"email": "cashier@example.com", "password": "cashier-pass"}
    )
    assert login.status_code == 200
    me = login.json()
    assert me["user"]["role"] == "business_staff"
    assert me["staff_branches"][0]["name"] == branch.name
    assert me["staff_branches"][0]["locality_name"] == "Chandanagar"

    # The staff member can't manage the business.
    staff_client = client_for(db.get(User, staff["id"]))
    assert staff_client.get(f"/api/v1/businesses/{biz.id}").status_code == 403
    assert staff_client.get("/api/v1/businesses/me").status_code == 403

    res = c.delete(f"/api/v1/businesses/{biz.id}/staff/{staff['id']}")
    assert res.status_code == 204
    again = client.post(
        "/api/v1/auth/login", json={"email": "cashier@example.com", "password": "cashier-pass"}
    )
    assert again.status_code == 403


def test_update_staff_branches_and_password(
    client: TestClient, client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    owner = make_user(Role.business_owner)
    biz, branch = make_business(db, owner)
    second = Branch(
        business_id=biz.id, name="Miyapur", address="X Road", locality_id=locality(db, "Miyapur").id
    )
    db.add(second)
    db.commit()
    c = client_for(owner)
    staff = c.post(
        f"/api/v1/businesses/{biz.id}/staff",
        json={
            "email": "s2@example.com",
            "full_name": "S",
            "password": "staff-pass-1",
            "branch_ids": [str(branch.id)],
        },
    ).json()
    res = c.patch(
        f"/api/v1/businesses/{biz.id}/staff/{staff['id']}",
        json={"branch_ids": [str(branch.id), str(second.id)], "password": "staff-pass-2"},
    )
    assert res.status_code == 200
    assert set(res.json()["branch_ids"]) == {str(branch.id), str(second.id)}
    ok = client.post(
        "/api/v1/auth/login", json={"email": "s2@example.com", "password": "staff-pass-2"}
    )
    assert ok.status_code == 200


def test_admin_business_management(
    client: TestClient, client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    owner = make_user(Role.business_owner, email="mocha@example.com")
    biz, branch = make_business(db, owner)
    admin = client_for(make_user(Role.admin))

    listed = admin.get("/api/v1/admin/businesses", params={"q": "mocha"}).json()
    assert listed["total"] == 1 and listed["items"][0]["branch_count"] == 1

    res = admin.patch(f"/api/v1/admin/businesses/{biz.id}/status", json={"status": "suspended"})
    assert res.status_code == 200 and res.json()["status"] == "suspended"
    res = admin.patch(
        f"/api/v1/admin/branches/{branch.id}/pricing-plan", json={"pricing_plan": "subscription"}
    )
    assert res.status_code == 200 and res.json()["pricing_plan"] == "subscription"
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"business.status_changed", "branch.pricing_plan_changed"} <= actions

    owner_client = client_for(owner)
    assert owner_client.get("/api/v1/admin/businesses").status_code == 403


def test_admin_creates_business_for_managed_campaigns(
    client: TestClient, client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    admin = client_for(make_user(Role.admin))
    area = locality(db, "Kukatpally")
    res = admin.post(
        "/api/v1/admin/businesses",
        json={
            "owner_email": "walkin@example.com",
            "owner_name": "Walk In",
            "owner_phone": "9876543210",
            "business": {"name": "Biryani House", "category": "restaurant"},
            "branch": {
                "name": "KPHB Road",
                "address": "KPHB Main Road",
                "locality_id": str(area.id),
            },
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["business"]["branches"][0]["locality"]["name"] == "Kukatpally"
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "walkin@example.com", "password": data["temporary_password"]},
    )
    assert login.status_code == 200
    assert login.json()["business"]["name"] == "Biryani House"
    assert data["temporary_password"] != DEFAULT_PASSWORD
