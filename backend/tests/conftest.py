import os
import secrets
import tempfile

# Before any fullscope import: the engine is built from this at import time.
os.environ["FULLSCOPE_DATA_DIR"] = tempfile.mkdtemp(prefix="fullscope-test-")

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete

from fullscope.auth import service
from fullscope.db import Base, SessionLocal
from fullscope.main import app  # also loads every model into Base.metadata


@pytest.fixture(scope="session", autouse=True)
def _migrated() -> None:
    # The real migrations, so tests also prove they run.
    command.upgrade(Config(toml_file=Path(__file__).parents[1] / "pyproject.toml"), "head")


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(delete(table))
        db.commit()
    monkeypatch.setattr(service, "_setup_code", None)
    monkeypatch.setattr(service, "_failures", [])
    yield


@pytest.fixture
def signed_in(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """A client signed in to a freshly set up account."""
    client = TestClient(app)
    monkeypatch.setattr(service, "_setup_code", "test-code")
    form = {"setup_code": "test-code", "username": "owner", "password": secrets.token_urlsafe(16)}
    assert client.post("/api/auth/setup", json=form).status_code == 204
    return client
