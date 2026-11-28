import os
import tempfile

# Before any fullscope import: the engine is built from this at import time.
os.environ["FULLSCOPE_DATA_DIR"] = tempfile.mkdtemp(prefix="fullscope-test-")

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete

from fullscope.auth import service
from fullscope.auth.models import LoginSession, User
from fullscope.db import SessionLocal


@pytest.fixture(scope="session", autouse=True)
def _migrated() -> None:
    # The real migrations, so tests also prove they run.
    command.upgrade(Config(toml_file=Path(__file__).parents[1] / "pyproject.toml"), "head")


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    with SessionLocal() as db:
        db.execute(delete(LoginSession))
        db.execute(delete(User))
        db.commit()
    monkeypatch.setattr(service, "_setup_code", None)
    monkeypatch.setattr(service, "_failures", [])
    yield
