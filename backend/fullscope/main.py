"""FastAPI app: the API under /api, and the built SPA when STATIC_DIR is set (ADR-0006)."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from fullscope import settings

app = FastAPI(
    title="Fullscope",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


if settings.STATIC_DIR:
    static = Path(settings.STATIC_DIR)
    app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        # Client-side routes load index.html; unknown API paths stay 404.
        if path.startswith("api/"):
            raise HTTPException(status_code=404)
        return FileResponse(static / "index.html")
