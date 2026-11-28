"""The one local account: setup, sign-in, sessions and the sign-in rate limit (ADR-0009)."""

import hashlib
import logging
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from fullscope.auth.models import LoginSession, User

PASSWORD_MIN = 12  # NIST SP 800-63B; no composition rules
PASSWORD_MAX = 1024  # bounds the hashing work per request
SESSION_DAYS = 30
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 15 * 60

# argon2-cffi's defaults are Argon2id with the RFC 9106 low-memory profile.
_hasher = PasswordHasher()
# Verified when the username is wrong, so both failures take the same time.
_DUMMY_HASH = _hasher.hash("not a password")
# Uvicorn's logger is the one that reaches the container log.
_log = logging.getLogger("uvicorn.error")


class SetupError(Exception):
    """Setup refused because the input is invalid."""


class AccountExists(SetupError):
    pass


class WrongSetupCode(SetupError):
    pass


class TooManyFailures(Exception):
    """Sign-in locked until the failure window passes."""


def setup_needed(db: Session) -> bool:
    return db.scalar(select(func.count()).select_from(User)) == 0


# --- Setup code: proves the person creating the account can read the container log.

_setup_code: str | None = None


def ensure_setup_code(db: Session) -> None:
    """Create and log a one-time setup code while no account exists."""
    global _setup_code
    if _setup_code is None and setup_needed(db):
        _setup_code = secrets.token_urlsafe(9)
        _log.warning("Fullscope setup code: %s", _setup_code)


def check_password_length(password: str) -> None:
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise SetupError(f"Password must be {PASSWORD_MIN} to {PASSWORD_MAX} characters.")


def create_account(db: Session, setup_code: str, username: str, password: str) -> str:
    """Create the account and return a session token for it."""
    global _setup_code
    if not setup_needed(db):
        raise AccountExists("An account already exists.")
    if _setup_code is None or not secrets.compare_digest(setup_code.encode(), _setup_code.encode()):
        raise WrongSetupCode("Wrong setup code. It is in the container log.")
    if not username.strip():
        raise SetupError("Username is required.")
    check_password_length(password)
    db.add(User(username=username, password_hash=_hasher.hash(password), created_at=_now()))
    db.commit()
    _setup_code = None
    return _start_session(db)


def reset_account(db: Session) -> None:
    """Delete the account and every session; other data stays. Setup runs again."""
    db.execute(delete(LoginSession))
    db.execute(delete(User))
    db.commit()


# --- Sign-in rate limit: in memory, for the whole app (one account).

# An attempt counts as a failure from the start, under the lock, so parallel requests
# can't all pass the check before any of them fails. Success clears the list.
_failures: list[float] = []
_failures_lock = threading.Lock()


def _monotonic() -> float:
    return time.monotonic()


def _count_attempt() -> None:
    with _failures_lock:
        cutoff = _monotonic() - FAILURE_WINDOW_SECONDS
        _failures[:] = [t for t in _failures if t > cutoff]
        if len(_failures) >= MAX_FAILURES:
            raise TooManyFailures
        _failures.append(_monotonic())


def sign_in(db: Session, username: str, password: str) -> str | None:
    """Return a new session token, or None for a wrong username or password."""
    _count_attempt()
    user = db.scalar(select(User))
    known = user is not None and user.username == username
    ok = False
    if len(password) <= PASSWORD_MAX:
        try:
            _hasher.verify(user.password_hash if user and known else _DUMMY_HASH, password)
            ok = known
        except VerifyMismatchError:
            pass
    if not ok:
        return None
    with _failures_lock:
        _failures.clear()
    return _start_session(db)


# --- Sessions: the cookie holds a random token; the database holds its hash.


def _now() -> datetime:
    return datetime.now(UTC)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _start_session(db: Session) -> str:
    now = _now()
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=_hash_token(token),
            created_at=now,
            expires_at=now + timedelta(days=SESSION_DAYS),
        )
    )
    db.commit()
    return token


def session_valid(db: Session, token: str | None) -> bool:
    if not token:
        return False
    found = db.scalar(
        select(LoginSession.id).where(
            LoginSession.token_hash == _hash_token(token), LoginSession.expires_at > _now()
        )
    )
    return found is not None


def sign_out(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == _hash_token(token)))
        db.commit()
