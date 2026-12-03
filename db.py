"""SQLite 資料庫存取與查詢層（僅使用 Python 3.12 標準庫）。"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlsplit

from currency_map import CURRENCY_MAP, DEFAULT_SELECTED_CURRENCIES

DEFAULT_DB_PATH: Path = Path(__file__).resolve().parent / "data" / "indiegala.db"

EXPORT_MAX_ROWS: int = 20000
MAX_GAME_IDS: int = 500

_ALLOWED_MODES: frozenset[str] = frozenset({"multi", "single"})
_ALLOWED_ORDERS: frozenset[str] = frozenset({"asc", "desc"})
ALLOWED_CONTENT_TYPES: frozenset[str] = frozenset({"all", "game", "dlc"})
ALLOWED_NSFW_MODES: frozenset[str] = frozenset({"all", "sfw", "nsfw"})
ALLOWED_PRICE_TRENDS: frozenset[str] = frozenset(
    {"all", "any_drop", "new_low", "dropped", "at_low"}
)
NSFW_CONTENT_DESCRIPTOR_IDS: frozenset[int] = frozenset({3, 4})
NSFW_STRONG_TAG_IDS: frozenset[int] = frozenset({9130, 24904, 5611})
NSFW_COMBO_TAG_IDS: frozenset[int] = frozenset({6650, 12095})
ALLOWED_SORTS: frozenset[str] = frozenset(
    {
        "ratio",
        "target_usd",
        "save_usd",
        "usd_final",
        "usd_discount_pct",
        "twd_final",
        "home_final",
        "title",
        "review_pct",
        "review_count",
        "value_score",
        "price_drop_pct",
    }
)
_ALLOWED_SORTS: frozenset[str] = ALLOWED_SORTS

_FTS_TOKEN_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
_ISO_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")

_MAX_LINK_INPUT_LEN = 2048
_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_DANGEROUS_SCHEME_RE = re.compile(
    r"(?:javascript|data|vbscript|file|blob|about)\s*:",
    re.IGNORECASE,
)
_SHORTCUT_STEAM_RE = re.compile(r"^steam:([1-9]\d{0,7})$", re.IGNORECASE)
_SHORTCUT_IG_RE = re.compile(r"^ig:([A-Za-z0-9][A-Za-z0-9_-]{0,63})$", re.IGNORECASE)
_SAFE_GAME_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_CANDIDATE_STEAM_APPID_PREFIX_RE = re.compile(r"^([1-9]\d{2,7})(?:$|_)")
_STEAM_PROTOCOL_RE = re.compile(
    r"^steam://(?:store|run|rungameid|nav/games/details)/([1-9]\d{0,7})(?:[/?#]|$)",
    re.IGNORECASE,
)
_INDIEGALA_PATH_RE = re.compile(
    r"^/store/(?:game|product)/([^/?#]+)/([^/?#]+)(?:/|$)",
    re.IGNORECASE,
)
_STEAM_STORE_PATH_RE = re.compile(
    r"^/(?:agecheck/)?app/([1-9]\d{0,7})(?:/([^/?#]*))?(?:/|$)",
    re.IGNORECASE,
)
_STEAM_COMMUNITY_PATH_RE = re.compile(
    r"^/(?:app|games)/([1-9]\d{0,7})(?:/|$)",
    re.IGNORECASE,
)
_APP_PATH_RE = re.compile(r"^/app/([1-9]\d{0,7})(?:/|$)", re.IGNORECASE)
_STEAMGRIDDB_PATH_RE = re.compile(r"^/steam/([1-9]\d{0,7})(?:/|$)", re.IGNORECASE)
_GGDEALS_PATH_RE = re.compile(
    r"^/(?:[a-z]{2}/)?(?:game|dlc)/([^/?#]+)(?:/|$)",
    re.IGNORECASE,
)
_ITAD_PATH_RE = re.compile(r"^/game/([^/?#]+)(?:/|$)", re.IGNORECASE)
_POSITIVE_APPID_RE = re.compile(r"^[1-9]\d{0,7}$")

_STEAM_RESERVED_SEGMENTS: frozenset[str] = frozenset(
    {
        "",
        "discussions",
        "reviews",
        "announcements",
        "news",
        "events",
        "images",
        "videos",
        "workshop",
        "broadcasts",
        "guides",
        "sub",
        "bundle",
        "subs",
        "charts",
        "info",
    }
)

_LINK_CANDIDATE_RE = re.compile(
    r"(?:https?|steam)://[^\s<>\"'`\u3000\u3001\u3002\uff0c\uff01\uff1f\uff08\uff09\u3010\u3011\u300c\u300d\u300e\u300f]+"
    r"|(?:www\.)?(?:indiegala\.com|store\.steampowered\.com|steamcommunity\.com|steamdb\.info"
    r"|protondb\.com|steamcharts\.com|steamgriddb\.com|pcgamingwiki\.com|gg\.deals|isthereanydeal\.com)"
    r"/[^\s<>\"'`\u3000\u3001\u3002\uff0c\uff01\uff1f\uff08\uff09\u3010\u3011\u300c\u300d\u300e\u300f]+",
    re.IGNORECASE,
)
_BARE_HOST_DISALLOWED_LEFT_RE = re.compile(r"[A-Za-z0-9._@/\\-]")
_TRAILING_PUNCT_CHARS = ".,;:!?)}\\]>'\"，。！？）】》」』、"


def _slug_to_keywords(slug: str) -> str:
    """將商店網址 slug 安全轉換為乾淨搜尋關鍵字（與前端 slugToKeywords 規則一致）。"""
    if not slug:
        return ""
    try:
        decoded = unquote(str(slug))
    except Exception:  # noqa: BLE001
        decoded = str(slug)
    cleaned = re.sub(r"[-_+/]+", " ", decoded)
    cleaned = re.sub(r"[^\w\s]", " ", cleaned, flags=re.UNICODE)
    cleaned = re.sub(r"_+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:120]


def _extract_candidate_steam_appid(game_id: str) -> int | None:
    """若 IndieGala 商品 ID 以 3–8 位正整數開頭（非前導 0），擷取候選 Steam AppID。"""
    m = _CANDIDATE_STEAM_APPID_PREFIX_RE.match(game_id)
    if not m:
        return None
    return int(m.group(1))


def _parse_single_link_token(raw_token: str) -> dict[str, Any] | None:
    """解析單一已抽出的候選連結字串，嚴格白名單驗證協定與網域。"""
    token = raw_token.rstrip(_TRAILING_PUNCT_CHARS)
    if not token:
        return None

    low_token = token.lower()
    if low_token.startswith("steam://"):
        m = _STEAM_PROTOCOL_RE.match(token)
        if not m:
            return None
        appid = int(m.group(1))
        return {
            "source": "steam",
            "source_label": "Steam",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": "",
            "canonical_query": f"steam:{appid}",
            "raw_url": token,
        }

    if low_token.startswith(("http://", "https://")):
        url_for_parse = token
    elif "://" in token:
        return None
    else:
        url_for_parse = f"https://{token}"

    try:
        parts = urlsplit(url_for_parse)
    except ValueError:
        return None

    scheme = (parts.scheme or "").lower()
    if scheme not in {"http", "https"}:
        return None
    if parts.username or parts.password:
        return None

    host = (parts.hostname or "").lower()
    if not host:
        return None
    path = parts.path or ""

    # 1. IndieGala
    if host in {"indiegala.com", "www.indiegala.com"}:
        m = _INDIEGALA_PATH_RE.match(path)
        if not m:
            return None
        slug_raw = m.group(1)
        try:
            gid = unquote(m.group(2)).strip()
        except Exception:  # noqa: BLE001
            gid = m.group(2).strip()
        if not _SAFE_GAME_ID_RE.fullmatch(gid):
            return None
        cand_appid = _extract_candidate_steam_appid(gid)
        kw = _slug_to_keywords(slug_raw)
        return {
            "source": "indiegala",
            "source_label": "IndieGala",
            "mode": "game_id",
            "game_id": gid,
            "steam_appid": cand_appid,
            "fallback_keywords": kw,
            "canonical_query": f"ig:{gid}",
            "raw_url": token,
        }

    # 2. Steam Store
    if host == "store.steampowered.com":
        m = _STEAM_STORE_PATH_RE.match(path)
        if not m:
            return None
        appid = int(m.group(1))
        slug_seg = m.group(2) or ""
        kw = ""
        if slug_seg and slug_seg.strip().lower() not in _STEAM_RESERVED_SEGMENTS:
            kw = _slug_to_keywords(slug_seg)
        return {
            "source": "steam",
            "source_label": "Steam",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": kw,
            "canonical_query": f"steam:{appid}",
            "raw_url": token,
        }

    # 3. Steam Community
    if host in {"steamcommunity.com", "www.steamcommunity.com"}:
        m = _STEAM_COMMUNITY_PATH_RE.match(path)
        if not m:
            return None
        appid = int(m.group(1))
        return {
            "source": "steam",
            "source_label": "Steam",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": "",
            "canonical_query": f"steam:{appid}",
            "raw_url": token,
        }

    # 4. SteamDB
    if host in {"steamdb.info", "www.steamdb.info"}:
        m = _APP_PATH_RE.match(path)
        if not m:
            return None
        appid = int(m.group(1))
        return {
            "source": "steamdb",
            "source_label": "SteamDB",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": "",
            "canonical_query": f"steam:{appid}",
            "raw_url": token,
        }

    # 5. ProtonDB
    if host in {"protondb.com", "www.protondb.com"}:
        m = _APP_PATH_RE.match(path)
        if not m:
            return None
        appid = int(m.group(1))
        return {
            "source": "protondb",
            "source_label": "ProtonDB",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": "",
            "canonical_query": f"steam:{appid}",
            "raw_url": token,
        }

    # 6. SteamCharts
    if host in {"steamcharts.com", "www.steamcharts.com"}:
        m = _APP_PATH_RE.match(path)
        if not m:
            return None
        appid = int(m.group(1))
        return {
            "source": "steamcharts",
            "source_label": "SteamCharts",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": "",
            "canonical_query": f"steam:{appid}",
            "raw_url": token,
        }

    # 7. SteamGridDB
    if host in {"steamgriddb.com", "www.steamgriddb.com"}:
        m = _STEAMGRIDDB_PATH_RE.match(path)
        if not m:
            return None
        appid = int(m.group(1))
        return {
            "source": "steamgriddb",
            "source_label": "SteamGridDB",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": "",
            "canonical_query": f"steam:{appid}",
            "raw_url": token,
        }

    # 8. PCGamingWiki
    if host in {"pcgamingwiki.com", "www.pcgamingwiki.com"}:
        if path.lower() != "/api/appid.php":
            return None
        qs = parse_qs(parts.query, keep_blank_values=False)
        raw_appid = (qs.get("appid") or [""])[0].strip()
        if not _POSITIVE_APPID_RE.fullmatch(raw_appid):
            return None
        appid = int(raw_appid)
        return {
            "source": "pcgamingwiki",
            "source_label": "PCGamingWiki",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": "",
            "canonical_query": f"steam:{appid}",
            "raw_url": token,
        }

    # 9. GG.deals
    if host in {"gg.deals", "www.gg.deals"}:
        m = _GGDEALS_PATH_RE.match(path)
        if not m:
            return None
        kw = _slug_to_keywords(m.group(1))
        if not kw:
            return None
        return {
            "source": "ggdeals",
            "source_label": "GG.deals",
            "mode": "slug",
            "game_id": None,
            "steam_appid": None,
            "fallback_keywords": kw,
            "canonical_query": kw,
            "raw_url": token,
        }

    # 10. IsThereAnyDeal
    if host in {"isthereanydeal.com", "www.isthereanydeal.com"}:
        m = _ITAD_PATH_RE.match(path)
        if not m:
            return None
        kw = _slug_to_keywords(m.group(1))
        if not kw:
            return None
        return {
            "source": "itad",
            "source_label": "IsThereAnyDeal",
            "mode": "slug",
            "game_id": None,
            "steam_appid": None,
            "fallback_keywords": kw,
            "canonical_query": kw,
            "raw_url": token,
        }

    return None


def parse_game_link_query(raw_text: str | None) -> dict[str, Any] | None:
    """解析使用者貼上的受支援遊戲／比價站連結或快捷前綴（與前端 parsePastedGameLink 100% 一致）。

    支援 IndieGala、Steam、SteamDB、ProtonDB、SteamCharts、SteamGridDB、PCGamingWiki、
    GG.deals、IsThereAnyDeal、裸網域、分享文字夾帶 URL，以及快捷前綴 steam:<appid> / ig:<game_id>。
    拒絕 javascript:/data:/vbscript:/file: 等危險協定；非白名單網域或普通文字回傳 None。
    """
    if not isinstance(raw_text, str):
        return None
    text = raw_text.strip()
    if not text:
        return None
    if len(text) > _MAX_LINK_INPUT_LEN:
        text = text[:_MAX_LINK_INPUT_LEN]

    # 嚴格封鎖危險協定（含控制字元繞過）
    ctrl_stripped = _CTRL_CHARS_RE.sub("", text)
    if _DANGEROUS_SCHEME_RE.search(ctrl_stripped):
        return None

    # 快捷前綴：steam:<appid> / ig:<game_id>
    m_steam = _SHORTCUT_STEAM_RE.fullmatch(text)
    if m_steam:
        appid = int(m_steam.group(1))
        return {
            "source": "steam",
            "source_label": "Steam",
            "mode": "steam_appid",
            "game_id": None,
            "steam_appid": appid,
            "fallback_keywords": "",
            "canonical_query": f"steam:{appid}",
            "raw_url": f"steam:{appid}",
        }

    m_ig = _SHORTCUT_IG_RE.fullmatch(text)
    if m_ig:
        gid = m_ig.group(1)
        return {
            "source": "indiegala",
            "source_label": "IndieGala",
            "mode": "game_id",
            "game_id": gid,
            "steam_appid": _extract_candidate_steam_appid(gid),
            "fallback_keywords": "",
            "canonical_query": f"ig:{gid}",
            "raw_url": f"ig:{gid}",
        }

    # 掃描完整連結或裸網域（支援夾在分享句子中）
    for match in _LINK_CANDIDATE_RE.finditer(text):
        token = match.group(0)
        start = match.start()
        end = match.end()
        # 裸網域不可緊貼英數／網域／路徑字元，防止 evil-indiegala.com 或 foo.indiegala.com 偽造
        if "://" not in token and start > 0:
            prev_ch = text[start - 1]
            if _BARE_HOST_DISALLOWED_LEFT_RE.match(prev_ch):
                continue
        # 若緊貼右引號但左側無對稱開引號（常見於 SQLi payload 如 .../19000' OR 1=1--），拒絕視為有效連結
        if end < len(text) and text[end] in {"'", '"', "`"}:
            quote_ch = text[end]
            has_matching_open = start > 0 and text[start - 1] == quote_ch
            if not has_matching_open:
                continue
        parsed = _parse_single_link_token(token)
        if parsed is not None:
            return parsed

    return None


def _resolve_link_query_plan(
    conn: sqlite3.Connection | None,
    q: str,
) -> dict[str, Any] | None:
    """依資料庫實際收錄情況，將解析後的遊戲連結轉為精準查詢或自動退回計畫。"""
    parsed = parse_game_link_query(q)
    if parsed is None:
        return None

    mode = parsed["mode"]
    fallback_kw = parsed["fallback_keywords"]

    if mode == "slug":
        return {
            "parsed": parsed,
            "match_type": "keywords",
            "keywords": fallback_kw,
            "exact_game_id": None,
            "steam_appid": None,
            "fallback_used": False,
        }

    if mode == "steam_appid":
        aid = int(parsed["steam_appid"])
        aid_str = str(aid)
        if conn is not None:
            hit = conn.execute(
                "SELECT 1 FROM games WHERE steam_appid = ? OR id = ? OR id LIKE ? ESCAPE '\\' LIMIT 1",
                (aid, aid_str, f"{aid_str}\\_%"),
            ).fetchone()
            if hit is None and fallback_kw:
                return {
                    "parsed": parsed,
                    "match_type": "keywords",
                    "keywords": fallback_kw,
                    "exact_game_id": None,
                    "steam_appid": None,
                    "fallback_used": True,
                }
        return {
            "parsed": parsed,
            "match_type": "steam_appid",
            "keywords": "",
            "exact_game_id": None,
            "steam_appid": aid,
            "fallback_used": False,
        }

    # mode == "game_id"
    gid = str(parsed["game_id"])
    cand_aid = parsed["steam_appid"]
    if conn is not None:
        exact_row = conn.execute(
            "SELECT id, steam_appid FROM games WHERE id = ? LIMIT 1",
            (gid,),
        ).fetchone()
        if exact_row is None:
            exact_row = conn.execute(
                "SELECT id, steam_appid FROM games WHERE LOWER(id) = LOWER(?) LIMIT 1",
                (gid,),
            ).fetchone()
        if exact_row is not None:
            exact_id = str(exact_row["id"])
            related_aid = (
                int(exact_row["steam_appid"])
                if exact_row["steam_appid"] is not None
                else cand_aid
            )
            return {
                "parsed": parsed,
                "match_type": "exact_game_id",
                "keywords": "",
                "exact_game_id": exact_id,
                "steam_appid": related_aid,
                "fallback_used": False,
            }

        # 確切 ID 未收錄時，嘗試退回候選 steam_appid（同款他區版本）
        if cand_aid is not None:
            aid_str = str(cand_aid)
            aid_hit = conn.execute(
                "SELECT 1 FROM games WHERE steam_appid = ? OR id = ? OR id LIKE ? ESCAPE '\\' LIMIT 1",
                (cand_aid, aid_str, f"{aid_str}\\_%"),
            ).fetchone()
            if aid_hit is not None:
                return {
                    "parsed": parsed,
                    "match_type": "steam_appid",
                    "keywords": "",
                    "exact_game_id": None,
                    "steam_appid": cand_aid,
                    "fallback_used": True,
                }

        # 否則若有 slug 關鍵字，退回全文檢索
        if fallback_kw:
            return {
                "parsed": parsed,
                "match_type": "keywords",
                "keywords": fallback_kw,
                "exact_game_id": None,
                "steam_appid": None,
                "fallback_used": True,
            }

    return {
        "parsed": parsed,
        "match_type": "exact_game_id",
        "keywords": "",
        "exact_game_id": gid,
        "steam_appid": cand_aid,
        "fallback_used": False,
    }


def normalize_home_region(
    home_currency: str | None = "TWD",
    home_country: str | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """驗證並正規化使用者本地幣別與兩碼國碼，預設回退 TWD / TW。"""
    norm_cur = (home_currency or "TWD").strip().upper() or "TWD"
    info = CURRENCY_MAP.get(norm_cur)
    if info is None:
        raise ValueError(f"Unsupported home_currency: {home_currency!r}")

    raw_cc = (home_country or "").strip().upper()
    if raw_cc:
        if not _ISO_COUNTRY_RE.fullmatch(raw_cc):
            raise ValueError(f"Unsupported home_country: {home_country!r}")
        norm_cc = raw_cc
    else:
        country_codes = info.get("country_codes") or []
        norm_cc = str(country_codes[0]).upper() if country_codes else "US"

    return norm_cur, norm_cc, info

# Steam TagID -> 統一前端 SVG 圖示 key 對照表
TAG_ICON_MAP: dict[int, str] = {
    19: "action",
    4106: "action",
    3955: "action",
    1743: "action",
    1687: "action",
    1646: "action",
    21: "adventure",
    1698: "adventure",
    122: "rpg",
    4231: "rpg",
    4434: "rpg",
    4474: "rpg",
    10695: "rpg",
    17305: "rpg",
    21725: "rpg",
    9: "strategy",
    1676: "strategy",
    1645: "strategy",
    599: "simulation",
    1643: "simulation",
    10235: "simulation",
    87918: "simulation",
    597: "casual",
    492: "indie",
    3964: "indie",
    3799: "visual_novel",
    9551: "visual_novel",
    12095: "adult",
    6650: "adult",
    9130: "adult",
    1664: "puzzle",
    1667: "horror",
    1721: "horror",
    3978: "horror",
    1774: "shooter",
    1663: "shooter",
    3814: "shooter",
    4255: "shooter",
    4637: "shooter",
    1716: "roguelike",
    3959: "roguelike",
    42804: "roguelike",
    3859: "multiplayer",
    128: "multiplayer",
    7368: "multiplayer",
    1685: "coop",
    3843: "coop",
    3841: "coop",
    1742: "story",
    6971: "story",
    4486: "story",
    1695: "open_world",
    3810: "open_world",
    4085: "anime",
    4726: "anime",
    699: "racing",
    701: "sports",
    1625: "platformer",
    5379: "platformer",
    5395: "platformer",
    5537: "platformer",
    1677: "turn_based",
    1741: "turn_based",
    4325: "turn_based",
    14139: "turn_based",
    1666: "turn_based",
    1662: "survival",
}

# 優先收錄於 /api/meta categories 的核心遊戲類型與熱門標籤（前 24 個為主核心大類）
CORE_CATEGORY_TAG_IDS: tuple[int, ...] = (
    19,     # 動作
    21,     # 冒險
    122,    # 角色扮演
    9,      # 策略
    599,    # 模擬
    597,    # 休閒
    492,    # 獨立
    3799,   # 視覺小說
    12095,  # 色情內容
    1664,   # 解謎
    1667,   # 恐怖
    1774,   # 射擊
    1716,   # 類 Rogue
    3959,   # 輕度 Rogue
    3859,   # 多人
    1685,   # 合作
    1742,   # 劇情豐富
    1695,   # 開放世界
    4085,   # 日本動畫
    699,    # 競速
    701,    # 運動
    1625,   # 平台
    1677,   # 回合制
    1662,   # 生存
)

SECONDARY_CATEGORY_TAG_IDS: tuple[int, ...] = (
    4106,   # 動作冒險
    4231,   # 動作角色扮演
    4434,   # 日系角色扮演
    1663,   # 第一人稱射擊
    3810,   # 沙盒
    9551,   # 戀愛模擬
    6650,   # 裸露
    1645,   # 塔防
    1666,   # 卡牌遊戲
    3964,   # 像素風格
    1643,   # 建造
    1743,   # 格鬥
    1687,   # 潛行
    4726,   # 可愛
)

# 補位時略過過於籠統的技術／視角屬性標籤
_GENERIC_SKIP_TAG_IDS: frozenset[int] = frozenset(
    {
        4182,  # 單人
        3871,  # 2D
        4191,  # 3D
        4166,  # 氛圍
        4305,  # 鮮豔
        4195,  # 卡通
        4094,  # 極簡
    }
)

SCHEMA_SQL: str = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS currencies (
    currency TEXT PRIMARY KEY,
    name_zh TEXT NOT NULL,
    usd_rate REAL,
    symbol TEXT NOT NULL,
    decimals INTEGER NOT NULL DEFAULT 2,
    country_codes TEXT NOT NULL DEFAULT '[]',
    tier TEXT NOT NULL DEFAULT 'other',
    default_selected INTEGER NOT NULL DEFAULT 0,
    is_anomaly_fx INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS games (
    id TEXT PRIMARY KEY,
    sku TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    publisher TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL DEFAULT '',
    image_small_url TEXT NOT NULL DEFAULT '',
    drm TEXT NOT NULL DEFAULT '',
    platforms TEXT NOT NULL DEFAULT '[]',
    is_dlc INTEGER NOT NULL DEFAULT 0,
    parent_game_id TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT '',
    release_date TEXT NOT NULL DEFAULT '',
    on_sale INTEGER NOT NULL DEFAULT 0,
    discount_start TEXT NOT NULL DEFAULT '',
    discount_end TEXT NOT NULL DEFAULT '',
    usd_base REAL,
    usd_final REAL,
    usd_discount_pct REAL NOT NULL DEFAULT 0.0,
    twd_base REAL,
    twd_final REAL,
    twd_usd REAL,
    tw_available INTEGER NOT NULL DEFAULT 0,
    currency_count INTEGER NOT NULL DEFAULT 0,
    region_lock_hint TEXT NOT NULL DEFAULT 'WORLDWIDE',
    not_available_regions TEXT NOT NULL DEFAULT '[]',
    region_stock_available TEXT NOT NULL DEFAULT '[]',
    best_major_currency TEXT,
    best_major_symbol TEXT,
    best_major_decimals INTEGER,
    best_major_base REAL,
    best_major_local REAL,
    best_major_usd REAL,
    best_major_ratio REAL,
    best_major_save_usd REAL,
    steam_appid INTEGER,
    title_zh TEXT NOT NULL DEFAULT '',
    developer TEXT NOT NULL DEFAULT '',
    steam_publisher TEXT NOT NULL DEFAULT '',
    short_desc_zh TEXT NOT NULL DEFAULT '',
    steam_review_count INTEGER NOT NULL DEFAULT 0,
    steam_positive_pct INTEGER,
    steam_review_score INTEGER NOT NULL DEFAULT 0,
    steam_review_label TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    tags_text TEXT NOT NULL DEFAULT '',
    data_source TEXT NOT NULL DEFAULT 'rss',
    hist_low_usd REAL,
    hist_low_cur TEXT NOT NULL DEFAULT '',
    hist_low_date TEXT NOT NULL DEFAULT '',
    prev_best_usd REAL,
    price_drop_usd REAL NOT NULL DEFAULT 0,
    price_drop_pct REAL NOT NULL DEFAULT 0,
    hist_status TEXT NOT NULL DEFAULT 'baseline',
    is_nsfw INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS game_price_history (
    game_id TEXT PRIMARY KEY,
    pts_json TEXT NOT NULL,
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS prices (
    game_id TEXT NOT NULL,
    currency TEXT NOT NULL,
    base_price REAL NOT NULL,
    final_price REAL NOT NULL,
    discount_pct REAL NOT NULL DEFAULT 0.0,
    final_usd REAL,
    ratio_to_usd REAL,
    save_usd REAL,
    stock_available INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (game_id, currency),
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE,
    FOREIGN KEY (currency) REFERENCES currencies(currency)
);

CREATE TABLE IF NOT EXISTS game_tags (
    game_id TEXT NOT NULL,
    tag_id INTEGER NOT NULL,
    tag_name TEXT NOT NULL,
    PRIMARY KEY (game_id, tag_id),
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_games_best_ratio
    ON games(best_major_ratio, best_major_usd);
CREATE INDEX IF NOT EXISTS idx_games_usd_final
    ON games(usd_final);
CREATE INDEX IF NOT EXISTS idx_games_on_sale
    ON games(on_sale, best_major_ratio);
CREATE INDEX IF NOT EXISTS idx_games_flags
    ON games(on_sale, tw_available, currency_count, region_lock_hint);
CREATE INDEX IF NOT EXISTS idx_games_reviews
    ON games(steam_positive_pct, steam_review_count);
CREATE INDEX IF NOT EXISTS idx_games_is_dlc
    ON games(is_dlc);
CREATE INDEX IF NOT EXISTS idx_games_steam_appid
    ON games(steam_appid);
CREATE INDEX IF NOT EXISTS idx_games_hist_status
    ON games(hist_status, price_drop_pct);
CREATE INDEX IF NOT EXISTS idx_games_is_nsfw
    ON games(is_nsfw);
CREATE INDEX IF NOT EXISTS idx_game_tags_tag
    ON game_tags(tag_id, game_id);
CREATE INDEX IF NOT EXISTS idx_prices_cur_stock_ratio
    ON prices(currency, stock_available, ratio_to_usd, final_usd);
CREATE INDEX IF NOT EXISTS idx_prices_cur_stock_usd
    ON prices(currency, stock_available, final_usd);
CREATE INDEX IF NOT EXISTS idx_prices_game_stock_usd
    ON prices(game_id, stock_available, final_usd);

CREATE VIRTUAL TABLE IF NOT EXISTS games_fts USING fts5(
    id UNINDEXED,
    title,
    title_zh,
    publisher,
    steam_publisher,
    developer,
    sku,
    tags_text,
    tokenize='unicode61 remove_diacritics 2'
);
"""

