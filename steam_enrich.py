#!/usr/bin/env python3
"""Steam 官方免 Key 商店 API 元資料與標籤增量補齊工具（僅用 Python 3.12 標準庫）。

資料來源：
1. https://api.steampowered.com/IStoreService/GetTagList/v1/?language=tchinese
2. https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?input_json=...
"""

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
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = BASE_DIR / "data"
RAW_RSS_DIR: Path = DATA_DIR / "raw_rss"
DEFAULT_DB_PATH: Path = DATA_DIR / "indiegala.db"
STEAM_TAGS_CACHE_PATH: Path = DATA_DIR / "steam_tags.json"
STEAM_META_CACHE_PATH: Path = DATA_DIR / "steam_meta.json"

STEAM_TAG_LIST_URL: str = (
    "https://api.steampowered.com/IStoreService/GetTagList/v1/?language=tchinese"
)
STEAM_GET_ITEMS_URL: str = (
    "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
)

USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) IndiegalaPriceCompare/2.0"
)

# 排除前導零（如 00001_ig 內部包號），僅擷取 3~8 位有效候選 Steam AppID
CANDIDATE_APPID_RE: re.Pattern[str] = re.compile(r"^([1-9]\d{2,7})(?:_|$)")

# 若 GetTagList 離線或失敗時使用的內建繁中常見標籤對照備援表
FALLBACK_TAG_MAP: dict[int, str] = {
    9: "策略",
    19: "動作",
    21: "冒險",
    122: "角色扮演",
    128: "大型多人",
    492: "獨立",
    493: "搶先體驗",
    597: "休閒",
    599: "模擬",
    699: "競速",
    701: "運動",
    1621: "音樂",
    1625: "平台",
    1643: "建造",
    1645: "塔防",
    1646: "砍殺",
    1662: "生存",
    1663: "第一人稱射擊",
    1664: "解謎",
    1666: "卡牌遊戲",
    1667: "恐怖",
    1676: "即時策略",
    1677: "回合制",
    1684: "奇幻",
    1685: "合作",
    1687: "潛行",
    1695: "開放世界",
    1698: "點擊冒險",
    1716: "類 Rogue",
    1719: "歡樂",
    1721: "心理恐怖",
    1741: "回合制策略",
    1742: "劇情豐富",
    1743: "格鬥",
    1774: "射擊",
    3799: "視覺小說",
    3810: "沙盒",
    3814: "第三人稱射擊",
    3841: "單機合作",
    3843: "線上合作",
    3859: "多人",
    3871: "2D",
    3942: "科幻",
    3959: "輕度 Rogue",
    3964: "像素風格",
    3978: "生存恐怖",
    4085: "日本動畫",
    4106: "動作冒險",
    4166: "氛圍",
    4182: "單人",
    4191: "3D",
    4231: "動作角色扮演",
    4255: "清版射擊",
    4325: "回合制戰鬥",
    4434: "日系角色扮演",
    4486: "自選冒險體驗",
    4726: "可愛",
    4947: "愛情",
    5379: "2D 平台",
    5395: "3D 平台",
    6650: "裸露",
    6971: "多結局",
    7368: "單機多人",
    9130: "Hentai",
    9551: "戀愛模擬",
    12095: "色情內容",
    14139: "回合制戰術",
    42804: "動作類 Rogue",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tmp_path.write_bytes(raw)
    os.replace(tmp_path, path)


def _http_get_json(
    url: str,
    *,
    timeout: int = 30,
    retries: int = 3,
) -> dict[str, Any]:
    """帶 gzip 解壓、429 節流退避與指數重試的 HTTP GET JSON。"""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
    }

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                encoding = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_err = exc
            # 400 / 414 等請求大小或格式錯誤交由上層拆批處理，不浪費重試
            if exc.code in (400, 404, 414):
                raise
            if attempt < retries:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if exc.code == 429 and retry_after and retry_after.isdigit():
                    backoff = min(30.0, float(int(retry_after)))
                elif exc.code == 429:
                    backoff = 3.0 * (2**attempt)
                else:
                    backoff = 1.5 * (2**attempt)
                time.sleep(backoff)
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            gzip.BadGzipFile,
            ValueError,
        ) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * (2**attempt))

    raise RuntimeError(f"Steam API 請求失敗 ({url[:120]}...): {last_err}") from last_err


