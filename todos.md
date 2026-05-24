# Sprout Scout — Todo Plan

## ✅ 1. Remove "show all, scan on click" mode — DONE

- `search.ts`: removed `Mode` type, `mode` signal, `toggleMode`, `loadMode`, `runOnDemand`, `scanDone`. Search now always opens the SSE stream.
- `search.html`: removed `.mode-row` (toggle button + hint).
- `search.scss`: removed `.mode-row`, `.mode-toggle`, `.mode-hint` styles.
- `services/restaurant.ts`: removed `getRestaurants` and `getVeganDishes` (no callers left). Removed `HttpClient` import. Backend `GET /api/restaurants/{id}/vegan` route still exists — flagged for removal in step 7 if no other consumer surfaces.

## ✅ 2 + 3. Simplify the restaurant card — DONE

- Card now shows: **name, "Vegan options found" badge, address, phone, single primary-link button**.
- Dropped from card: dish list, confidence scores, matched keywords, source URL, fallback-links block, OSM `diet:vegan` hint, expand/collapse chevron, on-demand scan path.
- Primary link priority: `delivery_link.url` (e.g. foodora) → `restaurant.website` → Google Maps search built from name + address.
- Phone row hidden when empty (Overpass returns `phone` from `phone` or `contact:phone`).
- `services/restaurant.ts`: pruned `VeganDish` and `FallbackLink` interfaces; `ScanResult` reduced to `{ restaurant_id, delivery_link? }` since nothing else is consumed by the UI.
- `RestaurantCard` simplified to a presentational component with no scanning logic.

Build passes (`ng build --configuration development`).

---

## ✅ 4. Bruderundschwester not appearing — DONE

Root cause: tagged `amenity=cafe` in OSM, but the Overpass query only matched `amenity=restaurant`. Discovery was filtering it out before the scanner ever saw it.

- `services/overpass.py`: query now matches `restaurant|cafe|fast_food|pub|bar|biergarten|food_court|ice_cream` via a regex on `amenity`. Also propagates the `amenity` field on each restaurant payload.
- Verified: postcode 2340 went from 29 to 57 results; Bruder und Schwester (`node/1925290287`) now comes back with `website=http://www.bruderundschwester.com`.
- The homepage doesn't contain vegan keywords directly, but the one-hop crawl from #6 follows `/speisekarte` and the PDF adapter pulls 7 vegan dishes.

## ✅ 6. kennys.at — DONE

Root cause: menu lives one click deep at `/produkte/` (and sub-pages); homepage's only "vegan" mentions are inside image filenames, which BeautifulSoup strips during text extraction.

- `services/adapters/generic.py`: added `find_menu_links()` — same-host `<a>` candidates whose path or link text matches `menu|menü|menue|speisekarte|karte|produkte|gerichte|essen|food|drinks|getränke`, capped at 4.
- `services/scanner.py`: `_dispatch` now uses the post-redirect URL as the base (`response.url`), and falls through to `_crawl_menu_links` only when both pdf and generic scans on the homepage return empty. Each candidate is run through both adapters.
- Verified: `https://kennys.at/` now yields 8 vegan dishes via `/produkte/` and sub-pages. Same fix also rescues `bruderundschwester.com` from #4 (homepage → `/speisekarte` PDF → 7 dishes).

## ✅ 8. Lift the 30-restaurant scan cap — DONE

Full-zip scan now in effect. Defensive ceiling of 500 (no realistic Austrian zip approaches this); for zips above that the existing `capped` flag still surfaces correctly in the `start` event.

