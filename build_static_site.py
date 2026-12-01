#!/usr/bin/env python3
"""IndieGala 跨區比價靜態站點建置器（GitHub Pages 打包器）。

僅使用 Python 3.12 標準庫。從 SQLite 資料庫（預設 data/indiegala.db）匯出
供靜態前端以瀏覽器原生 DecompressionStream('gzip') 載入的緊湊 Gzip JSON 資料包，
並複製 static/ 前端檔案與建立 .nojekyll，直接輸出至 dist/ 目錄供 GitHub Pages 部署。

用法：
    python build_static_site.py --db data/indiegala.db --out dist
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from db import DEFAULT_DB_PATH, get_connection, get_meta
from price_history import (
    HISTORY_SCHEMA_VERSION,
    build_history_export_payload,
    load_history,
)

BASE_DIR: Path = Path(__file__).resolve().parent
DEFAULT_STATIC_DIR: Path = BASE_DIR / "static"
DEFAULT_OUT_DIR: Path = BASE_DIR / "dist"
DEFAULT_SITE_URL: str = "https://superboy234.github.io/indiegala-price-compare/"
CANONICAL_PLACEHOLDER: str = "<!-- CANONICAL_LINK_PLACEHOLDER -->"

# 複製至靜態輸出根目錄的前端核心檔案
STATIC_ASSET_FILES: tuple[str, ...] = (
    "index.html",
    "style.css",
    "i18n.js",
    "app.js",
)

# 額外靜態 SEO / 品牌資源（存在於 static/ 時自動同步複製至 dist/）
OPTIONAL_STATIC_ASSET_FILES: tuple[str, ...] = (
    "favicon.svg",
    "og-image.png",
)

# 縮減 URL 體積用之固定前綴（若實際值不以該前綴開頭則原樣保留完整 URL）
LINK_PREFIX: str = "https://www.indiegala.com/store/game/"
IMG_PREFIX: str = "https://www.indiegalacdn.com/store-img_game/games/"

# catalog.json.gz -> games[i] 陣列欄位精確索引表（共 40 欄，index 0..39）
# 前端解包時請嚴格對齊以下順序（0..32 完全保留既有定義）：
CATALOG_FIELDS: tuple[str, ...] = (
    "id",                   # 0:  str              商品主鍵 ID（如 "1000410"、"1113000_m"）
    "title",                # 1:  str              英文原標題
    "title_zh",             # 2:  str              Steam 繁體中文譯名（無則 ""）
    "publisher",            # 3:  str              發行商（已修復數字 ID）
    "developer",            # 4:  str              開發商（無則 ""）
    "link_rel",             # 5:  str              去除 LINK_PREFIX 後之相對路徑；非該前綴則保留原完整 URL
    "img_rel",              # 6:  str              去除 IMG_PREFIX 後之相對路徑；非該前綴則保留原完整 URL
    "drm",                  # 7:  str              DRM 類型（如 "Steam key"、"DRM free"、"Other"）
    "platforms",            # 8:  list[str]        支援平台陣列（如 ["Windows", "Mac", "Linux"]）
    "is_dlc",               # 9:  int              是否為 DLC（0 | 1）
    "data_source",          # 10: str              資料來源（"rss" | "catalog"）
    "on_sale",              # 11: int              是否特價中（0 | 1）
    "discount_end",         # 12: str              特價截止 ISO 時間（無則 ""）
    "usd_base",             # 13: int|float|None   美區原價（USD）
    "usd_final",            # 14: int|float|None   美區實價（USD）
    "usd_discount_pct",     # 15: int|float        美區折扣率（0..100）
    "twd_final",            # 16: int|float|None   新台幣實價（TWD）
    "twd_usd",              # 17: float|None       新台幣折合 USD
    "tw_available",         # 18: int              台灣（TW）是否可購買（0 | 1）
    "currency_count",       # 19: int              商品具備定價的幣別總數
    "region_lock_hint",     # 20: str              鎖區提示（WORLDWIDE / RESTRICTED / *_SKU）
    "steam_appid",          # 21: int|None         驗證後 Steam AppID
    "steam_review_count",   # 22: int              Steam 評論總數
    "steam_positive_pct",   # 23: int|None         Steam 好評率百分比（0..100）
    "steam_review_score",   # 24: int              Steam 評價等級分數（0..9）
    "steam_review_label",   # 25: str              Steam 評價繁中文字（如 "極度好評"，無則 ""）
    "tag_ids",              # 26: list[int]        Steam TagID 列表（依原 tags_json 順序，名稱查 tag_names）
    "best_major_cur_idx",   # 27: int|None         預計算主力區最低價幣別於 catalog.cur_list 之索引（無則 None）
    "best_major_base",      # 28: int|float|None   預計算主力區最低價原價（當地幣別）
    "best_major_local",     # 29: int|float|None   預計算主力區最低價實價（當地幣別）
    "best_major_usd",       # 30: float|None       預計算主力區最低價折合 USD
    "best_major_ratio",     # 31: float|None       預計算主力區最低價佔美區價格比例
    "best_major_save_usd",  # 32: float|None       預計算主力區最低價較美區省下 USD
    "hist_low_usd",         # 33: int|float|None   歷史最低折合 USD（無則 None）
    "hist_low_cur_idx",     # 34: int|None         歷史最低幣別於 catalog.cur_list 之索引（無則 None）
    "hist_low_date",        # 35: str              歷史最低日期（"YYYY-MM-DD"，無則 ""）
    "price_drop_usd",       # 36: int|float        較前次追蹤日降價 USD（無降價為 0）
    "price_drop_pct",       # 37: int|float        較前次追蹤日降幅百分比（0..100）
    "hist_status",          # 38: str              歷史動態（"new_low"|"dropped"|"at_low"|"normal"|"baseline"）
    "is_nsfw",              # 39: int              是否為成人內容 NSFW（0 | 1）
)

# price_history.json.gz -> games[game_id] 六元組欄位索引（詳情走勢圖按需懶載入與雲端延續用）
PRICE_HISTORY_ENTRY_FIELDS: tuple[str, ...] = (
    "lo_usd",    # 0: int|float|None  歷史最低折合 USD
    "lo_cur",    # 1: str             歷史最低幣別代碼（如 "UAH"）
    "lo_date",   # 2: str             歷史最低日期（"YYYY-MM-DD"）
    "us_lo",     # 3: int|float|None  美區歷史最低 USD
    "prev_usd",  # 4: int|float|None  前次追蹤日最低 USD（首日基準為 None）
    "pts",       # 5: list[list]      事件壓縮點 [[day_idx, best_usd, best_cur, usd_final], ...]
)

# prices_major.json.gz -> prices[game_id][i] 三元組欄位索引（cur_idx 對應該檔自身的 cur_list，共 37 個 tier=='major' 幣別）
PRICES_MAJOR_ENTRY_FIELDS: tuple[str, ...] = (
    "cur_idx",      # 0: int        對應 prices_major.cur_list 之索引（0..36，含 RUB 共 37 主力幣別）
    "final_price",  # 1: int|float  當地幣別實價
    "base_price",   # 2: int|float  當地幣別原價
)

# prices_all.json.gz -> prices[game_id][i] 四元組欄位索引（cur_idx 對應該檔自身的 cur_list，共 109 幣別）
PRICES_ALL_ENTRY_FIELDS: tuple[str, ...] = (
    "cur_idx",      # 0: int        對應 prices_all.cur_list 之索引（0..108，與 catalog.cur_list 相同）
    "final_price",  # 1: int|float  當地幣別實價
    "base_price",   # 2: int|float  當地幣別原價
    "stock_flag",   # 3: int        庫存可用旗標（1=有庫存且非禁售, 0=無庫存或禁售）
)

# details_extra.json.gz -> data[game_id] 五元組欄位索引（詳情彈窗按需懶載入）
DETAILS_EXTRA_FIELDS: tuple[str, ...] = (
    "short_desc_zh",              # 0: str  Steam 繁中簡介（無則 ""）
    "not_available_regions_str",  # 1: str  禁售國大寫 ISO 國碼以逗號分隔（如 "CN,RU"，無則 ""）
    "region_stock_count",         # 2: int  有庫存國家總數（len(region_stock_available)）
    "parent_game_id",             # 3: str  若為 DLC 則為母遊戲 ID，否則 ""
    "steam_publisher",            # 4: str  Steam 官方發行商字串（無則 ""）
)


def _strip_prefix(value: str | None, prefix: str) -> str:
    text = (value or "").strip()
    if text.startswith(prefix):
        return text[len(prefix) :]
    return text


def _compact_num(value: Any, *, ndigits: int | None = None) -> int | float | None:
    """將數值精簡為 JSON 最緊湊表示：整數浮點（如 590.0）轉為 int（590），不損失精度。"""
    if value is None:
        return None
    fval = float(value)
    if ndigits is not None:
        fval = round(fval, ndigits)
    if fval.is_integer():
        return int(fval)
    return fval


def _parse_json_list(raw: Any) -> list[Any]:
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def _write_json_gz(path: Path, payload: Any) -> tuple[int, int]:
    """以無空白緊湊 JSON + Gzip compresslevel=9 寫入檔案，回傳 (raw_bytes, gz_bytes)。"""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    _atomic_write_bytes(path, compressed)
    return len(raw), len(compressed)


def _write_json_plain(path: Path, payload: Any) -> int:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    _atomic_write_bytes(path, raw)
    return len(raw)


def _export_payloads(
    conn: sqlite3.Connection,
    *,
    history_json_path: Path | None = None,
) -> dict[str, Any]:
    """自 SQLite 資料庫組裝五份靜態資料包 payload。"""
    meta_bundle = get_meta(conn)
    meta_dict = meta_bundle["meta"]
    currencies_list = meta_bundle["currencies"]
    categories_list = meta_bundle["categories"]

    # 讀取歷史追蹤日期軸（meta.history_days_json）與各遊戲走勢點（game_price_history）
    days_row = conn.execute(
        "SELECT value FROM meta WHERE key = 'history_days_json'"
    ).fetchone()
    history_days: list[str] = [
        str(d).strip()
        for d in _parse_json_list(days_row["value"] if days_row else None)
        if str(d).strip()
    ]
    pts_by_game: dict[str, list[list[Any]]] = {}
    for hrow in conn.execute("SELECT game_id, pts_json FROM game_price_history"):
        pts_parsed = _parse_json_list(hrow["pts_json"])
        if pts_parsed:
            pts_by_game[str(hrow["game_id"])] = pts_parsed

    # 全站幣別字母排序表（供 catalog.json.gz 與 prices_all.json.gz 共用）
    all_cur_list: list[str] = sorted(c["currency"] for c in currencies_list)
    all_cur_idx: dict[str, int] = {code: idx for idx, code in enumerate(all_cur_list)}

    # 主力幣別字母排序表（tier == 'major'，含 RUB 共 37 種）
    major_cur_list: list[str] = sorted(
        c["currency"] for c in currencies_list if c["tier"] == "major"
    )
    major_cur_idx: dict[str, int] = {code: idx for idx, code in enumerate(major_cur_list)}

    # 收集完整 tag_names 對照表（合併 game_tags 與 games.tags_json，確保無缺漏）
    tag_names: dict[str, str] = {}
    for row in conn.execute(
        "SELECT DISTINCT tag_id, tag_name FROM game_tags ORDER BY tag_id ASC"
    ):
        tid_str = str(int(row["tag_id"]))
        tname = str(row["tag_name"] or "").strip()
        if tname:
            tag_names[tid_str] = tname

    # 依預設排序（best_major_ratio ASC NULLS LAST, best_major_usd ASC NULLS LAST, id ASC）讀取全部遊戲
    game_rows = conn.execute(
        """
        SELECT
            id,
            title,
            title_zh,
            publisher,
            developer,
            link,
            image_url,
            drm,
            platforms,
            is_dlc,
            data_source,
            on_sale,
            discount_end,
            usd_base,
            usd_final,
            usd_discount_pct,
            twd_final,
            twd_usd,
            tw_available,
            currency_count,
            region_lock_hint,
            steam_appid,
            steam_review_count,
            steam_positive_pct,
            steam_review_score,
            steam_review_label,
            tags_json,
            best_major_currency,
            best_major_base,
            best_major_local,
            best_major_usd,
            best_major_ratio,
            best_major_save_usd,
            hist_low_usd,
            hist_low_cur,
            hist_low_date,
            prev_best_usd,
            price_drop_usd,
            price_drop_pct,
            hist_status,
            is_nsfw,
            short_desc_zh,
            not_available_regions,
            region_stock_available,
            parent_game_id,
            steam_publisher
        FROM games
        ORDER BY
            best_major_ratio ASC NULLS LAST,
            best_major_usd ASC NULLS LAST,
            id ASC
        """
    ).fetchall()

    catalog_games: list[list[Any]] = []
    details_extra: dict[str, list[Any]] = {}
    history_games_obj: dict[str, dict[str, Any]] = {}
    latest_day = history_days[-1] if history_days else None

    for row in game_rows:
        gid = str(row["id"])
        platforms = [str(p) for p in _parse_json_list(row["platforms"]) if str(p)]

        # 依 tags_json 原順序抽取 tag_ids，同時補錄 tag_names
        tag_ids: list[int] = []
        seen_tids: set[int] = set()
        for entry in _parse_json_list(row["tags_json"]):
            if not isinstance(entry, dict):
                continue
            raw_tid = entry.get("id")
            tname = str(entry.get("name") or "").strip()
            if raw_tid is None:
                continue
            try:
                tid = int(raw_tid)
            except (TypeError, ValueError):
                continue
            if tid in seen_tids:
                continue
            seen_tids.add(tid)
            tag_ids.append(tid)
            if tname and str(tid) not in tag_names:
                tag_names[str(tid)] = tname

        best_cur = row["best_major_currency"]
        best_cur_idx = all_cur_idx.get(best_cur) if best_cur else None

        hist_cur = str(row["hist_low_cur"] or "").strip().upper()
        hist_cur_idx = all_cur_idx.get(hist_cur) if hist_cur else None

        steam_appid = int(row["steam_appid"]) if row["steam_appid"] is not None else None
        steam_pos_pct = (
            int(row["steam_positive_pct"])
            if row["steam_positive_pct"] is not None
            else None
        )

        record = [
            gid,                                                  # 0  id
            str(row["title"] or ""),                              # 1  title
            str(row["title_zh"] or ""),                           # 2  title_zh
            str(row["publisher"] or ""),                          # 3  publisher
            str(row["developer"] or ""),                          # 4  developer
            _strip_prefix(row["link"], LINK_PREFIX),              # 5  link_rel
            _strip_prefix(row["image_url"], IMG_PREFIX),          # 6  img_rel
            str(row["drm"] or ""),                                # 7  drm
            platforms,                                            # 8  platforms
            1 if int(row["is_dlc"] or 0) else 0,                  # 9  is_dlc
            str(row["data_source"] or "rss"),                     # 10 data_source
            1 if int(row["on_sale"] or 0) else 0,                 # 11 on_sale
            str(row["discount_end"] or ""),                       # 12 discount_end
            _compact_num(row["usd_base"]),                        # 13 usd_base
            _compact_num(row["usd_final"]),                       # 14 usd_final
            _compact_num(row["usd_discount_pct"] or 0.0, ndigits=1),  # 15 usd_discount_pct
            _compact_num(row["twd_final"]),                       # 16 twd_final
            _compact_num(row["twd_usd"], ndigits=6),              # 17 twd_usd
            1 if int(row["tw_available"] or 0) else 0,            # 18 tw_available
            int(row["currency_count"] or 0),                      # 19 currency_count
            str(row["region_lock_hint"] or "WORLDWIDE"),          # 20 region_lock_hint
            steam_appid,                                          # 21 steam_appid
            int(row["steam_review_count"] or 0),                  # 22 steam_review_count
            steam_pos_pct,                                        # 23 steam_positive_pct
            int(row["steam_review_score"] or 0),                  # 24 steam_review_score
            str(row["steam_review_label"] or ""),                 # 25 steam_review_label
            tag_ids,                                              # 26 tag_ids
            best_cur_idx,                                         # 27 best_major_cur_idx
            _compact_num(row["best_major_base"]),                 # 28 best_major_base
            _compact_num(row["best_major_local"]),                # 29 best_major_local
            _compact_num(row["best_major_usd"], ndigits=6),       # 30 best_major_usd
            _compact_num(row["best_major_ratio"], ndigits=6),     # 31 best_major_ratio
            _compact_num(row["best_major_save_usd"], ndigits=4),  # 32 best_major_save_usd
            _compact_num(row["hist_low_usd"], ndigits=4),         # 33 hist_low_usd
            hist_cur_idx,                                         # 34 hist_low_cur_idx
            str(row["hist_low_date"] or ""),                      # 35 hist_low_date
            _compact_num(row["price_drop_usd"] or 0.0, ndigits=4),  # 36 price_drop_usd
            _compact_num(row["price_drop_pct"] or 0.0, ndigits=1),  # 37 price_drop_pct
            str(row["hist_status"] or "baseline"),                # 38 hist_status
            1 if int(row["is_nsfw"] or 0) else 0,                 # 39 is_nsfw
        ]
        assert len(record) == len(CATALOG_FIELDS)
        catalog_games.append(record)

        pts = pts_by_game.get(gid)
        if pts or row["hist_low_usd"] is not None:
            us_vals = [
                float(pt[3])
                for pt in (pts or [])
                if isinstance(pt, (list, tuple)) and len(pt) > 3 and pt[3] is not None
            ]
            history_games_obj[gid] = {
                "lo_usd": row["hist_low_usd"],
                "lo_cur": hist_cur or "USD",
                "lo_date": str(row["hist_low_date"] or ""),
                "us_lo": min(us_vals) if us_vals else None,
                "prev_usd": row["prev_best_usd"],
                "prev_day": None,
                "last_usd": pts[-1][1] if pts else row["hist_low_usd"],
                "last_day": latest_day,
                "pts": pts or [],
            }

        not_avail_list = [
            str(code).strip().upper()
            for code in _parse_json_list(row["not_available_regions"])
            if str(code).strip()
        ]
        stock_list = _parse_json_list(row["region_stock_available"])

        details_extra[gid] = [
            str(row["short_desc_zh"] or ""),                      # 0 short_desc_zh
            ",".join(not_avail_list),                             # 1 not_available_regions_str
            len(stock_list),                                      # 2 region_stock_count
            str(row["parent_game_id"] or ""),                     # 3 parent_game_id
            str(row["steam_publisher"] or ""),                    # 4 steam_publisher
        ]

    # 若同目錄存在與 DB 同日期軸的 price_history.json，併入暫時下架商品歷史以利雲端永久延續
    if history_json_path is not None and history_json_path.is_file() and history_days:
        disk_hist = load_history(history_json_path)
        if disk_hist.get("days") == history_days:
            for gid, entry in disk_hist.get("games", {}).items():
                if gid not in history_games_obj:
                    history_games_obj[gid] = entry

    price_history_payload = build_history_export_payload(
        {
            "v": HISTORY_SCHEMA_VERSION,
            "updated_at": str(meta_dict.get("fetched_at") or ""),
            "days": history_days,
            "games": history_games_obj,
        }
    )

    # 一次串流掃描全部價格表，同步建置 prices_major（tier='major' 且 stock_available=1）與 prices_all（全 109 幣別）
    prices_major_map: dict[str, list[list[Any]]] = {}
    prices_all_map: dict[str, list[list[Any]]] = {}
    major_rows_count = 0
    all_rows_count = 0

    price_cursor = conn.execute(
        """
        SELECT
            p.game_id,
            p.currency,
            p.final_price,
            p.base_price,
            p.stock_available
        FROM prices p
        ORDER BY
            p.game_id ASC,
            p.stock_available DESC,
            p.final_usd ASC NULLS LAST,
            p.currency ASC
        """
    )
    try:
        while True:
            batch = price_cursor.fetchmany(10000)
            if not batch:
                break
            for pr in batch:
                gid = str(pr["game_id"])
                cur = str(pr["currency"])
                a_idx = all_cur_idx.get(cur)
                if a_idx is None:
                    continue
                final_p = _compact_num(pr["final_price"])
                base_p = _compact_num(pr["base_price"])
                stock_flag = 1 if int(pr["stock_available"] or 0) else 0

                all_bucket = prices_all_map.get(gid)
                if all_bucket is None:
                    all_bucket = []
                    prices_all_map[gid] = all_bucket
                all_bucket.append([a_idx, final_p, base_p, stock_flag])
                all_rows_count += 1

                if stock_flag == 1:
                    m_idx = major_cur_idx.get(cur)
                    if m_idx is not None:
                        major_bucket = prices_major_map.get(gid)
                        if major_bucket is None:
                            major_bucket = []
                            prices_major_map[gid] = major_bucket
                        major_bucket.append([m_idx, final_p, base_p])
                        major_rows_count += 1
    finally:
        price_cursor.close()

    # 依整數 tag_id 順序排列 tag_names，確保輸出可重現
    sorted_tag_names = {
        k: tag_names[k] for k in sorted(tag_names, key=lambda x: int(x))
    }

    catalog_payload = {
        "v": 1,
        "meta": meta_dict,
        "currencies": currencies_list,
        "categories": categories_list,
        "tag_names": sorted_tag_names,
        "cur_list": all_cur_list,
        "games": catalog_games,
    }
    prices_major_payload = {
        "cur_list": major_cur_list,
        "prices": prices_major_map,
    }
    prices_all_payload = {
        "cur_list": all_cur_list,
        "prices": prices_all_map,
    }

    return {
        "catalog": catalog_payload,
        "prices_major": prices_major_payload,
        "prices_all": prices_all_payload,
        "details_extra": details_extra,
        "price_history": price_history_payload,
        "meta": meta_dict,
        "counts": {
            "games": len(catalog_games),
            "currencies_all": len(all_cur_list),
            "currencies_major": len(major_cur_list),
            "tag_names": len(sorted_tag_names),
            "prices_major_rows": major_rows_count,
            "prices_all_rows": all_rows_count,
            "details_extra_games": len(details_extra),
            "price_history_games": len(price_history_payload["games"]),
            "price_history_days": len(history_days),
        },
    }


def _normalize_site_url(site_url: str | None) -> str:
    url = (site_url or DEFAULT_SITE_URL).strip()
    if not url:
        url = DEFAULT_SITE_URL
    if not url.endswith("/"):
        url += "/"
    return url


def _render_static_index_html(src_html: str, site_url: str) -> str:
    """為靜態部署版 index.html 注入 <link rel=\"canonical\"> 並對齊部署網址。"""
    canonical_tag = f'<link rel="canonical" href="{site_url}">'
    rendered = src_html
    if site_url != DEFAULT_SITE_URL:
        rendered = rendered.replace(DEFAULT_SITE_URL, site_url)
    if CANONICAL_PLACEHOLDER in rendered:
        rendered = rendered.replace(CANONICAL_PLACEHOLDER, canonical_tag, 1)
    elif 'rel="canonical"' not in rendered and "rel='canonical'" not in rendered:
        if "</head>" in rendered:
            rendered = rendered.replace("</head>", f"  {canonical_tag}\n</head>", 1)
    return rendered


