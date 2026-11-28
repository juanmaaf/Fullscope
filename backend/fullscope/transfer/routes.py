"""Export and import API."""

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.db import get_db
from fullscope.transfer import service

router = APIRouter(
    prefix="/api", tags=["export and import"], dependencies=[Depends(require_session)]
)
Db = Annotated[Session, Depends(get_db)]


@router.get("/export")
def export(db: Db) -> Response:
    data = service.export(db)
    filename = f"fullscope-export-{data.exported_at.date().isoformat()}.json"
    return Response(
        content=data.model_dump_json(indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import", status_code=204)
def import_file(db: Db, data: Annotated[Any, Body()]) -> None:
    try:
        service.import_file(db, service.parse(data))
    except service.NotEmpty as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except service.InvalidImport as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
