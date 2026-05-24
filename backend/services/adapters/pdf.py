import asyncio
import io
import logging
import re
import time
from urllib.parse import urljoin, urlparse, parse_qs, unquote

import httpx
import pdfplumber
from bs4 import BeautifulSoup

from services.extractor import extract_vegan_dishes
from services.safe_fetch import safe_get, safe_head

log = logging.getLogger("sprout")


def _rss_mb() -> float:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except Exception:
        pass
    return 0.0


PDF_VIEWER_PARAMS = ("file", "url", "src")
MAX_PDF_BYTES = 10 * 1024 * 1024


_PDF_ATTR_BY_TAG = {"a": "href", "iframe": "src", "object": "data", "embed": "src"}


def collect_pdf_urls(soup: BeautifulSoup, base_url: str) -> list[str]:
    candidates: list[str] = []

    for el in soup.find_all(list(_PDF_ATTR_BY_TAG)):
        value = el.get(_PDF_ATTR_BY_TAG[el.name])
        if not value:
            continue
        absolute = urljoin(base_url, value)
        if _looks_like_pdf_url(absolute):
            candidates.append(absolute)
            continue
        extracted = _extract_pdf_from_viewer(absolute)
        if extracted:
            candidates.append(extracted)

    seen = set()
    deduped = []
    for url in candidates:
        if url not in seen:
            seen.add(url)
            deduped.append(url)
    return deduped


def _looks_like_pdf_url(url: str) -> bool:
    path = urlparse(url).path.lower()
    return path.endswith(".pdf")


def _extract_pdf_from_viewer(url: str) -> str | None:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    for key in PDF_VIEWER_PARAMS:
        if key in qs:
            candidate = unquote(qs[key][0])
            if ".pdf" in candidate.lower():
                return urljoin(url, candidate)
    return None


async def scan(soup: BeautifulSoup, base_url: str, client: httpx.AsyncClient) -> list[dict]:
    dishes: list[dict] = []
    for pdf_url in collect_pdf_urls(soup, base_url):
        rss_a = _rss_mb()
        t_fetch = time.monotonic()
        try:
            content = await _fetch_pdf(pdf_url, client)
        except Exception:
            continue
        size_kb = (len(content) // 1024) if content else 0
        log.info(f"    pdf_fetch url={pdf_url} kb={size_kb} rss={_rss_mb():.0f} d_rss={_rss_mb()-rss_a:+.0f} ms={(time.monotonic()-t_fetch)*1000:.0f}")
        if content:
            rss_b = _rss_mb()
            t_parse = time.monotonic()
            dishes += await asyncio.to_thread(_scan_pdf_bytes, content, pdf_url)
            log.info(f"    pdf_parse kb={size_kb} rss={_rss_mb():.0f} d_rss={_rss_mb()-rss_b:+.0f} ms={(time.monotonic()-t_parse)*1000:.0f}")
    return dishes


async def scan_url(url: str, client: httpx.AsyncClient) -> list[dict]:
    try:
        content = await _fetch_pdf(url, client)
    except Exception:
        return []
    if not content:
        return []
    return await asyncio.to_thread(_scan_pdf_bytes, content, url)


async def _fetch_pdf(url: str, client: httpx.AsyncClient) -> bytes | None:
    if not _looks_like_pdf_url(url):
        head = await safe_head(client, url)
        if head is None:
            return None
        content_type = head.headers.get("content-type", "").lower()
        if "pdf" not in content_type:
            return None
        if _content_length_over_cap(head):
            return None
    response = await safe_get(client, url, max_bytes=MAX_PDF_BYTES)
    if response is None or response.status_code >= 400:
        return None
    if "pdf" not in response.headers.get("content-type", "").lower() and not _looks_like_pdf_url(url):
        return None
    if len(response.content) > MAX_PDF_BYTES:
        return None
    return response.content


def _content_length_over_cap(response: httpx.Response) -> bool:
    raw = response.headers.get("content-length")
    if not raw:
        return False
    try:
        return int(raw) > MAX_PDF_BYTES
    except ValueError:
        return False


def _scan_pdf_bytes(content: bytes, source: str) -> list[dict]:
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            full_text = "\n".join((page.extract_text() or "") for page in pdf.pages)
    except Exception:
        return []
    return extract_vegan_dishes(full_text, source=source)
