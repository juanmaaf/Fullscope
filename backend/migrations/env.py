"""Alembic runs online against the SQLite file from settings (ADR-0004)."""

from alembic import context

from fullscope.db import engine

target_metadata = None

with engine.connect() as connection:
    # render_as_batch: SQLite can't ALTER most constraints; batch mode copies the table.
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
