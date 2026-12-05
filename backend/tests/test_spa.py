import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fullscope import main, settings


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<title>Fullscope</title>")
    (static / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setattr(settings, "STATIC_DIR", str(static))
    return TestClient(importlib.reload(main).app)


def test_client_routes_load_the_spa(client: TestClient) -> None:
    response = client.get("/accounts/1")
    assert response.status_code == 200
    assert "<title>Fullscope</title>" in response.text


def test_unknown_api_path_is_404(client: TestClient) -> None:
    assert client.get("/api/nope").status_code == 404


def test_top_level_files_are_served(client: TestClient) -> None:
    response = client.get("/favicon.svg")
    assert response.status_code == 200
    assert response.text == "<svg/>"


@pytest.mark.parametrize("path", ["/%2e%2e/secret.txt", "/..%2Fsecret.txt"])
def test_files_outside_the_static_folder_are_not_served(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert "secret" not in response.text


def test_a_nul_byte_in_the_path_loads_the_spa(client: TestClient) -> None:
    assert client.get("/%00").status_code == 200
