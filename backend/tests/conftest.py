import os

from app.core.config import Settings, get_settings

# Point the app at the test database before any engine is created.
_base = Settings()
os.environ["DATABASE_URL"] = _base.test_database_url
os.environ["ENVIRONMENT"] = "test"
get_settings.cache_clear()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())