def extract_candidate_appid(game_id: str, drm: str = "") -> int | None:
    """從 IndieGala 商品 ID 與 DRM 判斷候選 Steam AppID。"""
    if drm and "steam" not in drm.lower():
        return None
    gid = (game_id or "").strip()
    m = CANDIDATE_APPID_RE.match(gid)
    if not m:
        return None
    return int(m.group(1))


def extract_candidate_appids_from_items(items: Iterable[dict[str, Any]]) -> list[int]:
    """從已解析的商品字典清單中抽取去重排序後的候選 Steam AppID 清單。"""
    found: set[int] = set()
    for item in items:
        drm = str(item.get("drm") or "")
        if "steam" not in drm.lower():
            continue
        aid = extract_candidate_appid(str(item.get("id") or ""), drm)
        if aid is not None:
            found.add(aid)
    return sorted(found)


def extract_candidate_appids_from_db(db_path: Path = DEFAULT_DB_PATH) -> list[int]:
    """從既有 SQLite 資料庫抽取候選 Steam AppID。"""
    if not db_path.is_file():
        return []
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT id, drm FROM games WHERE LOWER(drm) LIKE '%steam%'"
        ).fetchall()
    finally:
        conn.close()
    found: set[int] = set()
    for gid, drm in rows:
        aid = extract_candidate_appid(str(gid or ""), str(drm or ""))
        if aid is not None:
            found.add(aid)
    return sorted(found)


def extract_candidate_appids_from_rss(raw_dir: Path = RAW_RSS_DIR) -> list[int]:
    """從 data/raw_rss/page_*.xml 快取檔抽取候選 Steam AppID。"""
    xml_paths = sorted(raw_dir.glob("page_*.xml"))
    found: set[int] = set()
    for xp in xml_paths:
        root = ET.parse(xp).getroot()
        channel = root.find("channel")
        if channel is None:
            continue
        browse = channel.find("browse")
        item_elems = (
            browse.findall("item") if browse is not None else channel.findall("item")
        )
        for elem in item_elems:
            drm = " ".join((elem.findtext("drminfo") or "").split())
            if "steam" not in drm.lower():
                continue
            raw_id = (elem.findtext("id") or "").strip()
            if not raw_id:
                link = (elem.findtext("link") or "").strip()
                raw_id = link.rstrip("/").split("/")[-1].strip() if link else ""
            aid = extract_candidate_appid(raw_id, drm)
            if aid is not None:
                found.add(aid)
    return sorted(found)


def _fallback_tags_str_map() -> dict[str, str]:
    return {str(k): v for k, v in FALLBACK_TAG_MAP.items()}


def load_steam_tags(cache_path: Path = STEAM_TAGS_CACHE_PATH) -> dict[str, str]:
    """離線讀取 Steam 標籤繁中對照表；若無快取則使用內建備援表。"""
    merged = _fallback_tags_str_map()
    if cache_path.is_file() and cache_path.stat().st_size > 0:
        try:
            raw = json.loads(cache_path.read_text(encoding="utf-8"))
            tag_dict = raw.get("tags") if isinstance(raw, dict) and "tags" in raw else raw
            if isinstance(tag_dict, dict):
                for k, v in tag_dict.items():
                    if str(k).isdigit() and isinstance(v, str) and v.strip():
                        merged[str(k)] = v.strip()
        except (OSError, ValueError):
            pass
    return merged


