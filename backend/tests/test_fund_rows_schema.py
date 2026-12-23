"""The fund row tables (#204, ADR-0025): the upgrade only adds them. Fake data only."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, text

from tests.test_funds_schema import migrate

BEFORE = "e7c2a5f8d104"
NEW = {"fund_row", "fund_row_entry"}


def _tables(connection: Connection) -> dict[str, tuple[str, list[object]]]:
    """Every table's definition and rows, but Alembic's own."""
    query = "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name != 'alembic_version'"
    return {
        name: (sql, [tuple(row) for row in connection.execute(text(f'SELECT * FROM "{name}"'))])  # noqa: S608
        for name, sql in connection.execute(text(query)).all()
    }


def test_the_upgrade_adds_two_tables_and_changes_nothing_else(tmp_path: Path) -> None:
    with migrate(tmp_path / "before-204.db", BEFORE) as connection:
        connection.execute(
            text(
                "INSERT INTO import_batch (id, account_id, source, first_date, last_date,"
                " balance_misses, balance_offers, created_at) VALUES"
                " (1, 1, 'inversis', '2026-02-10', '2026-02-10', '[]', '[]', '2026-02-11')"
            )
        )
        connection.commit()
        before = _tables(connection)
        config = Config(toml_file=Path(__file__).parents[1] / "pyproject.toml")
        config.attributes["connection"] = connection
        command.upgrade(config, "a6d3f1b8e257")
        after = _tables(connection)
    assert after.keys() - before.keys() == NEW
    assert {name: table for name, table in after.items() if name not in NEW} == before
    assert before["import_batch"][1] and before["posting"][1]
