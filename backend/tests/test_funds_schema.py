"""The fund columns (#203, ADR-0018): the upgrade keeps every row, and only a 133 posting
names a fund. Fake data only."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, event, text
from sqlalchemy.exc import IntegrityError

BEFORE = "d4a8f2b6c913"
DATA = """
INSERT INTO account (id, name, name_key, type, currency, created_at) VALUES
  (1, 'Bank', 'bank', 'cash', 'EUR', '2026-01-01'),
  (2, 'Fund', 'fund', 'investment', 'EUR', '2026-01-01'),
  (3, 'Plan', 'plan', 'pension', 'EUR', '2026-01-01');
INSERT INTO balance (id, account_id, date, amount_minor, created_at) VALUES
  (1, 2, '2026-01-31', 90000, '2026-01-31');
INSERT INTO entry (id, date, template, note, created_at) VALUES
  (1, '2026-02-10', 'transfer', NULL, '2026-02-10');
INSERT INTO posting (id, entry_id, account_id, currency, amount_minor) VALUES
  (1, 1, 1, 'EUR', -10000),
  (2, 1, 2, 'EUR', 10000)
"""


def _foreign_keys_on(dbapi_connection: Any, _record: Any) -> None:
    # As the app runs: with foreign keys on, rebuilding a table would cascade.
    dbapi_connection.execute("PRAGMA foreign_keys = ON")


@contextmanager
def migrate(path: Path, revision: str, then: str | None = None) -> Generator[Connection]:
    """A database at `revision` with DATA in it, then upgraded to `then`."""
    engine = create_engine(f"sqlite:///{path}")
    event.listen(engine, "connect", _foreign_keys_on)
    config = Config(toml_file=Path(__file__).parents[1] / "pyproject.toml")
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)
        for statement in filter(str.strip, DATA.split(";")):
            connection.execute(text(statement))
        connection.commit()
        if then:
            command.upgrade(config, then)
        yield connection
    engine.dispose()


def test_upgrading_keeps_accounts_entries_and_postings(tmp_path: Path) -> None:
    with migrate(tmp_path / "before-203.db", BEFORE, then="head") as connection:
        rows = connection.execute(text("SELECT id, isin, units FROM account ORDER BY id")).all()
        postings = connection.execute(
            text("SELECT id, account_id, amount_minor, fund_account_id FROM posting ORDER BY id")
        ).all()
        balances = connection.execute(text("SELECT count(*) FROM balance")).scalar()
    assert [tuple(r) for r in rows] == [(1, None, None), (2, None, None), (3, None, None)]
    assert [tuple(p) for p in postings] == [(1, 1, -10000, None), (2, 2, 10000, None)]
    assert balances == 1


@pytest.mark.parametrize(
    ("system_code", "fund", "ok"),
    [("133", 2, True), ("133", None, False), ("117", 2, False), (None, 2, False)],
)
def test_only_a_133_posting_names_a_fund_and_it_must(
    tmp_path: Path, system_code: str | None, fund: int | None, ok: bool
) -> None:
    insert = text(
        "INSERT INTO posting (entry_id, account_id, system_code, currency, amount_minor,"
        " fund_account_id) VALUES (1, :account, :code, 'EUR', 500, :fund)"
    )
    values = {"account": None if system_code else 1, "code": system_code, "fund": fund}
    with migrate(tmp_path / "check.db", "head") as connection:
        if ok:
            connection.execute(insert, values)
        else:
            with pytest.raises(IntegrityError):
                connection.execute(insert, values)


def test_a_fund_named_by_a_posting_cant_be_deleted(tmp_path: Path) -> None:
    with migrate(tmp_path / "restrict.db", "head") as connection:
        connection.execute(
            text(
                "INSERT INTO posting (entry_id, system_code, currency, amount_minor,"
                " fund_account_id) VALUES (1, '133', 'EUR', 500, 3)"
            )
        )
        with pytest.raises(IntegrityError):  # the plan has no postings of its own
            connection.execute(text("DELETE FROM account WHERE id = 3"))