_V2_GAMES_COLUMNS: tuple[tuple[str, str], ...] = (
    ("parent_game_id", "TEXT NOT NULL DEFAULT ''"),
    ("steam_appid", "INTEGER"),
    ("title_zh", "TEXT NOT NULL DEFAULT ''"),
    ("developer", "TEXT NOT NULL DEFAULT ''"),
    ("steam_publisher", "TEXT NOT NULL DEFAULT ''"),
    ("short_desc_zh", "TEXT NOT NULL DEFAULT ''"),
    ("steam_review_count", "INTEGER NOT NULL DEFAULT 0"),
    ("steam_positive_pct", "INTEGER"),
    ("steam_review_score", "INTEGER NOT NULL DEFAULT 0"),
    ("steam_review_label", "TEXT NOT NULL DEFAULT ''"),
    ("tags_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("tags_text", "TEXT NOT NULL DEFAULT ''"),
    ("data_source", "TEXT NOT NULL DEFAULT 'rss'"),
    ("hist_low_usd", "REAL"),
    ("hist_low_cur", "TEXT NOT NULL DEFAULT ''"),
    ("hist_low_date", "TEXT NOT NULL DEFAULT ''"),
    ("prev_best_usd", "REAL"),
    ("price_drop_usd", "REAL NOT NULL DEFAULT 0"),
    ("price_drop_pct", "REAL NOT NULL DEFAULT 0"),
    ("hist_status", "TEXT NOT NULL DEFAULT 'baseline'"),
    ("is_nsfw", "INTEGER NOT NULL DEFAULT 0"),
)


def compute_is_nsfw(
    *,
    game_id: str = "",
    sku: str = "",
    link: str = "",
    image_url: str = "",
    tagids: Iterable[int | str] | None = None,
    content_descriptorids: Iterable[int | str] | None = None,
) -> bool:
    """判定商品是否屬成人內容（NSFW），避免誤殺一般主流 3A 遊戲。

    滿足以下任一條件即回傳 True：
    1. IndieGala 成人標記：game_id、sku、link 或 image_url（不分大小寫）包含 '_adult'。
    2. Steam 官方內容分級：content_descriptorids 包含 3（Adult Only Sexual Content）
       或 4（Frequent Nudity or Sexual Content）。
    3. Steam 強成人標籤：tagids 包含 9130（Hentai）、24904（NSFW）或 5611（Mature），
       或同時包含 6650（裸露）與 12095（色情內容）。
    """
    for field in (game_id, sku, link, image_url):
        if field and "_adult" in str(field).lower():
            return True

    if content_descriptorids:
        for raw_did in content_descriptorids:
            try:
                did = int(raw_did)
            except (TypeError, ValueError):
                continue
            if did in NSFW_CONTENT_DESCRIPTOR_IDS:
                return True

    if tagids:
        tag_set: set[int] = set()
        for raw_tid in tagids:
            try:
                tid = int(raw_tid)
            except (TypeError, ValueError):
                continue
            if tid in NSFW_STRONG_TAG_IDS:
                return True
            tag_set.add(tid)
        if NSFW_COMBO_TAG_IDS.issubset(tag_set):
            return True

    return False


def get_tag_icon(tag_id: int) -> str:
    """回傳 Steam TagID 對應的統一前端 SVG 圖示 key。"""
    return TAG_ICON_MAP.get(int(tag_id), "tag")


def build_steam_links(steam_appid: int | None, title: str) -> dict[str, str | None]:
    """依驗證後的 Steam AppID 與遊戲標題產生 SteamDB Packages 與 Steam 商店連結。"""
    if steam_appid is not None:
        try:
            aid = int(steam_appid)
        except (TypeError, ValueError):
            aid = 0
        if aid > 0:
            return {
                "steamdb_packages_url": f"https://steamdb.info/app/{aid}/subs/",
                "steam_store_url": f"https://store.steampowered.com/app/{aid}/",
            }
    return {
        "steamdb_packages_url": f"https://steamdb.info/search/?a=sub&q={quote_plus(title or '')}",
        "steam_store_url": None,
    }


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """建立 SQLite 連線並啟用 WAL、外鍵與 Row factory。"""
    db_target = str(db_path)
    if db_target != ":memory:":
        Path(db_target).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_target, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    if db_target != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    return conn


def _ensure_v2_migrations(conn: sqlite3.Connection) -> None:
    """確保舊版資料庫就地升級時自動補齊 v2.0 欄位與新版 games_fts。"""
    existing_cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(games)").fetchall()
    }
    for col_name, col_def in _V2_GAMES_COLUMNS:
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE games ADD COLUMN {col_name} {col_def};")

    fts_cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(games_fts)").fetchall()
    }
    expected_fts_cols = {
        "id",
        "title",
        "title_zh",
        "publisher",
        "steam_publisher",
        "developer",
        "sku",
        "tags_text",
    }
    if fts_cols and not expected_fts_cols.issubset(fts_cols):
        conn.execute("DROP TABLE games_fts;")
        conn.execute(
            """
            CREATE VIRTUAL TABLE games_fts USING fts5(
                id UNINDEXED,
                title,
                title_zh,
                publisher,
                steam_publisher,
                developer,
                sku,
                tags_text,
                tokenize='unicode61 remove_diacritics 2'
            );
            """
        )