def _build_robots_txt(site_url: str) -> str:
    return (
        "User-agent: *\n"
        "Allow: /\n\n"
        f"Sitemap: {site_url}sitemap.xml\n"
    )


def _build_sitemap_xml(site_url: str, lastmod_date: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url>\n"
        f"    <loc>{site_url}</loc>\n"
        f"    <lastmod>{lastmod_date}</lastmod>\n"
        "    <changefreq>daily</changefreq>\n"
        "    <priority>1.0</priority>\n"
        "  </url>\n"
        "</urlset>\n"
    )


def build_static_site(
    db_path: Path | str = DEFAULT_DB_PATH,
    out_dir: Path | str = DEFAULT_OUT_DIR,
    static_dir: Path | str = DEFAULT_STATIC_DIR,
    site_url: str = DEFAULT_SITE_URL,
) -> dict[str, Any]:
    """將 SQLite 資料庫與 static/ 前端打包為可部署於 GitHub Pages 的靜態站點。"""
    t0 = time.perf_counter()
    db_file = Path(db_path)
    out_path = Path(out_dir)
    static_path = Path(static_dir)
    normalized_site_url = _normalize_site_url(site_url)

    if not db_file.exists():
        raise FileNotFoundError(f"找不到 SQLite 資料庫：{db_file}")

    for asset in STATIC_ASSET_FILES:
        src = static_path / asset
        if not src.exists():
            raise FileNotFoundError(f"找不到靜態前端檔案：{src}")

    out_path.mkdir(parents=True, exist_ok=True)
    data_out = out_path / "data"
    data_out.mkdir(parents=True, exist_ok=True)

    now_utc = datetime.now(timezone.utc)
    version_ts = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    lastmod_date = now_utc.strftime("%Y-%m-%d")

    # 1. 複製靜態前端與 SEO 資產（含可選 static/*.svg，例如 favicon.svg）、注入 canonical，並建立 .nojekyll / robots.txt / sitemap.xml
    copied_assets: dict[str, int] = {}
    for asset in STATIC_ASSET_FILES:
        src = static_path / asset
        dst = out_path / asset
        if asset == "index.html":
            rendered_html = _render_static_index_html(
                src.read_text(encoding="utf-8"),
                normalized_site_url,
            )
            html_bytes = rendered_html.encode("utf-8")
            _atomic_write_bytes(dst, html_bytes)
            copied_assets[asset] = len(html_bytes)
        else:
            shutil.copy2(src, dst)
            copied_assets[asset] = dst.stat().st_size

    for opt_asset in OPTIONAL_STATIC_ASSET_FILES:
        src = static_path / opt_asset
        if src.is_file():
            dst = out_path / opt_asset
            shutil.copy2(src, dst)
            copied_assets[opt_asset] = dst.stat().st_size

    for js_src in sorted(static_path.glob("*.js")):
        if not js_src.is_file() or js_src.name in copied_assets:
            continue
        js_dst = out_path / js_src.name
        shutil.copy2(js_src, js_dst)
        copied_assets[js_src.name] = js_dst.stat().st_size

    for svg_src in sorted(static_path.glob("*.svg")):
        if not svg_src.is_file():
            continue
        svg_dst = out_path / svg_src.name
        shutil.copy2(svg_src, svg_dst)
        copied_assets[svg_src.name] = svg_dst.stat().st_size

    nojekyll_path = out_path / ".nojekyll"
    _atomic_write_bytes(nojekyll_path, b"")

    robots_bytes = _build_robots_txt(normalized_site_url).encode("utf-8")
    _atomic_write_bytes(out_path / "robots.txt", robots_bytes)
    copied_assets["robots.txt"] = len(robots_bytes)

    sitemap_bytes = _build_sitemap_xml(normalized_site_url, lastmod_date).encode("utf-8")
    _atomic_write_bytes(out_path / "sitemap.xml", sitemap_bytes)
    copied_assets["sitemap.xml"] = len(sitemap_bytes)

    # 2. 讀取資料庫並匯出緊湊 Gzip JSON 資料包
    sibling_history = db_file.resolve().parent / "price_history.json"
    conn = get_connection(db_file)
    try:
        exported = _export_payloads(conn, history_json_path=sibling_history)
    finally:
        conn.close()

    file_stats: dict[str, dict[str, int]] = {}
    gz_targets: tuple[tuple[str, str], ...] = (
        ("catalog", "catalog.json.gz"),
        ("prices_major", "prices_major.json.gz"),
        ("prices_all", "prices_all.json.gz"),
        ("details_extra", "details_extra.json.gz"),
        ("price_history", "price_history.json.gz"),
    )
    for key, filename in gz_targets:
        raw_sz, gz_sz = _write_json_gz(data_out / filename, exported[key])
        file_stats[f"data/{filename}"] = {"raw_bytes": raw_sz, "gz_bytes": gz_sz}

    # 3. 寫入 manifest.json（未壓縮，含 files.price_history 與 meta 統計摘要）
    meta_dict = exported["meta"]
    manifest_payload = {
        "mode": "static",
        "version": version_ts,
        "meta": {
            "total_games": meta_dict["total_games"],
            "base_games_count": meta_dict["base_games_count"],
            "dlc_games_count": meta_dict["dlc_games_count"],
            "sfw_games_count": meta_dict["sfw_games_count"],
            "nsfw_games_count": meta_dict["nsfw_games_count"],
            "history_tracked_days": meta_dict["history_tracked_days"],
            "history_since": meta_dict["history_since"],
            "history_latest": meta_dict["history_latest"],
            "new_low_games": meta_dict["new_low_games"],
            "dropped_games": meta_dict["dropped_games"],
            "at_low_games": meta_dict["at_low_games"],
        },
        "files": {
            "catalog": "data/catalog.json.gz",
            "prices_major": "data/prices_major.json.gz",
            "prices_all": "data/prices_all.json.gz",
            "details_extra": "data/details_extra.json.gz",
            "price_history": "data/price_history.json.gz",
        },
    }
    manifest_sz = _write_json_plain(data_out / "manifest.json", manifest_payload)
    file_stats["data/manifest.json"] = {
        "raw_bytes": manifest_sz,
        "gz_bytes": manifest_sz,
    }

    elapsed = time.perf_counter() - t0
    return {
        "version": version_ts,
        "site_url": normalized_site_url,
        "out_dir": str(out_path.resolve()),
        "elapsed_seconds": round(elapsed, 2),
        "counts": exported["counts"],
        "assets": copied_assets,
        "files": file_stats,
    }


