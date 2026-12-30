"""Owner-editable settings stored in SQLite. Secrets never leave the server."""

from __future__ import annotations

import json
import sqlite3
import uuid

from xtz.brand import DEFAULT_COLOR, DEFAULT_GREETING, NAME
from xtz.db import get_meta, set_meta
from xtz.llm import ModelConfig, normalize_base_url
from xtz.security import parse_allowed_domains

DEFAULTS = {
    "bot_name": NAME,
    "bot_color": DEFAULT_COLOR,
    "bot_greeting": DEFAULT_GREETING,
    "allowed_domains": "",
    "provider": "openai",
    "base_url": "",
    "api_key": "",
    "chat_model": "",
    "embedding_model": "",
}


def ensure_defaults(conn: sqlite3.Connection) -> None:
    if not get_meta(conn, "bot_id"):
        set_meta(conn, "bot_id", uuid.uuid4().hex[:12])
    for key, value in DEFAULTS.items():
        if get_meta(conn, key) is None:
            set_meta(conn, key, value)


def public_settings(conn: sqlite3.Connection) -> dict:
    return {
        "bot_id": get_meta(conn, "bot_id"),
        "bot_name": get_meta(conn, "bot_name") or DEFAULTS["bot_name"],
        "bot_color": get_meta(conn, "bot_color") or DEFAULTS["bot_color"],
        "bot_greeting": get_meta(conn, "bot_greeting") or DEFAULTS["bot_greeting"],
        "allowed_domains": get_meta(conn, "allowed_domains") or "",
    }


def admin_settings(conn: sqlite3.Connection) -> dict:
    data = public_settings(conn)
    api_key = get_meta(conn, "api_key") or ""
    data.update(
        {
            "provider": get_meta(conn, "provider") or "openai",
            "base_url": get_meta(conn, "base_url") or "",
            "chat_model": get_meta(conn, "chat_model") or "",
            "embedding_model": get_meta(conn, "embedding_model") or "",
            "api_key_set": bool(api_key),
            "api_key_hint": ("••••" + api_key[-4:]) if len(api_key) >= 4 else ("••••" if api_key else ""),
        }
    )
    return data


def update_widget(conn: sqlite3.Connection, payload: dict) -> dict:
    name = str(payload.get("bot_name") or "").strip()[:80]
    color = str(payload.get("bot_color") or "").strip()
    greeting = str(payload.get("bot_greeting") or "").strip()[:280]
    domains = str(payload.get("allowed_domains") or "").strip()
    if name:
        set_meta(conn, "bot_name", name)
    if color and color.startswith("#") and len(color) in {4, 7}:
        set_meta(conn, "bot_color", color)
    if greeting:
        set_meta(conn, "bot_greeting", greeting)
    set_meta(conn, "allowed_domains", ",".join(parse_allowed_domains(domains)))
    return public_settings(conn)


def update_model(conn: sqlite3.Connection, payload: dict) -> dict:
    provider = str(payload.get("provider") or "openai").strip().lower()
    if provider not in {"openai", "ollama"}:
        provider = "openai"
    base_url = normalize_base_url(provider, str(payload.get("base_url") or ""))
    chat_model = str(payload.get("chat_model") or "").strip()[:120]
    embedding_model = str(payload.get("embedding_model") or "").strip()[:120]
    set_meta(conn, "provider", provider)
    set_meta(conn, "base_url", base_url)
    set_meta(conn, "chat_model", chat_model)
    set_meta(conn, "embedding_model", embedding_model)
    if "api_key" in payload:
        api_key = str(payload.get("api_key") or "").strip()
        # Empty string means "leave the existing key unchanged" unless clear_api_key is set.
        if payload.get("clear_api_key"):
            set_meta(conn, "api_key", "")
        elif api_key:
            set_meta(conn, "api_key", api_key)
    return admin_settings(conn)


def model_config(conn: sqlite3.Connection) -> ModelConfig:
    provider = get_meta(conn, "provider") or "openai"
    return ModelConfig(
        provider=provider,
        base_url=normalize_base_url(provider, get_meta(conn, "base_url") or ""),
        api_key=get_meta(conn, "api_key") or "",
        chat_model=get_meta(conn, "chat_model") or "",
        embedding_model=get_meta(conn, "embedding_model") or "",
    )


def allowed_domains(conn: sqlite3.Connection) -> list[str]:
    return parse_allowed_domains(get_meta(conn, "allowed_domains") or "")


def export_public_json(conn: sqlite3.Connection) -> str:
    return json.dumps(public_settings(conn))
