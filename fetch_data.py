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

from catalog_sync import (
    CATALOG_REGIONS_DIR,
    load_catalog_snapshots,
    sync_catalog_region,
)
from contrib_db import (
    DEFAULT_CONTRIB_DIR,
    discover_contrib_files,
    merge_contributions,
)
from currency_map import CURRENCY_MAP, get_currency_info, is_currency_available
from db import DEFAULT_DB_PATH, compute_is_nsfw, get_connection, init_schema
from price_history import (
    DEFAULT_HISTORY_PATH,
    load_history,
    save_history,
    seed_history_from_url,
    update_history,
)
from steam_enrich import (
    STEAM_META_CACHE_PATH,
    STEAM_TAGS_CACHE_PATH,
    enrich_steam_metadata,
    extract_candidate_appid,
    extract_candidate_appids_from_items,
    load_steam_tags,
)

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


_WORD_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_STOP_WORDS = frozenset(
    {
        "the",
        "of",
        "and",
        "in",
        "to",
        "for",
        "with",
        "edition",
        "deluxe",
        "gold",
        "ultimate",
        "complete",
        "bundle",
        "pack",
        "collection",
        "digital",
        "game",
        "games",
        "dlc",
        "steam",
    }
)
_NON_GAME_STEAM_SUFFIX_RE = re.compile(
    r"(?:\btrailer(?:\s+\d+)?|\bteaser(?:\s+\d+)?|\bwebisode(?:\s+\d+)?|\bdemo|\bsoundtrack)\s*$",
    re.IGNORECASE,
)


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff" or "\uac00" <= ch <= "\ud7af" for ch in text)


def _content_words(text: str) -> set[str]:
    return {w for w in _WORD_TOKEN_RE.findall((text or "").lower()) if w not in _STOP_WORDS}


def _is_plausible_steam_match(
    ig_title: str,
    ig_publisher: str,
    steam_rec: dict[str, Any],
) -> bool:
    """防呆過濾 IndieGala BundleID/SubID 意外撞上無關 Steam AppID 或預告片/佔位項。"""
    if not steam_rec.get("valid", True):
        return False
    st_name = str(steam_rec.get("name_zh") or "").strip()
    if not st_name or st_name.lower() in {"none", "null"}:
        return False

    # 若 Steam 項目是 Trailer / Teaser / Webisode / Demo / Soundtrack，但 IG 標題未提及則為撞號
    m_suffix = _NON_GAME_STEAM_SUFFIX_RE.search(st_name)
    if m_suffix:
        kind = m_suffix.group(0).strip().split()[0].lower()
        low_ig = (ig_title or "").lower()
        if kind == "soundtrack":
            if "soundtrack" not in low_ig and "ost" not in low_ig:
                return False
        elif kind not in low_ig:
            return False

    # 若雙方皆為純拉丁標題（無 CJK），標題有效詞與發行商詞皆完全零交集時視為 SubID/BundleID 撞號
    if not _has_cjk(ig_title) and not _has_cjk(st_name):
        w_ig = _content_words(ig_title)
        w_st = _content_words(st_name)
        if w_ig and w_st and not (w_ig & w_st):
            st_pubs = " ".join(str(p) for p in (steam_rec.get("publishers") or []))
            p_ig = _content_words(ig_publisher) if not (ig_publisher or "").isdigit() else set()
            p_st = _content_words(st_pubs)
            if not (p_ig & p_st):
                return False
    return True