def fetch_steam_tags(
    cache_path: Path = STEAM_TAGS_CACHE_PATH,
    *,
    use_cache: bool = True,
    refresh: bool = False,
) -> dict[str, str]:
    """抓取並快取 Steam 繁中標籤清單（失敗時退回快取或內建備援表）。"""
    if use_cache and not refresh and cache_path.is_file() and cache_path.stat().st_size > 0:
        cached = load_steam_tags(cache_path)
        if len(cached) >= len(FALLBACK_TAG_MAP) + 20:
            return cached

    try:
        data = _http_get_json(STEAM_TAG_LIST_URL, timeout=30, retries=3)
        raw_tags = data.get("response", {}).get("tags", [])
        tags_map = _fallback_tags_str_map()
        fetched_count = 0
        for entry in raw_tags:
            if not isinstance(entry, dict):
                continue
            tid = entry.get("tagid")
            name = (entry.get("name") or "").strip()
            if tid is not None and name:
                tags_map[str(int(tid))] = name
                fetched_count += 1
        if fetched_count > 0:
            _atomic_write_json(
                cache_path,
                {
                    "updated_at": _now_iso(),
                    "language": "tchinese",
                    "count": len(tags_map),
                    "tags": tags_map,
                },
            )
            print(f"Steam 繁中標籤對照表已更新：{fetched_count} 筆 -> {cache_path}")
            return tags_map
    except Exception as exc:  # noqa: BLE001
        print(
            f"[警告] Steam 標籤對照表抓取失敗 ({exc})，改用本機快取／內建備援表。",
            file=sys.stderr,
        )

    return load_steam_tags(cache_path)


def load_steam_meta_cache(
    cache_path: Path = STEAM_META_CACHE_PATH,
) -> tuple[dict[str, dict[str, Any]], str]:
    """讀取本機 data/steam_meta.json 快取，回傳 (items_by_appid_str, updated_at)。"""
    if not cache_path.is_file() or cache_path.stat().st_size == 0:
        return {}, ""
    try:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, ""

    if not isinstance(raw, dict):
        return {}, ""

    if isinstance(raw.get("items"), dict):
        items = {
            str(k): v for k, v in raw["items"].items() if isinstance(v, dict)
        }
        updated_at = str(raw.get("updated_at") or "")
        return items, updated_at

    # 相容頂層直接為 {appid_str: record} 之結構
    items = {
        str(k): v
        for k, v in raw.items()
        if str(k).isdigit() and isinstance(v, dict)
    }
    return items, ""


def save_steam_meta_cache(
    items: dict[str, dict[str, Any]],
    cache_path: Path = STEAM_META_CACHE_PATH,
    *,
    updated_at: str | None = None,
) -> str:
    """原子寫入 Steam 元資料快取檔。"""
    ts = updated_at or _now_iso()
    valid_count = sum(1 for v in items.values() if v.get("valid", True))
    payload = {
        "updated_at": ts,
        "total_cached": len(items),
        "valid_count": valid_count,
        "items": items,
    }
    _atomic_write_json(cache_path, payload)
    return ts


def _extract_named_list(raw_list: Any) -> list[str]:
    if not isinstance(raw_list, list):
        return []
    seen: set[str] = set()
    result: list[str] = []
    for entry in raw_list:
        if isinstance(entry, dict):
            name = html.unescape(str(entry.get("name") or "")).strip()
        else:
            name = html.unescape(str(entry or "")).strip()
        if name and name not in seen:
            seen.add(name)
            result.append(name)
    return result


