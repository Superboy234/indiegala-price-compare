#!/usr/bin/env python3
"""IndieGala 全站商店目錄（/games/ajax/all）區域價格掃描與快照快取工具。

僅使用 Python 3.12 標準庫。用於補齊官方多幣別 RSS 未收錄的商品（如 SEGA / ATLUS
Persona 全系列、Capcom、Bandai 與多數成人章節商品），並支援切換 VPN 多次掃描
將不同國家/幣別價格疊加保存於 data/catalog_regions/<COUNTRY>_<CURRENCY>.json。
"""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import html
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = BASE_DIR / "data"
CATALOG_REGIONS_DIR: Path = DATA_DIR / "catalog_regions"

SITE_BASE_URL: str = "https://www.indiegala.com"
CDN_BASE_URL: str = "https://www.indiegalacdn.com/"
STORE_ALL_URL: str = f"{SITE_BASE_URL}/games/all"
STORE_AJAX_URL_TEMPLATE: str = (
    f"{SITE_BASE_URL}/games/ajax/all/alphabetically/{{page}}"
)

USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_COUNTRY_RE = re.compile(
    r"(?:menuStoreCountry|StoreCountry)\s*=\s*['\"]([a-zA-Z]{2})['\"]"
)
_CURRENCY_RE = re.compile(
    r"(?:menuStoreCurrency|StoreCurrency)\s*=\s*['\"]([a-zA-Z]{3})['\"]"
)
_SYMBOL_RE = re.compile(r"CurrencySymbol\s*=\s*['\"]([^'\"]{1,12})['\"]")

_TOTAL_ITEMS_RE = re.compile(
    r'<div[^>]+class="[^"]*page-link-cont[^"]*"[^>]*>\s*([\d,]+)\s+items\s*</div>',
    re.IGNORECASE,
)
_PAGE_LINK_RE = re.compile(r"/games/ajax/all/alphabetically/(\d+)")
_CARD_SPLIT_RE = re.compile(
    r'(?=<div[^>]+class="[^"]*(?<=["\s])main-list-results-item(?=["\s])[^"]*")'
)

_ATTR_PROD_ID_RE = re.compile(r'data-prod-id="([^"]+)"')
_ATTR_SLUG_RE = re.compile(r'data-prod-slugged="([^"]*)"')
_ATTR_TITLE_RE = re.compile(r'data-prod-title="([^"]*)"')
_ATTR_PIC_RE = re.compile(r'data-prod-picture="([^"]*)"')
_ATTR_IMG_SRC_RE = re.compile(r'data-img-src="([^"]*)"')
_HREF_GAME_RE = re.compile(r'href="(/store/game/[^"]+)"')
_H3_TITLE_RE = re.compile(r"<h3[^>]*>\s*<a[^>]*>(.*?)</a>\s*</h3>", re.DOTALL)

_PRICE_OLD_RE = re.compile(
    r'class="[^"]*(?<=["\s])main-list-results-item-price-old(?=["\s])[^"]*"[^>]*>(.*?)</div>',
    re.DOTALL,
)
_PRICE_NEW_RE = re.compile(
    r'class="[^"]*(?<=["\s])main-list-results-item-price-new(?=["\s])[^"]*"[^>]*>(.*?)</div>',
    re.DOTALL,
)
_PRICE_SINGLE_RE = re.compile(
    r'class="[^"]*(?<=["\s])main-list-results-item-price(?=["\s])[^"]*"[^>]*>(.*?)</div>',
    re.DOTALL,
)
_PLATFORMS_BLOCK_RE = re.compile(
    r'class="[^"]*(?<=["\s])main-list-results-item-data-platforms(?=["\s])[^"]*"[^>]*>(.*?)</div>',
    re.DOTALL,
)
_TAG_STRIP_RE = re.compile(r"<[^>]+>")
_NUM_RUN_RE = re.compile(r"\d[\d.,\s\u00a0]*\d|\d")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tmp_path.write_bytes(raw)
    os.replace(tmp_path, path)