- `routers/restaurants.py`: `SCAN_RESTAURANT_CAP` raised to 500. New `SSE_KEEPALIVE_INTERVAL = 15`.
- Replaced the `asyncio.as_completed` consumer with `asyncio.wait(timeout=SSE_KEEPALIVE_INTERVAL, return_when=FIRST_COMPLETED)` in a loop. When 15s elapse with no scan completing, the stream emits `:keepalive\n\n` (an SSE comment — browsers ignore, but proxies see traffic and don't drop the connection). Disconnect check still runs every iteration. Cleanup cancels remaining `pending` tasks on exit.
- `components/search/search.html`: when `p.total > 50` and not capped, shows a "large area — this may take a few minutes" hint next to the spinner so the user expects a multi-minute scan.
- README: SSE section updated (ceiling + keepalive note).

Build passes (`ng build --configuration development`). Backend module imports cleanly with the new constants.

## ✅ 9. Amenity filter dropdown — DONE

Native `<select>` (no Material dep). Backend-side filtering, so fewer scans / fewer outbound HTTP calls when an amenity is selected.

- `services/overpass.py`: `FOOD_AMENITIES` constant unchanged (the Overpass query still pulls all eight in one call so the cache stays useful across filter switches).
- `routers/restaurants.py`: extracted `_validate_query`, `_load_restaurants`, `_filter_by_amenity` helpers. Both `GET /api/restaurants` and `GET /api/restaurants/scan` accept `amenity=<value>` (validated against `FOOD_AMENITIES`, 400 on unknown). Cache key stays zip-only — switching the dropdown is a cache hit + cheap in-memory filter, so no extra Overpass calls.
- `services/restaurant.ts`: `scanStream(zip, amenity?)` builds the URL with `URLSearchParams`.
- `components/search/search.ts`: `AMENITY_OPTIONS` const + `selectedAmenity` field passed to the stream.
- `components/search/search.html` + `search.scss`: native `<select class="amenity-select">` between zip input and country select; styled the enabled variant.

Build passes (`ng build --configuration development`).

## ✅ 12. Soft-natural UI redesign — DONE

Reframed the editorial-magazine look into a calmer "field guide" aesthetic. Controls became more obviously interactive; brand accent shifted from yellow-chartreuse to soft leaf-green.

- `styles.scss`: brand accent vars repurposed — `--chartreuse` (#E8F564 yellow → #C8E0BA soft leaf), `--chartreuse-d` (#C8D844 → #9FBE89). New `--leaf`, `--leaf-d` aliases. New soft-shadow tokens (`--shadow-soft`, `--shadow-medium`, `--shadow-cta`, `--shadow-cta-h`). Global `@keyframes cta-spin` lives here so it's not subject to component-scoped CSS quirks; `prefers-reduced-motion` block carries an explicit override for `.cta-spinner` so essential feedback keeps rotating.
- `search.scss`: control surface became a rounded paper panel (1px sage border, 14px radius, soft drop shadow). Tabs are a pill-shaped segmented control. Form controls are 54px with bordered fields, focus snaps the border to moss + a 4px sage-soft halo (no more yellow ring). Radius pills are real selectable buttons (forest fill + sage rings/unit on active). CTA is 54px with weight 600 sans label, soft drop shadow that deepens on hover, and an `is-stop` variant that paints rust during an in-flight scan.
- `field-select.{ts,html,scss}`: new custom dropdown component — sage-bordered trigger that matches the field style, rounded paper panel with soft shadow. Open-direction is computed from the trigger's `getBoundingClientRect` (flips upward when there's ≤336px below and more space above). `:host` is permanently `z-index: 50` so the panel always paints over later siblings.
- `restaurant-card.{html,scss}`: `Nº 01` prefix removed. Cards became standalone surfaces — paper bg, 1px sage border, 12px radius, soft drop shadow, 14px gap between cards. Hover lifts 1px and darkens the border.
- Typography unified — every interactive control uses Albert Sans (weight 500 default, 600 active/selected). Fraunces display is reserved for hero, results count, scan progress numerals, restaurant card name, and the small italic accents in scan caption / error notice / footer / brand wordmark. `Nº 01 · The Field Guide` eyebrow + `Vol. I · Vienna · AT` brand-meta nav both removed.
- Loading spinner replaces the trailing arrow on the CTA during locate / scan (zip + radius forms).

## ✅ 13. Paginated results — DONE

Page size 10 (only paginates when more results come in). `currentPage` signal + `pagedItems` / `totalPages` / `pageNumbers` computed signals in `search.ts`. Smart ellipsis kicks in past 7 pages: `[1, …, current-1, current, current+1, …, total]`. New search resets the page to 1 inside `startStream`. `setPage` smooth-scrolls back to the top of the results section. Styles live in `search.scss` (`.pagination`, `.page-btn`, `.page-arrow`, `.page-ellipsis`) — sage-bordered paper buttons, forest-fill on active, hairline divider above.

## ✅ 14. Stop control + Overpass resilience — DONE

Stop is purely frontend: `Search.stop()` calls `streamSub.unsubscribe()`, which triggers the `EventSource.close()` teardown in `RestaurantService.streamFrom`. Backend's existing `request.is_disconnected()` polling in `_stream_scan` then cancels in-flight scan tasks via the `finally` block. Already-found results stay visible. CTA flips to rust `is-stop` variant during `loading()`; locating remains disabled-with-spinner because `getCurrentPosition` has no clean abort.

Overpass resilience:
- `services/overpass.py`: `_run_query` retries up to 3 attempts with 1s/2s backoff on `429 | 502 | 503 | 504` and `httpx.RequestError`. Permanent 4xx (excluding 429) raises immediately.
- `routers/restaurants.py`: `_load_restaurants` and `_load_restaurants_by_radius` wrap the `fetch_*` calls in `try/except (httpx.HTTPStatusError, httpx.RequestError)` and convert to `HTTPException(503, "The restaurant directory is temporarily unavailable. Please try again in a moment.")`.
- `services/restaurant.ts` `streamFrom`: tracks whether any SSE event was received. If `EventSource` reaches `CLOSED` without any data (i.e. the initial GET failed with non-2xx), calls `subscriber.error()` instead of silently completing. Previously the spinner spun forever on a 500/503.
- `search.ts`: error handler message updated to "Could not start the search. The directory service is temporarily unavailable — please try again in a moment."

## ✅ 11. Radius search ("Near me" mode) — DONE

Two-mode search via segmented control: existing `By zip` plus new `Near me` (500m / 1km / 2km, default 500m). Backend hard-clips to Austria via the Overpass `area["ISO3166-1"="AT"]` filter; cross-border hits are dropped at the source.

- `services/overpass.py`: extracted `_run_query`. New `fetch_restaurants_by_radius(lat, lon, radius_m)` using `(around:R,lat,lon)(area.country)` against the same eight food amenities.
- `routers/restaurants.py`: new `_validate_radius_query` and `_load_restaurants_by_radius` (cache key `AT_radius_{round(lat,3)}_{round(lon,3)}_{radius}` ≈ 100m grid). Two new endpoints: `GET /api/restaurants-by-radius` and `GET /api/restaurants/scan-by-radius`. Refactored streaming/keepalive/cancellation logic into `_stream_scan` reused by both SSE endpoints.
- `services/restaurant.ts`: extracted `streamFrom(url)` helper. New `scanStreamByRadius(lat, lon, radius, amenity?)`.
- `components/search/search.ts`: `mode`, `radius`, `coords`, `geoStatus` signals. `searchByRadius()` is async and calls `getFreshCoords()` (Promise wrapper around `getCurrentPosition`, `maximumAge: 60000`) on every press — denial or unavailable → snap to zip + inline error. No standalone refresh/locate button; the Search button is the single entry point. `tryLargerRadius()` powers the empty-state suggestion.
- `components/search/search.html` + `.scss`: segmented control (`By zip` / `Near me`), radius pill group, "Try N km" suggest button on empty radius result. While locating, the Search button shows an inline white spinner (`.spinner-on-dark`) + `Locating…` label.

Build passes (`ng build --configuration development`). Backend module imports cleanly.

---

## 🔒 Pre-launch security hardening

Audit done 2026-05-08 against the deployed-but-unreleased state of `main`. Items are ordered by severity. **#15 is a launch blocker** — public, anonymous SSRF into the cloud provider's metadata endpoint and internal services.

## ✅ 15. Block SSRF in the scanner — DONE

New helper `backend/services/safe_fetch.py` validates every outbound URL before fetching:

- `is_safe_url(url)` rejects non-http(s) schemes, missing hosts, IP-literal URLs that resolve to private space, and DNS hostnames whose `getaddrinfo` returns *any* address that is `is_private | is_loopback | is_link_local | is_reserved | is_multicast | is_unspecified` (or unparseable).
- `safe_get` / `safe_head` walk redirects manually (`MAX_REDIRECTS = 5`) and re-validate each `Location` hop before the next request.

Wired into:
- `services/scanner.py`: `httpx.AsyncClient` switched to `follow_redirects=False`. Initial homepage fetch and every menu-link crawl candidate go through `safe_get`.
- `services/adapters/pdf.py`: `_fetch_pdf` uses `safe_head` + `safe_get` for every PDF candidate, including ones unwrapped from `?file=`/`?url=`/`?src=` viewer params.

End-to-end verified — `scan_restaurant` returns the no-menu fallback with no fetch issued for `http://169.254.169.254/...`, `http://127.0.0.1/...`, `http://10.0.0.1/...`. Integration test (`tests.scan_examples`) still produces the five expected outcomes (Zen → delivery link, Akakiko → 2 dishes, Ofenbarung + MisterBeans → no_menu, Bruder → 7 dishes from PDF).

Residual risk: DNS-rebinding window between `_resolve_safe` and the actual `client.get` is open. Mitigation would be IP-literal pinning with explicit `Host` header — deferred since the current attack model (OSM-edited URLs, attacker-controlled redirects) is fully covered by the resolve-then-fetch check.

## ✅ 16. Delete `GET /api/restaurants/{id}/vegan` — DONE

`git grep` confirmed zero callers. Removed the `@router.get("/restaurants/{restaurant_id}/vegan")` handler in `backend/routers/restaurants.py`. The `scan_restaurant` import stays — still used by `_stream_scan` and `tests.scan_examples`.

Routes after the change: `/api/restaurants`, `/api/restaurants-by-radius`, `/api/restaurants/scan`, `/api/restaurants/scan-by-radius`, `/health`. The unused `RestaurantCard.index` input still pending — folded into #10 cleanup.

## ✅ 17. Move frontend `apiUrl` into Angular environment files — DONE

Standard Angular environment pattern in place. Production bundle no longer leaks `localhost:8000` (verified by `grep`).

- New `frontend/src/environments/environment.ts` — `{ production: false, apiUrl: 'http://localhost:8000/api' }`.
- New `frontend/src/environments/environment.production.ts` — `{ production: true, apiUrl: 'https://api.sprout-scout.at/api' }`. Subdomain split (frontend on `www.sprout-scout.at` via Codeberg Pages, backend on `api.sprout-scout.at` via Scaleway Serverless Containers with a CNAME to `<container-host>.functions.fnc.fr-par.scw.cloud`). Reason for not collapsing onto a single origin: SSE streams need unbuffered transport, and any extra static-host proxy hop in front of the live scan stream is asking for buffering / connection-drop trouble.
- `angular.json`: production configuration gained a `fileReplacements` entry swapping `environment.ts` for `environment.production.ts`. Also bumped the `anyComponentStyle` budget from 4kB warn / 8kB error to 12kB warn / 20kB error — pre-existing issue, `search.scss` had grown to 12kB over successive redesigns and was blocking the prod build entirely.
- `services/restaurant.ts`: hardcoded literal replaced with `private apiUrl = environment.apiUrl;` (import from `'../../environments/environment'`).
- Deploy note: when DNS for `sprout-scout.at` is configured, add `api.sprout-scout.at` as a custom domain in the Scaleway container, and add the matching CNAME at the registrar pointing at the `<container-host>.functions.fnc.fr-par.scw.cloud` host shown in the container detail page. Scaleway auto-provisions Let's Encrypt. If you change the API host, only `environment.production.ts` needs a one-line edit.

Dev build: 1.65 MB (unoptimized). Prod build: 310 kB raw / 80 kB gzipped main bundle, zero `localhost` strings in the output.

## ✅ 18. Tighten CORS — DONE

CORS is now env-driven so the production origin list lives on Scaleway rather than baked into the image.

- `backend/main.py`: reads `ALLOWED_ORIGINS` (comma-separated). Defaults to `http://localhost:4200` for dev so a fresh checkout works without env config. `allow_methods=["GET"]` — every public route is GET-only. `allow_headers=["*"]` is fine since `allow_credentials` stays at its default (`False`); no cookies, no auth, no preflight surface to widen.
- Production env var on the Scaleway container (documented in README *Backend → Scaleway Serverless Containers*): `ALLOWED_ORIGINS=https://www.sprout-scout.at,https://sprout-scout.at,https://heislsheimen.codeberg.page` (Codeberg URL stays in until launch so the live frontend can be smoke-tested before DNS flips).
- Verified: backend imports cleanly with the default origin list, env var parsing trims whitespace and drops empty entries, integration regression (`tests.scan_examples`) still produces the five expected outcomes.

## ✅ 19. Replace cache-key sanitization with a hash — DONE

`backend/services/cache.py` — keys are SHA-256-hashed; on-disk filename is always a 64-hex-char `.json` so path traversal is impossible by construction. The same module also gained a Scaleway Object Storage backend (S3-compatible via boto3): if `CACHE_S3_BUCKET` + `CACHE_S3_ACCESS_KEY` + `CACHE_S3_SECRET_KEY` are set, all reads/writes go to Object Storage; otherwise the file backend is used (for local dev). Same public API. Production deploys on Scaleway Serverless Containers use the S3 backend so cached scans survive across cold starts (containers scale to zero after 15 min idle, which would otherwise wipe the local file cache). Object Storage requests are free, storage <€0.001/month for the project's cache. Locally you can `rm -rf backend/.cache/` if you want a clean slate. Integration test still produces all five expected outcomes.

## ✅ 21 + 22 + 23. Legal pages (Impressum, OSM attribution, Privacy) — DONE

Audit-driven legal triple shipped via a single non-disruptive modal pattern. The search flow is untouched — no router, no URL state, no surface changes to the existing controls.

- New `LegalModal` component (`frontend/src/app/components/legal-modal/`) — single component, `kind: 'impressum' | 'privacy'` input, emits `closed`. Backdrop click + Esc + close button. Sage-bordered paper panel, soft drop shadow, scrollable body with `max-height: calc(100vh - 48px)` so short viewports don't trap content.
- `App` (`app.ts`) gained a `legalOpen = signal<LegalKind | null>(null)` plus `openLegal` / `closeLegal`. Modal renders only when open.
- `app.html` footer redesigned into a right-aligned `.foot-text` column with three lines:
  1. existing tagline (`A field guide to vegan menus · {{ year }}.`),
  2. **OSM attribution** — `Restaurant data © OpenStreetMap contributors.` with the required link to `openstreetmap.org/copyright` (ODbL § 4.3),
  3. footer nav with `Impressum · Privacy` buttons that open the modal.
- **Impressum content** — Information gemäß § 5 ECG / § 25 MedienG: Valentin Röcklinger, K. Elisabethstrasse 13, 2340 Mödling, Austria, heislsheimen@gmail.com. Marked as non-commercial hobby project (no Firmenbuch/UID).
- **Privacy content** — GDPR Art. 13 notice: search terms / IP / geolocation / cached scan results, processors (Codeberg Pages, Scaleway, Google Fonts, OSM/Overpass), GDPR Art. 15–21 rights with Datenschutzbehörde complaint link, contact email.
- `search.html` + `.scss` — radius-mode now shows a small inline `geo-note` directly under the tabs: *"Your location is sent to find nearby restaurants. We don't store it."* So the user reads the consent statement before they hit Search.
- `README.md` Design Decisions section — new "Data attribution" bullet documenting the ODbL license and its § 4.3 attribution requirement.

Build passes (`ng build --configuration development`).

## ✅ 20. counter.dev real ID — DONE

`frontend/src/index.html` — placeholder `YOUR-COUNTER-DEV-ID` replaced with the real counter.dev site ID `ca079955-cd3a-4c77-8c03-778fc417f597`. Analytics now actually tracks.

Still open as a follow-up if desired (deferred — separate from launch blockers):
- **Subresource Integrity (SRI):** counter.dev publishes a versioned bundle, so pinning a `sha384-…` hash means the script breaks on every bundle update; the practical hardening here is to self-host a copy of `script.js` (then SRI-pin it) or accept the small supply-chain risk in exchange for live updates. No action taken — counter.dev is a small, EU-leaning analytics service, and the script runs inert unless `data-id` matches.
- **Content-Security-Policy:** worth adding before launch as a `<meta http-equiv>` tag in `index.html`. Starting policy: `default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; script-src 'self' https://cdn.counter.dev; connect-src 'self' https://api.sprout-scout.at;`. Test carefully — Angular's runtime emits inline styles and may need `'unsafe-inline'` on `style-src`. Deferred.

---

## ✅ 10. Cleanup pass — DONE

- `RestaurantCard.index` input + `prefix` getter deleted from `restaurant-card.ts`. Dead since #12 removed the `Nº 01 ·` prefix display from the card template.
- `Restaurant` interface (`services/restaurant.ts`) trimmed: `osm_diet_vegan` and `osm_type` removed. Both were declared but never read anywhere in the UI — backend still emits `osm_type` inside `no_menu_payload` but that payload is filtered out server-side (`_stream_scan` only yields restaurants with `dishes`), so the field never crosses the wire.
- `GET /api/restaurants/{id}/vegan` was already removed in #16. No stragglers.
- **Backend extractor/adapter dedup — examined, no action.** Each adapter (`generic.py`, `pdf.py`) does format-specific normalization (HTML script-stripping + `get_text("\n")` for HTML; `pdfplumber.extract_text()` page-joining for PDF) and then hands off to the shared `extract_vegan_dishes(text, source)`. That's the right separation, not duplication.
- Integration test (`tests.scan_examples`) passes: Zen → delivery, Akakiko → 2 dishes, Ofenbarung + MisterBeans → no_menu, Bruder → 7 PDF dishes.

---

## Suggested order

1. ~~Investigate #4 and #6~~ — done.
2. ~~#9 amenity filter dropdown~~ — done.
3. ~~#8 lift the 30-restaurant cap~~ — done.
4. ~~#11 radius search~~ — done.
5. ~~#12 UI redesign~~ — done.
6. ~~#13 pagination~~ — done.
7. ~~#14 stop control + Overpass resilience~~ — done.
8. ~~#15 + #16 SSRF hardening~~ — done.
9. ~~#21 Impressum + #22 OSM attribution + #23 privacy notice~~ — done.
10. ~~#17 environment-based `apiUrl`~~ — done.
11. ~~#18 CORS lockdown~~ — done.
12. ~~#19 cache-key hash + #20 counter.dev real ID~~ — done. (CSP / SRI deferred as separate follow-ups, see #20.)
13. ~~#10 cleanup~~ — done.
14. Deploy — **done (2026-05-10)**.
    - ✅ Codeberg account created (`heislsheimen`), SSH key generated and registered, `codeberg.org/heislsheimen/sprout-scout` repo created.
    - ✅ First frontend deploy ran via `frontend/scripts/deploy-codeberg.ps1` — `pages` branch live, `curl https://heislsheimen.codeberg.page/sprout-scout/` returns `307 → https://www.sprout-scout.at/` (proves `.domains` works, bundle is up).
    - ✅ **Backend host decision (2026-05-09)** — Render rejected (15-min idle sleep). Northflank tried briefly but its "free Sandbox" plan meters compute on top of the slot (~$5.40/month at smallest size), so it isn't actually free. Settled on **Scaleway Serverless Containers** (`fr-par`) with **scale-to-zero** + cache backed by **Scaleway Object Storage**. Bill: €0/month within the recurring monthly free tier (400 000 GB-s memory + 200 000 vCPU-s). Trade-off: 1–3 s cold start on the first request after a 15-min idle window. Cache porting (~50 lines in `services/cache.py`) preserves cache across cold starts. Clever Cloud (~€5/mo always-on) and min-scale=1 on Scaleway (~€2/mo) are escape valves if cold starts ever bother us. See README *Backend → Scaleway Serverless Containers* for the full setup walkthrough.
    - ✅ **Backend deployed** — image built via GitHub Actions (`.github/workflows/build-backend.yml`, secret `SCW_SECRET_KEY`) and pushed to `rg.fr-par.scw.cloud/sprout-scout/sprout-scout-api:latest`. Container running at `https://<host>.functions.fnc.fr-par.scw.cloud` with 256 MB / 100 mvCPU, min-scale 0 / max-scale 5, sandbox v2, request timeout 300 s. Env vars: `ALLOWED_ORIGINS`, `CACHE_S3_BUCKET=sprout-scout-cache`, `CACHE_S3_ACCESS_KEY`, `CACHE_S3_SECRET_KEY` (marked Secret). Smoke test: `/api/restaurants?zip_code=2346&country=AT` → 200 with empty `restaurants` array (correct — no OSM matches in 2346); first request wrote a JSON object to the bucket.
    - ✅ **DNS (2026-05-10)** — domain switched from initial registrar to easyname. Records at easyname's `cns1/2/3.cloudpit` nameservers: apex `A 217.197.84.141` + `AAAA 2a0a:4580:103f:c0de::2` (Codeberg), apex `TXT sprout-scout.heislsheimen.codeberg.page` (required for Codeberg apex owner-lookup — without it pages-server returns 424 *"could not obtain repo owner from custom domain"*), `www CNAME sprout-scout.heislsheimen.codeberg.page` (project-site format, **not** `heislsheimen.codeberg.page` — that's the personal-site format and won't resolve owner for project repos), `api CNAME sproutscout6ac23ac7-sprout-scout-api.functions.fnc.fr-par.scw.cloud`.
    - ✅ **Custom domain on Scaleway** — `api.sprout-scout.at` added; Let's Encrypt cert provisioned. `https://api.sprout-scout.at/health` returns `{"status":"ok"}`.
    - ✅ **Frontend canonical flipped to apex.** `.domains` order is `sprout-scout.at` then `www.sprout-scout.at`; default URL `heislsheimen.codeberg.page/sprout-scout/` 307-redirects to `https://sprout-scout.at/`. Apex serves the Angular bundle; www currently 421s (cert under new CNAME hadn't issued yet at flip time — self-resolves as Caddy on-demand TLS retries).
    - ✅ **Smoke test (live origin)** — zip search, "Near me" radius, Impressum + Privacy modals, OSM attribution all confirmed working.

## Out of scope (confirmed)

- Headless browser for foodora/lieferando/kennys.
- OCR on non-PDF image menus.
- Countries other than Austria.

---

## 🔧 Post-launch fixes (2026-05-13)

### ✅ 24. Stuck SSE scan ("Scanning 34/36" hangs for ages) — DONE

**Symptom:** for some zips (e.g. `1200`) the scan progress freezes near the end and only resolves after a long wait — sometimes long enough that the user assumes it failed. Clicking a result card link during the freeze appeared to make the loading state "stick", but that was incidental: the event loop was already blocked.

**Root cause:** `pdfplumber.open(...).extract_text()` in `services/adapters/pdf.py` is synchronous + CPU-bound. Called from inside an async coroutine, it blocks the event loop. While blocked: no progress events emit, no other concurrent scans make I/O progress, and the `asyncio.wait_for(..., timeout=25)` outer wrap is moot — cancellation only fires at `await` checkpoints, and a blocking sync call has none. A single large/awkward PDF in the last batch of 8 was freezing the SSE stream for tens of seconds.

**Fix landed:**
- `services/adapters/pdf.py`: `_scan_pdf_bytes` is still sync, but now invoked via `asyncio.to_thread(_scan_pdf_bytes, content, url)` from both `scan` and `scan_url`. Parsing now runs off-loop; the rest of the event loop keeps draining I/O and emitting progress.
- New `MAX_PDF_BYTES = 10 * 1024 * 1024` cap. Belt-and-suspenders: `_fetch_pdf` short-circuits on `content-length` over the cap (during the HEAD probe for non-`.pdf` URLs) and on actual body size after GET. Skips before the parse threadpool is ever touched.
- `routers/restaurants.SCAN_PER_RESTAURANT_TIMEOUT` lowered 25 → 20 s now that the timeout actually fires against PDF parsing.
- Integration test (`tests.scan_examples`) still produces the five expected outcomes.

### ✅ 25. Remove cta-nib arrow on Begin scan button — DONE

`search.html`: both Zip-mode and Radius-mode CTAs had a trailing `↗` SVG (`<span class="cta-nib">`) next to the label. Removed from both blocks. `search.scss`: corresponding `.cta-nib` selector + hover translate rule deleted. `.cta-glyph` (the leaf badge on the left) and `.cta-spinner` are unchanged.

### ✅ 26. Container OOM on big-zip scans — DONE (2026-05-24)

**Symptom:** scanning zip 1200 (93 venues) or 1210 (149 venues) from the live site got stuck mid-stream and then showed the inline "directory temporarily unavailable" banner. Phone repro on cellular surfaced it consistently.

**Investigation (full log of fixes shipped this day):**

1. **Reproduced from the desktop:** streaming `/api/restaurants/scan?zip_code=1200` showed 88/93 events, then **146 s of total silence (no `:keepalive` frames)**, then `RemoteProtocolError: peer closed connection`. Same pattern at 1210. Looked like the event loop was wedged.
2. **Pulled Scaleway Cockpit logs** (via a temporary read-only token + Loki/Prometheus REST APIs) and matched timestamps. Every scan request was followed ~30–40 s later by `INFO:     Started server process [1]` — a **fresh uvicorn instance, i.e. Scaleway was killing and respawning the container mid-stream.** The SSE drop was the consequence, not the cause.
3. **Memory metrics confirmed OOM-shaped kill:** `serverless_container_memory_usage_bytes` showed RSS climbing 128 → 421 MB during a scan, then dropping to 0 (kill) — even though `memory_limit` is configured at 256 MB. Scaleway's actual enforcement ceiling sits ~500 MB for a 256 MB-configured container; the spikes between metric samples crossed it.
4. **First fix — HTML body cap (commit `d4fa4be`):** `safe_get` was reading whole HTML bodies into `response.text` with no upper bound. Switched it to `client.send(stream=True)` + chunk-bounded read; aborts past `MAX_BODY_BYTES = 1.5 MB`. PDF fetches opt into the existing 10 MB cap via a new `max_bytes` parameter. This also closes [security.md §2.1](security.md). Cut peak RSS from 421 → 235 MB on 1200, but **container still OOM-killed**.
5. **Second attempt — `SCAN_CONCURRENCY` 8 → 4 + per-scan RSS logging (commit `8976a59`):** halves the simultaneous parser/connection load. Added structured per-scan logs (`scan id=... dt=... kind=... rss_mb=...`) and `scan_start`/`scan_end` so we could see what the container was actually doing. Helped some but the kill pattern returned.
6. **Third attempt — `gc.collect()` + `malloc_trim(0)` after each scan (commit `eb132a3`):** suspected glibc allocator retention. Probe logged `rss_pre` / `rss_post` / `freed`. On 1200 this fully fixed the OOM — four back-to-back scans stabilized at RSS ~161 MB. **But 1210 still failed**, and on the slow scans `freed=0` meaning the allocator couldn't reclaim because concurrent scans were still using the same memory pages.
7. **Fourth attempt — per-adapter memory deltas (commit `22d3c43`):** added log lines around each scanner stage (fetch / parse / pdf_fetch / pdf_parse / crawl) with size + RSS delta + duration. Smoking gun: a single 849 KB PDF expanded to `d_rss=+88 MB` and took 13 s to parse inside `pdfplumber.extract_text()`. The "leak" wasn't a Python reference leak — it was `pdfplumber`'s genuine working-set blow-up, ~100× the source bytes.
8. **Real fix — swap `pdfplumber` → `pypdf` (commit `386b934`):** see §27 below. After this swap, 1210 finishes 149/149 cleanly with peak RSS ~156 MB.
9. **Cleanup (commit `d4871df`):** removed the diagnostic probes (per-stage logs, `gc.collect`/`malloc_trim`, per-scan RSS log, sprout logger setup). Kept the HTML body cap, the `SCAN_CONCURRENCY=4`, and the `pypdf` swap — those earn their keep. Reverted scanner/pdf/main/routers back to a clean state otherwise.

**Verification:** 1200 = 4–18 s, 1210 = 28–92 s depending on cache warmth, both 149/149 done, no container restarts, no `peer closed connection` errors.

### ✅ 30. UI polish: hide counter during phase 2, drop phone, drop chartreuse mark — DONE (2026-05-24)

Three small frontend-only items spotted after the phase-2 changes shipped (commit `c10c252`):

- **Counter parking at `N/N` during phase 2.** With the `progress` event firing on every phase-1 completion (including deferred ones), the counter hit `total` before phase 2 even started, then sat there for the remaining seconds. Confusing — the caption said "checking PDF menus for 4 more venues" while the number said done. Fix: in `search.html`, wrap `.scan-count` and `.scan-bar` in `@if (pdfPending() === 0)` so during phase 2 only the caption is visible. No backend change. Considered ticking `scanned` only after phase 2 actually finishes each venue, but that's strictly more code for an identical UX.
- **Phone removed from result cards.** `restaurant-card.html` now renders address only. Phone data still flows from Overpass; just unused in the UI. Dropped the `.meta-sep` + `.meta-item.phone` CSS too.
- **Chartreuse highlighter bar under "Vegan options found" removed.** Was a chartreuse `::after` rectangle behind the text via `z-index: -1`, intended as a marker-highlight. On click/tap it read as an underline → made the static tag look like an interactive link. Dropped the `::after` rule and the supporting `position: relative` / `width: fit-content` / `padding-bottom: 2px` on `.vegan-tag`.

### ✅ 29. Phase-1 concurrency raised back to 8 + phase-2 status caption + "Load the rest" — DONE (2026-05-24)

Three small enhancements on top of #28 once the two-phase scan was stable:

**Phase-1 concurrency 4 → 8** (commit `2c1bac0`). With PDFs deferred out of phase 1, every in-flight scan is HTML-only and capped at 1.5 MB body. Eight concurrent scans peak at ~120 MB on top of the ~130 MB baseline (≈ 250 MB) which fits inside the 256 MB ceiling. Live verification on 1220 (201 venues, fully cached): phase 1 finished in 22.3 s — roughly half the prior 33.5 s at concurrency 4.

**`pdf_phase` SSE event + UI caption** (commit `2c1bac0`). After phase 1 emits `progress=N/N` and before phase 2 starts, the backend now emits a `pdf_phase` event with `{count: K}` if any PDFs were deferred. The frontend's scan caption switches from *"reading menus"* to *"checking PDF menus for N more venues · this may take a bit longer"* and counts down as each phase-2 card arrives. So the user understands why the spinner keeps spinning after progress hits 100%.

**Cache always + "Load the rest" button** (commit `33b02a8`). 1080 (150 venues, 29 PDF-bearing) revealed a new ceiling: phase 2 took longer than Scaleway's 300 s per-request timeout (29 PDFs × ~10 s avg ≈ 290 s). Connection drops mid-batch even though the container is alive. Two-part fix:

- Backend: `scan_restaurant` now caches the result *always*, including partials that still carry `_pdf_urls_pending`. `scan_restaurant_pdfs` overwrites the cache with the final result when it completes a venue. Net effect: on a retry, phase 1 returns from cache instantly and phase 2 only re-processes the still-partial PDF venues. Each retry monotonically shrinks the pending set.
- Frontend: `subscriber.error` now branches on whether a `pdf_phase` event fired earlier in the stream. If yes, instead of the generic error banner it surfaces a *"{N} PDF menus took longer than expected. Load the rest →"* notice. The button re-runs the same scan with `resume=true` so items / current page / scan progress are preserved.

Live verification of the cache-always behaviour: first 1080 attempt left 16 PDFs pending in cache (started at 29, completed 13 before timeout). Second attempt's `pdf_phase_count` came back as 16 immediately — i.e. the partial cache survived and phase 2 started exactly where the previous one stopped. Two to three "Load the rest" clicks should fully resolve any zip up to the realistic Vienna size; further work (process pool, per-PDF concurrency 2, or a 300 → 600 s timeout bump) is on the v2 backlog if traffic exposes a zip too big for the interactive UX.

### ✅ 28. Two-phase scan: defer PDFs to phase 2 — DONE (2026-05-24)

Even after the `pypdf` swap (#27), zip 1220 (201 venues) and 1210 (149 venues with several heavy PDF menus) were still OOM-killing the Scaleway container mid-scan. The cumulative working set of multiple concurrent scans — each potentially fetching + parsing a multi-MB PDF — kept exceeding the 256 MB ceiling.

**Fix landed in two commits:**

- **`b053f7c`** — split `_dispatch` into two modes. With `defer_pdfs=True` the homepage and crawl sub-pages run only HTML extraction; PDF URLs are *collected* via `pdf.collect_pdf_urls` but not fetched/parsed. `_scan_uncached` tags the result with `_pdf_urls_pending` if any URLs were collected but no HTML dishes were found. `scan_restaurant` only caches the result when it's final (no pending PDFs). New `scan_restaurant_pdfs` async generator processes deferred PDF URLs serially and updates the cache. `_stream_scan` in the router runs phase 1 with concurrency 4 (existing), collects `deferred_pdfs` tuples, then iterates phase 2 sequentially after phase 1's `progress=N/N` event.
- **`ecf712a`** — phase-2 follow-up: emit `:keepalive` SSE comments between each PDF inside `scan_restaurant_pdfs` (it's now an async generator yielding `('tick', None)` ticks) so the Scaleway gateway sees traffic during a 30–60 s phase-2 batch and doesn't close the connection. Also re-added `gc.collect()` + glibc `malloc_trim(0)` after every phase-1 scan and after every phase-2 batch — without it the arena baseline drifted up across scans and the next request would tip over the limit.

**Verification on live deployment:**

| zip | venues | total | phase 1 | phase 2 | hits | errors | keepalives |
|-----|--------|-------|---------|---------|------|--------|------------|
| 1220 (cold) | 201 | 78.9 s | 33.1 s | 45.9 s | 35 | 0 | — |
| 1220 (warm) | 201 | 37.5 s | 37.5 s | 0 s (cache) | 35 | 0 | 0 |
| 1210 (cold) | 149 | 70.9 s | 28.6 s | 42.3 s | 11 | 0 | 5 |
| 1210 (warm) | 149 | 28.9 s | 28.9 s | 0 s (cache) | 11 | 0 | 0 |
| 1200 (warm) | 93  | 18.2 s | 18.2 s | 0 s (cache) | 6  | 0 | 0 |

No container restarts during any of these runs. Phase-2 keepalive count = 5 on the cold 1210 run is the gateway-keeping mechanism doing its job.

**Trade-off introduced:** in phase-1 deferred mode the homepage's `pdf.scan` no longer runs *before* `generic.scan`. So for sites where both HTML and PDF mention vegan, HTML now wins. Net effect on `tests.scan_examples`: zero — Bruder still extracts 10 dishes because the test calls `_scan_uncached` with default `defer_pdfs=False`, preserving the original PDF-first order for the test harness. Production big-zip scans use phase 1 = HTML-first by design; the difference is acceptable for keyword matching.

### ✅ 27. Swap `pdfplumber` → `pypdf` — DONE (2026-05-24)

The library swap that actually fixed #26. Documented here separately because the *why* will be relevant if anyone reaches for `pdfplumber` again or needs to evaluate Python PDF libraries.

**Local A/B on Bruder & Schwester's 2.4 MB menu PDF:**

|              | `pypdf` | `pdfplumber` |
|--------------|---------|--------------|
| parse time   | 13 s    | 52 s         |
| peak Python mem (tracemalloc) | **23 MB** | **227 MB** |
| chars extracted | 17,331 | 16,648 |
| vegan keyword matches | 8 | 8 |

`pypdf` is ~10× lighter, 4× faster, extracts **more** characters and finds the **same** vegan matches. For our keyword-driven extractor (`extract_vegan_dishes`), there's no quality regression — the integration test (`tests.scan_examples`) actually gets *better* (Bruder went from 7 → 10 dishes).

**Why `pypdf` over the alternatives:**

- **`pypdf` (MIT, lead maintainer Martin Thoma, Germany).** Lightweight, fast, well-maintained. Text quality is good for plain-text PDFs and most menu PDFs; weaker than `pdfplumber` on complex tables and zero help on scanned/image-only PDFs (same as `pdfplumber`, which is why OCR is still tracked as v2.1 backlog).
- **`PyMuPDF` / `fitz` (AGPL-3.0, MuPDF by Robin Watts / Paul Gardiner, UK; bindings by Artifex, US).** Lowest memory, fastest, best extraction quality. Rejected because AGPL-3.0 virally applies to anything that uses the API over a network. Sprout Scout's backend is public on Codeberg so it'd technically comply, but the license locks future direction (no proprietary forks, anyone using the deployed API can demand source). Not worth it for a ~2× win over `pypdf`.
- **`borb` (Apache 2.0, Joris Schellekens, Antwerp).** Decent quality, moderate memory. Less mature than `pypdf` for our use case; no compelling reason to pick over `pypdf`.
- **`pdfminer.six` (MIT, Switzerland fork).** Same parent code as `pdfplumber` — same memory profile. Skipped.
- **`pdfplumber` (the previous choice).** Built on `pdfminer.six` + adds layout/table extraction. Layout features unused by us. Memory cost catastrophic on 0.1 vCPU Scaleway container (see #26).

**Decision rule for future PDF work:** start with `pypdf`. If a specific case needs layout-accurate extraction (e.g. table-of-prices recognition), evaluate whether the layout signal actually changes scanner output before bringing back a heavier parser. The Scaleway container's working-set ceiling is the binding constraint, not extraction sophistication.

Requirements footprint also shrank: dropped `pdfplumber`, `pdfminer.six`, and `pypdfium2` (transitive deps), added `pypdf`. Net –3 packages.

---

## 🔭 v2 backlog (post-launch)

Things deferred until after the v1 public launch. Pick up when there's a reason to.

### v2.1 — OCR fallback for image-only PDFs (was #5)

**Target case:** `zuminderhof.at` ships a scanned PDF menu — `pdfplumber.extract_text()` returns empty, so the scanner currently surfaces it as `no_menu` even though the word *vegan* is visible on the page.

**Why deferred:** adds Tesseract + Poppler as system dependencies, which means extending the existing Scaleway container `Dockerfile` and accepting a larger image / longer cold start. Worth it once we know v1 traffic justifies the deploy complexity, or once a second image-only PDF surfaces.

**Plan when picked up:**
- `backend/services/adapters/pdf.py` — after `pdfplumber.extract_text()`, check whether the result is empty (or below a small whitespace threshold, e.g. <20 non-whitespace chars across all pages). **OCR runs *only* if normal extraction is empty** — if extraction yields text but no vegan keyword matches, *don't* OCR. Keeps the common path fast.
- If empty → fall through to OCR: rasterize each page with `pdf2image`, run `pytesseract.image_to_string`, concatenate.
- New pip deps: `pytesseract`, `pdf2image`. System deps: Tesseract binary, Poppler. Add `apt-get install` lines for those to the existing `backend/Dockerfile` and document in `backend/requirements.txt` + a "System dependencies" section in README.
- Per-PDF OCR timeout cap (e.g. 15s) so a 50-page scanned menu doesn't blow the 25s scan timeout for the whole restaurant.
- Verify against `zuminderhof.at`: download the PDF, confirm `extract_text()` returns empty, confirm OCR finds "vegan".
