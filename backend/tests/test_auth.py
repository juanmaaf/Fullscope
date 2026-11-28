import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from fullscope.auth import service
from fullscope.auth.models import LoginSession, User
from fullscope.auth.routes import COOKIE, require_session
from fullscope.db import SessionLocal
from fullscope.main import app

# Random per run: fake, and no literal for the secrets scanner to flag.
PASSWORD = secrets.token_urlsafe(16)
WRONG = PASSWORD + "x"


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def setup_code(client: TestClient, caplog: pytest.LogCaptureFixture) -> str:
    client.get("/api/auth/status")
    line = next(r.getMessage() for r in caplog.records if "setup code" in r.getMessage())
    return line.rsplit(" ", 1)[-1]


def set_up(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    form = {"setup_code": setup_code(client, caplog), "username": "owner", "password": PASSWORD}
    assert client.post("/api/auth/setup", json=form).status_code == 204


def sign_in(client: TestClient, password: str = PASSWORD, username: str = "owner") -> int:
    form = {"username": username, "password": password}
    return client.post("/api/auth/login", json=form).status_code


def status(client: TestClient) -> dict[str, bool]:
    return client.get("/api/auth/status").json()


# --- Setup


def test_fresh_install_needs_setup(client: TestClient) -> None:
    assert status(client) == {"setup_needed": True, "signed_in": False}


def test_setup_creates_the_account_and_signs_in(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    set_up(client, caplog)
    assert status(client) == {"setup_needed": False, "signed_in": True}


def test_setup_works_once(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    code = setup_code(client, caplog)
    form = {"setup_code": code, "username": "owner", "password": PASSWORD}
    assert client.post("/api/auth/setup", json=form).status_code == 204
    assert client.post("/api/auth/setup", json=form).status_code == 409


def test_setup_needs_the_logged_code(client: TestClient) -> None:
    client.get("/api/auth/status")
    form = {"setup_code": "guess", "username": "owner", "password": PASSWORD}
    assert client.post("/api/auth/setup", json=form).status_code == 403
    assert status(client)["setup_needed"]


def test_non_ascii_setup_code_is_just_wrong(client: TestClient) -> None:
    client.get("/api/auth/status")
    form = {"setup_code": "é", "username": "owner", "password": PASSWORD}
    assert client.post("/api/auth/setup", json=form).status_code == 403


@pytest.mark.parametrize("password", ["x" * 11, "x" * 1025])
def test_setup_rejects_password_length(
    client: TestClient, caplog: pytest.LogCaptureFixture, password: str
) -> None:
    form = {"setup_code": setup_code(client, caplog), "username": "owner", "password": password}
    assert client.post("/api/auth/setup", json=form).status_code == 422
    assert status(client)["setup_needed"]


# --- Sign-in


def test_sign_in_sets_a_strict_http_only_cookie(
    caplog: pytest.LogCaptureFixture,
) -> None:
    set_up(TestClient(app), caplog)
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"username": "owner", "password": PASSWORD})
    assert response.status_code == 204
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Secure" not in cookie  # plain HTTP, as on localhost
    assert status(client)["signed_in"]


def test_wrong_password_or_username_get_the_same_answer(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    set_up(client, caplog)
    wrong_password = client.post("/api/auth/login", json={"username": "owner", "password": WRONG})
    wrong_user = client.post("/api/auth/login", json={"username": "other", "password": PASSWORD})
    assert wrong_password.status_code == wrong_user.status_code == 401
    assert wrong_password.json() == wrong_user.json()


def test_sixth_failure_locks_sign_in_until_the_window_passes(
    client: TestClient, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_up(client, caplog)
    now = 1000.0
    monkeypatch.setattr(service, "_monotonic", lambda: now)
    for _ in range(service.MAX_FAILURES):
        assert sign_in(client, WRONG) == 401
    assert sign_in(client) == 429
    now += service.FAILURE_WINDOW_SECONDS + 1
    assert sign_in(client) == 204


def test_parallel_failures_cannot_exceed_the_limit(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    set_up(client, caplog)

    def attempt(_: int) -> str:
        with SessionLocal() as db:
            try:
                return "signed in" if service.sign_in(db, "owner", WRONG) else "wrong"
            except service.TooManyFailures:
                return "locked"

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt, range(10)))
    assert results.count("wrong") == service.MAX_FAILURES
    assert results.count("locked") == 10 - service.MAX_FAILURES


def test_stored_secrets_are_hashes(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    set_up(client, caplog)
    token = client.cookies[COOKIE]
    with SessionLocal() as db:
        user = db.scalars(select(User)).one()
        sessions = db.scalars(select(LoginSession)).all()
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash
    assert [s.token_hash for s in sessions] != [token]
    assert all(token not in s.token_hash for s in sessions)


# --- Sessions


@pytest.fixture
def protected() -> TestClient:
    """An app with one route guarded like every future /api route."""
    guarded = FastAPI()

    @guarded.get("/api/thing", dependencies=[Depends(require_session)])
    def thing() -> dict[str, str]:
        return {}

    guarded.include_router(app.router)
    return TestClient(guarded)


def test_protected_route_needs_a_session(
    protected: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    assert protected.get("/api/thing").status_code == 401
    set_up(protected, caplog)
    assert protected.get("/api/thing").status_code == 200


def test_expired_session_is_refused(
    protected: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    set_up(protected, caplog)
    with SessionLocal() as db:
        db.execute(update(LoginSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()
    assert protected.get("/api/thing").status_code == 401


def test_sign_out_ends_the_session_on_the_server(
    protected: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    set_up(protected, caplog)
    token = protected.cookies[COOKIE]
    assert protected.post("/api/auth/logout").status_code == 204
    protected.cookies.set(COOKIE, token)  # a copied cookie no longer works
    assert protected.get("/api/thing").status_code == 401


def test_every_api_route_requires_a_session_except_the_public_ones() -> None:
    public = {"/api/health", "/api/auth/status", "/api/auth/setup", "/api/auth/login"}
    public |= {"/api/auth/logout", "/api/docs", "/api/openapi.json", "/api/docs/oauth2-redirect"}
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/"):
            if route.path not in public:
                calls = [d.call for d in route.dependant.dependencies]
                assert require_session in calls, route.path


# --- Forgotten password


def test_reset_deletes_the_account_and_sessions(
    protected: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    set_up(protected, caplog)
    with SessionLocal() as db:
        service.reset_account(db)
    assert protected.get("/api/thing").status_code == 401
    assert status(protected)["setup_needed"]
