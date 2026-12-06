"""Category rules API (#136). Every route needs a session."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.db import get_db
from fullscope.rules import service
from fullscope.rules.models import CategoryRule

router = APIRouter(prefix="/api/rules", tags=["rules"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class RuleIn(BaseModel):
    text: str
    category_id: int


class NewRuleIn(RuleIn):
    before_id: int | None = None  # put it just before this rule; last when absent or gone


class RuleOut(BaseModel):
    id: int
    text: str
    category_id: int


class OrderIn(BaseModel):
    rule_ids: list[int]


def _out(rule: CategoryRule) -> RuleOut:
    return RuleOut(id=rule.id, text=rule.text, category_id=rule.category_id)


@router.get("")
def list_rules(db: Db) -> list[RuleOut]:
    return [_out(rule) for rule in service.list_rules(db)]


@router.post("", status_code=201)
def add_rule(form: NewRuleIn, db: Db) -> RuleOut:
    try:
        return _out(service.add_rule(db, form.text, form.category_id, form.before_id))
    except service.InvalidRule as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


# Before /{rule_id}, so "order" isn't read as a rule id.
@router.put("/order")
def reorder(form: OrderIn, db: Db) -> list[RuleOut]:
    try:
        return [_out(rule) for rule in service.reorder(db, form.rule_ids)]
    except service.InvalidRule as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.put("/{rule_id}")
def change_rule(rule_id: int, form: RuleIn, db: Db) -> RuleOut:
    try:
        return _out(service.change_rule(db, rule_id, form.text, form.category_id))
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail="No such rule.") from e
    except service.InvalidRule as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: int, db: Db) -> None:
    try:
        service.delete_rule(db, rule_id)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail="No such rule.") from e
