"""Runtime configuration from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return int(raw)


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    host: str
    port: int
    demo: bool
    admin_token: str | None
    session_days: int
    max_upload_bytes: int
    crawl_page_cap: int
    crawl_timeout_s: float
    chat_rate_limit: int
    chat_rate_window_s: int
    public_base_url: str | None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "xtz.sqlite3"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def token_file(self) -> Path:
        return self.data_dir / "admin-token.txt"


def load_settings() -> Settings:
    data_dir = Path(os.environ.get("XTZ_DATA_DIR", "./data")).expanduser().resolve()
    token = os.environ.get("XTZ_ADMIN_TOKEN", "").strip() or None
    public = os.environ.get("XTZ_PUBLIC_URL", "").strip() or None
    return Settings(
        data_dir=data_dir,
        host=os.environ.get("XTZ_HOST", "0.0.0.0"),
        port=_env_int("XTZ_PORT", 8080),
        demo=_env_bool("XTZ_DEMO", True),
        admin_token=token,
        session_days=_env_int("XTZ_SESSION_DAYS", 14),
        max_upload_bytes=_env_int("XTZ_MAX_UPLOAD_BYTES", 10 * 1024 * 1024),
        crawl_page_cap=_env_int("XTZ_CRAWL_PAGE_CAP", 20),
        crawl_timeout_s=float(os.environ.get("XTZ_CRAWL_TIMEOUT", "10")),
        chat_rate_limit=_env_int("XTZ_CHAT_RATE_LIMIT", 30),
        chat_rate_window_s=_env_int("XTZ_CHAT_RATE_WINDOW", 60),
        public_base_url=public.rstrip("/") if public else None,
    )
