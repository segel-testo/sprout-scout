import asyncio
import ctypes
import gc
import json

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from services.cache import aget_cached, aset_cached
from services.overpass import FOOD_AMENITIES, fetch_restaurants, fetch_restaurants_by_radius
from services.scanner import make_client, scan_restaurant, scan_restaurant_pdfs

router = APIRouter()

try:
    _libc = ctypes.CDLL("libc.so.6", use_errno=True)
    def _release_mem() -> None:
        gc.collect()
        try:
            _libc.malloc_trim(0)
        except Exception:
            pass
except Exception:
    def _release_mem() -> None:
        gc.collect()

SCAN_CONCURRENCY = 8
SCAN_PER_RESTAURANT_TIMEOUT = 20
SCAN_RESTAURANT_CAP = 500
SSE_KEEPALIVE_INTERVAL = 15
ALLOWED_RADII = {500, 1000, 2000}


def _validate_query(zip_code: str, country: str, amenity: str | None) -> None:
    if country != "AT":
        raise HTTPException(status_code=400, detail="Only Austria (AT) is supported currently.")
    if not zip_code.isdigit() or len(zip_code) != 4:
        raise HTTPException(status_code=400, detail="Austrian zip codes must be 4 digits.")
    if amenity is not None and amenity not in FOOD_AMENITIES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown amenity '{amenity}'. Allowed: {', '.join(FOOD_AMENITIES)}.",
        )


def _validate_radius_query(lat: float, lon: float, radius: int, amenity: str | None) -> None:
    if not -90 <= lat <= 90:
        raise HTTPException(status_code=400, detail="lat must be between -90 and 90.")
    if not -180 <= lon <= 180:
        raise HTTPException(status_code=400, detail="lon must be between -180 and 180.")
    if radius not in ALLOWED_RADII:
        raise HTTPException(
            status_code=400,
            detail=f"radius must be one of {sorted(ALLOWED_RADII)} (meters).",
        )
    if amenity is not None and amenity not in FOOD_AMENITIES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown amenity '{amenity}'. Allowed: {', '.join(FOOD_AMENITIES)}.",
        )


UPSTREAM_UNAVAILABLE = "The restaurant directory is temporarily unavailable. Please try again in a moment."


async def _load_restaurants(zip_code: str, country: str) -> list[dict]:
    cache_key = f"{country}_{zip_code}"
    cached = await aget_cached(cache_key)
    if cached:
        return cached["restaurants"]
    try:
        restaurants = await fetch_restaurants(zip_code)
    except (httpx.HTTPStatusError, httpx.RequestError) as e:
        raise HTTPException(status_code=503, detail=UPSTREAM_UNAVAILABLE) from e
    await aset_cached(cache_key, {"zip_code": zip_code, "country": country, "restaurants": restaurants})
    return restaurants


async def _load_restaurants_by_radius(lat: float, lon: float, radius: int) -> list[dict]:
    cache_key = f"AT_radius_{round(lat, 3)}_{round(lon, 3)}_{radius}"
    cached = await aget_cached(cache_key)
    if cached:
        return cached["restaurants"]
    try:
        restaurants = await fetch_restaurants_by_radius(lat, lon, radius)
    except (httpx.HTTPStatusError, httpx.RequestError) as e:
        raise HTTPException(status_code=503, detail=UPSTREAM_UNAVAILABLE) from e
    await aset_cached(cache_key, {"lat": lat, "lon": lon, "radius": radius, "restaurants": restaurants})
    return restaurants


def _filter_by_amenity(restaurants: list[dict], amenity: str | None) -> list[dict]:
    if not amenity:
        return restaurants
    return [r for r in restaurants if r.get("amenity") == amenity]


@router.get("/restaurants")
async def get_restaurants(zip_code: str, country: str = "AT", amenity: str | None = None):
    _validate_query(zip_code, country, amenity)
    restaurants = await _load_restaurants(zip_code, country)
    restaurants = _filter_by_amenity(restaurants, amenity)
    return {"zip_code": zip_code, "country": country, "amenity": amenity, "restaurants": restaurants}


@router.get("/restaurants-by-radius")
async def get_restaurants_by_radius(lat: float, lon: float, radius: int = 500, amenity: str | None = None):
    _validate_radius_query(lat, lon, radius, amenity)
    restaurants = await _load_restaurants_by_radius(lat, lon, radius)
    restaurants = _filter_by_amenity(restaurants, amenity)
    return {"lat": lat, "lon": lon, "radius": radius, "amenity": amenity, "restaurants": restaurants}


