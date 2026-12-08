"""FastAPI app: the API under /api, and the built SPA when STATIC_DIR is set (ADR-0006)."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from fullscope import settings
from fullscope.accounts import routes as accounts
from fullscope.auth import routes as auth
from fullscope.auth import service as auth_service
from fullscope.balances import routes as balances
from fullscope.budgets import routes as budgets
from fullscope.categories import routes as categories
from fullscope.closing import routes as closing
from fullscope.closing.core import ClosedMonth
from fullscope.db import SessionLocal
from fullscope.entries import routes as entries
from fullscope.flags import routes as flags
from fullscope.funds import routes as funds
from fullscope.imports import routes as imports
from fullscope.networth import routes as networth
from fullscope.rates import routes as rates
from fullscope.rules import routes as rules
from fullscope.statement import routes as statement
from fullscope.transfer import routes as transfer


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    # A fresh install logs its setup code at start.
    with SessionLocal() as db:
        auth_service.ensure_setup_code(db)
    yield


app = FastAPI(
    title="Fullscope",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
    lifespan=lifespan,
)


@app.exception_handler(ClosedMonth)
async def closed_month(_request: Request, e: ClosedMonth) -> JSONResponse:
    """Any guarded write that touches a closed month without ?confirm_closed=true (#139)."""
    detail = {"code": "closed_month", "closed_through": e.closed_through.isoformat()}
    return JSONResponse(status_code=409, content={"detail": detail})


app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(closing.router)
app.include_router(balances.router)
app.include_router(budgets.router)
app.include_router(categories.router)
app.include_router(entries.router)
app.include_router(flags.router)
app.include_router(flags.wallet_router)
app.include_router(flags.vehicle_router)
app.include_router(funds.router)
app.include_router(imports.router)
app.include_router(rates.router)
app.include_router(rules.router)
app.include_router(statement.router)
app.include_router(networth.router)
app.include_router(networth.allocation_router)
app.include_router(transfer.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


if settings.STATIC_DIR:
    static = Path(settings.STATIC_DIR)
    app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        # Client-side routes load index.html; unknown API paths stay 404.
        # Files Vite copies from public/ (favicons) are served as they are.
        if path.startswith("api/"):
            raise HTTPException(status_code=404)
        # is_file() first: resolve() raises on a NUL byte, is_file() returns False.
        file = static / path
        if file.is_file() and file.resolve().is_relative_to(static.resolve()):
            return FileResponse(file)
        return FileResponse(static / "index.html")