def parse_store_item(
    raw_item: dict[str, Any],
    requested_appid: int | None = None,
) -> dict[str, Any]:
    """解析 IStoreBrowseService/GetItems 單筆 store_item 並過濾假 AppID。"""
    raw_id = raw_item.get("appid") or raw_item.get("id") or requested_appid or 0
    try:
        appid = int(raw_id)
    except (TypeError, ValueError):
        appid = int(requested_appid or 0)

    name_zh = html.unescape(str(raw_item.get("name") or "")).strip()
    basic_info = raw_item.get("basic_info")
    has_basic = isinstance(basic_info, dict) and bool(basic_info)
    visible = raw_item.get("visible")
    success = raw_item.get("success")

    # 假 AppID / 無效 ID 過濾：無名稱、回傳狀態失敗、或不可見且無基本資訊均標記 valid=False
    is_valid = bool(name_zh) and name_zh.lower() not in {"none", "null"}
    if success is not None and int(success) != 1:
        is_valid = False
    if visible is False and not has_basic:
        is_valid = False

    if not is_valid:
        return {
            "appid": appid,
            "valid": False,
        }

    bi = basic_info if isinstance(basic_info, dict) else {}
    publishers = _extract_named_list(bi.get("publishers"))
    developers = _extract_named_list(bi.get("developers"))
    raw_desc = html.unescape(str(bi.get("short_description") or ""))
    short_desc_zh = re.sub(r"\s+", " ", raw_desc).strip()

    reviews_obj = raw_item.get("reviews")
    summary: dict[str, Any] = {}
    if isinstance(reviews_obj, dict):
        if isinstance(reviews_obj.get("summary_filtered"), dict):
            summary = reviews_obj["summary_filtered"]
        elif isinstance(reviews_obj.get("summary_language_specific"), dict):
            summary = reviews_obj["summary_language_specific"]

    try:
        review_count = int(summary.get("review_count") or 0)
    except (TypeError, ValueError):
        review_count = 0

    raw_pct = summary.get("percent_positive")
    if review_count > 0 and raw_pct is not None:
        try:
            positive_pct: int | None = max(0, min(100, int(raw_pct)))
        except (TypeError, ValueError):
            positive_pct = None
    else:
        positive_pct = None

    try:
        review_score = int(summary.get("review_score") or 0)
    except (TypeError, ValueError):
        review_score = 0

    review_label = str(summary.get("review_score_label") or "").strip()

    # 擷取前 10 個不重複 tagid
    raw_tagids = raw_item.get("tagids")
    tagids: list[int] = []
    seen_tags: set[int] = set()
    if isinstance(raw_tagids, list) and raw_tagids:
        candidates = raw_tagids
    elif isinstance(raw_item.get("tags"), list):
        candidates = [
            t.get("tagid") for t in raw_item["tags"] if isinstance(t, dict)
        ]
    else:
        candidates = []

    for tid in candidates:
        try:
            tid_int = int(tid)
        except (TypeError, ValueError):
            continue
        if tid_int > 0 and tid_int not in seen_tags:
            seen_tags.add(tid_int)
            tagids.append(tid_int)
            if len(tagids) >= 10:
                break

    raw_type = raw_item.get("type")
    try:
        app_type: int | None = int(raw_type) if raw_type is not None else None
    except (TypeError, ValueError):
        app_type = None

    # 擷取 Steam 官方內容分級描述子 ID（去重保序；相容頂層、basic_info 與 content_descriptors.ids）
    raw_descriptors: Any = raw_item.get("content_descriptorids")
    if not isinstance(raw_descriptors, list):
        raw_descriptors = bi.get("content_descriptorids")
    if not isinstance(raw_descriptors, list):
        cd_obj = raw_item.get("content_descriptors")
        if isinstance(cd_obj, dict) and isinstance(cd_obj.get("ids"), list):
            raw_descriptors = cd_obj["ids"]
        else:
            raw_descriptors = []

    content_descriptorids: list[int] = []
    seen_descriptors: set[int] = set()
    for did in raw_descriptors:
        try:
            did_int = int(did)
        except (TypeError, ValueError):
            continue
        if did_int > 0 and did_int not in seen_descriptors:
            seen_descriptors.add(did_int)
            content_descriptorids.append(did_int)

    return {
        "appid": appid,
        "valid": True,
        "app_type": app_type,
        "name_zh": name_zh,
        "publishers": publishers,
        "developers": developers,
        "short_desc_zh": short_desc_zh,
        "review_count": review_count,
        "positive_pct": positive_pct,
        "review_score": review_score,
        "review_label": review_label,
        "tagids": tagids,
        "content_descriptorids": content_descriptorids,
    }