@router.get("/restaurants/scan")
async def scan_zip(zip_code: str, request: Request, country: str = "AT", amenity: str | None = None):
    _validate_query(zip_code, country, amenity)
    restaurants = await _load_restaurants(zip_code, country)
    restaurants = _filter_by_amenity(restaurants, amenity)
    return _stream_scan(restaurants, request)


@router.get("/restaurants/scan-by-radius")
async def scan_radius(
    lat: float,
    lon: float,
    request: Request,
    radius: int = 500,
    amenity: str | None = None,
):
    _validate_radius_query(lat, lon, radius, amenity)
    restaurants = await _load_restaurants_by_radius(lat, lon, radius)
    restaurants = _filter_by_amenity(restaurants, amenity)
    return _stream_scan(restaurants, request)


def _stream_scan(restaurants: list[dict], request: Request) -> StreamingResponse:
    total_available = len(restaurants)
    batch = restaurants[:SCAN_RESTAURANT_CAP]
    total = len(batch)

    async def event_stream():
        yield _sse("start", {"total": total, "total_available": total_available, "capped": total_available > total})

        if total == 0:
            yield _sse("done", {"scanned": 0, "total": 0})
            return

        semaphore = asyncio.Semaphore(SCAN_CONCURRENCY)
        deferred_pdfs: list[tuple[dict, list[str], dict]] = []

        async with make_client() as client:
            async def scan_one(r):
                async with semaphore:
                    try:
                        result = await asyncio.wait_for(
                            scan_restaurant(r["id"], r.get("website", ""), r, client=client, defer_pdfs=True),
                            timeout=SCAN_PER_RESTAURANT_TIMEOUT,
                        )
                        out = ("ok", r, result)
                    except asyncio.CancelledError:
                        raise
                    except Exception as e:
                        out = ("error", r, str(e))
                    _release_mem()
                    return out

            pending = {asyncio.create_task(scan_one(r)) for r in batch}
            scanned = 0
            try:
                while pending:
                    if await request.is_disconnected():
                        break
                    done, pending = await asyncio.wait(
                        pending,
                        timeout=SSE_KEEPALIVE_INTERVAL,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    if not done:
                        yield ": keepalive\n\n"
                        continue
                    for task in done:
                        kind, r, payload = await task
                        scanned += 1
                        if kind == "ok":
                            pdf_urls = payload.pop("_pdf_urls_pending", None) if isinstance(payload, dict) else None
                            if payload.get("dishes"):
                                yield _sse("restaurant", {"restaurant": r, "scan": payload})
                            elif pdf_urls:
                                deferred_pdfs.append((r, pdf_urls, payload))
                        elif kind == "error":
                            yield _sse("error", {"restaurant_id": r["id"], "reason": payload})
                        yield _sse("progress", {"scanned": scanned, "total": total})

                # Phase 2: process deferred PDFs serially so the working set stays bounded
                # to a single pypdf parse at a time on the small Scaleway container.
                # scan_restaurant_pdfs is an async generator that yields ('tick', None)
                # between PDFs — we forward those as SSE keepalive frames so the
                # gateway doesn't drop the connection during long parses.
                if deferred_pdfs:
                    yield _sse("pdf_phase", {"count": len(deferred_pdfs)})
                for r, pdf_urls, phase1_result in deferred_pdfs:
                    if await request.is_disconnected():
                        break
                    yield ": keepalive\n\n"
                    try:
                        async for tag, payload in scan_restaurant_pdfs(
                            r["id"], r.get("website", ""), pdf_urls, phase1_result, client,
                        ):
                            if tag == "tick":
                                yield ": keepalive\n\n"
                            elif tag == "done":
                                if payload.get("dishes"):
                                    yield _sse("restaurant", {"restaurant": r, "scan": payload})
                    except asyncio.CancelledError:
                        raise
                    except Exception as e:
                        yield _sse("error", {"restaurant_id": r["id"], "reason": str(e)})
                    _release_mem()

                yield _sse("done", {"scanned": scanned, "total": total})
            finally:
                for t in pending:
                    if not t.done():
                        t.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"
