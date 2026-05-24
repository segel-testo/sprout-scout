import hashlib
import logging
import time

import httpx
from bs4 import BeautifulSoup

from services.adapters import foodora, generic, lieferando, pdf
from services.cache import aget_namespaced, aset_namespaced
from services.fallback import no_menu_payload
from services.safe_fetch import safe_get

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


SCAN_TIMEOUT = 20
USER_AGENT = "Mozilla/5.0 (compatible; SproutScoutBot/0.1; +https://sprout-scout.example)"
CLIENT_HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "de,en;q=0.8"}
CLIENT_LIMITS = httpx.Limits(max_connections=32, max_keepalive_connections=16)


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=SCAN_TIMEOUT,
        follow_redirects=False,
        headers=CLIENT_HEADERS,
        limits=CLIENT_LIMITS,
    )


async def scan_restaurant(
    restaurant_id: str,
    website: str,
    restaurant: dict | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict:
    cache_key = _cache_key(restaurant_id, website)
    cached = await aget_namespaced("scan", cache_key)
    if cached is not None:
        return cached

    result = await _scan_uncached(restaurant_id, website, restaurant, client)
    await aset_namespaced("scan", cache_key, result)
    return result


async def _scan_uncached(
    restaurant_id: str,
    website: str,
    restaurant: dict | None,
    client: httpx.AsyncClient | None = None,
) -> dict:
    if not website:
        return no_menu_payload(restaurant_id, restaurant)

    if client is None:
        async with make_client() as owned:
            dishes, delivery_link = await _dispatch(website, owned)
    else:
        dishes, delivery_link = await _dispatch(website, client)

    if dishes:
        return {
            "restaurant_id": restaurant_id,
            "dishes": _dedupe(dishes),
            "no_menu": False,
            "delivery_link": delivery_link,
        }

    return no_menu_payload(restaurant_id, restaurant, delivery_link=delivery_link)


async def _dispatch(website: str, client: httpx.AsyncClient) -> tuple[list[dict], dict | None]:
    if foodora.is_foodora_url(website):
        return [], _delivery_link("foodora", website)
    if lieferando.is_lieferando_url(website):
        return [], _delivery_link("lieferando", website)

    t0 = time.monotonic()
    rss0 = _rss_mb()
    response = await safe_get(client, website)
    if response is None or response.status_code >= 400:
        return [], None
    html_kb = len(response.content) // 1024
    log.info(f"  fetch url={website} kb={html_kb} rss={_rss_mb():.0f} d_rss={_rss_mb()-rss0:+.0f} ms={(time.monotonic()-t0)*1000:.0f}")

    t1 = time.monotonic()
    rss1 = _rss_mb()
    soup, text = _parse(response.text)
    final_url = str(response.url)
    log.info(f"  parse html_kb={html_kb} rss={_rss_mb():.0f} d_rss={_rss_mb()-rss1:+.0f} ms={(time.monotonic()-t1)*1000:.0f}")

    delivery_link: dict | None = None
    if (link := foodora.find_foodora_link(soup)):
        delivery_link = _delivery_link("foodora", link)
    elif (link := lieferando.find_lieferando_link(soup)):
        delivery_link = _delivery_link("lieferando", link)

    rss2 = _rss_mb()
    t2 = time.monotonic()
    if (dishes := await pdf.scan(soup, final_url, client)):
        log.info(f"  pdf_done dishes={len(dishes)} rss={_rss_mb():.0f} d_rss={_rss_mb()-rss2:+.0f} ms={(time.monotonic()-t2)*1000:.0f}")
        return dishes, delivery_link
    log.info(f"  pdf_none rss={_rss_mb():.0f} d_rss={_rss_mb()-rss2:+.0f} ms={(time.monotonic()-t2)*1000:.0f}")
    if (dishes := await generic.scan(text, final_url)):
        return dishes, delivery_link
    rss3 = _rss_mb()
    t3 = time.monotonic()
    if (dishes := await _crawl_menu_links(soup, final_url, client)):
        log.info(f"  crawl_done dishes={len(dishes)} rss={_rss_mb():.0f} d_rss={_rss_mb()-rss3:+.0f} ms={(time.monotonic()-t3)*1000:.0f}")
        return dishes, delivery_link
    return [], delivery_link


async def _crawl_menu_links(soup: BeautifulSoup, base_url: str, client: httpx.AsyncClient) -> list[dict]:
    dishes: list[dict] = []
    for link in generic.find_menu_links(soup, base_url):
        response = await safe_get(client, link)
        if response is None or response.status_code >= 400:
            continue
        sub_soup, sub_text = _parse(response.text)
        dishes += await pdf.scan(sub_soup, link, client)
        dishes += await generic.scan(sub_text, link)
    return dishes


def _parse(html: str) -> tuple[BeautifulSoup, str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup, soup.get_text(separator="\n")


def _delivery_link(platform: str, url: str) -> dict:
    labels = {"foodora": "View menu on foodora", "lieferando": "View menu on Lieferando"}
    return {"platform": platform, "url": url, "label": labels.get(platform, f"View menu on {platform}")}


def _dedupe(dishes: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for d in dishes:
        key = d["name"].strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(d)
    return out


def _cache_key(restaurant_id: str, website: str) -> str:
    digest = hashlib.sha1(website.encode("utf-8")).hexdigest()[:10] if website else "nourl"
    return f"{restaurant_id}_{digest}"
