"""Single-owner authentication. No default password is ever shipped."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from xtz.db import get_meta, set_meta

PBKDF2_ROUNDS = 210_000
TOKEN_BYTES = 24


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_secret(secret: str, salt: bytes | None = None) -> str:
    if salt is None:
        salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_secret(secret: str, stored: str) -> bool:
    try:
        algo, rounds_s, salt_hex, digest_hex = stored.split("$", 3)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    rounds = int(rounds_s)
    salt = bytes.fromhex(salt_hex)
    expected = bytes.fromhex(digest_hex)
    actual = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(actual, expected)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_admin_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def ensure_admin_token(
    conn: sqlite3.Connection,
    *,
    provided: str | None,
    token_file: Path,
) -> str | None:
    """Create or adopt the owner token. Returns the plaintext token only when newly generated."""
    existing = get_meta(conn, "admin_token_hash")
    if provided:
        set_meta(conn, "admin_token_hash", hash_secret(provided))
        return None
    if existing:
        return None
    token = generate_admin_token()
    set_meta(conn, "admin_token_hash", hash_secret(token))
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(token + "\n", encoding="utf-8")
    token_file.chmod(0o600)
    return token


def admin_token_configured(conn: sqlite3.Connection) -> bool:
    return bool(get_meta(conn, "admin_token_hash"))


def check_admin_token(conn: sqlite3.Connection, token: str) -> bool:
    stored = get_meta(conn, "admin_token_hash")
    if not stored or not token:
        return False
    return verify_secret(token, stored)


def create_session(conn: sqlite3.Connection, days: int) -> str:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    expires = now + timedelta(days=days)
    conn.execute(
        "INSERT INTO sessions(token_hash, created_at, expires_at) VALUES (?, ?, ?)",
        (hash_token(token), now.isoformat(), expires.isoformat()),
    )
    conn.commit()
    return token


def session_valid(conn: sqlite3.Connection, token: str | None) -> bool:
    if not token:
        return False
    row = conn.execute(
        "SELECT expires_at FROM sessions WHERE token_hash = ?",
        (hash_token(token),),
    ).fetchone()
    if row is None:
        return False
    try:
        expires = datetime.fromisoformat(row["expires_at"])
    except (TypeError, ValueError):
        return False
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < utcnow():
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
        conn.commit()
        return False
    return True


def destroy_session(conn: sqlite3.Connection, token: str | None) -> None:
    if not token:
        return
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
    conn.commit()


def ensure_session_secret(conn: sqlite3.Connection) -> str:
    secret = get_meta(conn, "session_secret")
    if secret:
        return secret
    secret = secrets.token_hex(32)
    set_meta(conn, "session_secret", secret)
    return secret