def init_schema(conn: sqlite3.Connection) -> None:
    """初始化所有資料表、索引與 FTS5 虛擬表（含舊版就地升級防呆）。"""
    # 若為舊庫先補欄位再建索引，避免新索引參照不存在欄位而報錯
    has_games = (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='games'"
        ).fetchone()
        is not None
    )
    if has_games:
        _ensure_v2_migrations(conn)
    conn.executescript(SCHEMA_SQL)
    conn.commit()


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


def _parse_tags_json(raw: Any, *, limit: int | None = None) -> list[dict[str, Any]]:
    items = _parse_json_list(raw)
    result: list[dict[str, Any]] = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        tid = entry.get("id")
        name = str(entry.get("name") or "").strip()
        if tid is not None and name:
            try:
                result.append({"id": int(tid), "name": name})
            except (TypeError, ValueError):
                continue
        if limit is not None and len(result) >= limit:
            break
    return result


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _to_float_or_none(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _build_categories(conn: sqlite3.Connection, max_items: int = 28) -> list[dict[str, Any]]:
    """從 game_tags 建立精選熱門類型分類清單（優先核心類型，最多 28 個）。"""
    rows = conn.execute(
        """
        SELECT tag_id, tag_name, COUNT(*) AS cnt
        FROM game_tags
        GROUP BY tag_id
        ORDER BY cnt DESC, tag_id ASC
        """
    ).fetchall()
    if not rows:
        return []

    by_id: dict[int, tuple[str, int]] = {
        int(r["tag_id"]): (str(r["tag_name"]), int(r["cnt"])) for r in rows
    }

    selected: list[dict[str, Any]] = []
    selected_ids: set[int] = set()

    def _add_group(tag_ids: Iterable[int]) -> None:
        present = [
            (tid, by_id[tid][0], by_id[tid][1])
            for tid in tag_ids
            if tid in by_id and tid not in selected_ids and by_id[tid][1] > 0
        ]
        present.sort(key=lambda x: (-x[2], x[0]))
        for tid, name, cnt in present:
            if len(selected) >= max_items:
                break
            selected_ids.add(tid)
            selected.append(
                {
                    "tag_id": tid,
                    "name": name,
                    "count": cnt,
                    "icon": get_tag_icon(tid),
                }
            )

    # 1. 核心遊戲大類優先
    _add_group(CORE_CATEGORY_TAG_IDS)
    # 2. 次核心熱門類型補位
    if len(selected) < max_items:
        _add_group(SECONDARY_CATEGORY_TAG_IDS)
    # 3. 其餘高計數非籠統標籤補滿
    if len(selected) < max_items:
        for r in rows:
            tid = int(r["tag_id"])
            if tid in selected_ids or tid in _GENERIC_SKIP_TAG_IDS:
                continue
            selected_ids.add(tid)
            selected.append(
                {
                    "tag_id": tid,
                    "name": str(r["tag_name"]),
                    "count": int(r["cnt"]),
                    "icon": get_tag_icon(tid),
                }
            )
            if len(selected) >= max_items:
                break

    return selected


def get_meta(conn: sqlite3.Connection) -> dict[str, Any]:
    """讀取資料庫中繼資料、完整幣別清單與精選 Steam 遊戲類型分類。"""
    meta_rows = conn.execute("SELECT key, value FROM meta").fetchall()
    raw_meta = {row["key"]: row["value"] for row in meta_rows}

    twd_rate = _to_float_or_none(raw_meta.get("twd_rate"))
    if twd_rate is None:
        twd_row = conn.execute(
            "SELECT usd_rate FROM currencies WHERE currency = 'TWD'"
        ).fetchone()
        if twd_row is not None:
            twd_rate = twd_row["usd_rate"]

    if "steam_enriched_games" in raw_meta:
        steam_enriched_games = _to_int(raw_meta.get("steam_enriched_games"), 0)
    else:
        steam_enriched_games = int(
            conn.execute(
                "SELECT COUNT(*) FROM games WHERE steam_appid IS NOT NULL"
            ).fetchone()[0]
        )

    if "high_rated_games" in raw_meta:
        high_rated_games = _to_int(raw_meta.get("high_rated_games"), 0)
    else:
        high_rated_games = int(
            conn.execute(
                """
                SELECT COUNT(*) FROM games
                WHERE steam_positive_pct >= 85 AND steam_review_count >= 100
                """
            ).fetchone()[0]
        )

    steam_updated_at = raw_meta.get("steam_updated_at") or None

    if "catalog_only_games" in raw_meta:
        catalog_only_games = _to_int(raw_meta.get("catalog_only_games"), 0)
    else:
        catalog_only_games = int(
            conn.execute(
                "SELECT COUNT(*) FROM games WHERE data_source = 'catalog'"
            ).fetchone()[0]
        )

    catalog_regions = [
        str(r) for r in _parse_json_list(raw_meta.get("catalog_regions")) if str(r).strip()
    ]

    if "dlc_games_count" in raw_meta:
        dlc_games_count = _to_int(raw_meta.get("dlc_games_count"), 0)
    else:
        dlc_games_count = int(
            conn.execute("SELECT COUNT(*) FROM games WHERE is_dlc = 1").fetchone()[0]
        )

    if "base_games_count" in raw_meta:
        base_games_count = _to_int(raw_meta.get("base_games_count"), 0)
    else:
        base_games_count = int(
            conn.execute("SELECT COUNT(*) FROM games WHERE is_dlc = 0").fetchone()[0]
        )

    history_days = [
        str(d).strip()
        for d in _parse_json_list(raw_meta.get("history_days_json"))
        if str(d).strip()
    ]
    if "history_tracked_days" in raw_meta:
        history_tracked_days = _to_int(raw_meta.get("history_tracked_days"), len(history_days))
    else:
        history_tracked_days = len(history_days)
    history_since = (
        str(raw_meta.get("history_since") or "").strip()
        or (history_days[0] if history_days else "")
    )
    history_latest = (
        str(raw_meta.get("history_latest") or "").strip()
        or (history_days[-1] if history_days else "")
    )

    if "new_low_games" in raw_meta:
        new_low_games = _to_int(raw_meta.get("new_low_games"), 0)
    else:
        new_low_games = int(
            conn.execute(
                "SELECT COUNT(*) FROM games WHERE hist_status = 'new_low'"
            ).fetchone()[0]
        )

    if "dropped_games" in raw_meta:
        dropped_games = _to_int(raw_meta.get("dropped_games"), 0)
    else:
        dropped_games = int(
            conn.execute(
                "SELECT COUNT(*) FROM games WHERE hist_status = 'dropped'"
            ).fetchone()[0]
        )

    if "at_low_games" in raw_meta:
        at_low_games = _to_int(raw_meta.get("at_low_games"), 0)
    else:
        at_low_games = int(
            conn.execute(
                "SELECT COUNT(*) FROM games WHERE hist_status = 'at_low'"
            ).fetchone()[0]
        )

    if "nsfw_games_count" in raw_meta:
        nsfw_games_count = _to_int(raw_meta.get("nsfw_games_count"), 0)
    else:
        nsfw_games_count = int(
            conn.execute("SELECT COUNT(*) FROM games WHERE is_nsfw = 1").fetchone()[0]
        )

    if "sfw_games_count" in raw_meta:
        sfw_games_count = _to_int(raw_meta.get("sfw_games_count"), 0)
    else:
        sfw_games_count = int(
            conn.execute("SELECT COUNT(*) FROM games WHERE is_nsfw = 0").fetchone()[0]
        )

    meta_dict: dict[str, Any] = {
        "fetched_at": raw_meta.get("fetched_at"),
        "rss_build_date": raw_meta.get("rss_build_date"),
        "fx_updated_at": raw_meta.get("fx_updated_at"),
        "total_games": _to_int(raw_meta.get("total_games"), 0),
        "base_games_count": base_games_count,
        "dlc_games_count": dlc_games_count,
        "sfw_games_count": sfw_games_count,
        "nsfw_games_count": nsfw_games_count,
        "multi_currency_games": _to_int(raw_meta.get("multi_currency_games"), 0),
        "on_sale_games": _to_int(raw_meta.get("on_sale_games"), 0),
        "total_prices": _to_int(raw_meta.get("total_prices"), 0),
        "twd_rate": twd_rate,
        "steam_enriched_games": steam_enriched_games,
        "high_rated_games": high_rated_games,
        "steam_updated_at": steam_updated_at,
        "catalog_only_games": catalog_only_games,
        "catalog_regions": catalog_regions,
        "history_tracked_days": history_tracked_days,
        "history_since": history_since,
        "history_latest": history_latest,
        "new_low_games": new_low_games,
        "dropped_games": dropped_games,
        "at_low_games": at_low_games,
    }

    cur_rows = conn.execute(
        """
        SELECT
            currency,
            name_zh,
            usd_rate,
            symbol,
            decimals,
            country_codes,
            tier,
            default_selected,
            is_anomaly_fx
        FROM currencies
        ORDER BY
            CASE WHEN tier = 'major' THEN 0 ELSE 1 END,
            default_selected DESC,
            currency ASC
        """
    ).fetchall()

    currencies = [
        {
            "currency": row["currency"],
            "name_zh": row["name_zh"],
            "usd_rate": row["usd_rate"],
            "symbol": row["symbol"],
            "decimals": int(row["decimals"]),
            "country_codes": _parse_json_list(row["country_codes"]),
            "tier": row["tier"],
            "default_selected": bool(row["default_selected"]),
            "is_anomaly_fx": bool(row["is_anomaly_fx"]),
        }
        for row in cur_rows
    ]

    categories = _build_categories(conn, max_items=28)

    return {
        "meta": meta_dict,
        "currencies": currencies,
        "categories": categories,
    }


def _normalize_currencies_param(
    currencies: Iterable[str] | str | None,
) -> list[str]:
    if currencies is None:
        return []
    if isinstance(currencies, str):
        raw_items: Iterable[Any] = currencies.split(",")
    else:
        raw_items = currencies
    seen: set[str] = set()
    result: list[str] = []
    for item in raw_items:
        code = str(item).strip().upper()
        if code and code not in seen:
            seen.add(code)
            result.append(code)
    return result


def _normalize_tags_param(
    tags: Iterable[int | str] | str | None,
) -> list[int]:
    if tags is None:
        return []
    if isinstance(tags, str):
        raw_items: Iterable[Any] = tags.split(",")
    else:
        raw_items = tags
    seen: set[int] = set()
    result: list[int] = []
    for item in raw_items:
        s = str(item).strip()
        if not s:
            continue
        try:
            tid = int(s)
        except ValueError as exc:
            raise ValueError(f"Invalid tag id: {item!r}") from exc
        if tid > 0 and tid not in seen:
            seen.add(tid)
            result.append(tid)
    return result


def _normalize_game_ids_param(
    game_ids: Iterable[str] | str | None,
) -> list[str] | None:
    if game_ids is None:
        return None
    if isinstance(game_ids, str):
        raw_items: Iterable[Any] = game_ids.split(",")
    else:
        raw_items = game_ids
    seen: set[str] = set()
    result: list[str] = []
    for item in raw_items:
        gid = str(item or "").strip()
        if gid and gid not in seen:
            seen.add(gid)
            result.append(gid)
    if len(result) > MAX_GAME_IDS:
        raise ValueError(
            f"game_ids 數量不可超過 {MAX_GAME_IDS} 筆（目前 {len(result)} 筆）"
        )
    return result


def _build_fts_match(q: str) -> str | None:
    tokens = _FTS_TOKEN_RE.findall(q)
    if not tokens:
        return None
    return " ".join(f'"{tok}"*' for tok in tokens)


def _is_dlc_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, int):
        return val != 0
    s = str(val or "").strip().lower()
    return s not in {"", "0", "false", "none"}