def merge_catalog_items(
    rss_items: list[dict[str, Any]],
    catalog_snapshots: list[dict[str, Any]],
    fx_data: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    """將多個地區的 /games/ajax/all 商店目錄快照合併到 RSS 商品清單中。

    - 已存在於 RSS 的商品：完全保留 RSS 的 109 幣別、精確禁售清單與折扣規則（data_source='rss'）。
    - 僅存在於商店目錄的商品（如 Persona / SEGA 等非 RSS 商品）：建立 data_source='catalog'
      商品紀錄並疊加全部已掃描地區快照之可售價格。
    """
    rates: dict[str, Any] = fx_data.get("rates") or {}
    merged: list[dict[str, Any]] = []
    rss_ids: set[str] = set()
    for item in rss_items:
        copied = dict(item)
        copied.setdefault("data_source", "rss")
        merged.append(copied)
        rss_ids.add(copied["id"])

    catalog_regions: list[str] = []
    seen_regions: set[str] = set()
    catalog_only: dict[str, dict[str, Any]] = {}

    for snap in catalog_snapshots:
        country = str(snap.get("country") or "").strip().upper()
        currency = str(snap.get("currency") or "").strip().upper()
        snap_symbol = str(snap.get("symbol") or "").strip()
        if not currency:
            continue

        region_label = f"{country}/{currency}" if country else currency
        if region_label not in seen_regions:
            seen_regions.add(region_label)
            catalog_regions.append(region_label)

        cinfo = get_currency_info(currency)
        symbol = snap_symbol or cinfo["symbol"]
        decimals = int(cinfo["decimals"])

        for raw in snap.get("items") or []:
            if not isinstance(raw, dict):
                continue
            gid = str(raw.get("id") or "").strip()
            if not gid or gid in rss_ids:
                continue

            base_val = raw.get("base_price")
            final_val = raw.get("final_price")
            try:
                base_f = float(base_val)
                final_f = float(final_val)
            except (TypeError, ValueError):
                continue
            if base_f < 0 or final_f < 0:
                continue

            if base_f > 0 and final_f < base_f:
                disc_pct = round((1.0 - final_f / base_f) * 100.0, 1)
            else:
                disc_pct = 0.0
                base_f = max(base_f, final_f)

            entry = catalog_only.get(gid)
            if entry is None:
                title = html.unescape(str(raw.get("title") or gid)).strip()
                slug = str(raw.get("slug") or "").strip()
                link = str(raw.get("link") or "").strip()
                image_url = normalize_image_url(raw.get("image_url"))
                drm = str(raw.get("drm") or "Other").strip() or "Other"
                platforms = [
                    str(p).strip()
                    for p in (raw.get("platforms") or [])
                    if str(p).strip()
                ]
                entry = {
                    "id": gid,
                    "sku": slug,
                    "title": title,
                    "publisher": "",
                    "link": link,
                    "image_url": image_url,
                    "image_small_url": image_url,
                    "drm": drm,
                    "platforms": platforms,
                    "is_dlc": "",
                    "state": "",
                    "release_date": "",
                    "on_sale": 0,
                    "discount_start": "",
                    "discount_end": "",
                    "usd_base": None,
                    "usd_final": None,
                    "usd_discount_pct": 0.0,
                    "banned_regions": set(),
                    "stock_regions": set(),
                    "region_lock_hint": detect_region_lock_hint(gid, title, set()),
                    "prices": {},
                    "data_source": "catalog",
                }
                catalog_only[gid] = entry
            else:
                if entry["drm"] != "Steam key" and raw.get("drm") == "Steam key":
                    entry["drm"] = "Steam key"
                for p in raw.get("platforms") or []:
                    p_str = str(p).strip()
                    if p_str and p_str not in entry["platforms"]:
                        entry["platforms"].append(p_str)
                if not entry["image_url"] and raw.get("image_url"):
                    img = normalize_image_url(raw.get("image_url"))
                    entry["image_url"] = img
                    entry["image_small_url"] = img

            if country:
                entry["stock_regions"].add(country)
            for cc in cinfo["country_codes"][:1]:
                if not country:
                    entry["stock_regions"].add(cc)

            entry["prices"][currency] = {
                "currency": currency,
                "symbol": symbol,
                "decimals": decimals,
                "base_price": base_f,
                "final_price": final_f,
                "discount_pct": disc_pct,
                "force_stock_available": True,
            }

    # 為 catalog 商品計算美區基準價（有 USD 快照直接取 USD，否則以首個已掃區折算 USD 參考價）
    for entry in catalog_only.values():
        pdict = entry["prices"]
        if "USD" in pdict:
            up = pdict["USD"]
            entry["usd_base"] = up["base_price"]
            entry["usd_final"] = up["final_price"]
            if up["base_price"] > 0 and up["final_price"] < up["base_price"]:
                entry["on_sale"] = 1
                entry["usd_discount_pct"] = up["discount_pct"]
        else:
            for code, pinfo in pdict.items():
                raw_rate = rates.get(code)
                try:
                    rate = float(raw_rate) if raw_rate is not None else 0.0
                except (TypeError, ValueError):
                    rate = 0.0
                if rate > 0:
                    ref_base = round(pinfo["base_price"] / rate, 2)
                    ref_final = round(pinfo["final_price"] / rate, 2)
                    entry["usd_base"] = ref_base
                    entry["usd_final"] = ref_final
                    if pinfo["base_price"] > 0 and pinfo["final_price"] < pinfo["base_price"]:
                        entry["on_sale"] = 1
                        entry["usd_discount_pct"] = pinfo["discount_pct"]
                    break
        merged.append(entry)

    return merged, catalog_regions


def populate_database(
    conn: sqlite3.Connection,
    games_items: list[dict[str, Any]],
    fx_data: dict[str, Any],
    *,
    rss_build_date: str = "",
    fetched_at: str | None = None,
    steam_meta: dict[str, dict[str, Any]] | None = None,
    steam_tags: dict[str, str] | None = None,
    steam_updated_at: str = "",
    catalog_regions: list[str] | None = None,
    history_data: dict[str, Any] | None = None,
    snapshot_date: str | None = None,
    out_history_holder: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """將已解析的遊戲清單、匯率、Steam 元資料與歷史價格寫入指定的 SQLite 連線（支援 :memory: 與測試）。"""
    init_schema(conn)

    # 清空舊資料確保全量重建乾淨
    conn.execute("DELETE FROM game_price_history;")
    conn.execute("DELETE FROM game_tags;")
    conn.execute("DELETE FROM prices;")
    conn.execute("DELETE FROM games_fts;")
    conn.execute("DELETE FROM games;")
    conn.execute("DELETE FROM currencies;")
    conn.execute("DELETE FROM meta;")

    rates: dict[str, Any] = fx_data.get("rates") or {}
    fx_updated_at: str = str(fx_data.get("time_last_update_utc") or "")
    steam_meta_map: dict[str, dict[str, Any]] = steam_meta or {}
    if steam_tags is not None:
        steam_tags_map: dict[str, str] = {str(k): str(v) for k, v in steam_tags.items()}
    elif steam_meta_map:
        steam_tags_map = load_steam_tags(STEAM_TAGS_CACHE_PATH)
    else:
        steam_tags_map = {}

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

    pending_game_rows: list[tuple[str, tuple[Any, ...], int]] = []
    history_input_rows: list[dict[str, Any]] = []
    price_rows: list[tuple[Any, ...]] = []
    game_tag_rows: list[tuple[str, int, str]] = []
    fts_rows: list[tuple[str, str, str, str, str, str, str, str]] = []

    multi_currency_games = 0
    on_sale_games = 0
    steam_enriched_games = 0
    high_rated_games = 0
    publisher_fixed_games = 0
    catalog_only_games = 0
    dlc_games_count = 0
    nsfw_games_count = 0

    for item in dedup_games.values():
        gid = item["id"]
        data_source = str(item.get("data_source") or "rss")
        if data_source == "catalog":
            catalog_only_games += 1
        usd_final = item["usd_final"]
        stock_regions: set[str] = item["stock_regions"]
        banned_regions: set[str] = item["banned_regions"]
        tw_available = 1 if is_currency_available("TWD", stock_regions, banned_regions) else 0

        twd_base: float | None = None
        twd_final: float | None = None
        twd_usd: float | None = None

        # 預計算 best_major_*（只從 default_selected=True 且 stock_available=1 且 final_usd 非空取最低）
        best_candidate: tuple[float, int, str, dict[str, Any]] | None = None
        # catalog 商品若僅掃描非主力幣別時之安全備援（仍排除 RUB 除非僅有 RUB）
        catalog_fallback: tuple[int, float, str, dict[str, Any]] | None = None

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

            if pinfo.get("force_stock_available"):
                stock_avail = 1
            else:
                stock_avail = (
                    1 if is_currency_available(code, stock_regions, banned_regions) else 0
                )

            if code == "TWD":
                twd_base = base_price
                twd_final = final_price
                twd_usd = final_usd
                if stock_avail == 1:
                    tw_available = 1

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

            if stock_avail == 1 and final_usd is not None:
                price_obj = {
                    "currency": code,
                    "symbol": cmeta["symbol"],
                    "decimals": cmeta["decimals"],
                    "base_price": base_price,
                    "final_price": final_price,
                    "final_usd": final_usd,
                    "ratio_to_usd": ratio_to_usd,
                    "save_usd": save_usd,
                }
                if cmeta["default_selected"]:
                    cand_key = (final_usd, 0 if code == "USD" else 1, code)
                    if best_candidate is None or cand_key < best_candidate[:3]:
                        best_candidate = (cand_key[0], cand_key[1], cand_key[2], price_obj)
                elif data_source == "catalog":
                    fb_key = (1 if code == "RUB" else 0, final_usd, code)
                    if catalog_fallback is None or fb_key < catalog_fallback[:3]:
                        catalog_fallback = (fb_key[0], fb_key[1], fb_key[2], price_obj)

        if best_candidate is not None:
            best = best_candidate[3]
        elif data_source == "catalog" and catalog_fallback is not None:
            best = catalog_fallback[3]
        else:
            best = None

        # 整合 Steam 元資料、修復純數字發行商 ID 與寫入類型標籤
        steam_appid: int | None = None
        steam_app_type: int | None = None
        title_zh = ""
        developer = ""
        steam_publisher = ""
        short_desc_zh = ""
        steam_review_count = 0
        steam_positive_pct: int | None = None
        steam_review_score = 0
        steam_review_label = ""
        tag_objects: list[dict[str, Any]] = []
        steam_content_descriptorids: list[Any] = []

        cand_appid = extract_candidate_appid(gid, item["drm"])
        srec = steam_meta_map.get(str(cand_appid)) if cand_appid is not None else None
        if isinstance(srec, dict) and _is_plausible_steam_match(
            item["title"], item["publisher"], srec
        ):
            steam_appid = int(srec.get("appid") or cand_appid)
            steam_content_descriptorids = list(srec.get("content_descriptorids") or [])
            raw_app_type = srec.get("app_type")
            if raw_app_type is not None:
                try:
                    steam_app_type = int(raw_app_type)
                except (TypeError, ValueError):
                    steam_app_type = None
            raw_name_zh = str(srec.get("name_zh") or "").strip()
            if raw_name_zh and raw_name_zh.casefold() != item["title"].strip().casefold():
                title_zh = raw_name_zh

            pubs = [str(p).strip() for p in (srec.get("publishers") or []) if str(p).strip()]
            devs = [str(d).strip() for d in (srec.get("developers") or []) if str(d).strip()]
            steam_publisher = ", ".join(pubs)
            developer = ", ".join(devs)
            short_desc_zh = str(srec.get("short_desc_zh") or "").strip()

            steam_review_count = int(srec.get("review_count") or 0)
            raw_pct = srec.get("positive_pct")
            if steam_review_count > 0 and raw_pct is not None:
                steam_positive_pct = max(0, min(100, int(raw_pct)))
            steam_review_score = int(srec.get("review_score") or 0)
            steam_review_label = str(srec.get("review_label") or "").strip()

            seen_tag_ids: set[int] = set()
            for raw_tid in srec.get("tagids") or []:
                try:
                    tid = int(raw_tid)
                except (TypeError, ValueError):
                    continue
                if tid in seen_tag_ids:
                    continue
                tname = steam_tags_map.get(str(tid), "").strip()
                if not tname:
                    continue
                seen_tag_ids.add(tid)
                tag_objects.append({"id": tid, "name": tname})
                game_tag_rows.append((gid, tid, tname))
                if len(tag_objects) >= 8:
                    break

            steam_enriched_games += 1
            if (
                steam_positive_pct is not None
                and steam_positive_pct >= 85
                and steam_review_count >= 100
            ):
                high_rated_games += 1

        rss_publisher = item["publisher"].strip()
        if (not rss_publisher or rss_publisher.isdigit()) and steam_publisher:
            effective_publisher = steam_publisher
            publisher_fixed_games += 1
        else:
            effective_publisher = rss_publisher

        tags_json = json.dumps(tag_objects, ensure_ascii=False)
        tags_text = " ".join(t["name"] for t in tag_objects)

        raw_is_dlc = str(item.get("is_dlc") or "").strip()
        parent_game_id = (
            ""
            if raw_is_dlc.lower() in {"", "none", "0", "false"}
            else raw_is_dlc
        )
        is_dlc_flag = 1 if (bool(parent_game_id) or steam_app_type == 4) else 0
        if is_dlc_flag == 1:
            dlc_games_count += 1

        is_nsfw_flag = (
            1
            if compute_is_nsfw(
                game_id=gid,
                sku=item["sku"],
                link=item["link"],
                image_url=item["image_url"],
                tagids=[t["id"] for t in tag_objects],
                content_descriptorids=steam_content_descriptorids,
            )
            else 0
        )
        if is_nsfw_flag == 1:
            nsfw_games_count += 1

        history_input_rows.append(
            {
                "id": gid,
                "best_major_usd": best["final_usd"] if best else None,
                "best_major_currency": best["currency"] if best else None,
                "usd_final": usd_final,
                "on_sale": bool(item["on_sale"]),
            }
        )

        pending_game_rows.append(
            (
                gid,
                (
                    gid,
                    item["sku"],
                    item["title"],
                    effective_publisher,
                    item["link"],
                    item["image_url"],
                    item["image_small_url"],
                    item["drm"],
                    json.dumps(item["platforms"], ensure_ascii=False),
                    is_dlc_flag,
                    parent_game_id,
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
                    steam_appid,
                    title_zh,
                    developer,
                    steam_publisher,
                    short_desc_zh,
                    steam_review_count,
                    steam_positive_pct,
                    steam_review_score,
                    steam_review_label,
                    tags_json,
                    tags_text,
                    data_source,
                ),
                is_nsfw_flag,
            )
        )

        fts_rows.append(
            (
                gid,
                item["title"],
                title_zh,
                effective_publisher,
                steam_publisher,
                developer,
                item["sku"],
                tags_text,
            )
        )

    now_iso = fetched_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    eff_snapshot_date = (snapshot_date or "").strip() or now_iso[:10]
    updated_history, hist_summaries = update_history(
        history_data,
        eff_snapshot_date,
        history_input_rows,
        updated_at=now_iso,
    )
    if out_history_holder is not None:
        out_history_holder["history"] = updated_history

    game_rows: list[tuple[Any, ...]] = []
    history_db_rows: list[tuple[str, str]] = []
    new_low_games = 0
    dropped_games = 0
    at_low_games = 0

    for gid, base_tuple, is_nsfw_flag in pending_game_rows:
        hsum = hist_summaries.get(gid)
        if hsum is not None:
            h_status = str(hsum["hist_status"])
            if h_status == "new_low":
                new_low_games += 1
            elif h_status == "dropped":
                dropped_games += 1
            elif h_status == "at_low":
                at_low_games += 1
            game_rows.append(
                base_tuple
                + (
                    hsum["hist_low_usd"],
                    hsum["hist_low_cur"],
                    hsum["hist_low_date"],
                    hsum["prev_best_usd"],
                    hsum["price_drop_usd"],
                    hsum["price_drop_pct"],
                    h_status,
                    is_nsfw_flag,
                )
            )
            pts = hsum.get("pts")
            if pts:
                history_db_rows.append(
                    (gid, json.dumps(pts, ensure_ascii=False, separators=(",", ":")))
                )
        else:
            game_rows.append(
                base_tuple + (None, "", "", None, 0.0, 0.0, "baseline", is_nsfw_flag)
            )

    conn.executemany(
        """
        INSERT INTO games (
            id, sku, title, publisher, link, image_url, image_small_url,
            drm, platforms, is_dlc, parent_game_id, state, release_date,
            on_sale, discount_start, discount_end,
            usd_base, usd_final, usd_discount_pct,
            twd_base, twd_final, twd_usd, tw_available,
            currency_count, region_lock_hint,
            not_available_regions, region_stock_available,
            best_major_currency, best_major_symbol, best_major_decimals,
            best_major_base, best_major_local, best_major_usd,
            best_major_ratio, best_major_save_usd,
            steam_appid, title_zh, developer, steam_publisher, short_desc_zh,
            steam_review_count, steam_positive_pct, steam_review_score,
            steam_review_label, tags_json, tags_text, data_source,
            hist_low_usd, hist_low_cur, hist_low_date,
            prev_best_usd, price_drop_usd, price_drop_pct, hist_status,
            is_nsfw
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?,
            ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            ?
        )
        """,
        game_rows,
    )

    if history_db_rows:
        conn.executemany(
            "INSERT INTO game_price_history (game_id, pts_json) VALUES (?, ?)",
            history_db_rows,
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

    if game_tag_rows:
        conn.executemany(
            "INSERT INTO game_tags (game_id, tag_id, tag_name) VALUES (?, ?, ?)",
            game_tag_rows,
        )

    conn.executemany(
        """
        INSERT INTO games_fts (
            id, title, title_zh, publisher, steam_publisher, developer, sku, tags_text
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        fts_rows,
    )

    twd_rate = currency_meta_lookup.get("TWD", {}).get("usd_rate")
    norm_catalog_regions = list(catalog_regions or [])
    base_games_count = len(game_rows) - dlc_games_count
    sfw_games_count = len(game_rows) - nsfw_games_count
    history_days = updated_history["days"]
    history_tracked_days = len(history_days)
    history_since = history_days[0] if history_days else ""
    history_latest = history_days[-1] if history_days else ""

    meta_pairs = [
        ("fetched_at", now_iso),
        ("rss_build_date", rss_build_date),
        ("fx_updated_at", fx_updated_at),
        ("total_games", str(len(game_rows))),
        ("base_games_count", str(base_games_count)),
        ("dlc_games_count", str(dlc_games_count)),
        ("sfw_games_count", str(sfw_games_count)),
        ("nsfw_games_count", str(nsfw_games_count)),
        ("multi_currency_games", str(multi_currency_games)),
        ("on_sale_games", str(on_sale_games)),
        ("total_prices", str(len(price_rows))),
        ("twd_rate", "" if twd_rate is None else str(twd_rate)),
        ("steam_enriched_games", str(steam_enriched_games)),
        ("high_rated_games", str(high_rated_games)),
        ("steam_updated_at", steam_updated_at),
        ("catalog_only_games", str(catalog_only_games)),
        ("catalog_regions", json.dumps(norm_catalog_regions, ensure_ascii=False)),
        ("history_days_json", json.dumps(history_days, ensure_ascii=False, separators=(",", ":"))),
        ("history_tracked_days", str(history_tracked_days)),
        ("history_since", history_since),
        ("history_latest", history_latest),
        ("new_low_games", str(new_low_games)),
        ("dropped_games", str(dropped_games)),
        ("at_low_games", str(at_low_games)),
    ]
    conn.executemany("INSERT INTO meta (key, value) VALUES (?, ?)", meta_pairs)
    conn.execute("ANALYZE;")
    conn.commit()

    return {
        "fetched_at": now_iso,
        "rss_build_date": rss_build_date,
        "fx_updated_at": fx_updated_at,
        "total_games": len(game_rows),
        "base_games_count": base_games_count,
        "dlc_games_count": dlc_games_count,
        "sfw_games_count": sfw_games_count,
        "nsfw_games_count": nsfw_games_count,
        "multi_currency_games": multi_currency_games,
        "on_sale_games": on_sale_games,
        "total_prices": len(price_rows),
        "total_currencies": len(currency_rows),
        "twd_rate": twd_rate,
        "steam_enriched_games": steam_enriched_games,
        "high_rated_games": high_rated_games,
        "publisher_fixed_games": publisher_fixed_games,
        "total_game_tags": len(game_tag_rows),
        "steam_updated_at": steam_updated_at,
        "catalog_only_games": catalog_only_games,
        "catalog_regions": norm_catalog_regions,
        "history_tracked_days": history_tracked_days,
        "history_since": history_since,
        "history_latest": history_latest,
        "new_low_games": new_low_games,
        "dropped_games": dropped_games,
        "at_low_games": at_low_games,
    }


def build_database(
    xml_paths: list[Path],
    fx_data: dict[str, Any],
    *,
    db_path: Path = DEFAULT_DB_PATH,
    rss_build_date: str = "",
    steam_meta: dict[str, dict[str, Any]] | None = None,
    steam_tags: dict[str, str] | None = None,
    steam_updated_at: str = "",
    parsed_items: list[dict[str, Any]] | None = None,
    catalog_snapshots: list[dict[str, Any]] | None = None,
    catalog_regions: list[str] | None = None,
    history_path: Path | None = None,
    snapshot_date: str | None = None,
    contrib_dir: Path | None = None,
) -> dict[str, Any]:
    """解析全部 XML 頁面並以原子替換方式建立 SQLite 資料庫與同步歷史價格檔。"""
    t0 = time.perf_counter()
    detected_build_date = rss_build_date
    eff_catalog_regions: list[str] = list(catalog_regions or [])

    if parsed_items is not None:
        all_items = parsed_items
    else:
        all_items = []
        for xp in xml_paths:
            parsed = parse_rss_xml(xp)
            if not detected_build_date and parsed["last_build_date"]:
                detected_build_date = parsed["last_build_date"]
            all_items.extend(parsed["items"])

        print(
            f"XML 解析完成：{len(xml_paths)} 頁共 {len(all_items)} 筆項目"
            f"（耗時 {time.perf_counter() - t0:.1f}s）"
        )

    if catalog_snapshots:
        all_items, detected_regions = merge_catalog_items(
            all_items, catalog_snapshots, fx_data
        )
        if not eff_catalog_regions:
            eff_catalog_regions = detected_regions

    t1 = time.perf_counter()
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # 預設將歷史檔與目標資料庫隔離於同目錄，確保暫存測試建庫絕不汙染正式 data/price_history.json
    eff_history_path = (
        Path(history_path)
        if history_path is not None
        else db_path.resolve().parent / "price_history.json"
    )
    existing_history = load_history(eff_history_path)
    hist_holder: dict[str, Any] = {}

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
            steam_meta=steam_meta,
            steam_tags=steam_tags,
            steam_updated_at=steam_updated_at,
            catalog_regions=eff_catalog_regions,
            history_data=existing_history,
            snapshot_date=snapshot_date,
            out_history_holder=hist_holder,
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
                steam_meta=steam_meta,
                steam_tags=steam_tags,
                steam_updated_at=steam_updated_at,
                catalog_regions=eff_catalog_regions,
                history_data=existing_history,
                snapshot_date=snapshot_date,
                out_history_holder=hist_holder,
            )
        finally:
            live_conn.close()
    else:
        # 替換完成後開啟一次以重新設回 WAL 模式供多執行緒高併發讀取
        final_conn = get_connection(db_path)
        final_conn.close()

    if "history" in hist_holder:
        save_history(hist_holder["history"], eff_history_path)

    if contrib_dir is not None:
        cdir = Path(contrib_dir)
        if cdir.exists():
            contrib_files = discover_contrib_files([cdir])
            if contrib_files:
                merge_res = merge_contributions(
                    contrib_files,
                    db_path=db_path,
                    conflict="smart",
                    fx_cache_path=FX_CACHE_PATH,
                )
                merged_meta = merge_res.get("meta") or {}
                if merged_meta:
                    stats.update(merged_meta)
                stats["contrib_merge_summary"] = merge_res
                curs_txt = ", ".join(merge_res.get("currencies_merged") or []) or "(無新幣別)"
                print(
                    f"社群貢獻包自動併入完成（{cdir}）：{merge_res['files_processed']} 份檔案、"
                    f"新增遊戲 {merge_res['games_added']}、新增價格 {merge_res['prices_added']}、"
                    f"更新價格 {merge_res['prices_updated']}、幣別 {curs_txt}"
                )

    print(
        f"SQLite 建庫完成：{db_path}（{stats['total_games']} 款遊戲"
        f"（含 {stats['catalog_only_games']} 款商店補錄、SFW {stats['sfw_games_count']} / NSFW {stats['nsfw_games_count']}）、"
        f"{stats['multi_currency_games']} 款多幣別、{stats['on_sale_games']} 款特價中、"
        f"{stats['steam_enriched_games']} 款已補齊 Steam、{stats['high_rated_games']} 款高評價、"
        f"{stats['publisher_fixed_games']} 款修復數字發行商、"
        f"歷史追蹤 {stats['history_tracked_days']} 天"
        f"（破新史低 {stats['new_low_games']} / 降價 {stats['dropped_games']} / 平史低 {stats['at_low_games']}）、"
        f"{stats['total_prices']} 筆價格、{stats['total_currencies']} 種幣別，"
        f"寫入耗時 {time.perf_counter() - t1:.1f}s）"
    )
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="抓取 IndieGala 全站 RSS、商店全目錄、即時匯率與 Steam 元資料並建立 SQLite 比價資料庫"
    )
    parser.add_argument(
        "--use-cache",
        action="store_true",
        help="沿用既有的 data/fx_rates.json 與 data/raw_rss/page_XX.xml（缺漏頁自動補抓）",
    )
    parser.add_argument(
        "--rebuild-only",
        action="store_true",
        help="不發任何網路請求，僅依現有快取檔（含商店目錄快照與 data/steam_meta.json）重建 data/indiegala.db",
    )
    parser.add_argument(
        "--skip-steam",
        action="store_true",
        help="跳過 Steam 網路抓取（若本機已有 data/steam_meta.json 則離線沿用）",
    )
    parser.add_argument(
        "--steam-only",
        action="store_true",
        help="沿用現有 RSS、商店目錄與匯率快取，僅增量抓取 Steam 元資料並重建 data/indiegala.db",
    )
    parser.add_argument(
        "--refresh-steam",
        action="store_true",
        help="忽略既有 data/steam_meta.json，強制重新抓取全部 Steam 元資料",
    )
    parser.add_argument(
        "--catalog-region",
        action="store_true",
        help="針對目前出口 IP/VPN 掃描 IndieGala 全站商店目錄存至 data/catalog_regions/、補齊新 Steam 元資料並重建資料庫",
    )
    parser.add_argument(
        "--skip-catalog",
        action="store_true",
        help="跳過商店全目錄補齊（不掃描也不併入 data/catalog_regions/*.json）",
    )
    parser.add_argument(
        "--catalog-workers",
        type=int,
        default=6,
        help="掃描全站商店目錄的併發執行緒數（預設 6）",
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
        "--steam-workers",
        type=int,
        default=4,
        help="抓取 Steam API 的併發執行緒數（預設 4）",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"輸出 SQLite 路徑（預設：{DEFAULT_DB_PATH}）",
    )
    parser.add_argument(
        "--history-path",
        type=Path,
        default=None,
        help=f"歷史價格 JSON 路徑（預設與 --db 同目錄之 price_history.json，如 {DEFAULT_HISTORY_PATH}）",
    )
    parser.add_argument(
        "--seed-history-url",
        type=str,
        default=None,
        help="若本機尚無 price_history.json，嘗試從指定 URL（如 GitHub Pages price_history.json.gz）下載延續",
    )
    parser.add_argument(
        "--snapshot-date",
        type=str,
        default=None,
        help="指定歷史快照 UTC 日期 YYYY-MM-DD（預設取今日 UTC 日期）",
    )
    parser.add_argument(
        "--contrib-dir",
        type=Path,
        default=DEFAULT_CONTRIB_DIR,
        help=f"社群貢獻包／額外 DB 目錄（預設：{DEFAULT_CONTRIB_DIR}；有合法檔案時建庫後自動以 smart 策略併入）",
    )
    parser.add_argument(
        "--no-contrib",
        action="store_true",
        help="關閉建庫後自動併入 --contrib-dir 中的社群貢獻包／額外 DB",
    )
    args = parser.parse_args(argv)

    t_start = time.perf_counter()
    eff_history_path = (
        Path(args.history_path)
        if args.history_path is not None
        else Path(args.db).resolve().parent / "price_history.json"
    )
    if args.seed_history_url and (
        not eff_history_path.is_file() or eff_history_path.stat().st_size == 0
    ):
        seeded = seed_history_from_url(args.seed_history_url, eff_history_path)
        if seeded:
            print(f"已從 {args.seed_history_url} 成功延續歷史價格至 {eff_history_path}。")
        else:
            print(
                f"遠端尚無既有歷史價格檔或略過下載（{args.seed_history_url}），本次將建立全新 Day 1 基準。"
            )
    rss_offline = args.rebuild_only or args.steam_only or args.catalog_region
    steam_offline = args.skip_steam or (
        args.rebuild_only and not args.steam_only and not args.catalog_region
    )

    fx_data = fetch_fx_rates(
        FX_CACHE_PATH,
        use_cache=args.use_cache,
        rebuild_only=rss_offline,
    )
    xml_paths, header = fetch_all_rss_pages(
        RAW_RSS_DIR,
        use_cache=args.use_cache,
        rebuild_only=rss_offline,
        max_pages=args.pages,
        workers=args.workers,
    )

    t_xml = time.perf_counter()
    rss_items: list[dict[str, Any]] = []
    detected_build_date = header["last_build_date"]
    for xp in xml_paths:
        parsed = parse_rss_xml(xp)
        if not detected_build_date and parsed["last_build_date"]:
            detected_build_date = parsed["last_build_date"]
        rss_items.extend(parsed["items"])
    print(
        f"XML 解析完成：{len(xml_paths)} 頁共 {len(rss_items)} 筆 RSS 項目"
        f"（耗時 {time.perf_counter() - t_xml:.1f}s）"
    )

    catalog_snapshots: list[dict[str, Any]] = []
    catalog_regions: list[str] = []
    if not args.skip_catalog:
        if args.catalog_region:
            sync_catalog_region(
                out_dir=CATALOG_REGIONS_DIR,
                workers=args.catalog_workers,
                max_pages=args.pages,
            )
            catalog_snapshots = load_catalog_snapshots(CATALOG_REGIONS_DIR)
        else:
            catalog_snapshots = load_catalog_snapshots(CATALOG_REGIONS_DIR)
            if not catalog_snapshots and not args.rebuild_only and not args.steam_only:
                sync_catalog_region(
                    out_dir=CATALOG_REGIONS_DIR,
                    workers=args.catalog_workers,
                    max_pages=args.pages,
                )
                catalog_snapshots = load_catalog_snapshots(CATALOG_REGIONS_DIR)

    if catalog_snapshots:
        all_items, catalog_regions = merge_catalog_items(
            rss_items, catalog_snapshots, fx_data
        )
        print(
            f"商店目錄合併完成：已載入地區 {catalog_regions}，"
            f"新增 {len(all_items) - len(rss_items)} 款非 RSS 商品（合計 {len(all_items)} 款）"
        )
    else:
        all_items = rss_items

    candidate_appids = extract_candidate_appids_from_items(all_items)
    steam_meta, steam_tags, steam_updated_at = enrich_steam_metadata(
        candidate_appids,
        meta_cache_path=STEAM_META_CACHE_PATH,
        tags_cache_path=STEAM_TAGS_CACHE_PATH,
        workers=args.steam_workers,
        refresh=args.refresh_steam,
        skip_network=steam_offline,
    )

    stats = build_database(
        xml_paths,
        fx_data,
        db_path=args.db,
        rss_build_date=detected_build_date,
        steam_meta=steam_meta,
        steam_tags=steam_tags,
        steam_updated_at=steam_updated_at,
        parsed_items=all_items,
        catalog_regions=catalog_regions,
        history_path=eff_history_path,
        snapshot_date=args.snapshot_date,
        contrib_dir=None if args.no_contrib else args.contrib_dir,
    )
    print(f"全部完成，總耗時 {time.perf_counter() - t_start:.1f}s。")
    if args.pages is None and header["total_games"]:
        print(
            f"RSS 宣告 totalGames={header['total_games']}，實際入庫 total_games={stats['total_games']}"
            f"（含 {stats['catalog_only_games']} 款商店補錄）"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
