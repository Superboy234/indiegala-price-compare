"""IndieGala 全站 RSS 與即時匯率抓取、清洗與 SQLite 建庫工具。"""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import html
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from currency_map import CURRENCY_MAP, get_currency_info, is_currency_available
from db import DEFAULT_DB_PATH, get_connection, init_schema

BASE_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = BASE_DIR / "data"
RAW_RSS_DIR: Path = DATA_DIR / "raw_rss"
FX_CACHE_PATH: Path = DATA_DIR / "fx_rates.json"

FX_API_URL: str = "https://open.er-api.com/v6/latest/USD"
RSS_URL_TEMPLATE: str = "https://www.indiegala.com/store_games_rss?page={page}"
CDN_BASE_URL: str = "https://www.indiegalacdn.com/"

USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) IndiegalaPriceCompare/1.0"
)

_SKU_LOCK_PATTERNS: list[tuple[str, re.Pattern[str], re.Pattern[str]]] = [
    (
        "US_SKU",
        re.compile(r"(?:^|[_-])us(?:$|[_-])", re.IGNORECASE),
        re.compile(r"[\(\[\s](?:US|USA)[\)\]]|\((?:US|USA)\)", re.IGNORECASE),
    ),
    (
        "EU_SKU",
        re.compile(r"(?:^|[_-])eu(?:$|[_-])", re.IGNORECASE),
        re.compile(r"[\(\[](?:EU|Europe)[\)\]]", re.IGNORECASE),
    ),
    (
        "LATAM_SKU",
        re.compile(r"(?:^|[_-])latam(?:$|[_-])", re.IGNORECASE),
        re.compile(r"[\(\[]LATAM[\)\]]", re.IGNORECASE),
    ),
    (
        "EMEA_SKU",
        re.compile(r"(?:^|[_-])emea(?:$|[_-])", re.IGNORECASE),
        re.compile(r"[\(\[]EMEA[\)\]]", re.IGNORECASE),
    ),
    (
        "JP_SKU",
        re.compile(r"(?:^|[_-])jp(?:$|[_-])", re.IGNORECASE),
        re.compile(r"[\(\[](?:JP|Japan)[\)\]]", re.IGNORECASE),
    ),
    (
        "RU_SKU",
        re.compile(r"(?:^|[_-])(?:ru|cis)(?:$|[_-])", re.IGNORECASE),
        re.compile(r"[\(\[](?:RU|CIS|RU/CIS)[\)\]]", re.IGNORECASE),
    ),
    (
        "CN_SKU",
        re.compile(r"(?:^|[_-])cn(?:$|[_-])", re.IGNORECASE),
        re.compile(r"[\(\[](?:CN|China)[\)\]]", re.IGNORECASE),
    ),
    (
        "ROW_SKU",
        re.compile(r"(?:^|[_-])row(?:$|[_-])", re.IGNORECASE),
        re.compile(r"[\(\[]ROW[\)\]]", re.IGNORECASE),
    ),
]


def _http_get_bytes(
    url: str,
    *,
    timeout: int = 120,
    retries: int = 3,
    accept_gzip: bool = True,
) -> bytes:
    """帶 gzip 解壓與指數退避重試的 HTTP GET。"""
    headers = {"User-Agent": USER_AGENT}
    if accept_gzip:
        headers["Accept-Encoding"] = "gzip"

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                encoding = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return raw
        except (urllib.error.URLError, TimeoutError, OSError, gzip.BadGzipFile) as exc:
            last_err = exc
            if attempt < retries:
                backoff = 2 ** (attempt + 1)
                print(
                    f"[重試 {attempt + 1}/{retries}] {url} 失敗 ({exc})，{backoff}s 後重試...",
                    file=sys.stderr,
                )
                time.sleep(backoff)
    raise RuntimeError(f"下載失敗 ({url}): {last_err}") from last_err


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def fetch_fx_rates(
    cache_path: Path = FX_CACHE_PATH,
    *,
    use_cache: bool = False,
    rebuild_only: bool = False,
) -> dict[str, Any]:
    """抓取或載入即時匯率 JSON（以 USD 為基準）。"""
    if (use_cache or rebuild_only) and cache_path.exists() and cache_path.stat().st_size > 0:
        return json.loads(cache_path.read_text(encoding="utf-8"))

    if rebuild_only:
        raise FileNotFoundError(
            f"找不到快取匯率檔：{cache_path}，請先執行不帶 --rebuild-only 的抓取。"
        )

    print(f"抓取即時匯率：{FX_API_URL}")
    raw = _http_get_bytes(FX_API_URL, timeout=30, retries=3, accept_gzip=True)
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or "rates" not in data:
        raise ValueError("匯率 API 回傳格式異常：缺少 rates 欄位")
    _atomic_write_bytes(cache_path, raw)
    print(
        f"匯率已更新：{len(data['rates'])} 種幣別，更新時間：{data.get('time_last_update_utc')}"
    )
    return data


