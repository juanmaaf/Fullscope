"""Categories API. Every route needs a session."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.categories import service
from fullscope.categories.models import Category
from fullscope.db import get_db

router = APIRouter(
    prefix="/api/categories", tags=["categories"], dependencies=[Depends(require_session)]
)
Db = Annotated[Session, Depends(get_db)]


class CategoryIn(BaseModel):
    name: str
    parent_code: str


class CategoryChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    parent_code: str | None = None
    hidden: bool | None = None


class MergeIn(BaseModel):
    into: int


class CategoryOut(BaseModel):
    id: int
    default_key: str | None
    name: str | None  # None: show the translated default_key
    parent_code: str
    hidden: bool
    posting_count: int


def _out(category: Category, posting_count: int) -> CategoryOut:
    return CategoryOut(
        id=category.id,
        default_key=category.default_key,
        name=category.name,
        parent_code=category.parent_code,
        hidden=category.hidden,
        posting_count=posting_count,
    )


def _http_error(e: Exception) -> HTTPException:
    if isinstance(e, service.NotFound):
        return HTTPException(status_code=404, detail="No such category.")
    if isinstance(e, service.DuplicateName | service.HasPostings):
        return HTTPException(status_code=409, detail=str(e))
    return HTTPException(status_code=422, detail=str(e))


Errors = (service.InvalidCategory, service.DuplicateName, service.NotFound, service.HasPostings)


@router.get("")
def list_categories(db: Db) -> list[CategoryOut]:
    return [_out(category, count) for category, count in service.list_categories(db)]


@router.post("", status_code=201)
def create_category(form: CategoryIn, db: Db) -> CategoryOut:
    try:
        return _out(service.create_category(db, form.name, form.parent_code), 0)
    except Errors as e:
        raise _http_error(e) from e


@router.patch("/{category_id}")
def update_category(
    category_id: int, change: CategoryChange, db: Db, confirm_closed: bool = False
) -> CategoryOut:
    try:
        category = service.update_category(
            db, category_id, change.name, change.parent_code, change.hidden, confirm_closed
        )
    except Errors as e:
        raise _http_error(e) from e
    return _out(category, service.posting_count(db, category.id))


@router.post("/{category_id}/merge", status_code=204)
def merge_category(category_id: int, form: MergeIn, db: Db, confirm_closed: bool = False) -> None:
    try:
        service.merge_category(db, category_id, form.into, confirm_closed)
    except Errors as e:
        raise _http_error(e) from e


@router.delete("/{category_id}", status_code=204)
def delete_category(category_id: int, db: Db) -> None:
    try:
        service.delete_category(db, category_id)
    except Errors as e:
        raise _http_error(e) from e
