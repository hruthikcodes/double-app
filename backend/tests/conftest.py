"""Test harness: a real Postgres database (`double_test`) migrated with Alembic once per session,
emptied after every test. Reference data (cities, localities) is kept; settings are re-seeded."""

import os
import tempfile
import uuid
from collections.abc import Callable, Iterator

from app.core.config import BACKEND_DIR, Settings, get_settings

_base = Settings()
os.environ.update(
    {
        "DATABASE_URL": _base.test_database_url,
        "ENVIRONMENT": "test",
        "RATE_LIMIT_ENABLED": "false",
        "ARGON2_TIME_COST": "1",
        "ARGON2_MEMORY_KIB": "1024",
        "DOCS_MODE": "public",
        "UPLOAD_DIR": tempfile.mkdtemp(prefix="double-test-uploads-"),
        "PUBLIC_BASE_URL": "http://testserver",
        "BACKUP_DIR": "/nonexistent",
    }
)
get_settings.cache_clear()

import pytest  # noqa: E402
from alembic.config import Config as AlembicConfig  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from alembic import command  # noqa: E402
from app.api.deps import ACCESS_COOKIE  # noqa: E402
from app.core import clock  # noqa: E402
from app.core.db import get_engine, session_factory  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import AuditLog, Base, User  # noqa: E402
from app.models.enums import Role  # noqa: E402
from app.services import activity, platform_settings  # noqa: E402
from app.services import auth as auth_service  # noqa: E402
from app.services.seed import seed_reference_data  # noqa: E402

KEEP_TABLES = {"cities", "localities"}
DEFAULT_PASSWORD = "correct-horse-42"


@event.listens_for(AuditLog, "before_insert")
def _every_action_has_a_sentence(_mapper: object, _connection: object, row: AuditLog) -> None:
    assert activity.knows(row.action), f"Add {row.action!r} to TEXT in services/activity.py"


@pytest.fixture(scope="session", autouse=True)
def _database() -> Iterator[None]:
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    with session_factory()() as db:
        seed_reference_data(db)
    yield
    get_engine().dispose()


def _whatever_was_recorded_reads_well() -> None:
    """The team reads these sentences, so check them with all that the tests make happen."""
    with session_factory()() as db:
        rows = db.scalars(select(AuditLog)).all()
        for row, entry in zip(rows, activity.entries(db, rows), strict=True):
            said = " ".join([entry.text, *(d.label + d.value for d in entry.details)])
            assert "something" not in entry.text and not set("{}[]") & set(said), (row.action, said)


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    yield
    clock.reset()
    limiter.reset()
    limiter.enabled = False
    try:
        _whatever_was_recorded_reads_well()
    finally:
        _empty_tables()


def _empty_tables() -> None:
    # Deleting the few rows a test leaves behind is ~15× faster than truncating every table.
    tables = [t.name for t in reversed(Base.metadata.sorted_tables) if t.name not in KEEP_TABLES]
    with get_engine().begin() as conn:
        conn.execute(text("; ".join(f"DELETE FROM {name}" for name in tables)))
    with session_factory()() as db:
        platform_settings.seed_defaults(db)
        db.commit()


@pytest.fixture(scope="session")
def app() -> FastAPI:
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


@pytest.fixture
def db() -> Iterator[Session]:
    with session_factory()() as session:
        yield session


MakeUser = Callable[..., User]


@pytest.fixture
def make_user(db: Session) -> MakeUser:
    def _make(
        role: Role = Role.business_owner,
        *,
        email: str | None = None,
        password: str = DEFAULT_PASSWORD,
        full_name: str = "Test User",
        is_active: bool = True,
    ) -> User:
        user = auth_service.create_user(
            db,
            email=email or f"{role.value}-{uuid.uuid4().hex[:8]}@example.com",
            password=password,
            full_name=full_name,
            role=role,
        )
        user.is_active = is_active
        db.commit()
        return user

    return _make


def login_as(client: TestClient, user: User) -> TestClient:
    """Authenticate a TestClient without the cost of argon2 (sets a valid access cookie)."""
    token, _ = create_access_token(user.id, user.role.value)
    client.cookies.set(ACCESS_COOKIE, token)
    return client


ClientFor = Callable[[User | None], TestClient]


@pytest.fixture
def client_for(app: FastAPI) -> ClientFor:
    def _client(user: User | None = None) -> TestClient:
        c = TestClient(app)
        return login_as(c, user) if user is not None else c

    return _client