def normalize_regions(raw_text: str | None) -> set[str]:
    """將逗號分隔國碼字串正規化為大寫 ISO 集合，過濾空值與 'NONE'。"""
    if not raw_text:
        return set()
    result: set[str] = set()
    for part in raw_text.split(","):
        code = part.strip().upper()
        if code and code != "NONE":
            result.add(code)
    return result


def normalize_image_url(raw_url: str | None) -> str:
    """若 boximg 為相對路徑，補全 IndieGala CDN 網域。"""
    url = (raw_url or "").strip()
    if not url or url.lower() == "none":
        return ""
    if url.startswith(("http://", "https://")):
        return url
    return CDN_BASE_URL + url.lstrip("/")


def detect_region_lock_hint(
    game_id: str,
    title: str,
    banned_regions: set[str],
) -> str:
    """依 game_id、title 與禁售國集合判定區域鎖定提示。"""
    gid = (game_id or "").strip()
    t = (title or "").strip()
    for label, id_pat, title_pat in _SKU_LOCK_PATTERNS:
        if id_pat.search(gid) or title_pat.search(t):
            return label
    if banned_regions:
        return "RESTRICTED"
    return "WORLDWIDE"


def _safe_float(text: str | None) -> float | None:
    if text is None:
        return None
    s = text.strip()
    if not s or s.lower() == "none":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _clean_text(text: str | None) -> str:
    if not text:
        return ""
    s = text.strip()
    if s.lower() == "none":
        return ""
    return s


