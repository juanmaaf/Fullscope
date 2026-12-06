"""Sign-in API, and `require_session` for every other /api route (ADR-0009)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth import service
from fullscope.db import get_db

COOKIE = "fullscope_session"

router = APIRouter(prefix="/api/auth", tags=["auth"])
Db = Annotated[Session, Depends(get_db)]


def require_session(request: Request, db: Db) -> None:
    """Dependency for every /api router except health and this one."""
    if not service.session_valid(db, request.cookies.get(COOKIE)):
        raise HTTPException(status_code=401, detail="Sign in first.")


class Status(BaseModel):
    setup_needed: bool
    signed_in: bool


class SetupForm(BaseModel):
    setup_code: str
    username: str
    password: str


class SignInForm(BaseModel):
    username: str
    password: str


def _set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=service.SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="strict",
        # HTTPS as seen by uvicorn: behind a proxy, see docs/using/self-hosting.md.
        secure=request.url.scheme == "https",
    )


@router.get("/status")
def status(request: Request, db: Db) -> Status:
    service.ensure_setup_code(db)
    return Status(
        setup_needed=service.setup_needed(db),
        signed_in=service.session_valid(db, request.cookies.get(COOKIE)),
    )


@router.post("/setup", status_code=204)
def setup(form: SetupForm, request: Request, response: Response, db: Db) -> None:
    try:
        token = service.create_account(db, form.setup_code, form.username, form.password)
    except service.AccountExists as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except service.WrongSetupCode as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except service.SetupError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    _set_cookie(request, response, token)


@router.post("/login", status_code=204)
def login(form: SignInForm, request: Request, response: Response, db: Db) -> None:
    try:
        token = service.sign_in(db, form.username, form.password)
    except service.TooManyFailures as e:
        raise HTTPException(
            status_code=429, detail="Too many failed sign-ins. Wait 15 minutes."
        ) from e
    if token is None:
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    _set_cookie(request, response, token)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db) -> None:
    service.sign_out(db, request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, httponly=True, samesite="strict")
