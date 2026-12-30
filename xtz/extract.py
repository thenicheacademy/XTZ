"""Extract plain text from uploaded files and HTML pages."""

from __future__ import annotations

import io
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

ALLOWED_EXTENSIONS = {".txt", ".md", ".markdown", ".pdf"}


class ExtractError(ValueError):
    pass


def extract_upload(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ExtractError("Upload a PDF, TXT, or Markdown file.")
    if suffix == ".pdf":
        return extract_pdf(data)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return text.strip()


def extract_pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ExtractError("Could not read that PDF.") from exc
    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            continue
    text = "\n\n".join(part.strip() for part in pages if part and part.strip())
    if not text.strip():
        raise ExtractError("That PDF did not contain extractable text.")
    return text.strip()


def extract_html(html: str, url: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "form"]):
        tag.decompose()
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    if not title:
        heading = soup.find(["h1", "h2"])
        if heading:
            title = heading.get_text(" ", strip=True)
    if not title:
        title = url
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = main.get_text("\n", strip=True)
    return title, text