def parse_item(item_elem: ET.Element) -> dict[str, Any] | None:
    """將單一 RSS <item> 元素解析為標準化字典（含過期折扣與國碼防呆）。"""
    link = _clean_text(item_elem.findtext("link"))
    sku = _clean_text(item_elem.findtext("sku"))
    raw_id = _clean_text(item_elem.findtext("id"))

    if raw_id:
        game_id = raw_id
    elif link:
        game_id = link.rstrip("/").split("/")[-1].strip()
    else:
        game_id = sku

    if not game_id:
        return None

    raw_title = (item_elem.findtext("title") or item_elem.findtext("product") or "").strip()
    title = html.unescape(raw_title)
    publisher = html.unescape((item_elem.findtext("publisher") or "").strip())

    drm = " ".join((item_elem.findtext("drminfo") or "").split())

    platforms: list[str] = []
    platforms_el = item_elem.find("platforms")
    if platforms_el is not None:
        for p_el in platforms_el:
            p_txt = (p_el.text or "").strip()
            if p_txt and p_txt not in platforms:
                platforms.append(p_txt)

    image_url = normalize_image_url(item_elem.findtext("boximg"))
    image_small_url = normalize_image_url(item_elem.findtext("boximg_small"))
    is_dlc = _clean_text(item_elem.findtext("isDLC"))
    state = _clean_text(item_elem.findtext("state"))
    release_date = _clean_text(item_elem.findtext("date"))
    discount_start = _clean_text(item_elem.findtext("discountStart"))
    discount_end = _clean_text(item_elem.findtext("discountEnd"))

    banned_regions = normalize_regions(item_elem.findtext("notAvailableRegions"))
    stock_regions = normalize_regions(item_elem.findtext("regionStockAvailable"))

    # 解析多幣別價格
    prices: dict[str, dict[str, Any]] = {}
    prices_el = item_elem.find("prices")
    if prices_el is not None:
        for p_el in prices_el:
            code = (p_el.attrib.get("currency") or "").strip().upper()
            if not code:
                continue
            base_val = _safe_float(p_el.findtext("base"))
            final_val = _safe_float(p_el.findtext("final"))
            if base_val is None or final_val is None:
                continue
            if base_val < 0 or final_val < 0:
                continue
            symbol = (p_el.attrib.get("symbol") or code).strip()
            try:
                decimals = int(p_el.attrib.get("decimals", "2"))
            except ValueError:
                decimals = 2

            # 嚴格防呆：不信任 <discountPercent>，僅在 final < base 時才計算折扣率
            if base_val > 0 and final_val < base_val:
                disc_pct = round((1.0 - final_val / base_val) * 100.0, 1)
            else:
                disc_pct = 0.0

            prices[code] = {
                "currency": code,
                "symbol": symbol,
                "decimals": decimals,
                "base_price": base_val,
                "final_price": final_val,
                "discount_pct": disc_pct,
            }

    # 美區基準價：優先取 <prices> 中的 USD，退回頂層 <priceUSD> / <discountPriceUSD>
    if "USD" in prices:
        usd_base: float | None = prices["USD"]["base_price"]
        usd_final: float | None = prices["USD"]["final_price"]
    else:
        usd_base = _safe_float(item_elem.findtext("priceUSD"))
        usd_final = _safe_float(item_elem.findtext("discountPriceUSD"))
        if usd_final is None:
            usd_final = usd_base
        if usd_base is not None and usd_final is not None:
            disc_pct = (
                round((1.0 - usd_final / usd_base) * 100.0, 1)
                if usd_base > 0 and usd_final < usd_base
                else 0.0
            )
            prices["USD"] = {
                "currency": "USD",
                "symbol": "$",
                "decimals": 2,
                "base_price": usd_base,
                "final_price": usd_final,
                "discount_pct": disc_pct,
            }

    # 嚴格過期折扣判斷：僅在實際 final < base 時才標記 on_sale=1
    if usd_base is not None and usd_final is not None and usd_base > 0 and usd_final < usd_base:
        on_sale = 1
        usd_discount_pct = round((1.0 - usd_final / usd_base) * 100.0, 1)
    else:
        on_sale = 0
        usd_discount_pct = 0.0
        discount_start = ""
        discount_end = ""

    region_lock_hint = detect_region_lock_hint(game_id, title, banned_regions)

    return {
        "id": game_id,
        "sku": sku,
        "title": title,
        "publisher": publisher,
        "link": link,
        "image_url": image_url,
        "image_small_url": image_small_url,
        "drm": drm,
        "platforms": platforms,
        "is_dlc": is_dlc,
        "state": state,
        "release_date": release_date,
        "on_sale": on_sale,
        "discount_start": discount_start,
        "discount_end": discount_end,
        "usd_base": usd_base,
        "usd_final": usd_final,
        "usd_discount_pct": usd_discount_pct,
        "banned_regions": banned_regions,
        "stock_regions": stock_regions,
        "region_lock_hint": region_lock_hint,
        "prices": prices,
    }


def parse_rss_xml(source: bytes | str | Path) -> dict[str, Any]:
    """解析單頁 IndieGala RSS XML（相容 <channel><browse><item> 與 <channel><item>）。"""
    if isinstance(source, Path):
        root = ET.parse(source).getroot()
    elif isinstance(source, bytes):
        root = ET.fromstring(source)
    else:
        root = ET.fromstring(source.encode("utf-8"))

    channel = root.find("channel")
    if channel is None:
        raise ValueError("RSS XML 缺少 <channel> 節點")

    last_build_date = _clean_text(channel.findtext("lastBuildDate"))
    total_pages = int(_clean_text(channel.findtext("totalPages")) or "1")
    total_games = int(_clean_text(channel.findtext("totalGames")) or "0")
    current_page = int(_clean_text(channel.findtext("currentPage")) or "1")

    browse = channel.find("browse")
    item_elems = (
        browse.findall("item") if browse is not None else channel.findall("item")
    )

    items: list[dict[str, Any]] = []
    for elem in item_elems:
        parsed = parse_item(elem)
        if parsed is not None:
            items.append(parsed)

    return {
        "last_build_date": last_build_date,
        "current_page": current_page,
        "total_pages": total_pages,
        "total_games": total_games,
        "items": items,
    }


