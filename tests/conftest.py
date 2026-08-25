import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SESSION_SECRET"] = "test-session-secret-long-enough"
os.environ["ADMIN_PASSWORD"] = "test-password"
os.environ["REQUEST_LIMIT_PER_SECOND"] = "1000"
os.environ["GEMINI_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    get_settings.cache_clear()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