def _http_get_text(
    url: str,
    *,
    xhr: bool = False,
    timeout: int = 30,
    retries: int = 3,
) -> str:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept-Encoding": "gzip",
        "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
    }
    if xhr:
        headers["X-Requested-With"] = "XMLHttpRequest"
        headers["Referer"] = STORE_ALL_URL

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                encoding = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            last_err = exc
            if attempt < retries:
                if exc.code == 429:
                    backoff = 3.0 * (2**attempt)
                else:
                    backoff = 1.5 * (2**attempt)
                time.sleep(backoff)
        except (urllib.error.URLError, TimeoutError, OSError, gzip.BadGzipFile) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * (2**attempt))

    raise RuntimeError(f"請求失敗 ({url}): {last_err}") from last_err


def _normalize_image_url(raw_url: str | None) -> str:
    url = html.unescape((raw_url or "").strip())
    if not url or url.lower() == "none":
        return ""
    if url.startswith(("http://", "https://")):
        return url
    return CDN_BASE_URL + url.lstrip("/")


def parse_price_number(raw: str | None) -> float | None:
    """從含幣別符號與千分位的價格字串擷取精確浮點數（支援歐美／亞太／拉美格式）。"""
    if not raw:
        return None
    cleaned = html.unescape(_TAG_STRIP_RE.sub("", raw)).strip()
    if not cleaned:
        return None
    if "free" in cleaned.lower():
        return 0.0

    m = _NUM_RUN_RE.search(cleaned)
    if not m:
        return None
    token = re.sub(r"[\s\u00a0]+", "", m.group(0))
    if not token:
        return None

    has_dot = "." in token
    has_comma = "," in token

    if has_dot and has_comma:
        if token.rfind(".") > token.rfind(","):
            # 例如 1,234.56 -> 逗號為千分位
            token = token.replace(",", "")
        else:
            # 例如 1.234,56 -> 點為千分位、逗號為小數點
            token = token.replace(".", "").replace(",", ".")
    elif has_comma:
        parts = token.split(",")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            # 例如 1,646 或 1,234,567 -> 千分位
            token = token.replace(",", "")
        else:
            # 例如 19,99 -> 歐洲小數點
            token = token.replace(",", ".")
    elif token.count(".") > 1:
        # 多個點號（例如 1.234.567）視為千分位
        token = token.replace(".", "")

    try:
        val = float(token)
        return val if val >= 0 else None
    except ValueError:
        return None


def detect_store_region(*, timeout: int = 30, retries: int = 3) -> dict[str, str]:
    """透過 GET /games/all 偵測目前出口 IP 對應的 IndieGala 國家代碼、幣別與符號。"""
    page_html = _http_get_text(STORE_ALL_URL, xhr=False, timeout=timeout, retries=retries)
    m_country = _COUNTRY_RE.search(page_html)
    m_currency = _CURRENCY_RE.search(page_html)
    m_symbol = _SYMBOL_RE.search(page_html)

    country = m_country.group(1).upper() if m_country else "US"
    currency = m_currency.group(1).upper() if m_currency else "USD"
    symbol = html.unescape(m_symbol.group(1)).strip() if m_symbol else currency
    return {
        "country": country,
        "currency": currency,
        "symbol": symbol,
    }