def _fetch_single_rss_page(
    page: int,
    raw_dir: Path,
    *,
    use_cache: bool,
) -> Path:
    page_path = raw_dir / f"page_{page:02d}.xml"
    if use_cache and page_path.exists() and page_path.stat().st_size > 0:
        return page_path

    url = RSS_URL_TEMPLATE.format(page=page)
    raw = _http_get_bytes(url, timeout=120, retries=3, accept_gzip=True)
    # 驗證 XML 完整性後才寫入快取，避免 502 HTML 頁覆蓋快取
    ET.fromstring(raw)
    _atomic_write_bytes(page_path, raw)
    return page_path


def fetch_all_rss_pages(
    raw_dir: Path = RAW_RSS_DIR,
    *,
    use_cache: bool = False,
    rebuild_only: bool = False,
    max_pages: int | None = None,
    workers: int = 2,
) -> tuple[list[Path], dict[str, Any]]:
    """抓取或載入全部 RSS 頁面，回傳 (排序後的 xml 路徑列表, 第 1 頁 header 資訊)。"""
    raw_dir.mkdir(parents=True, exist_ok=True)

    if rebuild_only:
        xml_paths = sorted(raw_dir.glob("page_*.xml"))
        if not xml_paths:
            raise FileNotFoundError(
                f"找不到快取 XML 檔案：{raw_dir}，請先執行不帶 --rebuild-only 的抓取。"
            )
        if max_pages is not None:
            xml_paths = xml_paths[:max_pages]
        first_info = parse_rss_xml(xml_paths[0])
        return xml_paths, {
            "last_build_date": first_info["last_build_date"],
            "total_pages": first_info["total_pages"],
            "total_games": first_info["total_games"],
        }

    # 先抓（或讀快取）第 1 頁以取得 totalPages 與 totalGames
    t0 = time.perf_counter()
    p1_path = _fetch_single_rss_page(1, raw_dir, use_cache=use_cache)
    p1_data = parse_rss_xml(p1_path)
    total_pages = p1_data["total_pages"]
    total_games = p1_data["total_games"]
    last_build_date = p1_data["last_build_date"]

    target_pages = min(total_pages, max_pages) if max_pages is not None else total_pages
    print(
        f"第 1/{target_pages} 頁完成（RSS 共 {total_pages} 頁、{total_games} 款遊戲，"
        f"buildDate={last_build_date}，耗時 {time.perf_counter() - t0:.1f}s）"
    )

    page_paths: dict[int, Path] = {1: p1_path}
    remaining = list(range(2, target_pages + 1))

    if remaining:
        clamped_workers = max(1, min(8, int(workers)))

        def _worker(p: int) -> tuple[int, Path, float]:
            ts = time.perf_counter()
            if not use_cache:
                time.sleep(0.2)
            path = _fetch_single_rss_page(p, raw_dir, use_cache=use_cache)
            return p, path, time.perf_counter() - ts

        with concurrent.futures.ThreadPoolExecutor(max_workers=clamped_workers) as pool:
            futures = {pool.submit(_worker, p): p for p in remaining}
            for fut in concurrent.futures.as_completed(futures):
                p, path, elapsed = fut.result()
                page_paths[p] = path
                print(
                    f"第 {p}/{target_pages} 頁完成（{path.stat().st_size / 1024 / 1024:.2f} MB，"
                    f"{elapsed:.1f}s）"
                )

    ordered_paths = [page_paths[p] for p in sorted(page_paths)]
    return ordered_paths, {
        "last_build_date": last_build_date,
        "total_pages": total_pages,
        "total_games": total_games,
    }


