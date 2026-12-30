"""Import pages from a site the owner controls."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser

import httpx

from xtz.extract import extract_html
from xtz.security import UnsafeURL, assert_safe_url, hostname_of

USER_AGENT = "XTZBot/0.1 (+https://github.com/thenicheacademy/XTZ; website owner import)"
MAX_REDIRECTS = 5
MAX_BYTES = 2_000_000


@dataclass
class CrawledPage:
    url: str
    title: str
    text: str


class CrawlError(ValueError):
    pass


def _client(timeout: float) -> httpx.Client:
    return httpx.Client(
        timeout=timeout,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,application/xml,text/plain;q=0.9,*/*;q=0.1"},
    )


def fetch_url(url: str, *, allowed_host: str, timeout: float) -> tuple[str, str, str]:
    """Return final URL, content type, and body. Validates every hop."""
    current = url
    with _client(timeout) as client:
        for _ in range(MAX_REDIRECTS + 1):
            assert_safe_url(current, allowed_host=allowed_host)
            try:
                response = client.get(current)
            except httpx.HTTPError as exc:
                raise CrawlError(f"Could not fetch {current}.") from exc
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise CrawlError("Redirect was missing a Location header.")
                current = urljoin(current, location)
                continue
            if response.status_code >= 400:
                raise CrawlError(f"{current} returned HTTP {response.status_code}.")
            body = response.content[: MAX_BYTES + 1]
            if len(body) > MAX_BYTES:
                raise CrawlError(f"{current} is too large to import.")
            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            text = body.decode(response.encoding or "utf-8", errors="replace")
            return str(response.url), content_type, text
    raise CrawlError("Too many redirects.")


def load_robots(seed: str, allowed_host: str, timeout: float) -> RobotFileParser:
    parsed = urlparse(seed)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    parser = RobotFileParser()
    parser.set_url(robots_url)
    try:
        _, _, body = fetch_url(robots_url, allowed_host=allowed_host, timeout=timeout)
        parser.parse(body.splitlines())
    except (CrawlError, UnsafeURL):
        # Missing robots.txt means crawling is allowed.
        parser.parse([])
    return parser


def allowed_by_robots(parser: RobotFileParser, url: str) -> bool:
    try:
        return parser.can_fetch(USER_AGENT, url) and parser.can_fetch("*", url)
    except Exception:
        return True


def _same_host(url: str, host: str) -> bool:
    try:
        return hostname_of(url) == host
    except UnsafeURL:
        return False


def discover_sitemap_urls(seed: str, allowed_host: str, timeout: float, cap: int) -> list[str]:
    parsed = urlparse(seed)
    candidates = []
    if seed.rstrip("/").endswith(".xml") or "sitemap" in parsed.path:
        candidates.append(seed)
    else:
        candidates.append(f"{parsed.scheme}://{parsed.netloc}/sitemap.xml")
        candidates.append(seed)

    found: list[str] = []
    seen: set[str] = set()

    def add(url: str) -> None:
        clean, _ = urldefrag(url)
        if clean in seen:
            return
        if not _same_host(clean, allowed_host):
            return
        seen.add(clean)
        found.append(clean)

    for candidate in candidates:
        if len(found) >= cap:
            break
        try:
            final_url, content_type, body = fetch_url(candidate, allowed_host=allowed_host, timeout=timeout)
        except (CrawlError, UnsafeURL):
            continue
        if "xml" in content_type or body.lstrip().startswith("<?xml") or "<urlset" in body[:500] or "<sitemapindex" in body[:500]:
            for loc in _parse_sitemap(body, final_url, allowed_host, timeout, cap):
                add(loc)
                if len(found) >= cap:
                    break
        elif candidate == seed:
            add(final_url)
    if not found:
        add(seed)
    return found[:cap]


def _parse_sitemap(body: str, base: str, allowed_host: str, timeout: float, cap: int) -> list[str]:
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return []
    tag = root.tag.lower()
    urls: list[str] = []
    if tag.endswith("sitemapindex"):
        for sitemap in root:
            loc = _child_text(sitemap, "loc")
            if not loc:
                continue
            loc = urljoin(base, loc)
            if not _same_host(loc, allowed_host):
                continue
            try:
                _, _, nested = fetch_url(loc, allowed_host=allowed_host, timeout=timeout)
            except (CrawlError, UnsafeURL):
                continue
            urls.extend(_parse_sitemap(nested, loc, allowed_host, timeout, cap))
            if len(urls) >= cap:
                break
        return urls[:cap]
    for node in root:
        loc = _child_text(node, "loc")
        if loc:
            urls.append(urljoin(base, loc))
        if len(urls) >= cap:
            break
    return urls[:cap]


def _child_text(node: ET.Element, name: str) -> str | None:
    for child in list(node):
        if child.tag.lower().endswith(name) and child.text:
            return child.text.strip()
    return None


def crawl_site(seed: str, *, page_cap: int, timeout: float) -> list[CrawledPage]:
    seed = seed.strip()
    if not seed:
        raise CrawlError("Enter a page URL or sitemap URL.")
    if "://" not in seed:
        seed = "https://" + seed
    try:
        allowed_host = assert_safe_url(seed)
    except UnsafeURL as exc:
        raise CrawlError(str(exc)) from exc

    robots = load_robots(seed, allowed_host, timeout)
    targets = discover_sitemap_urls(seed, allowed_host, timeout, page_cap)
    pages: list[CrawledPage] = []
    errors: list[str] = []

    for url in targets:
        if len(pages) >= page_cap:
            break
        if not allowed_by_robots(robots, url):
            continue
        try:
            final_url, content_type, body = fetch_url(url, allowed_host=allowed_host, timeout=timeout)
        except (CrawlError, UnsafeURL) as exc:
            errors.append(str(exc))
            continue
        if content_type and content_type not in {"text/html", "application/xhtml+xml", "text/plain", ""}:
            continue
        if content_type == "text/plain":
            title, text = final_url, body
        else:
            title, text = extract_html(body, final_url)
        text = text.strip()
        if len(text) < 40:
            continue
        pages.append(CrawledPage(url=final_url, title=title or final_url, text=text))

    if not pages:
        detail = errors[0] if errors else "No readable pages were found."
        raise CrawlError(detail)
    return pages
