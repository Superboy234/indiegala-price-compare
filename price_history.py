#!/usr/bin/env python3
"""IndieGala 歷史價格與史低追蹤引擎（僅使用 Python 3.12 標準庫）。

核心特色：
- 零汙染事件驅動壓縮：僅在價格、史低幣別或美區實價有實際變動時寫入走勢點位，
  未變動的日子僅更新 last_day，供前端水平延伸至最新追蹤日 days[-1]。
- 同日重跑完全冪等：同一 UTC 日期重複建庫不重複增加天數、不覆蓋前一日 prev_usd、
  且不丟失當日破新史低（new_low）或今日降價（dropped）標記。
- 永久雲端延續：支援從 GitHub Pages 既有的 price_history.json.gz 還原落盤，
  404 或網路異常時安全回傳 False 不中斷建庫流程。
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR: Path = Path(__file__).resolve().parent
DEFAULT_HISTORY_PATH: Path = BASE_DIR / "data" / "price_history.json"
DEFAULT_PAGES_HISTORY_URL: str = (
    "https://superboy234.github.io/indiegala-price-compare/data/price_history.json.gz"
)
HISTORY_SCHEMA_VERSION: int = 1
PRICE_EPSILON: float = 0.005

VALID_HIST_STATUSES: frozenset[str] = frozenset(
    {"new_low", "dropped", "at_low", "normal", "baseline"}
)

USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) IndiegalaPriceCompare/1.0"
)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def _compact_num(value: Any, *, ndigits: int | None = 4) -> int | float | None:
    """將數值精簡為最緊湊 JSON 表示（整數浮點轉 int，不損精度）。"""
    if value is None:
        return None
    fval = float(value)
    if ndigits is not None:
        fval = round(fval, ndigits)
    if fval.is_integer():
        return int(fval)
    return fval


def _to_float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        fval = float(value)
    except (TypeError, ValueError):
        return None
    if fval != fval:  # NaN guard
        return None
    return fval


def _round_price(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 4)


def _normalize_pts(raw_pts: Any, max_day_idx: int) -> list[list[Any]]:
    """將走勢點位正規化為 [[day_idx, best_usd, best_cur, usd_final], ...]。"""
    if not isinstance(raw_pts, list):
        return []
    result: list[list[Any]] = []
    for pt in raw_pts:
        if not isinstance(pt, (list, tuple)) or len(pt) < 3:
            continue
        try:
            d_idx = int(pt[0])
        except (TypeError, ValueError):
            continue
        if d_idx < 0 or (max_day_idx >= 0 and d_idx > max_day_idx):
            continue
        best_usd = _to_float_or_none(pt[1])
        if best_usd is None or best_usd < 0:
            continue
        best_cur = str(pt[2] or "USD").strip().upper() or "USD"
        us_val = _to_float_or_none(pt[3]) if len(pt) > 3 else None
        if us_val is not None and us_val < 0:
            us_val = None
        result.append(
            [
                d_idx,
                _round_price(best_usd),
                best_cur,
                _round_price(us_val),
            ]
        )
    # 依 day_idx 嚴格遞增去重（同日保留最後一筆）
    dedup: dict[int, list[Any]] = {}
    for pt in result:
        dedup[pt[0]] = pt
    return [dedup[k] for k in sorted(dedup)]


def create_empty_history(*, updated_at: str | None = None) -> dict[str, Any]:
    """建立空白標準歷史價格結構。"""
    return {
        "v": HISTORY_SCHEMA_VERSION,
        "updated_at": updated_at or "",
        "days": [],
        "games": {},
    }


def normalize_history_payload(payload: Any) -> dict[str, Any]:
    """將標準物件格式或緊湊 .gz 陣列格式統一正規化為標準歷史物件。"""
    if not isinstance(payload, dict):
        raise ValueError("歷史價格資料格式錯誤：頂層必須為物件")

    raw_days = payload.get("days")
    raw_games = payload.get("games")
    if not isinstance(raw_days, list) or not isinstance(raw_games, dict):
        raise ValueError("歷史價格資料格式錯誤：缺少 days 或 games 欄位")

    days: list[str] = [str(d).strip() for d in raw_days if str(d).strip()]
    max_day_idx = len(days) - 1
    latest_day = days[-1] if days else None
    prev_default_day = days[-2] if len(days) >= 2 else None
    updated_at = str(payload.get("updated_at") or "").strip()

    games: dict[str, dict[str, Any]] = {}
    for raw_gid, raw_entry in raw_games.items():
        gid = str(raw_gid).strip()
        if not gid:
            continue

        if isinstance(raw_entry, dict):
            pts = _normalize_pts(raw_entry.get("pts"), max_day_idx)
            lo_usd = _round_price(_to_float_or_none(raw_entry.get("lo_usd")))
            lo_cur = str(raw_entry.get("lo_cur") or "").strip().upper()
            lo_date = str(raw_entry.get("lo_date") or "").strip()
            us_lo = _round_price(_to_float_or_none(raw_entry.get("us_lo")))
            prev_usd = _round_price(_to_float_or_none(raw_entry.get("prev_usd")))
            raw_prev_day = raw_entry.get("prev_day")
            prev_day = (
                str(raw_prev_day).strip()
                if raw_prev_day not in (None, "")
                else None
            )
            last_usd = _round_price(_to_float_or_none(raw_entry.get("last_usd")))
            raw_last_day = raw_entry.get("last_day")
            last_day = (
                str(raw_last_day).strip()
                if raw_last_day not in (None, "")
                else None
            )
        elif isinstance(raw_entry, (list, tuple)) and len(raw_entry) >= 6:
            # 還原緊湊匯出格式：[lo_usd, lo_cur, lo_date, us_lo, prev_usd, pts]
            lo_usd = _round_price(_to_float_or_none(raw_entry[0]))
            lo_cur = str(raw_entry[1] or "").strip().upper()
            lo_date = str(raw_entry[2] or "").strip()
            us_lo = _round_price(_to_float_or_none(raw_entry[3]))
            prev_usd = _round_price(_to_float_or_none(raw_entry[4]))
            pts = _normalize_pts(raw_entry[5], max_day_idx)
            last_usd = pts[-1][1] if pts else lo_usd
            last_day = latest_day if latest_day else (days[pts[-1][0]] if pts else None)
            prev_day = prev_default_day if prev_usd is not None else None
        else:
            continue

        # 補齊可能缺漏的摘要欄位
        if pts:
            if last_usd is None:
                last_usd = pts[-1][1]
            if last_day is None and days:
                last_day = days[pts[-1][0]]
            if lo_usd is None:
                lo_pt = min(pts, key=lambda p: (p[1], p[0]))
                lo_usd = lo_pt[1]
                lo_cur = lo_cur or lo_pt[2]
                lo_date = lo_date or (days[lo_pt[0]] if days else "")
            if us_lo is None:
                us_vals = [p[3] for p in pts if p[3] is not None]
                if us_vals:
                    us_lo = min(us_vals)

        if lo_usd is None and not pts:
            continue

        games[gid] = {
            "lo_usd": lo_usd,
            "lo_cur": lo_cur or "USD",
            "lo_date": lo_date,
            "us_lo": us_lo,
            "prev_usd": prev_usd,
            "prev_day": prev_day,
            "last_usd": last_usd if last_usd is not None else lo_usd,
            "last_day": last_day,
            "pts": pts,
        }

    return {
        "v": HISTORY_SCHEMA_VERSION,
        "updated_at": updated_at,
        "days": days,
        "games": games,
    }


def load_history(path: Path = DEFAULT_HISTORY_PATH) -> dict[str, Any]:
    """載入本機歷史價格 JSON；不存在、空檔或損毀時回傳乾淨空結構。"""
    target = Path(path)
    if not target.is_file() or target.stat().st_size == 0:
        return create_empty_history()
    try:
        raw = target.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        parsed = json.loads(raw.decode("utf-8"))
        return normalize_history_payload(parsed)
    except (OSError, gzip.BadGzipFile, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"[警告] 讀取歷史價格檔失敗 ({target}: {exc})，改採全新基準重建。", file=sys.stderr)
        return create_empty_history()


def save_history(history: dict[str, Any], path: Path = DEFAULT_HISTORY_PATH) -> int:
    """以原子寫入保存標準歷史價格 JSON，回傳寫入位元組數。"""
    normalized = normalize_history_payload(history)
    raw = json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    _atomic_write_bytes(Path(path), raw)
    return len(raw)


def _extract_effective_price(row: dict[str, Any]) -> tuple[float | None, str, float | None, bool]:
    """自遊戲列萃取 (best_usd, best_cur, usd_final, on_sale)。"""
    raw_best_usd = row.get("best_major_usd")
    if raw_best_usd is None and "best_usd" in row:
        raw_best_usd = row.get("best_usd")
    best_major_usd = _to_float_or_none(raw_best_usd)
    usd_final = _to_float_or_none(row.get("usd_final"))

    if best_major_usd is not None and best_major_usd >= 0:
        best_usd = _round_price(best_major_usd)
        raw_cur = row.get("best_major_currency")
        if not raw_cur and "best_cur" in row:
            raw_cur = row.get("best_cur")
        best_cur = str(raw_cur or "").strip().upper() or "USD"
    elif usd_final is not None and usd_final >= 0:
        best_usd = _round_price(usd_final)
        best_cur = "USD"
    else:
        return None, "", None, False

    clean_usd_final = _round_price(usd_final) if (usd_final is not None and usd_final >= 0) else None
    on_sale = bool(row.get("on_sale", False))
    return best_usd, best_cur, clean_usd_final, on_sale


def _should_append_point(
    last_pt: list[Any],
    best_usd: float,
    best_cur: str,
    usd_final: float | None,
) -> bool:
    """事件驅動壓縮判定：任一維度超過閾值或幣別切換即寫入新點。"""
    last_best = float(last_pt[1])
    last_cur = str(last_pt[2])
    last_us = last_pt[3] if len(last_pt) > 3 else None

    if abs(best_usd - last_best) >= PRICE_EPSILON:
        return True
    if best_cur != last_cur:
        return True
    if (usd_final is None) != (last_us is None):
        return True
    if usd_final is not None and last_us is not None:
        if abs(usd_final - float(last_us)) >= PRICE_EPSILON:
            return True
    return False


def update_history(
    history: dict[str, Any] | None,
    snapshot_date: str,
    game_rows: Iterable[dict[str, Any]],
    *,
    updated_at: str | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """以事件驅動壓縮與同日冪等演算法更新歷史價格紀錄。

    Args:
        history: 既有歷史價格物件（None 或空字典將建立新基準）。
        snapshot_date: UTC 快照日期字串（YYYY-MM-DD）。
        game_rows: 本次掃描之遊戲列迭代器（每列需含 id、best_major_usd、
            best_major_currency、usd_final、on_sale）。
        updated_at: ISO 8601 UTC 更新時間字串（省略則取目前 UTC 時間）。

    Returns:
        (updated_history, summaries_by_game_id)
    """
    snap_date = str(snapshot_date or "").strip()
    if not snap_date:
        snap_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    now_iso = updated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if history is None or not history:
        base = create_empty_history(updated_at=now_iso)
    else:
        base = normalize_history_payload(history)

    days: list[str] = list(base["days"])
    if snap_date in days:
        day_idx = days.index(snap_date)
    else:
        day_idx = len(days)
        days.append(snap_date)

    # 淺拷貝 games 字典，保留暫時未出現於今日快照的既有遊戲歷史
    games_map: dict[str, dict[str, Any]] = {}
    for gid, entry in base["games"].items():
        games_map[gid] = {
            "lo_usd": entry["lo_usd"],
            "lo_cur": entry["lo_cur"],
            "lo_date": entry["lo_date"],
            "us_lo": entry["us_lo"],
            "prev_usd": entry["prev_usd"],
            "prev_day": entry["prev_day"],
            "last_usd": entry["last_usd"],
            "last_day": entry["last_day"],
            "pts": [list(pt) for pt in entry["pts"]],
        }

    summaries: dict[str, dict[str, Any]] = {}

    for row in game_rows:
        gid = str(row.get("id") or "").strip()
        if not gid:
            continue

        best_usd, best_cur, usd_final, on_sale = _extract_effective_price(row)
        if best_usd is None:
            continue

        existing = games_map.get(gid)

        # 全新遊戲（首次收錄）
        if existing is None:
            pts = [[day_idx, best_usd, best_cur, usd_final]]
            new_entry = {
                "lo_usd": best_usd,
                "lo_cur": best_cur,
                "lo_date": snap_date,
                "us_lo": usd_final,
                "prev_usd": None,
                "prev_day": None,
                "last_usd": best_usd,
                "last_day": snap_date,
                "pts": pts,
            }
            games_map[gid] = new_entry
            summaries[gid] = {
                "hist_low_usd": best_usd,
                "hist_low_cur": best_cur,
                "hist_low_date": snap_date,
                "us_low_usd": usd_final,
                "prev_best_usd": None,
                "price_drop_usd": 0.0,
                "price_drop_pct": 0.0,
                "hist_status": "baseline",
                "pts": pts,
            }
            continue

        same_day = existing["last_day"] == snap_date
        pts: list[list[Any]] = [list(pt) for pt in existing["pts"]]

        # 同日重跑：先剝除今日點位，以昨日為止之狀態重新計算，確保完全冪等不丟失降價/破史低狀態
        if same_day:
            prior_pts = [pt for pt in pts if pt[0] != day_idx]
            if not prior_pts and existing["prev_usd"] is None:
                # 首次收錄當日重跑：覆寫基準點並維持 baseline
                new_pts = [[day_idx, best_usd, best_cur, usd_final]]
                new_entry = {
                    "lo_usd": best_usd,
                    "lo_cur": best_cur,
                    "lo_date": snap_date,
                    "us_lo": usd_final,
                    "prev_usd": None,
                    "prev_day": None,
                    "last_usd": best_usd,
                    "last_day": snap_date,
                    "pts": new_pts,
                }
                games_map[gid] = new_entry
                summaries[gid] = {
                    "hist_low_usd": best_usd,
                    "hist_low_cur": best_cur,
                    "hist_low_date": snap_date,
                    "us_low_usd": usd_final,
                    "prev_best_usd": None,
                    "price_drop_usd": 0.0,
                    "price_drop_pct": 0.0,
                    "hist_status": "baseline",
                    "pts": new_pts,
                }
                continue

            # 還原昨日為止之基準（保留 prev_usd / prev_day 不被同日重跑覆蓋）
            pts = prior_pts
            prev_usd = existing["prev_usd"]
            prev_day = existing["prev_day"]
            if prev_usd is None and prior_pts:
                prev_usd = float(prior_pts[-1][1])
                prev_day = days[prior_pts[-1][0]]

            if prior_pts:
                lo_pt = min(prior_pts, key=lambda p: (p[1], p[0]))
                prior_lo_usd = float(lo_pt[1])
                prior_lo_cur = str(lo_pt[2])
                prior_lo_date = days[lo_pt[0]]
                # 防禦：若外部檔案原存有早於今日且更低之 lo_usd
                if (
                    existing["lo_usd"] is not None
                    and existing["lo_date"]
                    and existing["lo_date"] != snap_date
                    and float(existing["lo_usd"]) < prior_lo_usd
                ):
                    prior_lo_usd = float(existing["lo_usd"])
                    prior_lo_cur = existing["lo_cur"]
                    prior_lo_date = existing["lo_date"]
                prior_us_vals = [float(p[3]) for p in prior_pts if p[3] is not None]
                prior_us_lo = min(prior_us_vals) if prior_us_vals else None
            else:
                prior_lo_usd = float(prev_usd if prev_usd is not None else existing["lo_usd"])
                prior_lo_cur = existing["lo_cur"]
                prior_lo_date = prev_day or existing["lo_date"]
                prior_us_lo = existing["us_lo"]
        else:
            # 跨日新快照
            prior_lo_usd = float(existing["lo_usd"])
            prior_lo_cur = existing["lo_cur"]
            prior_lo_date = existing["lo_date"]
            prior_us_lo = existing["us_lo"]
            prev_usd = float(existing["last_usd"])
            prev_day = existing["last_day"]

        # 計算與前一次追蹤日之漲跌
        if prev_usd is not None:
            drop_usd = max(0.0, round(prev_usd - best_usd, 4))
            drop_pct = (
                round((drop_usd / prev_usd) * 100.0, 1)
                if prev_usd > 0 and drop_usd > 0
                else 0.0
            )
        else:
            drop_usd = 0.0
            drop_pct = 0.0

        # 狀態判定（容許 PRICE_EPSILON = 0.005 浮點誤差）
        if best_usd < prior_lo_usd - PRICE_EPSILON:
            hist_status = "new_low"
            new_lo_usd = best_usd
            new_lo_cur = best_cur
            new_lo_date = snap_date
        else:
            new_lo_usd = prior_lo_usd
            new_lo_cur = prior_lo_cur
            new_lo_date = prior_lo_date
            if drop_usd >= 0.01 and drop_pct >= 1.0:
                hist_status = "dropped"
            elif abs(best_usd - prior_lo_usd) <= PRICE_EPSILON and on_sale:
                hist_status = "at_low"
            else:
                hist_status = "normal"

        # 美區史低更新
        if usd_final is not None:
            new_us_lo = (
                usd_final
                if (prior_us_lo is None or usd_final < prior_us_lo)
                else prior_us_lo
            )
        else:
            new_us_lo = prior_us_lo

        # 事件驅動記錄 pts
        if not pts or _should_append_point(pts[-1], best_usd, best_cur, usd_final):
            pts.append([day_idx, best_usd, best_cur, usd_final])

        games_map[gid] = {
            "lo_usd": new_lo_usd,
            "lo_cur": new_lo_cur,
            "lo_date": new_lo_date,
            "us_lo": new_us_lo,
            "prev_usd": prev_usd,
            "prev_day": prev_day,
            "last_usd": best_usd,
            "last_day": snap_date,
            "pts": pts,
        }
        summaries[gid] = {
            "hist_low_usd": new_lo_usd,
            "hist_low_cur": new_lo_cur,
            "hist_low_date": new_lo_date,
            "us_low_usd": new_us_lo,
            "prev_best_usd": prev_usd,
            "price_drop_usd": drop_usd,
            "price_drop_pct": drop_pct,
            "hist_status": hist_status,
            "pts": pts,
        }

    updated_history = {
        "v": HISTORY_SCHEMA_VERSION,
        "updated_at": now_iso,
        "days": days,
        "games": games_map,
    }
    return updated_history, summaries


def build_history_export_payload(history: dict[str, Any]) -> dict[str, Any]:
    """將標準歷史物件轉為前端與雲端延續用之緊湊結構。

    輸出格式：
    {
      "v": 1,
      "updated_at": "...",
      "days": ["YYYY-MM-DD", ...],
      "games": {
        "<game_id>": [lo_usd, lo_cur, lo_date, us_lo, prev_usd, pts]
      }
    }
    """
    normalized = normalize_history_payload(history)
    compact_games: dict[str, list[Any]] = {}
    for gid in sorted(normalized["games"]):
        entry = normalized["games"][gid]
        compact_pts = [
            [
                int(pt[0]),
                _compact_num(pt[1], ndigits=4),
                str(pt[2]),
                _compact_num(pt[3], ndigits=4),
            ]
            for pt in entry["pts"]
        ]
        compact_games[gid] = [
            _compact_num(entry["lo_usd"], ndigits=4),
            str(entry["lo_cur"]),
            str(entry["lo_date"]),
            _compact_num(entry["us_lo"], ndigits=4),
            _compact_num(entry["prev_usd"], ndigits=4),
            compact_pts,
        ]
    return {
        "v": HISTORY_SCHEMA_VERSION,
        "updated_at": normalized["updated_at"],
        "days": normalized["days"],
        "games": compact_games,
    }


def export_history_gz(history: dict[str, Any], out_path: Path) -> tuple[int, int]:
    """將歷史價格輸出為緊湊 price_history.json.gz（compresslevel=9），回傳 (raw_bytes, gz_bytes)。"""
    payload = build_history_export_payload(history)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    _atomic_write_bytes(Path(out_path), compressed)
    return len(raw), len(compressed)


def seed_history_from_url(
    url: str,
    target_path: Path = DEFAULT_HISTORY_PATH,
    *,
    timeout: int = 30,
) -> bool:
    """從遠端 URL（例如 GitHub Pages 的 price_history.json.gz）下載並解壓落盤為標準歷史檔。

    若遠端回傳 404、網路異常或內容格式不符，均安全回傳 False 不中斷流程。
    """
    clean_url = (url or "").strip()
    if not clean_url:
        return False

    req = urllib.request.Request(
        clean_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Encoding": "gzip",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            encoding = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
        parsed = json.loads(raw.decode("utf-8"))
        normalized = normalize_history_payload(parsed)
        if not normalized["days"]:
            return False
        save_history(normalized, Path(target_path))
        return True
    except (
        urllib.error.HTTPError,
        urllib.error.URLError,
        TimeoutError,
        OSError,
        gzip.BadGzipFile,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValueError,
    ):
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="IndieGala 歷史價格檔案管理與雲端延續工具"
    )
    parser.add_argument(
        "--seed-url",
        type=str,
        default=None,
        help="嘗試從指定 URL 下載既有 price_history.json.gz 並解壓落盤（404 安全略過）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_HISTORY_PATH,
        help=f"本機歷史 JSON 路徑（預設：{DEFAULT_HISTORY_PATH}）",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="即使目標檔已存在仍強制以 --seed-url 覆寫",
    )
    args = parser.parse_args(argv)

    if args.seed_url:
        target = Path(args.out)
        if target.is_file() and target.stat().st_size > 0 and not args.force:
            hist = load_history(target)
            print(
                f"本機已存在歷史價格檔：{target}（已追蹤 {len(hist['days'])} 天、"
                f"{len(hist['games'])} 款遊戲），略過遠端 seed。"
            )
            return 0
        ok = seed_history_from_url(args.seed_url, target)
        if ok:
            hist = load_history(target)
            print(
                f"已從 {args.seed_url} 延續歷史價格至 {target}（已追蹤 {len(hist['days'])} 天、"
                f"{len(hist['games'])} 款遊戲，區間 {hist['days'][0]} ~ {hist['days'][-1]}）。"
            )
        else:
            print(
                f"遠端尚無既有歷史價格檔或下載略過（{args.seed_url}），本次將建立全新 Day 1 基準。"
            )
        return 0

    hist = load_history(args.out)
    print(
        f"歷史價格檔狀態：{args.out}（{len(hist['days'])} 天、{len(hist['games'])} 款遊戲）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
