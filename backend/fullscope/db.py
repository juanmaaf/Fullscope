"""SQLite engine (ADR-0004)."""

from typing import Any

from sqlalchemy import create_engine, event

from fullscope import settings

settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
engine = create_engine(settings.DATABASE_URL)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection: Any, _record: Any) -> None:
    # SQLite leaves foreign keys off by default; WAL lets reads run during a write.
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.close()