def fetch_items_batch(
    appids: list[int],
    *,
    timeout: int = 30,
    retries: int = 3,
) -> dict[str, dict[str, Any]]:
    """向 Valve IStoreBrowseService/GetItems 批次查詢 AppID；遇錯自動折半重試。"""
    if not appids:
        return {}

    payload = {
        "ids": [{"appid": int(aid)} for aid in appids],
        "context": {"language": "tchinese", "country_code": "TW"},
        "data_request": {
            "include_basic_info": True,
            "include_reviews": True,
            "include_tag_count": 10,
        },
    }
    encoded = urllib.parse.quote(
        json.dumps(payload, separators=(",", ":")),
        safe="",
    )
    url = f"{STEAM_GET_ITEMS_URL}?input_json={encoded}"

    try:
        data = _http_get_json(url, timeout=timeout, retries=retries)
    except Exception as exc:  # noqa: BLE001
        if len(appids) > 1:
            mid = len(appids) // 2
            print(
                f"[拆批重試] 批次 {len(appids)} 筆失敗 ({exc})，拆為 {mid} + {len(appids) - mid} 筆重試...",
                file=sys.stderr,
            )
            time.sleep(0.5)
            left = fetch_items_batch(appids[:mid], timeout=timeout, retries=retries)
            right = fetch_items_batch(appids[mid:], timeout=timeout, retries=retries)
            left.update(right)
            return left
        raise

    store_items = data.get("response", {}).get("store_items")
    if not isinstance(store_items, list):
        raise ValueError("Steam GetItems 回應缺少 response.store_items 陣列")

    results: dict[str, dict[str, Any]] = {}
    for raw_item in store_items:
        if not isinstance(raw_item, dict):
            continue
        parsed = parse_store_item(raw_item)
        if parsed["appid"] > 0:
            results[str(parsed["appid"])] = parsed

    # 若請求中某 appid 完全未被回傳，標記為無效避免重複浪費請求
    for aid in appids:
        key = str(aid)
        if key not in results:
            results[key] = {"appid": int(aid), "valid": False}

    return results