def _row_to_list_item(
    row: sqlite3.Row,
    *,
    include_short_desc: bool = False,
    home_meta: dict[str, Any] | None = None,
    exact_link_id: str | None = None,
) -> dict[str, Any]:
    steam_appid = (
        int(row["steam_appid"]) if row["steam_appid"] is not None else None
    )
    links = build_steam_links(steam_appid, row["title"])
    hmeta = home_meta or {
        "currency": "TWD",
        "country": "TW",
        "symbol": "NT$",
        "decimals": 0,
    }
    item: dict[str, Any] = {
        "id": row["id"],
        "title": row["title"],
        "title_zh": row["title_zh"] or "",
        "publisher": row["publisher"],
        "developer": row["developer"] or "",
        "link": row["link"],
        "image_url": row["image_url"],
        "drm": row["drm"],
        "platforms": _parse_json_list(row["platforms"]),
        "is_dlc": _is_dlc_bool(row["is_dlc"]),
        "parent_game_id": row["parent_game_id"] or "",
        "on_sale": bool(row["on_sale"]),
        "discount_end": row["discount_end"],
        "usd_base": row["usd_base"],
        "usd_final": row["usd_final"],
        "usd_discount_pct": row["usd_discount_pct"],
        "twd_final": row["twd_final"],
        "twd_usd": row["twd_usd"],
        "tw_available": bool(row["tw_available"]),
        "home_currency": hmeta["currency"],
        "home_country": hmeta["country"],
        "home_symbol": hmeta["symbol"],
        "home_decimals": int(hmeta["decimals"]),
        "home_final": row["home_final"],
        "home_usd": row["home_usd"],
        "home_available": bool(row["home_available"]),
        "home_banned": bool(row["home_banned"]),
        "currency_count": int(row["currency_count"]),
        "region_lock_hint": row["region_lock_hint"],
        "target_currency": row["target_currency"],
        "target_symbol": row["target_symbol"],
        "target_decimals": (
            int(row["target_decimals"]) if row["target_decimals"] is not None else 2
        ),
        "target_base": row["target_base"],
        "target_local": row["target_local"],
        "target_usd": row["target_usd"],
        "ratio": row["ratio"],
        "save_usd": row["save_usd"],
        "steam_appid": steam_appid,
        "steam_review_count": int(row["steam_review_count"] or 0),
        "steam_positive_pct": (
            int(row["steam_positive_pct"])
            if row["steam_positive_pct"] is not None
            else None
        ),
        "steam_review_score": int(row["steam_review_score"] or 0),
        "steam_review_label": row["steam_review_label"] or "",
        "tags": _parse_tags_json(row["tags_json"], limit=4),
        "steamdb_packages_url": links["steamdb_packages_url"],
        "steam_store_url": links["steam_store_url"],
        "data_source": row["data_source"] or "rss",
        "hist_low_usd": row["hist_low_usd"],
        "hist_low_cur": row["hist_low_cur"] or "",
        "hist_low_date": row["hist_low_date"] or "",
        "prev_best_usd": row["prev_best_usd"],
        "price_drop_usd": float(row["price_drop_usd"] or 0.0),
        "price_drop_pct": float(row["price_drop_pct"] or 0.0),
        "hist_status": row["hist_status"] or "baseline",
        "is_nsfw": bool(row["is_nsfw"]),
    }
    if include_short_desc:
        item["short_desc_zh"] = row["short_desc_zh"] or ""
    if exact_link_id and str(row["id"]).lower() == str(exact_link_id).lower():
        item["exact_link_match"] = True
    return item


