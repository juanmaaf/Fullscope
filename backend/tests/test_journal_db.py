from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, create_engine, delete, text
from sqlalchemy.exc import IntegrityError

from fullscope.accounts.models import Account
from fullscope.db import SessionLocal
from fullscope.journal.models import Entry, Posting

CONFIG = Path(__file__).parents[1] / "pyproject.toml"
V0_2_0_HEAD = "24a973914e0a"
NOW = datetime(2026, 3, 1, tzinfo=UTC)

# Fake data in every v0.2.0 table.
V0_2_0_ROWS = {
    "user": "(1, 'owner', 'fake-hash', '2026-01-01 10:00:00')",
    "login_session": "(1, 'fake-token-hash', '2026-01-01 10:00:00', '2026-02-01 10:00:00')",
    "account": """
        (1, 'Bank', 'bank', 'cash', 'EUR', '2026-01-01 10:00:00'),
        (2, 'Mortgage', 'mortgage', 'mortgage', 'EUR', '2026-01-01 10:00:00'),
        (3, 'Broker', 'broker', 'investment', 'USD', '2026-01-01 10:00:00')""",
    "balance": """
        (1, 1, '2026-01-31', 123456, '2026-02-01 10:00:00'),
        (2, 2, '2026-01-31', 15000000, '2026-02-01 10:00:00'),
        (3, 3, '2026-02-28', -5, '2026-03-01 10:00:00')""",
    "base_currency": "(1, 'EUR', '2026-01-01 10:00:00')",
    "exchange_rate": "(1, 'USD', '2026-01-31', '0.9123456789', '2026-02-01 10:00:00')",
}


def rows(connection: Connection, table: str) -> list[tuple[object, ...]]:
    return [tuple(row) for row in connection.execute(text(f'SELECT * FROM "{table}" ORDER BY id'))]  # noqa: S608


def test_upgrading_a_v0_2_0_database_leaves_every_row_unchanged(tmp_path: Path) -> None:
    config = Config(toml_file=CONFIG)
    engine = create_engine(f"sqlite:///{tmp_path / 'v0.2.0.db'}")
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, V0_2_0_HEAD)
        for table, values in V0_2_0_ROWS.items():
            connection.execute(text(f'INSERT INTO "{table}" VALUES {values}'))  # noqa: S608
        connection.commit()
        before = {table: rows(connection, table) for table in V0_2_0_ROWS}
        assert all(before.values())

        command.upgrade(config, "head")

        # #203 adds two empty columns to accounts: a fund's ISIN and units.
        before["account"] = [row + (None, None) for row in before["account"]]
        assert {table: rows(connection, table) for table in V0_2_0_ROWS} == before
        assert rows(connection, "entry") == []
        assert rows(connection, "posting") == []
    engine.dispose()


def test_the_migration_is_forward_only() -> None:
    head = ScriptDirectory.from_config(Config(toml_file=CONFIG)).get_revision("head")
    assert head is not None
    assert not hasattr(head.module, "downgrade")


def make_account() -> int:
    with SessionLocal() as db:
        account = Account(name="Bank", name_key="bank", type="cash", currency="EUR", created_at=NOW)
        db.add(account)
        db.commit()
        return account.id


def add_entry(*postings: Posting) -> None:
    with SessionLocal() as db:
        entry = Entry(date=date(2026, 3, 1), template="manual", created_at=NOW)
        entry.postings.extend(postings)
        db.add(entry)
        db.commit()


@pytest.mark.parametrize("both", [True, False], ids=["both", "neither"])
def test_a_posting_targets_exactly_one_account(both: bool) -> None:
    account_id, system_code = (make_account(), "629.EF") if both else (None, None)
    posting = Posting(
        account_id=account_id, system_code=system_code, currency="EUR", amount_minor=1
    )
    with pytest.raises(IntegrityError):
        add_entry(posting)


def test_an_account_with_postings_cannot_be_deleted() -> None:
    account_id = make_account()
    add_entry(
        Posting(account_id=account_id, currency="EUR", amount_minor=100),
        Posting(system_code="629.EF", currency="EUR", amount_minor=-100),
    )
    with SessionLocal() as db, pytest.raises(IntegrityError):
        db.execute(delete(Account).where(Account.id == account_id))
        db.commit()
