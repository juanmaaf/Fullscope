import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fullscope import main, settings


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>Fullscope</title>")
    monkeypatch.setattr(settings, "STATIC_DIR", str(tmp_path))
    return TestClient(importlib.reload(main).app)


def test_client_routes_load_the_spa(client: TestClient) -> None:
    response = client.get("/accounts/1")
    assert response.status_code == 200
    assert "<title>Fullscope</title>" in response.text


def test_unknown_api_path_is_404(client: TestClient) -> None:
    assert client.get("/api/nope").status_code == 404
