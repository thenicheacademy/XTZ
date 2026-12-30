from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from xtz.chunking import chunk_text
from xtz.extract import extract_html, extract_upload
from xtz.security import UnsafeURL, assert_safe_url


def _pdf_with_text(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    stream = DecodedStreamObject()
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream.set_data(f"BT /F1 12 Tf 20 100 Td ({safe}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = stream
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_chunk_text_splits_long_content() -> None:
    text = " ".join(["Harborlight Books sells poetry and local history."] * 40)
    chunks = chunk_text(text)
    assert len(chunks) > 1
    assert all(chunk.strip() for chunk in chunks)


def test_extract_markdown_and_html() -> None:
    md = extract_upload("hours.md", b"# Hours\n\nOpen Tuesday to Saturday.")
    assert "Tuesday" in md
    title, body = extract_html(
        "<html><head><title>Shop hours</title></head><body><main><p>Open Sunday from 11.</p></main></body></html>",
        "https://example.com/hours",
    )
    assert title == "Shop hours"
    assert "Sunday" in body


def test_paste_and_upload_are_indexed(admin_client: TestClient) -> None:
    paste = admin_client.post(
        "/api/admin/sources/paste",
        json={"title": "Workshop notes", "text": "The repair workshop opens on Wednesday afternoons for walk-in bookbinding."},
    )
    assert paste.status_code == 200
    assert any(source["title"] == "Workshop notes" for source in paste.json()["sources"])

    upload = admin_client.post(
        "/api/admin/sources/upload",
        files={"file": ("returns.md", b"# Returns\n\nUnused books can be returned within 30 days with a receipt.", "text/markdown")},
    )
    assert upload.status_code == 200
    assert any(source["title"] == "returns.md" for source in upload.json()["sources"])

    pdf_bytes = _pdf_with_text("Gift cards cannot be returned at Harborlight Books.")
    extracted = extract_upload("policy.pdf", pdf_bytes)
    assert "Gift cards" in extracted
    pdf = admin_client.post(
        "/api/admin/sources/upload",
        files={"file": ("policy.pdf", pdf_bytes, "application/pdf")},
    )
    assert pdf.status_code == 200


def test_private_and_local_urls_are_blocked() -> None:
    for url in (
        "http://127.0.0.1/",
        "http://localhost/admin",
        "http://192.168.0.10/secret",
        "http://10.0.0.8/",
        "http://169.254.169.254/latest/meta-data",
        "file:///etc/passwd",
    ):
        try:
            assert_safe_url(url)
        except UnsafeURL:
            continue
        raise AssertionError(f"{url} should have been blocked")


def test_crawl_rejects_private_targets(admin_client: TestClient) -> None:
    response = admin_client.post("/api/admin/sources/crawl", json={"url": "http://127.0.0.1:9/"})
    assert response.status_code == 400
    assert "Private" in response.json()["detail"] or "not allowed" in response.json()["detail"].lower() or "hostname" in response.json()["detail"].lower()
