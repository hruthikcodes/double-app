"""Role guards on a throwaway router, independent of feature endpoints."""

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.api.deps import AdminUser, CurrentUser, OwnerOrAdmin, Redeemer
from app.core.errors import install_error_handlers
from app.models.enums import Role
from tests.conftest import MakeUser, login_as

router = APIRouter()


@router.get("/any")
def any_user(user: CurrentUser) -> dict[str, str]:
    return {"role": user.role.value}


@router.get("/admin")
def admin_only(user: AdminUser) -> dict[str, str]:
    return {"role": user.role.value}


@router.get("/owner-or-admin")
def owner_or_admin(user: OwnerOrAdmin) -> dict[str, str]:
    return {"role": user.role.value}


@router.get("/redeem")
def redeemer(user: Redeemer) -> dict[str, str]:
    return {"role": user.role.value}


@pytest.fixture
def guard_app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.include_router(router)
    return app


EXPECTED = {
    "/any": {Role.admin, Role.business_owner, Role.business_staff, Role.influencer},
    "/admin": {Role.admin},
    "/owner-or-admin": {Role.admin, Role.business_owner},
    "/redeem": {Role.admin, Role.business_owner, Role.business_staff},
}


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("path", list(EXPECTED))
def test_role_matrix(guard_app: FastAPI, make_user: MakeUser, role: Role, path: str) -> None:
    client = login_as(TestClient(guard_app), make_user(role))
    res = client.get(path)
    if role in EXPECTED[path]:
        assert res.status_code == 200
    else:
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize("path", list(EXPECTED))
def test_anonymous_gets_401(guard_app: FastAPI, path: str) -> None:
    res = TestClient(guard_app).get(path)
    assert res.status_code == 401


def test_tampered_token_is_rejected(guard_app: FastAPI, make_user: MakeUser) -> None:
    client = login_as(TestClient(guard_app), make_user(Role.business_owner))
    token = client.cookies.get("double_access")
    assert token
    client.cookies.set("double_access", token[:-2] + ("aa" if token[-2:] != "aa" else "bb"))
    assert client.get("/any").status_code == 401
