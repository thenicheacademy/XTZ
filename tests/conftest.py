from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from xtz.app import create_app
from xtz.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        host="127.0.0.1",
        port=8080,
        demo=True,
        admin_token="test-admin-token",
        session_days=1,
        max_upload_bytes=10 * 1024 * 1024,
        crawl_page_cap=5,
        crawl_timeout_s=5,
        chat_rate_limit=30,
        chat_rate_window_s=60,
        public_base_url="http://testserver",
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


@pytest.fixture
def admin_client(client: TestClient) -> TestClient:
    response = client.post("/login", data={"token": "test-admin-token"}, follow_redirects=False)
    assert response.status_code == 303
    return client