def populate_database(
    conn: sqlite3.Connection,
    games_items: list[dict[str, Any]],
    fx_data: dict[str, Any],
    *,
    rss_build_date: str = "",
    fetched_at: str | None = None,
) -> dict[str, Any]:
    """將已解析的遊戲清單與匯率寫入指定的 SQLite 連線（支援 :memory: 與測試）。"""
    init_schema(conn)

    # 清空舊資料確保全量重建乾淨
    conn.execute("DELETE FROM prices;")
    conn.execute("DELETE FROM games_fts;")
    conn.execute("DELETE FROM games;")
    conn.execute("DELETE FROM currencies;")
    conn.execute("DELETE FROM meta;")

    rates: dict[str, Any] = fx_data.get("rates") or {}
    fx_updated_at: str = str(fx_data.get("time_last_update_utc") or "")

    # 依 game_id 去重並蒐集 RSS 中實際觀測到的幣別符號與小數位
    dedup_games: dict[str, dict[str, Any]] = {}
    observed_symbols: dict[str, tuple[str, int]] = {}
    for item in games_items:
        dedup_games[item["id"]] = item
        for code, pinfo in item["prices"].items():
            if code not in observed_symbols:
                observed_symbols[code] = (pinfo["symbol"], pinfo["decimals"])

    all_currency_codes = sorted(set(CURRENCY_MAP.keys()) | set(observed_symbols.keys()))

    currency_meta_lookup: dict[str, dict[str, Any]] = {}
    currency_rows: list[tuple[Any, ...]] = []
    for code in all_currency_codes:
        info = get_currency_info(code)
        obs = observed_symbols.get(code)
        symbol = obs[0] if obs else info["symbol"]
        decimals = obs[1] if obs else info["decimals"]

        raw_rate = rates.get(code)
        usd_rate: float | None
        try:
            usd_rate = float(raw_rate) if raw_rate is not None and float(raw_rate) > 0 else None
        except (TypeError, ValueError):
            usd_rate = None

        currency_meta_lookup[code] = {
            **info,
            "symbol": symbol,
            "decimals": decimals,
            "usd_rate": usd_rate,
        }
        currency_rows.append(
            (
                code,
                info["name_zh"],
                usd_rate,
                symbol,
                decimals,
                json.dumps(info["country_codes"], ensure_ascii=False),
                info["tier"],
                1 if info["default_selected"] else 0,
                1 if info["is_anomaly_fx"] else 0,
            )
        )

    conn.executemany(
        """
        INSERT INTO currencies (
            currency, name_zh, usd_rate, symbol, decimals,
            country_codes, tier, default_selected, is_anomaly_fx
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        currency_rows,
    )

    game_rows: list[tuple[Any, ...]] = []
    price_rows: list[tuple[Any, ...]] = []
    fts_rows: list[tuple[str, str, str, str]] = []

    multi_currency_games = 0
    on_sale_games = 0

    for item in dedup_games.values():
        gid = item["id"]
        usd_final = item["usd_final"]
        stock_regions: set[str] = item["stock_regions"]
        banned_regions: set[str] = item["banned_regions"]
        tw_available = 1 if is_currency_available("TWD", stock_regions, banned_regions) else 0

        twd_base: float | None = None
        twd_final: float | None = None
        twd_usd: float | None = None

        # 預計算 best_major_*（只從 default_selected=True 且 stock_available=1 且 final_usd 非空取最低）
        best_candidate: tuple[float, int, str, dict[str, Any]] | None = None

        item_prices = item["prices"]
        currency_count = len(item_prices)
        if currency_count > 3:
            multi_currency_games += 1
        if item["on_sale"]:
            on_sale_games += 1

        for code, pinfo in item_prices.items():
            cmeta = currency_meta_lookup[code]
            usd_rate = cmeta["usd_rate"]
            base_price = pinfo["base_price"]
            final_price = pinfo["final_price"]
            disc_pct = pinfo["discount_pct"]

            if usd_rate is not None and usd_rate > 0:
                final_usd: float | None = round(final_price / usd_rate, 6)
            else:
                final_usd = None

            if final_usd is not None and usd_final is not None and usd_final > 0:
                ratio_to_usd: float | None = round(final_usd / usd_final, 6)
            else:
                ratio_to_usd = None

            if final_usd is not None and usd_final is not None:
                save_usd: float | None = round(usd_final - final_usd, 4)
            else:
                save_usd = None

            stock_avail = (
                1 if is_currency_available(code, stock_regions, banned_regions) else 0
            )

            if code == "TWD":
                twd_base = base_price
                twd_final = final_price
                twd_usd = final_usd

            price_rows.append(
                (
                    gid,
                    code,
                    base_price,
                    final_price,
                    disc_pct,
                    final_usd,
                    ratio_to_usd,
                    save_usd,
                    stock_avail,
                )
            )

            if cmeta["default_selected"] and stock_avail == 1 and final_usd is not None:
                cand_key = (final_usd, 0 if code == "USD" else 1, code)
                if best_candidate is None or cand_key < best_candidate[:3]:
                    best_candidate = (
                        cand_key[0],
                        cand_key[1],
                        cand_key[2],
                        {
                            "currency": code,
                            "symbol": cmeta["symbol"],
                            "decimals": cmeta["decimals"],
                            "base_price": base_price,
                            "final_price": final_price,
                            "final_usd": final_usd,
                            "ratio_to_usd": ratio_to_usd,
                            "save_usd": save_usd,
                        },
                    )

        best = best_candidate[3] if best_candidate is not None else None

        game_rows.append(
            (
                gid,
                item["sku"],
                item["title"],
                item["publisher"],
                item["link"],
                item["image_url"],
                item["image_small_url"],
                item["drm"],
                json.dumps(item["platforms"], ensure_ascii=False),
                item["is_dlc"],
                item["state"],
                item["release_date"],
                item["on_sale"],
                item["discount_start"],
                item["discount_end"],
                item["usd_base"],
                usd_final,
                item["usd_discount_pct"],
                twd_base,
                twd_final,
                twd_usd,
                tw_available,
                currency_count,
                item["region_lock_hint"],
                json.dumps(sorted(banned_regions), ensure_ascii=False),
                json.dumps(sorted(stock_regions), ensure_ascii=False),
                best["currency"] if best else None,
                best["symbol"] if best else None,
                best["decimals"] if best else None,
                best["base_price"] if best else None,
                best["final_price"] if best else None,
                best["final_usd"] if best else None,
                best["ratio_to_usd"] if best else None,
                best["save_usd"] if best else None,
            )
        )

        fts_rows.append((gid, item["title"], item["publisher"], item["sku"]))

    conn.executemany(
        """
        INSERT INTO games (
            id, sku, title, publisher, link, image_url, image_small_url,
            drm, platforms, is_dlc, state, release_date,
            on_sale, discount_start, discount_end,
            usd_base, usd_final, usd_discount_pct,
            twd_base, twd_final, twd_usd, tw_available,
            currency_count, region_lock_hint,
            not_available_regions, region_stock_available,
            best_major_currency, best_major_symbol, best_major_decimals,
            best_major_base, best_major_local, best_major_usd,
            best_major_ratio, best_major_save_usd
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?,
            ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?
        )
        """,
        game_rows,
    )

    conn.executemany(
        """
        INSERT INTO prices (
            game_id, currency, base_price, final_price, discount_pct,
            final_usd, ratio_to_usd, save_usd, stock_available
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        price_rows,
    )

    conn.executemany(
        "INSERT INTO games_fts (id, title, publisher, sku) VALUES (?, ?, ?, ?)",
        fts_rows,
    )

    now_iso = fetched_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    twd_rate = currency_meta_lookup.get("TWD", {}).get("usd_rate")

    meta_pairs = [
        ("fetched_at", now_iso),
        ("rss_build_date", rss_build_date),
        ("fx_updated_at", fx_updated_at),
        ("total_games", str(len(game_rows))),
        ("multi_currency_games", str(multi_currency_games)),
        ("on_sale_games", str(on_sale_games)),
        ("total_prices", str(len(price_rows))),
        ("twd_rate", "" if twd_rate is None else str(twd_rate)),
    ]
    conn.executemany("INSERT INTO meta (key, value) VALUES (?, ?)", meta_pairs)
    conn.execute("ANALYZE;")
    conn.commit()

    return {
        "fetched_at": now_iso,
        "rss_build_date": rss_build_date,
        "fx_updated_at": fx_updated_at,
        "total_games": len(game_rows),
        "multi_currency_games": multi_currency_games,
        "on_sale_games": on_sale_games,
        "total_prices": len(price_rows),
        "total_currencies": len(currency_rows),
        "twd_rate": twd_rate,
    }


def build_database(
    xml_paths: list[Path],
    fx_data: dict[str, Any],
    *,
    db_path: Path = DEFAULT_DB_PATH,
    rss_build_date: str = "",
) -> dict[str, Any]:
    """解析全部 XML 頁面並以原子替換方式建立 SQLite 資料庫。"""
    t0 = time.perf_counter()
    all_items: list[dict[str, Any]] = []
    detected_build_date = rss_build_date

    for xp in xml_paths:
        parsed = parse_rss_xml(xp)
        if not detected_build_date and parsed["last_build_date"]:
            detected_build_date = parsed["last_build_date"]
        all_items.extend(parsed["items"])

    print(
        f"XML 解析完成：{len(xml_paths)} 頁共 {len(all_items)} 筆項目"
        f"（耗時 {time.perf_counter() - t0:.1f}s）"
    )

    t1 = time.perf_counter()
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_db_path = db_path.with_name(db_path.name + ".tmp")

    for p in (tmp_db_path, Path(f"{tmp_db_path}-wal"), Path(f"{tmp_db_path}-shm")):
        if p.exists():
            p.unlink()

    conn = get_connection(tmp_db_path)
    try:
        stats = populate_database(
            conn,
            all_items,
            fx_data,
            rss_build_date=detected_build_date,
        )
        # 在替換檔案前將 WAL 刷回主檔並關閉連線，確保單檔乾淨替換
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        conn.execute("PRAGMA journal_mode = DELETE;")
    finally:
        conn.close()

    for suffix in ("-wal", "-shm"):
        side = Path(f"{tmp_db_path}{suffix}")
        if side.exists():
            side.unlink()

    try:
        for suffix in ("-wal", "-shm"):
            old_side = Path(f"{db_path}{suffix}")
            if old_side.exists():
                old_side.unlink()
        os.replace(tmp_db_path, db_path)
    except PermissionError:
        # 若既有資料庫正被其他程序讀取無法置換檔案，改於原庫 transaction 內重建
        print("目標資料庫正被占用，改採連線內交易更新...", file=sys.stderr)
        if tmp_db_path.exists():
            tmp_db_path.unlink()
        live_conn = get_connection(db_path)
        try:
            stats = populate_database(
                live_conn,
                all_items,
                fx_data,
                rss_build_date=detected_build_date,
            )
        finally:
            live_conn.close()
    else:
        # 替換完成後開啟一次以重新設回 WAL 模式供多執行緒高併發讀取
        final_conn = get_connection(db_path)
        final_conn.close()

    print(
        f"SQLite 建庫完成：{db_path}（{stats['total_games']} 款遊戲、"
        f"{stats['multi_currency_games']} 款多幣別、{stats['on_sale_games']} 款特價中、"
        f"{stats['total_prices']} 筆價格、{stats['total_currencies']} 種幣別，"
        f"寫入耗時 {time.perf_counter() - t1:.1f}s）"
    )
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="抓取 IndieGala 全站 RSS 與即時匯率並建立 SQLite 比價資料庫"
    )
    parser.add_argument(
        "--use-cache",
        action="store_true",
        help="沿用既有的 data/fx_rates.json 與 data/raw_rss/page_XX.xml（缺漏頁自動補抓）",
    )
    parser.add_argument(
        "--rebuild-only",
        action="store_true",
        help="不發任何網路請求，僅依現有快取檔重建 data/indiegala.db",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=None,
        help="僅抓取／處理前 N 頁（除錯用）",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=2,
        help="下載 RSS 的併發執行緒數（預設 2）",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"輸出 SQLite 路徑（預設：{DEFAULT_DB_PATH}）",
    )
    args = parser.parse_args(argv)

    t_start = time.perf_counter()
    fx_data = fetch_fx_rates(
        FX_CACHE_PATH,
        use_cache=args.use_cache,
        rebuild_only=args.rebuild_only,
    )
    xml_paths, header = fetch_all_rss_pages(
        RAW_RSS_DIR,
        use_cache=args.use_cache,
        rebuild_only=args.rebuild_only,
        max_pages=args.pages,
        workers=args.workers,
    )
    stats = build_database(
        xml_paths,
        fx_data,
        db_path=args.db,
        rss_build_date=header["last_build_date"],
    )
    print(f"全部完成，總耗時 {time.perf_counter() - t_start:.1f}s。")
    if args.pages is None and header["total_games"]:
        print(
            f"RSS 宣告 totalGames={header['total_games']}，實際入庫 total_games={stats['total_games']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
