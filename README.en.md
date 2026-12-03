<p align="right"><a href="README.md">繁體中文</a> | <strong>English</strong></p>

# IndieGala Regional Price Comparator

[![Live Demo](https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-0ea5e9?style=flat-square&logo=githubpages&logoColor=white)](https://superboy234.github.io/indiegala-price-compare/)
[![Release](https://img.shields.io/github/v/release/Superboy234/indiegala-price-compare?style=flat-square&label=Release)](https://github.com/Superboy234/indiegala-price-compare/releases/latest)
[![Deploy GitHub Pages](https://github.com/Superboy234/indiegala-price-compare/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/Superboy234/indiegala-price-compare/actions/workflows/deploy-pages.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B%20Stdlib%20Only-3776ab?style=flat-square&logo=python&logoColor=white)](#requirements)
[![Currencies: 109](https://img.shields.io/badge/Currencies-109%20Regions-10b981?style=flat-square)](#key-features)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b?style=flat-square)](LICENSE)

> **Live Web App (GitHub Pages — Zero Installation)**: [**https://superboy234.github.io/indiegala-price-compare/**](https://superboy234.github.io/indiegala-price-compare/)  
> Automatically updated every day at **UTC 04:00 (Taipei 12:00 UTC+8)** via GitHub Actions (`.github/workflows/deploy-pages.yml`). All prices and exchange rates are packed into compact Gzip JSON bundles and decompressed client-side with the browser's native `DecompressionStream('gzip')` API.

A self-hostable and static-deployable **IndieGala Store regional pricing comparator, PC game deal tracker, Steam review aggregator, and SteamDB region-lock lookup dashboard**. Built entirely with **Python 3.12 standard library + SQLite (WAL / FTS5) + Vanilla HTML/CSS/ES Modules + Apple 26 (Liquid Glass) UI and pure inline SVG art** — **zero third-party packages and zero external CDN dependencies**.

Compare prices across **109 currencies** with live USD/TWD currency conversion, automatically filter out-of-stock and region-banned false lows (`RUB` and anomalous currencies are excluded from default multi-region picks while remaining selectable), backfill thousands of non-RSS store titles (including SEGA / ATLUS *Persona* series, Capcom, Bandai, and adult catalog entries) via full store catalog scanning, and enrich titles with Steam metadata (Traditional Chinese titles, publishers, developers, positive review ratio, review counts, and genre tags) using Valve's keyless public APIs.

> **繁體中文摘要**：支援 **IndieGala 全站 109 幣別跨區比價、低價區匯率換算、Steam 評價與類型分類篩選、本體／DLC 區分與 SteamDB Packages 鎖區直連**，零外部套件依賴並每日透過 GitHub Pages 自動更新。完整繁體中文說明請見 [**README.md**](README.md)。

---

## Table of Contents

- [Key Features](#key-features)
- [Architecture & Data Pipeline](#architecture--data-pipeline)
- [Requirements](#requirements)
- [Project Structure](#project-structure)
- [Quick Start](#quick-start)
- [Daily Data Updates](#daily-data-updates)
- [Live Web App & Static Site Build (GitHub Pages)](#live-web-app--static-site-build-github-pages)
- [REST API Endpoints](#rest-api-endpoints)
- [Testing & Verification](#testing--verification)
- [FAQ](#faq)
- [Cross-Region Checkout & GalaCredit Notes](#cross-region-checkout--galacredit-notes)
- [License](#license)

---

## Key Features

- **Instant Paste-Link Price Lookup (Global `Ctrl+V`)**: Paste any Steam (`store.steampowered.com/app/...`, `steamcommunity.com/app/...`, `steam://...`), IndieGala (`indiegala.com/store/game/...`), SteamDB, ProtonDB, SteamCharts, SteamGridDB, PCGamingWiki, GG.deals, or IsThereAnyDeal link (including URLs embedded in shared messages, plus `steam:<appid>` and `ig:<game_id>` shortcuts) directly into the search bar or anywhere outside inputs with `Ctrl+V`. Matches all regional/edition SKUs of the title and pins/highlights the exact pasted SKU with 100% parity across local API and GitHub Pages static mode (strict protocol/domain allowlist against XSS).
- **One-Click Zero-Blur Performance Mode (Shortcut `P`)**: Toggle `data-perf="low"` from the pure-SVG lightning button in the top bar or press `P` for ultra-smooth, low-power rendering on laptops, integrated GPUs, older machines, and RDP sessions — disables expensive `backdrop-filter` blur (swapping to crisp high-contrast solid surfaces and 1px hairlines), trims multi-layer shadows, pauses the geometric background, cat companion rAF loop, custom crystal cursor/trail, and click particles, and enables `content-visibility: auto` on table rows. Persisted independently in `localStorage` (`ig_perf_mode_v1`) so turning it off restores your original visual effects preference losslessly.
- **Community Regional Price Contributions & Extra DB Export/Merge (`contrib_db.py`)**: For the ~4,091 wholesale catalog listings omitted from IndieGala's official RSS (such as SEGA / ATLUS *Persona*, Capcom, Bandai, and adult titles), [`contrib_db.py`](contrib_db.py) exports auto-sanitized, SHA-256-verified **lightweight contribution packs (`.igpack.json.gz` / `.igpack.json`, recommended for GitHub PRs)** or **standalone sanitized SQLite extra DBs (`.db` / `.sqlite`)**. Includes `export`, `validate`, `inspect`, and atomic idempotent `merge` (`smart` / `keep-existing` / `prefer-contrib`) with full derived-field & FTS5 recomputation, seamless `fetch_data.py` (`--contrib-dir` / `--no-contrib`) integration, and GitHub Actions CI gating (see [`contrib/README.md`](contrib/README.md)).
- **Zero-Dependency 4-Language UI (i18n)**: Powered by a standalone ES Module [`static/i18n.js`](static/i18n.js) supporting **Traditional Chinese (`zh-Hant`), Simplified Chinese (`zh-Hans`), English (`en`), and Japanese (`ja`)**. Auto-detects the browser language via `navigator.languages`, persists choices in `localStorage` (`ig_lang_v1`), and hot-switches instantly from the top-bar pure-SVG globe selector without page reload. Covers 100% of UI strings, all 37 major region/currency names, 50+ popular Steam genre tags, Steam review tiers, SVG chart readouts, toasts, and CSV headers — automatically prioritizing original English game titles in `en`/`ja` modes.
- **Privacy-First Local User Region Auto-Detection & Dynamic Local Pricing**: Detects the user's region in 0 ms with **zero external IP geolocation APIs** via a 3-tier pipeline: (1) `localStorage` override (`ig_user_region_v1`) → (2) browser IANA timezone (`Intl.DateTimeFormat().resolvedOptions().timeZone`, 100+ timezone mappings) → (3) browser locale fallback (defaulting safely to `US/USD`). Switch between Auto-Detect and all 37 major regions in the top bar: the base display currency dynamically updates to **`USD ↔ {Local Currency}`** (converting across all 108 live FX rates), while the table's local price column, "Available in {Region}" toggle, Active Chips, and detail modal KPI/ban alerts update in sync across both static GitHub Pages mode and local API mode (`home_currency`, `home_country`, `home_only`, `sort=home_final`, 100% backward compatible with `tw_only` and `twd_*`).
- **109-Currency Regional Price Comparison & Live FX Conversion**: Fetches live USD exchange rates from `open.er-api.com` and cross-checks `regionStockAvailable` against `notAvailableRegions` to eliminate out-of-stock listings, region-banned false lows, and expired discounts. Organizes 37 major VPN currencies (`RUB` and 10 anomalous/deprecated currencies among the 109 supported currencies are disabled by default but manually toggleable) with instant `USD ↔ Local Currency` display switching.
- **Full Store Catalog Backfill & Multi-Region VPN Stacking**: Official multi-currency IndieGala RSS feeds omit thousands of listings (such as SEGA / ATLUS *Persona* titles, Capcom, Bandai, and many adult catalog games). Use `--catalog-region` to scan `/games/ajax/all` and stack snapshots from multiple VPN regions in `data/catalog_regions/`. Backfilled titles still receive Steam metadata, reviews, and SteamDB links, marked with a catalog badge in the UI.
- **Steam Reviews, Genre Tags & Base Game / DLC Filtering**: Incrementally syncs Steam store metadata via Valve's keyless APIs (`GetTagList` and `IStoreBrowseService/GetItems`) for review scores, review counts, positive percentages, localized titles, and genre tags. Combines RSS `<isDLC>` with Steam `app_type` to filter **All / Base Games Only / DLC Only**. Includes one-click **High-Rated Picks** (≥ 85% positive and ≥ 100 reviews), a composite `value_score` sort (high ratings × low regional ratio), and multi-select SVG genre tag pills.
- **Numeric Publisher ID Repair & SQLite FTS5 Search**: Automatically replaces numeric publisher IDs from IndieGala RSS feeds with verified Steam publisher names and indexes English titles, Traditional Chinese titles, publishers, developers, product IDs/SKUs, and tags in SQLite FTS5 for instant full-text search.
- **One-Click SteamDB Packages Region-Lock Check**: Every game row and detail dialog links directly to `https://steamdb.info/app/<appid>/subs/` (safely falling back to SteamDB Packages search for non-Steam or invalid AppIDs) so you can inspect Steam CD key activation and run restrictions before purchasing.
- **4 Dual-Handle Range Sliders & Collapsible Filter Drawer**: Keeps the main toolbar clean with removable Active Filter Chips while organizing **4 native dual-handle `<input type="range">` sliders** in a 2×2 grid inside the collapsible Advanced Filter drawer — US price ratio (`0%–150%`), US final price (`$0–$100+`), Steam positive ratio (`0%–100%`), and Steam review count (15 nonlinear stops) — complete with presets, persisted drawer state, and keyboard accessibility.
- **Watch Later Wishlist & Baseline Price-Drop Tracking**: 100% feature-parity across both local API mode and GitHub Pages static mode, persisted in `localStorage` (`ig_watch_later_v1`, up to 500 titles with live cross-tab synchronization via the `storage` event). One-click pure SVG bookmark toggles appear in 4 places (main table actions, High-Rated Picks showcase cards, detail modal header, and Lucky Pick results) with spring animation, Liquid Glass toast feedback, and cat companion reactions. Captures the baseline price when saved and highlights subsequent drops (`-XX%` emerald badge + pulsing header indicator), alongside an Apple 26 Liquid Glass manager modal featuring live USD/TWD totals and savings, inline personal notes (auto-saved, 120 chars), sanitized JSON backup/merge import, UTF-8 BOM CSV export, non-blocking two-step clear, and one-click **"Show Watch Later Only"** main-table filtering.
- **Lucky Pick & UTF-8 BOM CSV Export**: Randomly draws a matching deal from your active filter pool with a reel animation and result card; export up to 20,000 filtered rows to `indiegala_prices.csv` with UTF-8 BOM for direct opening in Microsoft Excel.
- **Apple 26 Liquid Glass UI & Pure Inline SVG Art**: Features frosted glass containers (`backdrop-filter` with specular inner highlights and solid-color fallbacks), Light/Dark/System themes, global Liquid Glass popovers (`popover="manual"`), an inline SVG sprite system (zero emojis, zero external images/CDNs), GPU-composited geometric background (auto-paused in background tabs), custom crystal SVG cursor with aurora trail, background cat companion, middle-click autoscroll anchor, click burst particles, native `<dialog>` cursor protection, and full respect for `prefers-reduced-motion` and coarse touch pointers.

---

## Architecture & Data Pipeline

```mermaid
flowchart LR
    FX["open.er-api.com<br/>Live USD FX Rates"] --> Fetch["fetch_data.py<br/>Clean, Normalize & Build"]
    RSS["IndieGala RSS<br/>109 Currencies / Stock & Bans"] --> Fetch
    Cat["catalog_sync.py<br/>Full Catalog (/games/ajax/all)"] --> Fetch
    Contrib["contrib_db.py<br/>Community Packs / Extra DBs (contrib/)"] --> Fetch
    Steam["steam_enrich.py<br/>Valve Keyless API (Reviews & Tags)"] --> Fetch
    Fetch --> DB[("SQLite WAL + FTS5<br/>data/indiegala.db")]
    DB --> Local["server.py<br/>Local HTTP Server & REST API"]
    DB --> Build["build_static_site.py<br/>Gzip JSON Bundles + SEO Assets"]
    Build --> Pages["GitHub Pages (dist/)<br/>Client-Side DecompressionStream Engine"]
```

---

## Requirements

- **Python 3.12+** (no `pip install` or external Python packages required)
- **OS**: Windows (includes one-click `start.bat`), macOS, or Linux
- Optional for frontend syntax verification in tests: **Node.js** (used by `node --check static/app.js` in `tests/test_pipeline.py`)

---

## Project Structure

```text
indiegala-price-compare/
├── currency_map.py      # 109 currencies metadata, country codes, major/anomaly/default flags (RUB off by default)
├── db.py                # SQLite schema (WAL, composite indexes, FTS5 full-text search, tag relations) & query layer
├── catalog_sync.py      # Full store catalog (/games/ajax/all) regional snapshot scanner & VPN multi-region stacker
├── contrib_db.py        # Community extra SQLite DB & lightweight pack (.igpack.json.gz/.db) export, validation, inspection & merge CLI
├── contrib/
│   └── README.md        # Bilingual guide for community regional price contributions & GitHub PR workflow
├── steam_enrich.py      # Valve keyless API incremental fetcher & cache for Steam metadata and tag dictionary
├── fetch_data.py        # End-to-end FX + IndieGala RSS + catalog + Steam metadata database builder
├── build_static_site.py # GitHub Pages static bundler (Gzip JSON bundles, canonical link, robots.txt & sitemap.xml)
├── server.py            # Local multi-threaded HTTP server (REST API, /api/lucky, static frontend & CSV export)
├── start.bat            # Windows one-click launcher (guides initial database build if missing)
├── .github/workflows/
│   └── deploy-pages.yml # Daily GitHub Actions workflow to fetch, build, and deploy GitHub Pages
├── LICENSE              # MIT License
├── README.md            # Traditional Chinese Documentation
├── README.en.md         # English Documentation
├── static/
│   ├── index.html       # Dashboard HTML (SVG sprites, i18n/region selectors, geometric bg, dual sliders, native dialogs, SEO)
│   ├── style.css        # Apple 26 Liquid Glass styles, light/dark themes, dual-range rules & FX styles
│   ├── i18n.js          # Zero-dependency 4-language dictionary (zh-Hant/zh-Hans/en/ja), region/tag maps & 3-tier region detector
│   ├── app.js           # Frontend ES Module (Local API / Static Gzip dual engine, dynamic local pricing, filters, Lucky Pick, FX)
│   ├── favicon.svg      # Pure SVG brand icon
│   └── og-image.png     # Open Graph / Twitter Card social preview image (1200x630)
├── dist/                # Static deployment output generated by build_static_site.py (gitignored)
├── data/                # Local runtime data generated by fetch_data.py (gitignored)
│   ├── indiegala.db     # Local SQLite database
│   ├── fx_rates.json    # Cached live USD exchange rates (open.er-api.com)
│   ├── steam_tags.json  # Cached Steam tag ID-to-name mapping
│   ├── steam_meta.json  # Incremental cache of Steam titles, publishers, developers, reviews & tags
│   ├── catalog_regions/ # Regional full-catalog snapshots (e.g. TW_TWD.json, US_USD.json, UA_UAH.json)
│   └── raw_rss/         # Raw paginated IndieGala RSS XML cache (page_01.xml ...)
└── tests/
    └── test_pipeline.py # Unit, integration, frontend compliance, static build & E2E HTTP tests
```

---

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/Superboy234/indiegala-price-compare.git
cd indiegala-price-compare
```

### 2. Fetch Data & Build the Local Database

Run from the repository root:

```bash
python fetch_data.py
```

The script automatically:
1. Fetches live USD exchange rates from `https://open.er-api.com/v6/latest/USD` into `data/fx_rates.json`.
2. Downloads all IndieGala RSS pages from `https://www.indiegala.com/store_games_rss` into `data/raw_rss/` with gzip support and retry backoff.
3. Scans the full store catalog for your current exit IP region if `data/catalog_regions/` is empty and `--skip-catalog` is not set.
4. Calls `steam_enrich.py` to incrementally fetch Valve's keyless APIs (`GetTagList` and `IStoreBrowseService/GetItems`) and cache results in `data/steam_tags.json` and `data/steam_meta.json`.
5. Strips expired discounts, repairs numeric publisher IDs, normalizes banned/in-stock country codes, builds `data/indiegala.db`, and precomputes best major-region prices and FTS5 indexes.

CLI options for `fetch_data.py`:

| Flag | Description |
| :--- | :--- |
| `--use-cache` | Reuse existing `data/raw_rss/` and `data/fx_rates.json` without re-downloading |
| `--rebuild-only` | Rebuild `data/indiegala.db` strictly from local caches (RSS, catalog snapshots, Steam cache) with zero network requests |
| `--skip-steam` | Skip Steam API network calls and reuse existing local Steam cache |
| `--steam-only` | Reuse cached RSS, catalog, and FX data; incrementally fetch Steam metadata and rebuild `data/indiegala.db` |
| `--refresh-steam` | Ignore `data/steam_meta.json` and force a full refresh of all Steam metadata |
| `--catalog-region` | Scan the full store catalog for the current exit IP/VPN into `data/catalog_regions/<COUNTRY>_<CURRENCY>.json`, enrich new Steam AppIDs, and rebuild the DB |
| `--skip-catalog` | Skip full store catalog scanning and do not merge `data/catalog_regions/*.json` |
| `--catalog-workers N` | Concurrency for full store catalog scanning (default: `6`) |
| `--pages N` | Process only the first `N` pages (useful for debugging) |
| `--workers N` | Concurrency for RSS downloads (default: `2`) |
| `--steam-workers N` | Concurrency for Steam API batches (default: `4`) |
| `--db PATH` | Output SQLite database path (default: `data/indiegala.db`) |
| `--contrib-dir PATH` | Directory containing validated community packs / extra DBs to auto-merge with `smart` policy after build (default: `contrib/`) |
| `--no-contrib` | Disable automatic merging of community packs / extra DBs from `--contrib-dir` |

You can also run `python steam_enrich.py` standalone to update Steam caches, or `python catalog_sync.py` standalone to capture a catalog snapshot for your current IP region.

### 3. Full Store Catalog Backfill & Multi-Region VPN Stacking

Because IndieGala's official RSS omits publishers such as SEGA / ATLUS (*Persona* series), Capcom, Bandai, and many adult catalog items, you can backfill and compare multi-region prices by stacking snapshots:

1. **Scan your current region (e.g. Taiwan IP)**:
   ```bash
   python fetch_data.py --catalog-region
   ```
   Detects your exit country and currency (e.g. `TW/TWD`), writes `data/catalog_regions/TW_TWD.json`, enriches newly discovered Steam AppIDs, and rebuilds `data/indiegala.db`.
2. **Switch VPN and stack additional regions (optional)**:
   Switch your VPN to US (`US/USD`), Ukraine (`UA/UAH`), Turkey (`TR/TRY`), or other regions and re-run:
   ```bash
   python fetch_data.py --catalog-region
   ```
   All JSON snapshots under `data/catalog_regions/` are automatically merged when building the database. Once a `US/USD` snapshot is present, ratio-to-US and USD savings are computed directly against the US store price; otherwise a scanned-region USD baseline is used so filters and sorting continue to work smoothly.
3. **Coexistence with RSS Data**:
   - Games already present in official RSS retain full 109-currency pricing and exact stock/ban country lists (`data_source="rss"`).
   - Newly backfilled games are tagged `data_source="catalog"` and clearly badged in the UI.

### 4. Community Regional Price Contributions & Extra DB Export/Merge (`contrib_db.py`)

Use [`contrib_db.py`](contrib_db.py) to export auto-sanitized, integrity-checked **`.igpack.json.gz` lightweight packs** (recommended for GitHub PRs) or **standalone sanitized SQLite extra DBs (`.db`)**, validate them, preview diffs, and atomically merge them into your local database:

```bash
# Scan your current VPN region and export a sanitized catalog-only pack (PR-ready)
python contrib_db.py export --scan-current-region --catalog-only --out contrib/UA_UAH.igpack.json.gz

# Export a standalone sanitized SQLite extra DB from a local snapshot or DB
python contrib_db.py export --from-region-json data/catalog_regions/TW_TWD.json --catalog-only --format sqlite --out TW_TWD_extra.db

# Validate, inspect diff against local DB, and atomically merge (supports mixed .igpack.* / .db / dirs)
python contrib_db.py validate contrib --allow-empty
python contrib_db.py inspect contrib/UA_UAH.igpack.json.gz --db data/indiegala.db
python contrib_db.py merge contrib TW_TWD_extra.db --db data/indiegala.db --conflict smart
```

See [**`contrib/README.md`**](contrib/README.md) for the full schema, sanitization guarantees, conflict policies, and PR checklist.

### 5. Start the Local Server

**Option A: Double-click `start.bat` (Windows)**
- Automatically changes to the project folder; if `data\indiegala.db` is missing, prompts to run `python fetch_data.py`.
- Starts the server and opens `http://127.0.0.1:8765/` in your default browser.

**Option B: Command Line (Windows / macOS / Linux)**

```bash
python server.py
```

CLI options for `server.py`:

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--host` | `127.0.0.1` | Bind host address |
| `--port` | `8765` | Listen port (`0` selects an ephemeral free port) |
| `--db` | `data/indiegala.db` | SQLite database path |
| `--no-open` | Off | Do not automatically open the browser on startup |

---

## Daily Data Updates

To refresh local prices and exchange rates at any time, run:

```bash
python fetch_data.py
```

Existing Steam metadata is reused incrementally so only newly discovered AppIDs are queried. Refresh your browser tab to view updated data — `server.py` opens short-lived SQLite connections per request and automatically invalidates its `/api/meta` cache whenever the DB/WAL fingerprint changes.

---

## Live Web App & Static Site Build (GitHub Pages)

### Hosted Version & Daily GitHub Actions Pipeline

- **URL**: [**https://superboy234.github.io/indiegala-price-compare/**](https://superboy234.github.io/indiegala-price-compare/)
- **Daily Automation**: `.github/workflows/deploy-pages.yml` runs daily at **UTC 04:00**, caching `data/steam_meta.json` and `data/steam_tags.json` across runs via `actions/cache@v4`. Manual triggers via `workflow_dispatch` also support a `refresh_steam` boolean input to force a full Steam metadata refresh.
- **Rate-Limit Resilience & Community Contribution Gate**: Before building, the workflow runs `python contrib_db.py validate contrib --allow-empty` to reject malformed or unsafe PR packs; `fetch_data.py` then automatically merges validated packs under `contrib/` using the `smart` conflict policy. If cloud runner IPs encounter rate limiting while scanning the full catalog, the workflow automatically falls back to `python fetch_data.py --skip-catalog --use-cache` using the freshly downloaded 109-currency RSS data so daily updates never fail silently.

### Building the Static Bundle Locally

After building `data/indiegala.db`, package the standalone static site with:

```bash
python build_static_site.py --db data/indiegala.db --out dist
```

CLI options: `--db` (default `data/indiegala.db`), `--out` (default `dist`), `--static` (default `static`), and `--site-url` (default `https://superboy234.github.io/indiegala-price-compare/`, used to inject `<link rel="canonical">` and generate `robots.txt` / `sitemap.xml`).

Generated files inside `dist/` (Gzip `compresslevel=9` for native browser `DecompressionStream('gzip')`):

| File | Description |
| :--- | :--- |
| `dist/index.html` | Entry HTML with injected `<link rel="canonical">`, Open Graph, Twitter Card & JSON-LD (`WebApplication`) |
| `dist/robots.txt` | Crawler directives pointing to `sitemap.xml` |
| `dist/sitemap.xml` | Standard Sitemap 0.9 XML with the current UTC build date (`<lastmod>`) |
| `dist/data/manifest.json` | Static mode marker, UTC build timestamp & bundle manifest (uncompressed) |
| `dist/data/catalog.json.gz` | Global metadata, 109 currency configs, genre categories & compact catalog rows (loaded on first paint) |
| `dist/data/prices_major.json.gz` | In-stock price index for 37 major currencies including `RUB` (fast custom multi-region & single-region queries) |
| `dist/data/prices_all.json.gz` | Full 109-currency price and stock flags (lazy-loaded when inspecting all currencies or detail modals) |
| `dist/data/details_extra.json.gz` | Steam descriptions, banned country codes, in-stock country counts, DLC parent IDs & Steam publishers (lazy-loaded) |

---

## REST API Endpoints

All API responses are UTF-8 encoded with `Cache-Control: no-store`. Invalid types, negative values, out-of-range numbers, or non-allowlisted sort keys return `400 Bad Request`.

### `GET /api/meta`
Returns database statistics (`total_games`, `base_games_count`, `dlc_games_count`, multi-currency counts, on-sale count, `steam_enriched_games`, `high_rated_games`, `catalog_only_games`, `catalog_regions`, timestamps, TWD rate), all 109 currency definitions, and top genre `categories` (`[{tag_id, name, count, icon}]`).

### `GET /api/games`
Queries and sorts the regional price comparison list. Each item includes regional pricing metrics, `data_source` (`'rss'` \| `'catalog'`), `is_dlc` (bool), `parent_game_id`, `steam_appid`, `title_zh`, `developer`, `steam_review_count`, `steam_positive_pct`, `steam_review_score`, `steam_review_label`, `tags`, `steamdb_packages_url`, and `steam_store_url`.

Query parameters:

| Parameter | Type / Default | Description |
| :--- | :--- | :--- |
| `mode` | `multi` \| `single` (default `multi`) | `multi` finds lowest price across selected regions; `single` inspects one currency |
| `currency` | string (default `UAH`) | Target currency code for `mode=single` (uppercased automatically) |
| `currencies` | comma-separated string (optional) | Custom currency list for `mode=multi` (e.g. `UAH,TRY,ARS`); empty uses precomputed major regions (excluding `RUB`) |
| `q` | string (optional) | Full-text search across English/Chinese titles, publisher, developer, game ID/SKU, and tags |
| `content_type` | `all` \| `game` \| `dlc` (default `all`) | Filter by content type (`all`, `game` base titles only, or `dlc` only); invalid values return `400` |
| `nsfw_mode` | `all` \| `sfw` \| `nsfw` (default `all`) | Content rating filter (`all`, `sfw` general audience only, or `nsfw` adult only); invalid values return `400` |
| `price_trend` | `all` \| `any_drop` \| `new_low` \| `dropped` \| `at_low` (default `all`) | Historical price trend filter (`any_drop`, `new_low`, `dropped`, `at_low`); invalid values return `400` |
| `min_ratio` / `max_ratio` | float ≥ 0 (optional) | Lower/upper bound for target-to-US price ratio (auto-swaps if `min > max`) |
| `min_usd` / `max_usd` | float ≥ 0 (optional) | Lower/upper bound for US final price in USD (auto-swaps if `min > max`) |
| `on_sale` | `1` / `true` | Show currently discounted titles only (expired discounts already excluded) |
| `steam_only` | `1` / `true` | Show Steam key titles only |
| `home_currency` | 3-letter code (default `TWD`) | User's local currency (e.g. `TWD`, `JPY`, `EUR`, `GBP`, `USD`); adds `home_final`/`home_usd`/`home_available`/`home_banned` per row (`400` on invalid code) |
| `home_country` | 2-letter ISO code (auto-derived) | User's local country code (e.g. `TW`, `JP`, `DE`, `GB`, `US`) used against `not_available_regions` for exact ban detection (`400` on invalid code) |
| `home_only` | `1` / `true` | Show only titles in stock and not region-banned in the selected local region |
| `tw_only` | `1` / `true` | Show titles available in Taiwan (`TW`) only (preserved for backward compatibility) |
| `exclude_locked_sku` | `1` / `true` | Exclude visibly region-locked SKUs (`US_SKU`, `EU_SKU`, `LATAM_SKU`, etc.) |
| `exclude_three_currency` | `1` / `true` | Exclude titles that only list USD/EUR/GBP with no regional pricing |
| `min_positive_pct` / `max_positive_pct` | int 0..100 (optional) | Steam positive review percentage range (auto-swaps if `min > max`) |
| `min_reviews` / `max_reviews` | int ≥ 0 (optional) | Steam review count range (auto-swaps if `min > max`) |
| `high_rated` | `1` / `true` | High-rated filter (≥ 85% positive and ≥ 100 reviews; respects stricter explicit thresholds) |
| `tags` | comma-separated positive ints (optional) | Filter by Steam `tag_id` intersection (e.g. `tags=3799,122`) |
| `ids` | comma-separated game IDs (optional, max 500) | Restrict results to specific game IDs (powers Watch Later main-table filtering & live price refresh); explicit empty `ids=` safely returns 0 rows, > 500 IDs returns `400 Bad Request` |
| `watch_later_empty` | `1` / `true` | Explicit empty Watch Later filter; safely returns 0 rows |
| `sort` | default `ratio` | One of: `ratio`, `target_usd`, `save_usd`, `usd_final`, `usd_discount_pct`, `home_final`, `twd_final`, `title`, `review_pct`, `review_count`, `value_score`, `price_drop_pct` |
| `order` | `asc` \| `desc` (default `asc`) | Sort direction |
| `page` | int ≥ 1 (default `1`) | Page number |
| `page_size` | int 1..500 (default `50`) | Items per page (up to 500 for single-request Watch Later live refresh) |

### `GET /api/games/<game_id>`
Returns full metadata for a single title, including `is_dlc`, `parent_game_id`, `data_source`, `short_desc_zh`, all tags, SteamDB Packages & Steam Store URLs, `not_available_regions`, `region_stock_available`, and the complete multi-currency price matrix sorted by stock availability and USD price. Returns `404` if not found.

### `GET /api/lucky`
Accepts the same filter parameters as `/api/games` and randomly picks one matching game:
- Returns `200 OK` JSON `{"pool_size": N, "picked": {...}, "reel": [...]}` (`reel` contains up to 12 candidates for the UI spinner).
- When no games match, returns `200 OK` JSON `{"pool_size": 0, "picked": null, "reel": []}`.

### `GET /api/export.csv`
Exports all matching games (up to 20,000 rows) under the same filter and sort parameters as `/api/games`, returning UTF-8 BOM encoded `indiegala_prices.csv` ready for Excel.

---

## Testing & Verification

All tests use Python 3.12 standard library `unittest` in [`tests/test_pipeline.py`](tests/test_pipeline.py):

- **Offline unit, frontend compliance & static-site build tests (no `data/indiegala.db` required)**:
  ```bash
  python -m unittest tests.test_pipeline.TestCurrencyMap tests.test_pipeline.TestCatalogSyncUnit tests.test_pipeline.TestSyntheticXmlPipeline tests.test_pipeline.TestFrontendModernWebCompliance tests.test_pipeline.TestStaticSiteBuilderAndSearchPerf.test_build_static_site_synthetic_schema_and_files tests.test_pipeline.TestStaticSiteBuilderAndSearchPerf.test_build_static_site_seo_assets_and_metadata -v
  ```
- **Full test suite (requires a built `data/indiegala.db` via `python fetch_data.py`)**:
  ```bash
  python -m unittest discover -s tests -v
  ```

---

## FAQ

<details>
<summary><strong>Q1. What is the difference between the hosted GitHub Pages app and running <code>server.py</code> locally?</strong></summary>

Both run the exact same UI, filters, Lucky Pick, and CSV export:
- **GitHub Pages version**: Requires no installation, auto-updates daily at UTC 04:00, and runs 100% client-side by decompressing Gzip JSON bundles in your browser.
- **Local server version**: Lets you refresh prices on demand with `python fetch_data.py`, stack multi-region store catalog snapshots via VPN (`--catalog-region`), and integrate with the local REST API.
</details>

<details>
<summary><strong>Q2. How do I verify whether an IndieGala Steam key is region-locked?</strong></summary>

Open any game's detail modal to review the region-lock hint badge (`WORLDWIDE`, `RESTRICTED`, `US_SKU`, `EU_SKU`, `LATAM_SKU`, `JP_SKU`, `RU_SKU`, etc.) and banned country list, then click **SteamDB Packages** (`https://steamdb.info/app/<appid>/subs/`) to inspect key activation and play restrictions on the exact Steam sub packages.
</details>

<details>
<summary><strong>Q3. Why are RUB and certain exotic currencies excluded from default multi-region picks?</strong></summary>

In `currency_map.py`, `RUB` has `default_selected=False` due to payment restrictions, and 10 hyper-distorted or deprecated currencies within the 109-currency catalog (`AFN`, `IQD`, `IRR`, `LBP`, `LYD`, `MMK`, `SDG`, `UZS`, `YER`, `ZMK`) are flagged `is_anomaly_fx=True` so unrealistic conversions never pollute best-deal rankings. You can still opt in manually under the Advanced Filter VPN panel or view them in Single-Region mode.
</details>

<details>
<summary><strong>Q4. Why do some games (e.g. SEGA / ATLUS Persona titles) display a catalog backfill badge?</strong></summary>

IndieGala's official multi-currency RSS feed omits certain publishers (including SEGA / ATLUS, Capcom, Bandai) and many adult catalog titles. `catalog_sync.py` supplements the database from `/games/ajax/all` (`data_source="catalog"`) so those titles still get Steam ratings, genre filters, and SteamDB lookup links.
</details>

<details>
<summary><strong>Q5. Can I fork this repository and host my own auto-updating instance?</strong></summary>

Yes. Fork the repository, go to **Settings → Pages** and select **GitHub Actions** as the source, then enable the `Deploy GitHub Pages` workflow. If deploying to a custom domain or different path, pass `--site-url https://<your-domain>/` to `build_static_site.py` so `canonical`, `robots.txt`, and `sitemap.xml` match your deployment URL.
</details>

---

## Cross-Region Checkout & GalaCredit Notes

1. **Stock, Regional Bans & SteamDB Verification**: While the tool cross-checks `regionStockAvailable` and `notAvailableRegions` to eliminate out-of-stock and banned false lows, always inspect the region-lock hint (`US_SKU`, `EU_SKU`, `LATAM_SKU`, `EMEA_SKU`, `JP_SKU`), banned country codes, and **SteamDB Packages** (`subs`) before purchasing.
2. **RUB & Anomalous Currencies**: `RUB` and anomalous/deprecated currencies (`IRR`, `LBP`, `SDG`, `ZMK`, etc.) are excluded from default multi-region picks to avoid unpayable or distorted listings, while remaining manually selectable.
3. **Three-Currency-Only Listings**: Roughly a third of IndieGala listings only offer USD/EUR/GBP pricing. Enable **Exclude 3-currency-only items** to focus on games with true regional pricing differences.
4. **Checkout & Payment Risk Controls**: IndieGala determines storefront currency and stock from your checkout IP; cross-region purchases may still be restricted by card issuer country, PayPal region checks, 3-D Secure, or anti-proxy controls.
5. **GalaCredit Rules**: GalaCredit balance usage typically follows account base currency and store promo rules; certain flash deals or non-USD checkouts may restrict GalaCredit redemption or require minimum thresholds. Always verify final currency, foreign transaction fees, and key activation regions at checkout.
6. **Exchange Rates & Freshness**: Conversions use indicative mid-market rates from `open.er-api.com` and may differ slightly from bank/card settlement rates. Prices, discounts, Steam reviews, and stock change frequently; verify directly on IndieGala and Steam before purchasing.

---

## License

Released under the [MIT License](LICENSE).
