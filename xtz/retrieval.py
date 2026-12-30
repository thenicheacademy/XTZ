"""Keyword retrieval with optional embedding re-rank."""

from __future__ import annotations

import math
import re
import sqlite3
import struct
from dataclasses import dataclass

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "to", "of", "in",
    "on", "for", "with", "at", "by", "from", "as", "is", "are", "was", "were",
    "be", "been", "being", "it", "this", "that", "these", "those", "i", "you",
    "we", "they", "he", "she", "my", "your", "our", "their", "me", "do", "does",
    "did", "can", "could", "would", "should", "will", "just", "about", "into",
    "than", "too", "very", "what", "which", "who", "whom", "when", "where",
    "why", "how", "any", "all", "some", "please", "tell", "know",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9'-]{1,}", re.I)


@dataclass
class Hit:
    chunk_id: int
    source_id: int
    title: str
    origin: str | None
    content: str
    score: float


def tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in TOKEN_RE.findall(text)]


def content_tokens(text: str) -> list[str]:
    return [tok for tok in tokenize(text) if tok not in STOPWORDS and len(tok) > 1]


def fts_query(text: str) -> str | None:
    tokens = content_tokens(text)
    if not tokens:
        tokens = tokenize(text)
    if not tokens:
        return None
    # Prefix match keeps short visitor questions useful without exposing FTS syntax.
    parts = []
    for tok in tokens[:12]:
        safe = tok.replace('"', "")
        if safe:
            parts.append(f'"{safe}"*')
    return " OR ".join(parts) if parts else None


def pack_vector(values: list[float]) -> bytes:
    return struct.pack(f"{len(values)}f", *values)


def unpack_vector(blob: bytes, dim: int) -> list[float]:
    return list(struct.unpack(f"{dim}f", blob))


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0 or nb <= 0:
        return 0.0
    return dot / math.sqrt(na * nb)


def _token_hit(query_token: str, content_tokens_set: set[str]) -> bool:
    if query_token in content_tokens_set:
        return True
    for token in content_tokens_set:
        if token.startswith(query_token) or query_token.startswith(token):
            if min(len(token), len(query_token)) >= 4:
                return True
    return False


def overlap_ratio(query: str, content: str) -> float:
    q = content_tokens(query)
    if not q:
        q = tokenize(query)
    if not q:
        return 0.0
    c = set(tokenize(content))
    hits = sum(1 for token in q if _token_hit(token, c))
    return hits / len(q)


def search(
    conn: sqlite3.Connection,
    query: str,
    *,
    limit: int = 5,
    query_vector: list[float] | None = None,
    embedding_model: str | None = None,
) -> list[Hit]:
    match = fts_query(query)
    rows: list[sqlite3.Row] = []
    if match:
        try:
            rows = conn.execute(
                """
                SELECT c.id AS chunk_id, c.source_id, c.content, s.title, s.origin,
                       bm25(chunks_fts) AS rank
                FROM chunks_fts
                JOIN chunks c ON c.id = chunks_fts.chunk_id
                JOIN sources s ON s.id = c.source_id
                WHERE chunks_fts MATCH ? AND s.status = 'ready'
                ORDER BY rank
                LIMIT 24
                """,
                (match,),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []

    if not rows:
        # Fallback scan for very short or unusual queries.
        like_tokens = content_tokens(query)[:4]
        if like_tokens:
            clauses = " OR ".join(["c.content LIKE ?" for _ in like_tokens])
            params = [f"%{tok}%" for tok in like_tokens]
            rows = conn.execute(
                f"""
                SELECT c.id AS chunk_id, c.source_id, c.content, s.title, s.origin, 0 AS rank
                FROM chunks c
                JOIN sources s ON s.id = c.source_id
                WHERE s.status = 'ready' AND ({clauses})
                LIMIT 24
                """,
                params,
            ).fetchall()

    hits: list[Hit] = []
    for row in rows:
        overlap = max(
            overlap_ratio(query, row["content"]),
            overlap_ratio(query, str(row["title"])),
        )
        if overlap <= 0:
            continue
        score = overlap + (0.15 * (1.0 / (1.0 + abs(float(row["rank"])))))
        hits.append(
            Hit(
                chunk_id=int(row["chunk_id"]),
                source_id=int(row["source_id"]),
                title=str(row["title"]),
                origin=row["origin"],
                content=str(row["content"]),
                score=score,
            )
        )

    if query_vector and embedding_model and hits:
        ids = [hit.chunk_id for hit in hits]
        placeholders = ",".join("?" for _ in ids)
        emb_rows = conn.execute(
            f"SELECT chunk_id, dim, vector FROM embeddings WHERE model = ? AND chunk_id IN ({placeholders})",
            [embedding_model, *ids],
        ).fetchall()
        vectors = {
            int(r["chunk_id"]): unpack_vector(r["vector"], int(r["dim"]))
            for r in emb_rows
        }
        rescored: list[Hit] = []
        for hit in hits:
            vec = vectors.get(hit.chunk_id)
            semantic = cosine(query_vector, vec) if vec else 0.0
            rescored.append(
                Hit(
                    chunk_id=hit.chunk_id,
                    source_id=hit.source_id,
                    title=hit.title,
                    origin=hit.origin,
                    content=hit.content,
                    score=(0.55 * hit.score) + (0.45 * max(semantic, 0.0)),
                )
            )
        hits = rescored

    hits.sort(key=lambda h: h.score, reverse=True)
    # Keep chunks that share enough of the question to be useful.
    filtered = [h for h in hits if overlap_ratio(query, h.content) >= 0.34 or overlap_ratio(query, h.title) >= 0.34]
    if not filtered:
        return []
    best = filtered[0].score
    close = [h for h in filtered if h.score >= best * 0.82]
    return close[:limit]


def relevant_enough(query: str, hits: list[Hit]) -> bool:
    if not hits:
        return False
    best = hits[0]
    return overlap_ratio(query, best.content) >= 0.34 or best.score >= 0.6