def enrich_steam_metadata(
    candidate_appids: Iterable[int],
    *,
    meta_cache_path: Path = STEAM_META_CACHE_PATH,
    tags_cache_path: Path = STEAM_TAGS_CACHE_PATH,
    batch_size: int = 100,
    workers: int = 4,
    refresh: bool = False,
    skip_network: bool = False,
    save_every: int = 10,
) -> tuple[dict[str, dict[str, Any]], dict[str, str], str]:
    """增量抓取並快取 Steam 元資料與繁中標籤。

    回傳 (steam_meta_by_appid_str, steam_tags_by_tagid_str, steam_updated_at)。
    """
    unique_appids = sorted({int(a) for a in candidate_appids if int(a) > 0})

    if skip_network:
        tags_map = load_steam_tags(tags_cache_path)
        meta_items, updated_at = load_steam_meta_cache(meta_cache_path)
        return meta_items, tags_map, updated_at

    tags_map = fetch_steam_tags(
        tags_cache_path,
        use_cache=not refresh,
        refresh=refresh,
    )
    meta_items, prev_updated_at = load_steam_meta_cache(meta_cache_path)

    if refresh:
        missing = unique_appids
    else:
        missing = [
            aid
            for aid in unique_appids
            if str(aid) not in meta_items
            or (
                meta_items[str(aid)].get("valid", True)
                and "app_type" not in meta_items[str(aid)]
            )
        ]

    if not missing:
        print(
            f"Steam 元資料快取已齊全：{len(unique_appids)} 個候選 AppID 全數命中快取（{meta_cache_path}）。"
        )
        return meta_items, tags_map, prev_updated_at or _now_iso()

    clamped_batch = max(1, min(100, int(batch_size)))
    clamped_workers = max(1, min(8, int(workers)))
    batches = [
        missing[i : i + clamped_batch]
        for i in range(0, len(missing), clamped_batch)
    ]

    print(
        f"開始增量抓取 Steam 元資料：待補 {len(missing)} / {len(unique_appids)} 個 AppID"
        f"（共 {len(batches)} 批，每批 {clamped_batch} 筆，{clamped_workers} 執行緒）..."
    )
    t0 = time.perf_counter()

    def _run_batch(batch_idx: int, batch_ids: list[int]) -> tuple[int, dict[str, dict[str, Any]]]:
        time.sleep(0.12)
        return batch_idx, fetch_items_batch(batch_ids, timeout=30, retries=3)

    completed_batches = 0
    failed_batches = 0
    fetched_total = 0
    valid_fetched = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=clamped_workers) as pool:
        future_map = {
            pool.submit(_run_batch, idx, batch): (idx, batch)
            for idx, batch in enumerate(batches, start=1)
        }
        for fut in concurrent.futures.as_completed(future_map):
            idx, batch = future_map[fut]
            try:
                _, batch_res = fut.result()
            except Exception as exc:  # noqa: BLE001
                failed_batches += 1
                print(
                    f"[警告] Steam 第 {idx}/{len(batches)} 批（{len(batch)} 筆）失敗：{exc}",
                    file=sys.stderr,
                )
                continue

            meta_items.update(batch_res)
            completed_batches += 1
            fetched_total += len(batch_res)
            valid_fetched += sum(1 for v in batch_res.values() if v.get("valid", True))

            if completed_batches % save_every == 0 or completed_batches == len(batches):
                save_steam_meta_cache(meta_items, meta_cache_path)
                elapsed = time.perf_counter() - t0
                print(
                    f"Steam 進度：{completed_batches}/{len(batches)} 批完成"
                    f"（已取 {fetched_total} 筆、有效 {valid_fetched} 筆，耗時 {elapsed:.1f}s）",
                    flush=True,
                )

    final_updated_at = save_steam_meta_cache(meta_items, meta_cache_path)
    total_valid = sum(
        1 for aid in unique_appids if meta_items.get(str(aid), {}).get("valid", False)
    )
    total_invalid = sum(
        1
        for aid in unique_appids
        if str(aid) in meta_items and not meta_items[str(aid)].get("valid", False)
    )
    print(
        f"Steam 元資料補齊完成：候選 {len(unique_appids)}、有效 {total_valid}、"
        f"過濾無效 {total_invalid}、失敗批數 {failed_batches}，"
        f"總耗時 {time.perf_counter() - t0:.1f}s。"
    )
    return meta_items, tags_map, final_updated_at


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="抓取並增量快取 Steam 官方商店繁中元資料、評價與標籤對照表"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"抽取候選 AppID 用的既有資料庫路徑（預設：{DEFAULT_DB_PATH}）",
    )
    parser.add_argument(
        "--raw-rss",
        type=Path,
        default=RAW_RSS_DIR,
        help=f"若資料庫不存在時改從 RSS 快取抽取候選 AppID（預設：{RAW_RSS_DIR}）",
    )
    parser.add_argument(
        "--meta-cache",
        type=Path,
        default=STEAM_META_CACHE_PATH,
        help=f"Steam 元資料快取檔路徑（預設：{STEAM_META_CACHE_PATH}）",
    )
    parser.add_argument(
        "--tags-cache",
        type=Path,
        default=STEAM_TAGS_CACHE_PATH,
        help=f"Steam 繁中標籤快取檔路徑（預設：{STEAM_TAGS_CACHE_PATH}）",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="單次 API 批次查詢 AppID 數（預設 100，最大 100）",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="併發執行緒數（預設 4）",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="忽略既有快取，重新抓取全部候選 AppID 與標籤",
    )
    parser.add_argument(
        "--tags-only",
        action="store_true",
        help="僅更新 Steam 繁中標籤對照表",
    )
    args = parser.parse_args(argv)

    if args.tags_only:
        fetch_steam_tags(args.tags_cache, use_cache=not args.refresh, refresh=args.refresh)
        return 0

    candidates = extract_candidate_appids_from_db(args.db)
    if not candidates:
        candidates = extract_candidate_appids_from_rss(args.raw_rss)
    if not candidates:
        print(
            "找不到任何候選 Steam AppID（請確認 data/indiegala.db 或 data/raw_rss/ 已存在）。",
            file=sys.stderr,
        )
        return 1

    enrich_steam_metadata(
        candidates,
        meta_cache_path=args.meta_cache,
        tags_cache_path=args.tags_cache,
        batch_size=args.batch_size,
        workers=args.workers,
        refresh=args.refresh,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
