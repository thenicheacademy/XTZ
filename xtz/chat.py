"""Grounded answers with citations, including a no-key demo path."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone

from xtz.brand import NAME
from xtz.llm import ModelConfig, ModelError, chat_complete, embed_texts
from xtz.retrieval import Hit, relevant_enough, search

IDK = "I don't know. The available content does not cover that."
GREETING_RE = re.compile(r"^\s*(hi|hello|hey|good (morning|afternoon|evening)|howdy)\b[\s!.]*$", re.I)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def citations_from(hits: list[Hit]) -> list[dict]:
    seen: set[int] = set()
    items: list[dict] = []
    for hit in hits:
        if hit.source_id in seen:
            continue
        seen.add(hit.source_id)
        items.append(
            {
                "n": len(items) + 1,
                "source_id": hit.source_id,
                "title": hit.title,
                "url": hit.origin,
                "excerpt": hit.content[:240],
            }
        )
    return items


def extractive_answer(hits: list[Hit], citations: list[dict]) -> str:
    by_source = {c["source_id"]: c["n"] for c in citations}
    if not hits:
        return IDK
    hit = hits[0]
    excerpt = hit.content.strip()
    if len(excerpt) > 520:
        excerpt = excerpt[:517].rsplit(" ", 1)[0] + "…"
    n = by_source.get(hit.source_id, 1)
    return f"{excerpt} [{n}]"


def build_messages(bot_name: str, question: str, hits: list[Hit], citations: list[dict]) -> list[dict[str, str]]:
    source_blocks = []
    by_source = {c["source_id"]: c for c in citations}
    for hit in hits:
        cite = by_source.get(hit.source_id)
        n = cite["n"] if cite else 0
        url = hit.origin or ""
        source_blocks.append(f"[{n}] {hit.title}\nURL: {url}\n{hit.content}")
    system = (
        f"You are {bot_name}, a website assistant for {NAME}. "
        "Answer only from the sources below. "
        "If the sources do not contain the answer, say you don't know and do not invent facts. "
        "Cite sources inline like [1]. Keep the answer concise and factual."
    )
    user = "Sources:\n\n" + "\n\n".join(source_blocks) + f"\n\nQuestion: {question}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def ensure_conversation(
    conn: sqlite3.Connection,
    conversation_id: str | None,
    *,
    visitor_id: str | None,
    origin: str | None,
) -> str:
    now = _now()
    if conversation_id:
        row = conn.execute("SELECT id FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if row:
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
            conn.commit()
            return conversation_id
    new_id = conversation_id or str(uuid.uuid4())
    conn.execute(
        "INSERT INTO conversations(id, visitor_id, origin, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (new_id, visitor_id, origin, now, now),
    )
    conn.commit()
    return new_id


def log_message(
    conn: sqlite3.Connection,
    conversation_id: str,
    role: str,
    content: str,
    citations: list[dict] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO messages(conversation_id, role, content, citations, created_at) VALUES (?, ?, ?, ?, ?)",
        (conversation_id, role, content, json.dumps(citations or []), _now()),
    )
    conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (_now(), conversation_id))
    conn.commit()


def answer_question(
    conn: sqlite3.Connection,
    question: str,
    *,
    bot_name: str,
    greeting: str,
    model: ModelConfig | None,
) -> dict:
    question = (question or "").strip()
    if not question:
        raise ValueError("Enter a question.")
    if len(question) > 2000:
        raise ValueError("That question is too long.")

    if GREETING_RE.match(question):
        return {"answer": greeting, "citations": [], "grounded": True, "mode": "greeting"}

    query_vector = None
    embedding_model = None
    if model and model.embeddings_enabled:
        try:
            query_vector = embed_texts(model, [question])[0]
            embedding_model = model.embedding_model
        except ModelError:
            query_vector = None

    hits = search(conn, question, limit=5, query_vector=query_vector, embedding_model=embedding_model)
    if not relevant_enough(question, hits):
        return {"answer": IDK, "citations": [], "grounded": False, "mode": "idk"}

    citations = citations_from(hits)
    if model and model.enabled:
        try:
            text = chat_complete(model, build_messages(bot_name, question, hits, citations))
            lowered = text.lower()
            if "i don't know" in lowered or "i do not know" in lowered:
                return {"answer": IDK, "citations": [], "grounded": False, "mode": "model"}
            return {"answer": text, "citations": citations, "grounded": True, "mode": "model"}
        except ModelError:
            # Fall through to extractive answers so the widget stays useful.
            pass

    return {
        "answer": extractive_answer(hits, citations),
        "citations": citations,
        "grounded": True,
        "mode": "extractive",
    }


def list_conversations(conn: sqlite3.Connection, limit: int = 100) -> list[dict]:
    rows = conn.execute(
        """
        SELECT c.id, c.origin, c.created_at, c.updated_at,
               (SELECT content FROM messages m WHERE m.conversation_id = c.id AND m.role = 'user' ORDER BY m.id LIMIT 1) AS preview,
               (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
        FROM conversations c
        ORDER BY c.updated_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def get_conversation(conn: sqlite3.Connection, conversation_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if row is None:
        return None
    messages = conn.execute(
        "SELECT role, content, citations, created_at FROM messages WHERE conversation_id = ? ORDER BY id",
        (conversation_id,),
    ).fetchall()
    payload = dict(row)
    payload["messages"] = []
    for message in messages:
        item = dict(message)
        try:
            item["citations"] = json.loads(item["citations"] or "[]")
        except json.JSONDecodeError:
            item["citations"] = []
        payload["messages"].append(item)
    return payload
