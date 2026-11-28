# Backend

Python 3.14, FastAPI, SQLAlchemy 2, Alembic, SQLite ([ADR-0003](../docs/adr/0003-backend-python-fastapi-sqlalchemy.md), [ADR-0004](../docs/adr/0004-sqlite-money-as-integer-minor-units.md)). Install [uv](https://docs.astral.sh/uv/).

| Task | Command |
|---|---|
| Install | `uv sync` |
| Migrate | `uv run alembic upgrade head` |
| Run (port 8000) | `uv run uvicorn fullscope.main:app --reload` |
| New migration | `uv run alembic revision -m "<what>"` |
| Test | `uv run pytest` |
| Lint and types | `uv run ruff format . && uv run ruff check . && uv run pyright && uv run lint-imports` |

The database file goes to `data/fullscope.db` (`FULLSCOPE_DATA_DIR` changes the folder).

## Layout

One package per feature under `fullscope/`, each with `routes`, `service`, `models` and `core` (pure logic, no SQLAlchemy or FastAPI). import-linter enforces the layers.