def _fmt_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="將 data/indiegala.db 與 static/ 打包為 GitHub Pages 靜態站點"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"輸入 SQLite 資料庫路徑（預設：{DEFAULT_DB_PATH}）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"靜態站點輸出目錄（預設：{DEFAULT_OUT_DIR}）",
    )
    parser.add_argument(
        "--static",
        type=Path,
        default=DEFAULT_STATIC_DIR,
        help=f"靜態前端原始碼目錄（預設：{DEFAULT_STATIC_DIR}）",
    )
    parser.add_argument(
        "--site-url",
        type=str,
        default=DEFAULT_SITE_URL,
        help=f"靜態站點公開網址，用於 canonical / robots.txt / sitemap.xml（預設：{DEFAULT_SITE_URL}）",
    )
    args = parser.parse_args(argv)

    summary = build_static_site(
        db_path=args.db,
        out_dir=args.out,
        static_dir=args.static,
        site_url=args.site_url,
    )
    counts = summary["counts"]
    print(
        f"靜態站點建置完成：{summary['out_dir']}（version={summary['version']}，"
        f"耗時 {summary['elapsed_seconds']:.2f}s）"
    )
    print(
        f"資料統計：{counts['games']} 款遊戲、{counts['currencies_major']}/{counts['currencies_all']} 幣別、"
        f"{counts['tag_names']} 個標籤、主力有庫存價 {counts['prices_major_rows']} 筆、"
        f"全站價格 {counts['prices_all_rows']} 筆、"
        f"歷史追蹤 {counts['price_history_days']} 天 / {counts['price_history_games']} 款"
    )
    total_gz = 0
    for rel_name, st in summary["files"].items():
        raw_b = st["raw_bytes"]
        gz_b = st["gz_bytes"]
        total_gz += gz_b
        ratio = (gz_b / raw_b * 100.0) if raw_b else 100.0
        print(
            f"  - {rel_name:28s}  raw={_fmt_size(raw_b):>9s}  "
            f"out={_fmt_size(gz_b):>9s} ({gz_b:,} B, {ratio:.1f}%)"
        )
    print(f"資料包總計：{_fmt_size(total_gz)} ({total_gz:,} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
