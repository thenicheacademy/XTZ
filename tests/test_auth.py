from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from xtz.app import create_app
from xtz.auth import admin_token_configured, check_admin_token
from xtz.config import Settings
from xtz.db import connect, get_meta, init_db


def test_first_run_generates_token_and_has_no_default(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        host="127.0.0.1",
        port=8080,
        demo=False,
        admin_token=None,
        session_days=1,
        max_upload_bytes=1024,
        crawl_page_cap=5,
        crawl_timeout_s=5,
        chat_rate_limit=30,
        chat_rate_window_s=60,
        public_base_url=None,
    )
    app = create_app(settings)
    token = app.state.generated_admin_token
    assert token
    assert token != "admin"
    assert token != "password"
    assert settings.token_file.read_text(encoding="utf-8").strip() == token

    conn = connect(settings.db_path)
    init_db(conn)
    assert admin_token_configured(conn)
    stored = get_meta(conn, "admin_token_hash")
    assert stored
    assert token not in stored
    assert check_admin_token(conn, token)
    assert not check_admin_token(conn, "admin")
    assert not check_admin_token(conn, "password")


def test_dashboard_requires_login(client: TestClient) -> None:
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"

    denied = client.get("/api/admin/overview")
    assert denied.status_code == 401


def test_wrong_token_is_rejected(client: TestClient) -> None:
    response = client.post("/login", data={"token": "wrong-token"})
    assert response.status_code == 401
    assert client.get("/api/admin/overview").status_code == 401


def test_valid_token_opens_admin_api(admin_client: TestClient) -> None:
    response = admin_client.get("/api/admin/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["brand"]["name"] == "XTZ"
    assert "api_key" not in payload["settings"]
    assert payload["settings"]["api_key_set"] is False