def _build_games_query(
    *,
    mode: str = "multi",
    currency: str = "UAH",
    currencies: Iterable[str] | str | None = None,
    q: str = "",
    min_ratio: float | None = None,
    max_ratio: float | None = None,
    min_usd: float | None = None,
    max_usd: float | None = None,
    on_sale: bool = False,
    steam_only: bool = False,
    tw_only: bool = False,
    home_currency: str = "TWD",
    home_country: str | None = None,
    home_only: bool = False,
    exclude_locked_sku: bool = False,
    exclude_three_currency: bool = False,
    min_positive_pct: int | None = None,
    max_positive_pct: int | None = None,
    min_reviews: int | None = None,
    max_reviews: int | None = None,
    high_rated: bool = False,
    content_type: str = "all",
    nsfw_mode: str = "all",
    price_trend: str = "all",
    tags: Iterable[int | str] | str | None = None,
    game_ids: Iterable[str] | str | None = None,
    sort: str = "ratio",
    order: str = "asc",
    include_short_desc: bool = False,
    link_plan: dict[str, Any] | None = None,
) -> tuple[str, str, str, list[Any], str, list[Any], dict[str, Any]]:
    """組合 (base_sql, window_sql, count_sql, params, order_by_sql, order_params, home_meta)。"""
    norm_mode = (mode or "multi").strip().lower()
    if norm_mode not in _ALLOWED_MODES:
        raise ValueError(f"Unsupported mode: {mode!r}")

    norm_sort = (sort or "ratio").strip().lower()
    if norm_sort not in _ALLOWED_SORTS:
        raise ValueError(f"Unsupported sort: {sort!r}")

    norm_order = (order or "asc").strip().lower()
    if norm_order not in _ALLOWED_ORDERS:
        raise ValueError(f"Unsupported order: {order!r}")
    order_dir = "ASC" if norm_order == "asc" else "DESC"

    norm_content_type = (content_type or "all").strip().lower()
    if norm_content_type not in ALLOWED_CONTENT_TYPES:
        raise ValueError(f"Unsupported content_type: {content_type!r}")

    norm_nsfw_mode = (nsfw_mode or "all").strip().lower()
    if norm_nsfw_mode not in ALLOWED_NSFW_MODES:
        raise ValueError(f"Unsupported nsfw_mode: {nsfw_mode!r}")

    norm_price_trend = (price_trend or "all").strip().lower()
    if norm_price_trend not in ALLOWED_PRICE_TRENDS:
        raise ValueError(f"Unsupported price_trend: {price_trend!r}")

    norm_home_cur, norm_home_cc, home_info = normalize_home_region(
        home_currency=home_currency,
        home_country=home_country,
    )
    home_meta: dict[str, Any] = {
        "currency": norm_home_cur,
        "country": norm_home_cc,
        "symbol": str(home_info["symbol"]),
        "decimals": int(home_info["decimals"]),
    }
    is_tw_home = norm_home_cur == "TWD" and norm_home_cc == "TW"

    norm_currency = (currency or "UAH").strip().upper()
    norm_currencies = _normalize_currencies_param(currencies)
    norm_tags = _normalize_tags_param(tags)
    norm_game_ids = _normalize_game_ids_param(game_ids)

    # 區間上下限防呆正規化
    eff_min_ratio = float(min_ratio) if min_ratio is not None else None
    eff_max_ratio = float(max_ratio) if max_ratio is not None else None
    if (
        eff_min_ratio is not None
        and eff_max_ratio is not None
        and eff_min_ratio > eff_max_ratio
    ):
        eff_min_ratio, eff_max_ratio = eff_max_ratio, eff_min_ratio

    eff_min_usd = float(min_usd) if min_usd is not None else None
    eff_max_usd = float(max_usd) if max_usd is not None else None
    if (
        eff_min_usd is not None
        and eff_max_usd is not None
        and eff_min_usd > eff_max_usd
    ):
        eff_min_usd, eff_max_usd = eff_max_usd, eff_min_usd

    # 先收集所有純 games 層級篩選條件，供自訂多幣別模式先行以 filtered_games CTE 縮減候選集
    game_where_clauses: list[str] = []
    game_params: list[Any] = []

    if norm_game_ids is not None:
        if not norm_game_ids:
            game_where_clauses.append("1 = 0")
        else:
            id_placeholders = ",".join("?" for _ in norm_game_ids)
            game_where_clauses.append(f"g.id IN ({id_placeholders})")
            game_params.extend(norm_game_ids)

    # 遊戲連結精準查價（支援 IndieGala/Steam/SteamDB/ProtonDB/SteamCharts/GG.deals/ITAD）與關鍵字全文檢索
    q_clean = (q or "").strip()
    eff_link_plan = link_plan if link_plan is not None else (_resolve_link_query_plan(None, q_clean) if q_clean else None)
    exact_priority_id: str | None = None
    keyword_q = q_clean

    if eff_link_plan is not None:
        mtype = eff_link_plan.get("match_type")
        if mtype == "steam_appid":
            aid = int(eff_link_plan["steam_appid"])
            aid_str = str(aid)
            game_where_clauses.append(
                "(g.steam_appid = ? OR g.id = ? OR g.id LIKE ? ESCAPE '\\')"
            )
            game_params.extend([aid, aid_str, f"{aid_str}\\_%"])
            keyword_q = ""
        elif mtype == "exact_game_id":
            exact_gid = str(eff_link_plan["exact_game_id"])
            related_aid = eff_link_plan.get("steam_appid")
            exact_priority_id = exact_gid
            if related_aid is not None:
                aid_int = int(related_aid)
                aid_str = str(aid_int)
                game_where_clauses.append(
                    "(LOWER(g.id) = LOWER(?) OR g.steam_appid = ? OR g.id = ? OR g.id LIKE ? ESCAPE '\\')"
                )
                game_params.extend([exact_gid, aid_int, aid_str, f"{aid_str}\\_%"])
            else:
                game_where_clauses.append("LOWER(g.id) = LOWER(?)")
                game_params.append(exact_gid)
            keyword_q = ""
        elif mtype == "keywords":
            keyword_q = str(eff_link_plan.get("keywords") or "").strip()

    if keyword_q:
        has_non_ascii = any(ord(ch) > 127 for ch in keyword_q)
        if not has_non_ascii:
            fts_query = _build_fts_match(keyword_q)
            like_pat = f"%{keyword_q}%"
            if fts_query:
                game_where_clauses.append(
                    "g.id IN ("
                    "SELECT id FROM games WHERE id = ? OR id LIKE ? "
                    "UNION "
                    "SELECT id FROM games_fts WHERE games_fts MATCH ?"
                    ")"
                )
                game_params.extend([keyword_q, like_pat, fts_query])
            else:
                game_where_clauses.append(
                    "(g.id LIKE ? OR g.title LIKE ? OR g.title_zh LIKE ? "
                    "OR g.publisher LIKE ? OR g.steam_publisher LIKE ? OR g.developer LIKE ?)"
                )
                game_params.extend([like_pat] * 6)
        else:
            terms = [t for t in keyword_q.split() if t][:6]
            for term in terms:
                like_t = f"%{term}%"
                term_fts = _build_fts_match(term)
                if term_fts:
                    game_where_clauses.append(
                        "(g.id = ? OR g.id IN (SELECT id FROM games_fts WHERE games_fts MATCH ?) "
                        "OR g.title LIKE ? OR g.title_zh LIKE ? OR g.publisher LIKE ? "
                        "OR g.steam_publisher LIKE ? OR g.developer LIKE ? OR g.tags_text LIKE ?)"
                    )
                    game_params.extend(
                        [
                            term,
                            term_fts,
                            like_t,
                            like_t,
                            like_t,
                            like_t,
                            like_t,
                            like_t,
                        ]
                    )
                else:
                    game_where_clauses.append(
                        "(g.id LIKE ? OR g.title LIKE ? OR g.title_zh LIKE ? "
                        "OR g.publisher LIKE ? OR g.steam_publisher LIKE ? "
                        "OR g.developer LIKE ? OR g.tags_text LIKE ?)"
                    )
                    game_params.extend([like_t] * 7)

    if eff_min_usd is not None:
        game_where_clauses.append("g.usd_final IS NOT NULL AND g.usd_final >= ?")
        game_params.append(eff_min_usd)

    if eff_max_usd is not None:
        game_where_clauses.append("g.usd_final IS NOT NULL AND g.usd_final <= ?")
        game_params.append(eff_max_usd)

    if on_sale:
        game_where_clauses.append("g.on_sale = 1")

    if steam_only:
        game_where_clauses.append("LOWER(g.drm) LIKE '%steam%'")

    if tw_only or (home_only and is_tw_home):
        game_where_clauses.append("g.tw_available = 1")

    if exclude_locked_sku:
        game_where_clauses.append("g.region_lock_hint NOT LIKE '%_SKU'")

    if exclude_three_currency:
        game_where_clauses.append("g.currency_count > 3")

    if norm_content_type == "game":
        game_where_clauses.append("g.is_dlc = 0")
    elif norm_content_type == "dlc":
        game_where_clauses.append("g.is_dlc = 1")

    if norm_nsfw_mode == "sfw":
        game_where_clauses.append("g.is_nsfw = 0")
    elif norm_nsfw_mode == "nsfw":
        game_where_clauses.append("g.is_nsfw = 1")

    if norm_price_trend == "any_drop":
        game_where_clauses.append("g.hist_status IN ('new_low', 'dropped')")
    elif norm_price_trend == "new_low":
        game_where_clauses.append("g.hist_status = 'new_low'")
    elif norm_price_trend == "dropped":
        game_where_clauses.append("g.hist_status = 'dropped'")
    elif norm_price_trend == "at_low":
        game_where_clauses.append("g.hist_status IN ('new_low', 'at_low')")

    # 高評價推薦與 Steam 好評率／評論數雙向區間篩選
    eff_min_pct = int(min_positive_pct) if min_positive_pct is not None else None
    eff_max_pct = int(max_positive_pct) if max_positive_pct is not None else None
    if eff_min_pct is not None and eff_max_pct is not None and eff_min_pct > eff_max_pct:
        eff_min_pct, eff_max_pct = eff_max_pct, eff_min_pct

    eff_min_reviews = int(min_reviews) if min_reviews is not None else None
    eff_max_reviews = int(max_reviews) if max_reviews is not None else None
    if (
        eff_min_reviews is not None
        and eff_max_reviews is not None
        and eff_min_reviews > eff_max_reviews
    ):
        eff_min_reviews, eff_max_reviews = eff_max_reviews, eff_min_reviews

    if high_rated:
        eff_min_pct = max(85, eff_min_pct) if eff_min_pct is not None else 85
        eff_min_reviews = max(100, eff_min_reviews) if eff_min_reviews is not None else 100

    if eff_min_pct is not None or eff_max_pct is not None:
        game_where_clauses.append("g.steam_positive_pct IS NOT NULL")
        if eff_min_pct is not None:
            game_where_clauses.append("g.steam_positive_pct >= ?")
            game_params.append(eff_min_pct)
        if eff_max_pct is not None:
            game_where_clauses.append("g.steam_positive_pct <= ?")
            game_params.append(eff_max_pct)

    if eff_max_reviews is not None:
        game_where_clauses.append("g.steam_appid IS NOT NULL")
        game_where_clauses.append("g.steam_review_count <= ?")
        game_params.append(eff_max_reviews)

    if eff_min_reviews is not None:
        game_where_clauses.append("g.steam_review_count >= ?")
        game_params.append(eff_min_reviews)

    # 標籤多選（AND 語意：每個選中 tag 皆符合）
    for tid in norm_tags:
        game_where_clauses.append(
            "EXISTS (SELECT 1 FROM game_tags gt WHERE gt.game_id = g.id AND gt.tag_id = ?)"
        )
        game_params.append(tid)

    cte_sql = ""
    params: list[Any] = []
    where_clauses: list[str] = []

    home_banned_token = f'"{norm_home_cc}"'
    home_join_sql = (
        ""
        if is_tw_home
        else """
            LEFT JOIN prices hp
              ON hp.game_id = g.id
             AND hp.currency = ?
             AND hp.stock_available = 1
             AND INSTR(g.not_available_regions, ?) = 0
        """
    )
    home_join_params: list[Any] = (
        [] if is_tw_home else [norm_home_cur, home_banned_token]
    )

    if norm_mode == "single":
        from_sql = f"""
            FROM games g
            JOIN prices p ON p.game_id = g.id
            JOIN currencies c ON c.currency = p.currency{home_join_sql}
        """
        params.extend(home_join_params)
        where_clauses.append("p.currency = ?")
        params.append(norm_currency)
        where_clauses.append("p.stock_available = 1")
        where_clauses.append("p.final_usd IS NOT NULL")
        where_clauses.extend(game_where_clauses)
        params.extend(game_params)

        col_target_currency = "p.currency"
        col_target_symbol = "c.symbol"
        col_target_decimals = "c.decimals"
        col_target_base = "p.base_price"
        col_target_local = "p.final_price"
        col_target_usd = "p.final_usd"
        col_ratio = "p.ratio_to_usd"
        col_save_usd = "p.save_usd"
    elif not norm_currencies or frozenset(norm_currencies) == DEFAULT_SELECTED_CURRENCIES:
        # mode == "multi" 且未自訂幣別（或與預設主力 36 幣別完全相同）：
        # 直接走預計算 best_major_*（僅含 default_selected=1 且有庫存，天然排除 RUB）
        from_sql = f"FROM games g{home_join_sql}"
        params.extend(home_join_params)
        where_clauses.append("g.best_major_usd IS NOT NULL")
        where_clauses.extend(game_where_clauses)
        params.extend(game_params)

        col_target_currency = "g.best_major_currency"
        col_target_symbol = "g.best_major_symbol"
        col_target_decimals = "g.best_major_decimals"
        col_target_base = "g.best_major_base"
        col_target_local = "g.best_major_local"
        col_target_usd = "g.best_major_usd"
        col_ratio = "g.best_major_ratio"
        col_save_usd = "g.best_major_save_usd"
    else:
        # mode == "multi" 且有自訂幣別集合：
        # 存在遊戲層級篩選時先以 filtered_games CTE 縮減候選 game_id，
        # 再限定 p.game_id IN (SELECT id FROM filtered_games)，避免對 70 萬筆 prices 全表 GROUP BY。
        placeholders = ",".join("?" for _ in norm_currencies)
        if game_where_clauses:
            fg_where_sql = " AND ".join(game_where_clauses)
            cte_sql = f"""
                WITH filtered_games AS (
                    SELECT g.id
                    FROM games g
                    WHERE {fg_where_sql}
                ),
                best_prices AS (
                    SELECT
                        p.game_id,
                        p.currency,
                        p.base_price,
                        p.final_price,
                        MIN(p.final_usd) AS final_usd,
                        p.ratio_to_usd,
                        p.save_usd
                    FROM prices p
                    WHERE p.game_id IN (SELECT id FROM filtered_games)
                      AND p.currency IN ({placeholders})
                      AND p.stock_available = 1
                      AND p.final_usd IS NOT NULL
                    GROUP BY p.game_id
                )
            """
            params.extend(game_params)
            params.extend(norm_currencies)
        else:
            # 無遊戲層級條件時：幣別數較多（>= 6）改走 game_id 順序索引避免 TEMP B-TREE GROUP BY
            game_scope_clause = (
                "p.game_id IN (SELECT id FROM games)\n                      AND "
                if len(norm_currencies) >= 6
                else ""
            )
            cte_sql = f"""
                WITH best_prices AS (
                    SELECT
                        p.game_id,
                        p.currency,
                        p.base_price,
                        p.final_price,
                        MIN(p.final_usd) AS final_usd,
                        p.ratio_to_usd,
                        p.save_usd
                    FROM prices p
                    WHERE {game_scope_clause}p.currency IN ({placeholders})
                      AND p.stock_available = 1
                      AND p.final_usd IS NOT NULL
                    GROUP BY p.game_id
                )
            """
            params.extend(norm_currencies)

        from_sql = f"""
            FROM best_prices rp
            JOIN games g ON g.id = rp.game_id
            JOIN currencies c ON c.currency = rp.currency{home_join_sql}
        """
        params.extend(home_join_params)

        col_target_currency = "rp.currency"
        col_target_symbol = "c.symbol"
        col_target_decimals = "c.decimals"
        col_target_base = "rp.base_price"
        col_target_local = "rp.final_price"
        col_target_usd = "rp.final_usd"
        col_ratio = "rp.ratio_to_usd"
        col_save_usd = "rp.save_usd"

    if home_only and not is_tw_home:
        where_clauses.append("hp.game_id IS NOT NULL")

    if is_tw_home:
        col_home_final = "g.twd_final"
        col_home_usd = "g.twd_usd"
        col_home_available = "g.tw_available"
    else:
        col_home_final = "hp.final_price"
        col_home_usd = "hp.final_usd"
        col_home_available = "(CASE WHEN hp.game_id IS NOT NULL THEN 1 ELSE 0 END)"
    col_home_banned = (
        f'(CASE WHEN INSTR(g.not_available_regions, \'{home_banned_token}\') > 0 THEN 1 ELSE 0 END)'
    )

    if eff_min_ratio is not None:
        where_clauses.append(f"{col_ratio} IS NOT NULL AND {col_ratio} >= ?")
        params.append(eff_min_ratio)

    if eff_max_ratio is not None:
        where_clauses.append(f"{col_ratio} IS NOT NULL AND {col_ratio} <= ?")
        params.append(eff_max_ratio)

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    short_desc_col = ",\n        g.short_desc_zh" if include_short_desc else ""
    select_cols = f"""
        g.id,
        g.title,
        g.title_zh,
        g.publisher,
        g.developer,
        g.link,
        g.image_url,
        g.drm,
        g.platforms,
        g.is_dlc,
        g.parent_game_id,
        g.on_sale,
        g.discount_end,
        g.usd_base,
        g.usd_final,
        g.usd_discount_pct,
        g.twd_final,
        g.twd_usd,
        g.tw_available,
        {col_home_final} AS home_final,
        {col_home_usd} AS home_usd,
        {col_home_available} AS home_available,
        {col_home_banned} AS home_banned,
        g.currency_count,
        g.region_lock_hint,
        g.steam_appid,
        g.steam_review_count,
        g.steam_positive_pct,
        g.steam_review_score,
        g.steam_review_label,
        g.tags_json,
        g.data_source,
        g.hist_low_usd,
        g.hist_low_cur,
        g.hist_low_date,
        g.prev_best_usd,
        g.price_drop_usd,
        g.price_drop_pct,
        g.hist_status,
        g.is_nsfw{short_desc_col},
        {col_target_currency} AS target_currency,
        {col_target_symbol} AS target_symbol,
        {col_target_decimals} AS target_decimals,
        {col_target_base} AS target_base,
        {col_target_local} AS target_local,
        {col_target_usd} AS target_usd,
        {col_ratio} AS ratio,
        {col_save_usd} AS save_usd
    """

    # 高評價 × 低價綜合推薦分（100% SQLite 原生純算術，跨平台免外部數學函式）
    value_score_expr = (
        "(CASE "
        "WHEN g.steam_positive_pct IS NULL OR g.steam_review_count <= 0 THEN NULL "
        "ELSE ("
        "CASE "
        "WHEN g.steam_review_count >= 1000 THEN 1.5 "
        "WHEN g.steam_review_count >= 200 THEN 1.3 "
        "WHEN g.steam_review_count >= 50 THEN 1.15 "
        "WHEN g.steam_review_count >= 10 THEN 1.0 "
        "ELSE 0.6 END "
        f"* g.steam_positive_pct / MAX(COALESCE({col_ratio}, 1.0), 0.12)"
        ") END)"
    )

    sort_map = {
        "ratio": f"{col_ratio} {order_dir} NULLS LAST, {col_target_usd} ASC NULLS LAST, g.id ASC",
        "target_usd": f"{col_target_usd} {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "save_usd": f"{col_save_usd} {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "usd_final": f"g.usd_final {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "usd_discount_pct": f"g.usd_discount_pct {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "twd_final": f"g.twd_final {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "home_final": f"{col_home_final} {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "title": f"g.title COLLATE NOCASE {order_dir}, g.id ASC",
        "review_pct": f"g.steam_positive_pct {order_dir} NULLS LAST, g.steam_review_count DESC, {col_ratio} ASC NULLS LAST, g.id ASC",
        "review_count": f"g.steam_review_count {order_dir}, g.steam_positive_pct DESC NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "value_score": f"{value_score_expr} {order_dir} NULLS LAST, g.steam_review_count DESC, {col_ratio} ASC NULLS LAST, g.id ASC",
        "price_drop_pct": (
            f"g.price_drop_pct {order_dir}, "
            "CASE g.hist_status WHEN 'new_low' THEN 0 WHEN 'dropped' THEN 1 WHEN 'at_low' THEN 2 ELSE 3 END ASC, "
            f"{col_ratio} ASC NULLS LAST, g.id ASC"
        ),
    }
    order_params: list[Any] = []
    if exact_priority_id:
        order_by_sql = (
            f"ORDER BY (CASE WHEN LOWER(g.id) = LOWER(?) THEN 0 ELSE 1 END) ASC, "
            f"{sort_map[norm_sort]}"
        )
        order_params.append(exact_priority_id)
    else:
        order_by_sql = f"ORDER BY {sort_map[norm_sort]}"

    base_sql = f"{cte_sql}\nSELECT {select_cols}\n{from_sql}\n{where_sql}"
    window_sql = f"{cte_sql}\nSELECT COUNT(*) OVER() AS _total, {select_cols}\n{from_sql}\n{where_sql}"
    count_sql = f"{cte_sql}\nSELECT COUNT(*) AS cnt\n{from_sql}\n{where_sql}"
    return base_sql, window_sql, count_sql, params, order_by_sql, order_params, home_meta


def query_games(
    conn: sqlite3.Connection,
    *,
    mode: str = "multi",
    currency: str = "UAH",
    currencies: Iterable[str] | str | None = None,
    q: str = "",
    min_ratio: float | None = None,
    max_ratio: float | None = None,
    min_usd: float | None = None,
    max_usd: float | None = None,
    on_sale: bool = False,
    steam_only: bool = False,
    tw_only: bool = False,
    home_currency: str = "TWD",
    home_country: str | None = None,
    home_only: bool = False,
    exclude_locked_sku: bool = False,
    exclude_three_currency: bool = False,
    min_positive_pct: int | None = None,
    max_positive_pct: int | None = None,
    min_reviews: int | None = None,
    max_reviews: int | None = None,
    high_rated: bool = False,
    content_type: str = "all",
    nsfw_mode: str = "all",
    price_trend: str = "all",
    tags: Iterable[int | str] | str | None = None,
    game_ids: Iterable[str] | str | None = None,
    sort: str = "ratio",
    order: str = "asc",
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """分頁查詢跨區比價遊戲清單。"""
    norm_page = max(1, int(page))
    norm_page_size = max(1, min(MAX_GAME_IDS, int(page_size)))
    offset = (norm_page - 1) * norm_page_size

    link_plan = _resolve_link_query_plan(conn, q) if (q or "").strip() else None

    _, window_sql, count_sql, params, order_by_sql, order_params, home_meta = _build_games_query(
        mode=mode,
        currency=currency,
        currencies=currencies,
        q=q,
        min_ratio=min_ratio,
        max_ratio=max_ratio,
        min_usd=min_usd,
        max_usd=max_usd,
        on_sale=on_sale,
        steam_only=steam_only,
        tw_only=tw_only,
        home_currency=home_currency,
        home_country=home_country,
        home_only=home_only,
        exclude_locked_sku=exclude_locked_sku,
        exclude_three_currency=exclude_three_currency,
        min_positive_pct=min_positive_pct,
        max_positive_pct=max_positive_pct,
        min_reviews=min_reviews,
        max_reviews=max_reviews,
        high_rated=high_rated,
        content_type=content_type,
        nsfw_mode=nsfw_mode,
        price_trend=price_trend,
        tags=tags,
        game_ids=game_ids,
        sort=sort,
        order=order,
        link_plan=link_plan,
    )

    data_sql = f"{window_sql}\n{order_by_sql}\nLIMIT ? OFFSET ?"
    rows = conn.execute(data_sql, [*params, *order_params, norm_page_size, offset]).fetchall()
    if rows:
        total = int(rows[0]["_total"])
    elif norm_page == 1:
        total = 0
    else:
        total_row = conn.execute(count_sql, params).fetchone()
        total = int(total_row["cnt"]) if total_row is not None else 0

    total_pages = math.ceil(total / norm_page_size) if total > 0 else 0
    exact_link_id = (
        str(link_plan["exact_game_id"])
        if link_plan and link_plan.get("match_type") == "exact_game_id" and link_plan.get("exact_game_id")
        else None
    )
    items = [
        _row_to_list_item(row, home_meta=home_meta, exact_link_id=exact_link_id)
        for row in rows
    ]

    result: dict[str, Any] = {
        "total": total,
        "page": norm_page,
        "page_size": norm_page_size,
        "total_pages": total_pages,
        "items": items,
    }
    if link_plan is not None:
        parsed_meta = dict(link_plan["parsed"])
        parsed_meta["matched_exact_id"] = exact_link_id
        parsed_meta["fallback_used"] = bool(link_plan.get("fallback_used"))
        result["parsed_link"] = parsed_meta
    return result


def pick_lucky_game(
    conn: sqlite3.Connection,
    **filters: Any,
) -> dict[str, Any] | None:
    """從符合目前篩選條件的遊戲池中隨機抽選一款遊戲與滾輪候選列。

    若篩選池為空回傳 None；否則回傳：
    {"pool_size": int, "picked": dict, "reel": list[dict]}。
    """
    q_val = str(filters.get("q", "") or "")
    link_plan = _resolve_link_query_plan(conn, q_val) if q_val.strip() else None

    _, window_sql, _, params, _, _, home_meta = _build_games_query(
        mode=filters.get("mode", "multi"),
        currency=filters.get("currency", "UAH"),
        currencies=filters.get("currencies"),
        q=q_val,
        min_ratio=filters.get("min_ratio"),
        max_ratio=filters.get("max_ratio"),
        min_usd=filters.get("min_usd"),
        max_usd=filters.get("max_usd"),
        on_sale=bool(filters.get("on_sale", False)),
        steam_only=bool(filters.get("steam_only", False)),
        tw_only=bool(filters.get("tw_only", False)),
        home_currency=filters.get("home_currency", "TWD"),
        home_country=filters.get("home_country"),
        home_only=bool(filters.get("home_only", False)),
        exclude_locked_sku=bool(filters.get("exclude_locked_sku", False)),
        exclude_three_currency=bool(filters.get("exclude_three_currency", False)),
        min_positive_pct=filters.get("min_positive_pct"),
        max_positive_pct=filters.get("max_positive_pct"),
        min_reviews=filters.get("min_reviews"),
        max_reviews=filters.get("max_reviews"),
        high_rated=bool(filters.get("high_rated", False)),
        content_type=filters.get("content_type", "all"),
        nsfw_mode=filters.get("nsfw_mode", "all"),
        price_trend=filters.get("price_trend", "all"),
        tags=filters.get("tags"),
        game_ids=filters.get("game_ids"),
        sort="ratio",
        order="asc",
        include_short_desc=True,
        link_plan=link_plan,
    )

    sql = f"{window_sql}\nORDER BY RANDOM()\nLIMIT 12"
    rows = conn.execute(sql, params).fetchall()
    if not rows:
        return None

    pool_size = int(rows[0]["_total"])
    picked = _row_to_list_item(rows[0], include_short_desc=True, home_meta=home_meta)
    reel = [
        {
            "id": r["id"],
            "title": r["title"],
            "title_zh": r["title_zh"] or "",
            "target_currency": r["target_currency"],
            "target_local": r["target_local"],
            "ratio": r["ratio"],
        }
        for r in rows
    ]
    return {
        "pool_size": pool_size,
        "picked": picked,
        "reel": reel,
    }


def get_game_detail(conn: sqlite3.Connection, game_id: str) -> dict[str, Any] | None:
    """取得單一遊戲完整資料、Steam 評價與標籤及全部幣別價格矩陣。"""
    row = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    if row is None:
        return None

    price_rows = conn.execute(
        """
        SELECT
            p.currency,
            c.name_zh,
            c.symbol,
            c.decimals,
            c.country_codes,
            c.tier,
            c.default_selected,
            c.is_anomaly_fx,
            p.base_price,
            p.final_price,
            p.discount_pct,
            p.final_usd,
            p.ratio_to_usd,
            p.save_usd,
            p.stock_available
        FROM prices p
        JOIN currencies c ON c.currency = p.currency
        WHERE p.game_id = ?
        ORDER BY
            p.stock_available DESC,
            p.final_usd ASC NULLS LAST,
            p.currency ASC
        """,
        (game_id,),
    ).fetchall()

    prices = [
        {
            "currency": pr["currency"],
            "name_zh": pr["name_zh"],
            "symbol": pr["symbol"],
            "decimals": int(pr["decimals"]),
            "country_codes": _parse_json_list(pr["country_codes"]),
            "tier": pr["tier"],
            "default_selected": bool(pr["default_selected"]),
            "is_anomaly_fx": bool(pr["is_anomaly_fx"]),
            "base_price": pr["base_price"],
            "final_price": pr["final_price"],
            "discount_pct": pr["discount_pct"],
            "final_usd": pr["final_usd"],
            "ratio_to_usd": pr["ratio_to_usd"],
            "save_usd": pr["save_usd"],
            "stock_available": bool(pr["stock_available"]),
        }
        for pr in price_rows
    ]

    steam_appid = (
        int(row["steam_appid"]) if row["steam_appid"] is not None else None
    )
    links = build_steam_links(steam_appid, row["title"])

    # 還原歷史價格走勢點與美區史低
    days_meta_row = conn.execute(
        "SELECT value FROM meta WHERE key = 'history_days_json'"
    ).fetchone()
    history_days = [
        str(d).strip()
        for d in _parse_json_list(days_meta_row["value"] if days_meta_row else None)
        if str(d).strip()
    ]
    hist_row = conn.execute(
        "SELECT pts_json FROM game_price_history WHERE game_id = ?",
        (game_id,),
    ).fetchone()
    raw_pts = _parse_json_list(hist_row["pts_json"] if hist_row else None)
    history_points: list[dict[str, Any]] = []
    us_vals: list[float] = []
    for pt in raw_pts:
        if not isinstance(pt, (list, tuple)) or len(pt) < 3:
            continue
        try:
            d_idx = int(pt[0])
        except (TypeError, ValueError):
            continue
        if not (0 <= d_idx < len(history_days)):
            continue
        best_usd_val = _to_float_or_none(pt[1])
        if best_usd_val is None:
            continue
        best_cur_val = str(pt[2] or "USD").strip().upper() or "USD"
        usd_final_val = _to_float_or_none(pt[3]) if len(pt) > 3 else None
        if usd_final_val is not None:
            us_vals.append(usd_final_val)
        history_points.append(
            {
                "date": history_days[d_idx],
                "best_usd": best_usd_val,
                "best_cur": best_cur_val,
                "usd_final": usd_final_val,
            }
        )
    us_lo = min(us_vals) if us_vals else None

    price_history = {
        "tracked_days": len(history_days),
        "latest_day": history_days[-1] if history_days else "",
        "lo_usd": row["hist_low_usd"],
        "lo_cur": row["hist_low_cur"] or "",
        "lo_date": row["hist_low_date"] or "",
        "us_lo": us_lo,
        "prev_usd": row["prev_best_usd"],
        "points": history_points,
    }

    return {
        "id": row["id"],
        "sku": row["sku"],
        "title": row["title"],
        "title_zh": row["title_zh"] or "",
        "publisher": row["publisher"],
        "steam_publisher": row["steam_publisher"] or "",
        "developer": row["developer"] or "",
        "short_desc_zh": row["short_desc_zh"] or "",
        "link": row["link"],
        "image_url": row["image_url"],
        "image_small_url": row["image_small_url"],
        "drm": row["drm"],
        "platforms": _parse_json_list(row["platforms"]),
        "is_dlc": _is_dlc_bool(row["is_dlc"]),
        "parent_game_id": row["parent_game_id"] or "",
        "state": row["state"],
        "release_date": row["release_date"],
        "on_sale": bool(row["on_sale"]),
        "discount_start": row["discount_start"],
        "discount_end": row["discount_end"],
        "usd_base": row["usd_base"],
        "usd_final": row["usd_final"],
        "usd_discount_pct": row["usd_discount_pct"],
        "twd_base": row["twd_base"],
        "twd_final": row["twd_final"],
        "twd_usd": row["twd_usd"],
        "tw_available": bool(row["tw_available"]),
        "currency_count": int(row["currency_count"]),
        "region_lock_hint": row["region_lock_hint"],
        "not_available_regions": _parse_json_list(row["not_available_regions"]),
        "region_stock_available": _parse_json_list(row["region_stock_available"]),
        "best_major_currency": row["best_major_currency"],
        "best_major_symbol": row["best_major_symbol"],
        "best_major_decimals": (
            int(row["best_major_decimals"])
            if row["best_major_decimals"] is not None
            else None
        ),
        "best_major_base": row["best_major_base"],
        "best_major_local": row["best_major_local"],
        "best_major_usd": row["best_major_usd"],
        "best_major_ratio": row["best_major_ratio"],
        "best_major_save_usd": row["best_major_save_usd"],
        "steam_appid": steam_appid,
        "steam_review_count": int(row["steam_review_count"] or 0),
        "steam_positive_pct": (
            int(row["steam_positive_pct"])
            if row["steam_positive_pct"] is not None
            else None
        ),
        "steam_review_score": int(row["steam_review_score"] or 0),
        "steam_review_label": row["steam_review_label"] or "",
        "tags": _parse_tags_json(row["tags_json"], limit=8),
        "steamdb_packages_url": links["steamdb_packages_url"],
        "steam_store_url": links["steam_store_url"],
        "data_source": row["data_source"] or "rss",
        "hist_low_usd": row["hist_low_usd"],
        "hist_low_cur": row["hist_low_cur"] or "",
        "hist_low_date": row["hist_low_date"] or "",
        "prev_best_usd": row["prev_best_usd"],
        "price_drop_usd": float(row["price_drop_usd"] or 0.0),
        "price_drop_pct": float(row["price_drop_pct"] or 0.0),
        "hist_status": row["hist_status"] or "baseline",
        "is_nsfw": bool(row["is_nsfw"]),
        "price_history": price_history,
        "prices": prices,
    }


def iter_export_rows(
    conn: sqlite3.Connection,
    **filters: Any,
) -> Iterator[dict[str, Any]]:
    """複用 query_games 查詢條件匯出全量匹配結果（上限 20000 筆）。"""
    limit_val = filters.pop("limit", EXPORT_MAX_ROWS)
    limit = max(1, min(EXPORT_MAX_ROWS, int(limit_val)))

    # 安全忽略僅用於分頁的參數
    filters.pop("page", None)
    filters.pop("page_size", None)

    q_val = str(filters.get("q", "") or "")
    link_plan = _resolve_link_query_plan(conn, q_val) if q_val.strip() else None

    base_sql, _, _, params, order_by_sql, order_params, home_meta = _build_games_query(
        mode=filters.get("mode", "multi"),
        currency=filters.get("currency", "UAH"),
        currencies=filters.get("currencies"),
        q=q_val,
        min_ratio=filters.get("min_ratio"),
        max_ratio=filters.get("max_ratio"),
        min_usd=filters.get("min_usd"),
        max_usd=filters.get("max_usd"),
        on_sale=bool(filters.get("on_sale", False)),
        steam_only=bool(filters.get("steam_only", False)),
        tw_only=bool(filters.get("tw_only", False)),
        home_currency=filters.get("home_currency", "TWD"),
        home_country=filters.get("home_country"),
        home_only=bool(filters.get("home_only", False)),
        exclude_locked_sku=bool(filters.get("exclude_locked_sku", False)),
        exclude_three_currency=bool(filters.get("exclude_three_currency", False)),
        min_positive_pct=filters.get("min_positive_pct"),
        max_positive_pct=filters.get("max_positive_pct"),
        min_reviews=filters.get("min_reviews"),
        max_reviews=filters.get("max_reviews"),
        high_rated=bool(filters.get("high_rated", False)),
        content_type=filters.get("content_type", "all"),
        nsfw_mode=filters.get("nsfw_mode", "all"),
        price_trend=filters.get("price_trend", "all"),
        tags=filters.get("tags"),
        game_ids=filters.get("game_ids"),
        sort=filters.get("sort", "ratio"),
        order=filters.get("order", "asc"),
        link_plan=link_plan,
    )

    sql = f"{base_sql}\n{order_by_sql}\nLIMIT ?"
    exact_link_id = (
        str(link_plan["exact_game_id"])
        if link_plan and link_plan.get("match_type") == "exact_game_id" and link_plan.get("exact_game_id")
        else None
    )
    cursor = conn.execute(sql, [*params, *order_params, limit])
    try:
        while True:
            batch = cursor.fetchmany(500)
            if not batch:
                break
            for row in batch:
                yield _row_to_list_item(
                    row, home_meta=home_meta, exact_link_id=exact_link_id
                )
    finally:
        cursor.close()
