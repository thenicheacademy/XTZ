from __future__ import annotations

import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import uvicorn

from xtz.app import create_app
from xtz.config import Settings


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_parallel_dashboard_requests_do_not_corrupt_sqlite(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        host="127.0.0.1",
        port=_free_port(),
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
    app = create_app(settings)
    config = uvicorn.Config(app, host=settings.host, port=settings.port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://{settings.host}:{settings.port}"
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            if httpx.get(f"{base}/health", timeout=0.2).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.05)
    else:
        server.should_exit = True
        raise AssertionError("XTZ test server did not start")

    try:
        with httpx.Client(base_url=base, follow_redirects=False, timeout=5) as client:
            login = client.post("/login", data={"token": "test-admin-token"})
            assert login.status_code == 303
            paths = ["/api/admin/overview", "/api/admin/sources", "/api/admin/conversations"] * 20

            def hit(path: str) -> int:
                return client.get(path).status_code

            with ThreadPoolExecutor(max_workers=8) as pool:
                codes = list(pool.map(hit, paths))
            assert codes == [200] * len(codes)
            sources = client.get("/api/admin/sources")
            assert sources.status_code == 200
            assert len(sources.json()["sources"]) == 5
    finally:
        server.should_exit = True
        thread.join(timeout=5)