def _parse_card_html(card: str) -> dict[str, Any] | None:
    m_id = _ATTR_PROD_ID_RE.search(card)
    m_href = _HREF_GAME_RE.search(card)
    href = html.unescape(m_href.group(1)).strip() if m_href else ""

    if m_id:
        game_id = html.unescape(m_id.group(1)).strip()
    elif href:
        game_id = href.rstrip("/").split("/")[-1].strip()
    else:
        return None

    if not game_id:
        return None

    m_slug = _ATTR_SLUG_RE.search(card)
    if m_slug and m_slug.group(1).strip():
        slug = html.unescape(m_slug.group(1)).strip()
    elif href:
        segs = href.strip("/").split("/")
        slug = segs[-2] if len(segs) >= 2 else ""
    else:
        slug = ""

    m_title = _ATTR_TITLE_RE.search(card)
    if m_title and m_title.group(1).strip():
        title = html.unescape(m_title.group(1)).strip()
    else:
        m_h3 = _H3_TITLE_RE.search(card)
        title = (
            html.unescape(_TAG_STRIP_RE.sub("", m_h3.group(1))).strip()
            if m_h3
            else game_id
        )

    if href:
        link = href if href.startswith(("http://", "https://")) else f"{SITE_BASE_URL}{href}"
    elif slug:
        link = f"{SITE_BASE_URL}/store/game/{slug}/{game_id}"
    else:
        link = f"{SITE_BASE_URL}/store/game/{game_id}"

    m_img = _ATTR_IMG_SRC_RE.search(card) or _ATTR_PIC_RE.search(card)
    image_url = _normalize_image_url(m_img.group(1) if m_img else "")

    m_plat = _PLATFORMS_BLOCK_RE.search(card)
    plat_block = m_plat.group(1) if m_plat else card
    drm = "Steam key" if "fa-steam" in plat_block else "Other"
    platforms: list[str] = []
    if "fa-windows" in plat_block:
        platforms.append("Windows")
    if "fa-apple" in plat_block:
        platforms.append("Mac")
    if "fa-linux" in plat_block:
        platforms.append("Linux")

    is_adult = "main-list-results-item-adult-badge" in card

    m_old = _PRICE_OLD_RE.search(card)
    m_new = _PRICE_NEW_RE.search(card)
    base_price: float | None = None
    final_price: float | None = None
    if m_old and m_new:
        base_price = parse_price_number(m_old.group(1))
        final_price = parse_price_number(m_new.group(1))
        if base_price is None:
            base_price = final_price
        if final_price is None:
            final_price = base_price
    else:
        m_single = _PRICE_SINGLE_RE.search(card)
        if m_single:
            val = parse_price_number(m_single.group(1))
            base_price = val
            final_price = val

    if base_price is None or final_price is None:
        return None

    if base_price > 0 and final_price < base_price:
        on_sale = True
        discount_pct = round((1.0 - final_price / base_price) * 100.0, 1)
    else:
        on_sale = False
        discount_pct = 0.0
        base_price = max(base_price, final_price)

    return {
        "id": game_id,
        "slug": slug,
        "title": title,
        "link": link,
        "image_url": image_url,
        "drm": drm,
        "platforms": platforms,
        "is_adult": is_adult,
        "base_price": base_price,
        "final_price": final_price,
        "discount_pct": discount_pct,
        "on_sale": on_sale,
    }


def parse_catalog_page_html(html_str: str) -> tuple[list[dict[str, Any]], int, int]:
    """解析單頁 AJAX 目錄 HTML，回傳 (商品清單, 總頁數, 宣告總筆數)。"""
    m_total = _TOTAL_ITEMS_RE.search(html_str)
    total_items = int(m_total.group(1).replace(",", "")) if m_total else 0

    page_nums = [int(p) for p in _PAGE_LINK_RE.findall(html_str)]
    total_pages = max(page_nums) if page_nums else (
        max(1, math.ceil(total_items / 36)) if total_items > 0 else 1
    )

    parts = _CARD_SPLIT_RE.split(html_str)
    items: list[dict[str, Any]] = []
    for chunk in parts:
        if not chunk.startswith("<div") or "main-list-results-item" not in chunk[:120]:
            continue
        parsed = _parse_card_html(chunk)
        if parsed is not None:
            items.append(parsed)

    return items, total_pages, total_items


def fetch_catalog_page(
    page: int,
    *,
    timeout: int = 30,
    retries: int = 3,
) -> tuple[list[dict[str, Any]], int, int, str]:
    """抓取並解析單頁 /games/ajax/all/alphabetically/{page}。"""
    url = STORE_AJAX_URL_TEMPLATE.format(page=page)
    body = _http_get_text(url, xhr=True, timeout=timeout, retries=retries)

    current_country = ""
    html_str = body
    stripped = body.lstrip()
    if stripped.startswith("{"):
        data = json.loads(stripped)
        if not isinstance(data, dict):
            raise ValueError(f"第 {page} 頁回應非預期 JSON 物件")
        html_str = str(data.get("html") or "")
        current_country = str(data.get("current_country") or "").upper()

    items, total_pages, total_items = parse_catalog_page_html(html_str)
    return items, total_pages, total_items, current_country


