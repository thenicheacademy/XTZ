"""Turn owner-provided content into stored chunks."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from xtz.chunking import chunk_text
from xtz.crawl import CrawledPage, crawl_site
from xtz.extract import ExtractError, extract_upload
from xtz.llm import ModelConfig, ModelError, embed_texts
from xtz.retrieval import pack_vector


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def add_source(
    conn: sqlite3.Connection,
    *,
    kind: str,
    title: str,
    text: str,
    origin: str | None = None,
    model: ModelConfig | None = None,
) -> int:
    chunks = chunk_text(text)
    if not chunks:
        raise ValueError("That source did not contain enough text to index.")
    cur = conn.execute(
        """
        INSERT INTO sources(kind, title, origin, status, chunk_count, created_at)
        VALUES (?, ?, ?, 'ready', ?, ?)
        """,
        (kind, title.strip() or "Untitled", origin, len(chunks), _now()),
    )
    source_id = int(cur.lastrowid)
    chunk_ids: list[int] = []
    for ordinal, content in enumerate(chunks):
        chunk_cur = conn.execute(
            "INSERT INTO chunks(source_id, ordinal, content) VALUES (?, ?, ?)",
            (source_id, ordinal, content),
        )
        chunk_id = int(chunk_cur.lastrowid)
        chunk_ids.append(chunk_id)
        conn.execute(
            "INSERT INTO chunks_fts(content, title, source_id, chunk_id) VALUES (?, ?, ?, ?)",
            (content, title, source_id, chunk_id),
        )
    conn.commit()
    if model and model.embeddings_enabled:
        try:
            store_embeddings(conn, chunk_ids, chunks, model)
        except ModelError:
            # Keyword search still works if embeddings fail.
            pass
    return source_id


def store_embeddings(
    conn: sqlite3.Connection,
    chunk_ids: list[int],
    texts: list[str],
    model: ModelConfig,
) -> None:
    batch_size = 16
    for start in range(0, len(texts), batch_size):
        batch_ids = chunk_ids[start : start + batch_size]
        batch_texts = texts[start : start + batch_size]
        vectors = embed_texts(model, batch_texts)
        for chunk_id, vector in zip(batch_ids, vectors):
            conn.execute(
                """
                INSERT INTO embeddings(chunk_id, model, dim, vector)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(chunk_id) DO UPDATE SET model = excluded.model, dim = excluded.dim, vector = excluded.vector
                """,
                (chunk_id, model.embedding_model, len(vector), pack_vector(vector)),
            )
    conn.commit()


def ingest_paste(conn: sqlite3.Connection, title: str, text: str, model: ModelConfig | None = None) -> int:
    if not text or not text.strip():
        raise ValueError("Paste some text to add.")
    return add_source(conn, kind="paste", title=title or "Pasted notes", text=text, model=model)


def ingest_upload(
    conn: sqlite3.Connection,
    filename: str,
    data: bytes,
    model: ModelConfig | None = None,
) -> int:
    try:
        text = extract_upload(filename, data)
    except ExtractError as exc:
        raise ValueError(str(exc)) from exc
    title = filename.rsplit("/", 1)[-1]
    return add_source(conn, kind="upload", title=title, text=text, origin=filename, model=model)


def ingest_crawl(
    conn: sqlite3.Connection,
    seed: str,
    *,
    page_cap: int,
    timeout: float,
    model: ModelConfig | None = None,
) -> list[int]:
    pages: list[CrawledPage] = crawl_site(seed, page_cap=page_cap, timeout=timeout)
    ids: list[int] = []
    for page in pages:
        ids.append(
            add_source(
                conn,
                kind="crawl",
                title=page.title,
                text=page.text,
                origin=page.url,
                model=model,
            )
        )
    return ids


def delete_source(conn: sqlite3.Connection, source_id: int) -> None:
    chunk_ids = [int(r["id"]) for r in conn.execute("SELECT id FROM chunks WHERE source_id = ?", (source_id,))]
    for chunk_id in chunk_ids:
        conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (chunk_id,))
    conn.execute("DELETE FROM sources WHERE id = ?", (source_id,))
    conn.commit()


def list_sources(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, kind, title, origin, status, error, chunk_count, created_at
        FROM sources
        ORDER BY id DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def reindex_embeddings(conn: sqlite3.Connection, model: ModelConfig) -> int:
    if not model.embeddings_enabled:
        return 0
    rows = conn.execute("SELECT id, content FROM chunks ORDER BY id").fetchall()
    if not rows:
        return 0
    store_embeddings(conn, [int(r["id"]) for r in rows], [str(r["content"]) for r in rows], model)
    return len(rows)
