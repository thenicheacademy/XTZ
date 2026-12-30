"""Split source text into overlapping retrieval chunks."""

from __future__ import annotations

import re

TARGET_CHARS = 700
OVERLAP_CHARS = 120
MIN_CHARS = 40

_WHITESPACE = re.compile(r"[ \t]+")
_BLANK = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _WHITESPACE.sub(" ", text)
    text = _BLANK.sub("\n\n", text)
    return text.strip()


def chunk_text(text: str, *, target: int = TARGET_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    cleaned = normalize_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= target:
        return [cleaned] if len(cleaned) >= MIN_CHARS or cleaned else []

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    chunks: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        piece = current.strip()
        if piece:
            chunks.append(piece)
        current = ""

    for para in paragraphs:
        if len(para) > target:
            if current:
                flush()
            start = 0
            while start < len(para):
                end = min(len(para), start + target)
                if end < len(para):
                    split_at = para.rfind(" ", start + target // 2, end)
                    if split_at > start:
                        end = split_at
                piece = para[start:end].strip()
                if piece:
                    chunks.append(piece)
                if end >= len(para):
                    break
                start = max(end - overlap, start + 1)
            continue
        candidate = para if not current else f"{current}\n\n{para}"
        if len(candidate) <= target:
            current = candidate
        else:
            flush()
            current = para
    flush()

    if overlap and len(chunks) > 1:
        overlapped: list[str] = [chunks[0]]
        for prev, chunk in zip(chunks, chunks[1:]):
            tail = prev[-overlap:].strip()
            if tail and not chunk.startswith(tail):
                overlapped.append(f"{tail} {chunk}".strip())
            else:
                overlapped.append(chunk)
        chunks = overlapped

    return [c for c in chunks if len(c) >= MIN_CHARS] or ([cleaned] if cleaned else [])