def sync_catalog_region(
    *,
    out_dir: Path = CATALOG_REGIONS_DIR,
    workers: int = 6,
    max_pages: int | None = None,
) -> Path:
    """掃描目前出口 IP 所在地區之 IndieGala 全站商品目錄並寫入地區快照 JSON。"""
    t0 = time.perf_counter()
    region = detect_store_region()
    country = region["country"]
    currency = region["currency"]
    symbol = region["symbol"]

    items_p1, total_pages, total_items, ajax_country = fetch_catalog_page(1)
    if ajax_country and ajax_country != country:
        country = ajax_country

    target_pages = min(total_pages, int(max_pages)) if max_pages is not None else total_pages
    print(
        f"開始掃描 IndieGala 全站商店目錄：地區 {country}/{currency} ({symbol})，"
        f"共 {target_pages} 頁（站台宣告 {total_items} 款，{workers} 執行緒）...",
        flush=True,
    )

    page_results: dict[int, list[dict[str, Any]]] = {1: items_p1}
    failed_pages: list[int] = []

    remaining = list(range(2, target_pages + 1))
    clamped_workers = max(1, min(12, int(workers)))

    if remaining:

        def _worker(p: int) -> tuple[int, list[dict[str, Any]]]:
            time.sleep(0.05)
            p_items, _, _, _ = fetch_catalog_page(p, timeout=30, retries=3)
            return p, p_items

        done_count = 1
        with concurrent.futures.ThreadPoolExecutor(max_workers=clamped_workers) as pool:
            fmap = {pool.submit(_worker, p): p for p in remaining}
            for fut in concurrent.futures.as_completed(fmap):
                p = fmap[fut]
                try:
                    _, p_items = fut.result()
                    page_results[p] = p_items
                except Exception as exc:  # noqa: BLE001
                    failed_pages.append(p)
                    print(f"[警告] 目錄第 {p}/{target_pages} 頁失敗：{exc}", file=sys.stderr)
                done_count += 1
                if done_count % 50 == 0 or done_count == target_pages:
                    elapsed = time.perf_counter() - t0
                    cur_items = sum(len(v) for v in page_results.values())
                    print(
                        f"目錄掃描進度：{done_count}/{target_pages} 頁"
                        f"（已收錄 {cur_items} 筆，失敗 {len(failed_pages)} 頁，耗時 {elapsed:.1f}s）",
                        flush=True,
                    )

    # 若有零星頁失敗，結束前單執行緒補抓一次
    if failed_pages:
        still_failed: list[int] = []
        for p in sorted(failed_pages):
            try:
                time.sleep(0.5)
                p_items, _, _, _ = fetch_catalog_page(p, timeout=45, retries=3)
                page_results[p] = p_items
            except Exception as exc:  # noqa: BLE001
                still_failed.append(p)
                print(f"[警告] 補抓第 {p} 頁仍失敗：{exc}", file=sys.stderr)
        failed_pages = still_failed

    dedup_items: dict[str, dict[str, Any]] = {}
    for p in sorted(page_results):
        for item in page_results[p]:
            dedup_items[item["id"]] = item

    ordered_items = list(dedup_items.values())
    out_path = Path(out_dir) / f"{country}_{currency}.json"
    payload = {
        "country": country,
        "currency": currency,
        "symbol": symbol,
        "fetched_at": _now_iso(),
        "total_pages": target_pages,
        "total_items_declared": total_items,
        "item_count": len(ordered_items),
        "failed_pages": failed_pages,
        "items": ordered_items,
    }
    _atomic_write_json(out_path, payload)
    print(
        f"商店目錄快照完成：{out_path}（{country}/{currency}，{len(ordered_items)} 款去重商品，"
        f"失敗頁數 {len(failed_pages)}，耗時 {time.perf_counter() - t0:.1f}s）",
        flush=True,
    )
    return out_path


def load_catalog_snapshots(
    regions_dir: Path = CATALOG_REGIONS_DIR,
) -> list[dict[str, Any]]:
    """載入 data/catalog_regions/ 底下所有已保存的地區商店目錄快照。"""
    rdir = Path(regions_dir)
    if not rdir.is_dir():
        return []
    snapshots: list[dict[str, Any]] = []
    for path in sorted(rdir.glob("*.json")):
        if path.name.endswith(".tmp"):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            snapshots.append(data)
    return snapshots


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="掃描目前出口 IP 地區之 IndieGala 全站商店目錄並保存區域快照"
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=CATALOG_REGIONS_DIR,
        help=f"地區快照輸出目錄（預設：{CATALOG_REGIONS_DIR}）",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="併發下載頁數的執行緒數（預設 6）",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=None,
        help="僅掃描前 N 頁（除錯用）",
    )
    args = parser.parse_args(argv)

    sync_catalog_region(
        out_dir=args.out_dir,
        workers=args.workers,
        max_pages=args.pages,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
