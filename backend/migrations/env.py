"""Alembic runs online against the SQLite file from settings (ADR-0004).

A test can pass its own connection in `config.attributes["connection"]`.
"""

from alembic import context
from sqlalchemy import Connection

from fullscope.db import engine

target_metadata = None


def run(connection: Connection) -> None:
    # render_as_batch: SQLite can't ALTER most constraints; batch mode copies the table.
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


if (given := context.config.attributes.get("connection")) is not None:
    run(given)
else:
    with engine.connect() as connection:
        run(connection)
