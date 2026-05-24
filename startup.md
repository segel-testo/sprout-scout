# Sprout Scout — Startup

Resume here after a break.

## Project

- **Source repo (GitHub):** https://github.com/segel-testo/sprout-scout
- **Deploy repo (Codeberg):** https://codeberg.org/heislsheimen/sprout-scout
- **Local path:** `C:\Vali\coding\sprout-scout`

## Where we stopped (2026-05-24)

**The site is live at <https://sprout-scout.at/>.** Backend at <https://api.sprout-scout.at/> (Scaleway, fr-par, scale-to-zero with S3-backed cache). Frontend on Codeberg Pages. `www.sprout-scout.at` cert is provisioned and 307-redirects to the apex cleanly.

DNS landed via easyname (domain switched from the initial registrar). Records: apex `A 217.197.84.141` + `AAAA 2a0a:4580:103f:c0de::2` (Codeberg), apex `TXT sprout-scout.heislsheimen.codeberg.page` (Codeberg's apex owner-lookup — without it pages-server returns 424 *"could not obtain repo owner from custom domain"*), `www CNAME sprout-scout.heislsheimen.codeberg.page` (project-site format, **not** `heislsheimen.codeberg.page`), `api CNAME sproutscout6ac23ac7-sprout-scout-api.functions.fnc.fr-par.scw.cloud` + custom domain added on the container so Scaleway auto-provisioned a Let's Encrypt cert.

`.domains` order is `sprout-scout.at` then `www.sprout-scout.at`. Apex is canonical (default URL 307-redirects there). Smoke test passed: zip search, "Near me" radius, Impressum + Privacy modals, OSM attribution.

**Latest fixes (2026-05-24) — big-zip OOM resolved.** Scanning zip 1200 (93 venues), 1210 (149), or 1220 (201) had been OOM-killing the Scaleway container mid-stream and surfacing as the inline "directory temporarily unavailable" banner. Full investigation log in `todos.md` #26–#28. Net code changes that landed:

- **`pdfplumber` → `pypdf`** (commit `386b934`). The structural fix. `pdfplumber` was inflating one 849 KB PDF to ~88 MB of working set and taking 13 s on 0.1 vCPU; `pypdf` does the same work in ~5 MB and ~13 s for the worst case observed. Same vegan keyword matches, slightly more chars extracted. MIT licensed, lead maintainer in Germany — fits the EU-sovereignty stance. Rationale + alternative-library comparison documented in `todos.md` #27 and `README.md` *Design Decisions*.
- **HTML body cap** (commit `d4fa4be`). `safe_get` streams the response body and aborts past 1.5 MB; PDF fetches opt into the existing 10 MB ceiling via a new `max_bytes` parameter. Also closes `security.md` §2.1.
- **`SCAN_CONCURRENCY` 8 → 4** (commit `8976a59`). Halves the simultaneous parser/connection load.
- **Two-phase scan, PDFs deferred** (commits `b053f7c` + `ecf712a`). Phase 1 runs all venues doing HTML-only extraction; PDF URLs are *collected* but not parsed. Phase 2 iterates the small subset that had deferred PDFs and parses them serially, so peak working set is bounded to one `pypdf` parse at a time. Phase 2 emits `:keepalive` SSE comments between PDFs so the Scaleway gateway doesn't drop the connection during long batches. `gc.collect() + malloc_trim(0)` after every scan releases pypdf / BeautifulSoup arenas back to the OS.
- **Phase-1 concurrency back to 8 + `pdf_phase` event + "Load the rest" button** (commits `2c1bac0` + `33b02a8`). With phase 1 HTML-only it's safe to use concurrency 8 again (peak ~250 MB, fits). A new `pdf_phase` SSE event surfaces the deferred-PDF count to the UI so the scan caption flips to *"checking PDF menus for N more venues"* between phases. For zips where phase 2 itself exceeds Scaleway's 300 s request timeout (≈30+ PDF venues), `scan_restaurant` now caches partial phase-1 results too, and the frontend offers a *"Load the rest →"* button on timeout that resumes just the unfinished PDFs without re-running phase 1.
- **UI polish on top of phase 2** (commit `c10c252`). Counter + progress bar now hide during phase 2 so the `N/N` figure doesn't park at total while the "checking PDF menus" caption is still running — caption stands alone until phase 2 wraps. Result cards no longer render the phone number (data still flows from Overpass, just unused). Chartreuse highlighter bar under "Vegan options found" removed — read as an underline on tap and made the static tag look clickable.

Verified: 1220 = 22–79 s end-to-end depending on cache warmth, 1210 = 16–71 s, 1200 = 4–18 s. 1080 (150 venues, 29 PDF-bearing — the largest fresh-cache stress test we have) completes incrementally via 2–3 "Load the rest" clicks; cache-always confirms each retry shrinks the pending set monotonically.

**Earlier fixes (2026-05-13):**
- Stuck SSE scan resolved (#24). Sync PDF parsing was blocking the event loop, freezing the SSE stream when a slow/large PDF hit the final batch. Wrapped parsing in `asyncio.to_thread` + a 10 MB PDF size cap. Per-scan timeout dropped 25 → 20 s.
- Removed the trailing `↗` arrow from the Begin scan / Stop CTA in both zip and radius modes (#25).

## First message to Claude (resume)

> Resume sprout-scout. Read `startup.md`, `todos.md`, and the *Deployment* section of `README.md`. Anything in the v2 backlog still worth picking up?

## Run it locally

Open two terminals at `C:\Vali\coding\sprout-scout`.

**Backend** → http://localhost:8000
```powershell
cd backend; venv\Scripts\python -m uvicorn main:app --reload
```

**Frontend** → http://localhost:4200
```powershell
cd frontend; npx ng serve
```

## Regression check

```powershell
cd backend; venv\Scripts\python -m tests.scan_examples
```

Expected: Zen → delivery link, Akakiko → dishes, Pizzeria Ofenbarung + Mister Beans → no_menu fallback, Bruder & Schwester → dishes from PDF.
