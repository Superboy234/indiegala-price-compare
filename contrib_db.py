#!/usr/bin/env python3
"""社群額外 DB 與輕量貢獻包（Contribution DB / Pack）導出、校驗、檢視與拼入系統。

僅使用 Python 3.12 標準庫（零第三方套件）。

背景說明：
IndieGala 官方多幣別 RSS 僅收錄約 9,387 款遊戲，其餘約 4,091 款批發目錄商品
（如 SEGA / ATLUS Persona 系列、Capcom、Bandai 與多數成人分類作品）需透過
`/games/ajax/all` 依出口地區逐區掃描。本模組提供：
1. 自動脫敏導出兩種標準交換格式：
   - 格式 A：輕量貢獻包（`.igpack.json.gz` / `.igpack.json`，預設推薦用於 GitHub PR）
   - 格式 B：獨立脫敏 SQLite 額外 DB（`.db` / `.sqlite`，可直接本機交換與拼入）
2. 嚴格防投毒與完整性校驗（`validate`）：格式標頭、SHA-256、幣別白名單、價格合理性、
   URL 白名單與零本機路徑／個資掃描。
3. 唯讀預覽分析（`inspect`）：檢視來源摘要並可對照主庫預覽新增／補齊筆數。
4. 交易原子、冪等拼入主庫（`merge`）：支援 `smart` / `keep-existing` / `prefer-contrib`
   衝突策略與 `--dry-run`，拼入後自動完整重算衍生欄位、FTS5 索引與 `meta` 統計。
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import hmac
import html
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from currency_map import (
    ANOMALY_FX_CURRENCIES,
    CURRENCY_MAP,
    EXCLUDED_DEFAULT_MAJOR,
    get_currency_info,
    is_currency_available,
)
from db import DEFAULT_DB_PATH, compute_is_nsfw, get_connection, init_schema

BASE_DIR: Path = Path(__file__).resolve().parent
DEFAULT_CONTRIB_DIR: Path = BASE_DIR / "contrib"
DEFAULT_FX_CACHE_PATH: Path = BASE_DIR / "data" / "fx_rates.json"

PACK_FORMAT: str = "indiegala-contrib-pack"
DB_FORMAT: str = "indiegala-contrib-db"
SCHEMA_VERSION: int = 1

SITE_BASE_URL: str = "https://www.indiegala.com"
CDN_BASE_URL: str = "https://www.indiegalacdn.com/"
ALLOWED_LINK_HOSTS: frozenset[str] = frozenset({"www.indiegala.com"})
ALLOWED_IMAGE_HOSTS: frozenset[str] = frozenset(
    {"www.indiegalacdn.com", "www.indiegala.com"}
)
VALID_CURRENCIES: frozenset[str] = frozenset(CURRENCY_MAP.keys())
VALID_DATA_SOURCES: frozenset[str] = frozenset({"catalog", "rss", "contrib"})
VALID_CONFLICT_MODES: frozenset[str] = frozenset(
    {"smart", "keep-existing", "prefer-contrib"}
)

# 防溢出／防投毒上限（主庫實測 IRR/LBP 合法最高單價約 3e8，取 1e10 留足安全餘裕）
MAX_PRICE_AMOUNT: float = 1e10
# 防止壓縮炸彈（gzip bomb）之解壓上限（200 MiB）
MAX_DECOMPRESSED_BYTES: int = 200 * 1024 * 1024
MAX_RAW_FILE_BYTES: int = 200 * 1024 * 1024

MAX_GAME_ID_LEN: int = 128
MAX_TITLE_LEN: int = 300
MAX_SKU_LEN: int = 200
MAX_PUBLISHER_LEN: int = 200
MAX_URL_LEN: int = 512
MAX_DRM_LEN: int = 64
MAX_NOTE_LEN: int = 300
MAX_SOURCE_LEN: int = 64

_SQLITE_HEADER_MAGIC: bytes = b"SQLite format 3\x00"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ISO_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
_SAFE_GAME_ID_RE = re.compile(r"^[A-Za-z0-9._:@+-]{1,128}$")
_SAFE_REL_STORE_PATH_RE = re.compile(r"^/store/[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+$")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")

# 嚴格零本機路徑／個人隱私敏感字樣偵測規則
_SENSITIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "windows_user_path",
        re.compile(r"[A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]", re.IGNORECASE),
    ),
    (
        "windows_drive_path",
        re.compile(r"(?:^|[\s\"'(\[])[A-Za-z]:\\[^\s\"']{2,}"),
    ),
    (
        "unc_network_path",
        re.compile(r"(?:^|[\s\"'(\[])\\\\[A-Za-z0-9._-]+\\[^\s\"']+"),
    ),
    (
        "unix_home_path",
        re.compile(r"(?:^|[\s\"'(\[])/(?:Users|home)/[A-Za-z0-9._-]+", re.IGNORECASE),
    ),
    (
        "unix_root_path",
        re.compile(r"(?:^|[\s\"'(\[])/root(?:/|$)"),
    ),
    (
        "file_uri",
        re.compile(r"file://", re.IGNORECASE),
    ),
    (
        "email_provider",
        re.compile(
            r"@(?:gmail|outlook|hotmail|yahoo|icloud|protonmail|proton|qq|163|126|live|msn)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "email_address",
        re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}\b"),
    ),
    (
        "private_or_loopback_ip",
        re.compile(
            r"(?:^|[^0-9.])("
            r"127\.0\.0\.1|"
            r"192\.168\.\d{1,3}\.\d{1,3}|"
            r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
            r"172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
            r")(?:[^0-9.]|$)"
        ),
    ),
    (
        "localhost_endpoint",
        re.compile(r"\blocalhost:\d{2,5}\b", re.IGNORECASE),
    ),
)

_PLATFORM_TO_SHORT: dict[str, str] = {
    "windows": "win",
    "win": "win",
    "win32": "win",
    "win64": "win",
    "mac": "mac",
    "macos": "mac",
    "osx": "mac",
    "apple": "mac",
    "linux": "linux",
    "steamos": "linux",
}
_PLATFORM_TO_DB_NAME: dict[str, str] = {
    "win": "Windows",
    "mac": "Mac",
    "linux": "Linux",
}
_PLATFORM_CANONICAL_ORDER: tuple[str, ...] = ("win", "mac", "linux")

_SKU_LOCK_PATTERNS: tuple[tuple[str, re.Pattern[str], re.Pattern[str]], ...] = (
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
)

CONTRIB_DB_SCHEMA_SQL: str = """
CREATE TABLE contrib_manifest (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE games (
    id TEXT PRIMARY KEY,
    sku TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    publisher TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL DEFAULT '',
    drm TEXT NOT NULL DEFAULT '',
    platforms TEXT NOT NULL DEFAULT '',
    is_dlc INTEGER NOT NULL DEFAULT 0,
    data_source TEXT NOT NULL DEFAULT 'catalog'
);

CREATE TABLE prices (
    game_id TEXT NOT NULL,
    currency TEXT NOT NULL,
    base_price REAL NOT NULL,
    final_price REAL NOT NULL,
    discount_pct REAL NOT NULL DEFAULT 0.0,
    on_sale INTEGER NOT NULL DEFAULT 0,
    stock_available INTEGER NOT NULL DEFAULT 1,
    region_blocked INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (game_id, currency),
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE
);

CREATE INDEX idx_contrib_prices_currency ON prices(currency);
"""

_ALLOWED_CONTRIB_TABLES: frozenset[str] = frozenset(
    {"contrib_manifest", "games", "prices"}
)


@dataclass
class ValidationResult:
    """單一貢獻檔之校驗結果。"""

    path: Path
    ok: bool
    file_format: str = ""
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    payload: dict[str, Any] | None = None

    def to_summary_dict(self) -> dict[str, Any]:
        stats = (self.payload or {}).get("stats") or {}
        regions = (self.payload or {}).get("regions") or []
        return {
            "path": str(self.path),
            "ok": self.ok,
            "format": self.file_format,
            "schema_version": (self.payload or {}).get("schema_version"),
            "exported_at": (self.payload or {}).get("exported_at"),
            "source": (self.payload or {}).get("source"),
            "game_count": stats.get("game_count", 0),
            "price_count": stats.get("price_count", 0),
            "currencies": sorted(
                {str(r.get("currency") or "").upper() for r in regions if r.get("currency")}
            ),
            "sha256": (self.payload or {}).get("sha256", ""),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


# ---------------------------------------------------------------------------
# 基礎正規化、脫敏與安全校驗輔助函式
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso_utc(raw: str | None) -> datetime | None:
    text = (raw or "").strip()
    if not text or len(text) > 64:
        return None
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt


def _is_real_number(val: Any) -> bool:
    return (
        isinstance(val, (int, float))
        and not isinstance(val, bool)
        and math.isfinite(float(val))
    )


def _find_sensitive_leak(text: str | None) -> str | None:
    """檢查字串是否包含本機路徑、帳號信箱或內網 IP，命中時回傳規則代碼。"""
    if not text:
        return None
    for rule_name, pattern in _SENSITIVE_PATTERNS:
        if pattern.search(text):
            return rule_name
    return None


def _normalize_platforms_short(raw: Any) -> str:
    """將主庫 JSON 陣列、Python list 或逗號字串正規化為緊湊標準字串（如 'win,mac'）。"""
    tokens: list[str] = []
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, str):
        s = raw.strip()
        if not s:
            items = []
        elif s.startswith("["):
            try:
                parsed = json.loads(s)
                items = parsed if isinstance(parsed, list) else [s]
            except ValueError:
                items = [p.strip() for p in s.split(",") if p.strip()]
        else:
            items = [p.strip() for p in re.split(r"[,;/|\s]+", s) if p.strip()]
    else:
        items = []

    seen: set[str] = set()
    for item in items:
        mapped = _PLATFORM_TO_SHORT.get(str(item or "").strip().lower())
        if mapped and mapped not in seen:
            seen.add(mapped)
            tokens.append(mapped)
    ordered = [p for p in _PLATFORM_CANONICAL_ORDER if p in seen]
    return ",".join(ordered)


def _platforms_short_to_db_json(platforms_short: str) -> str:
    """將緊湊平台字串（如 'win,mac'）轉為主庫標準 JSON 陣列字串（如 '[\"Windows\", \"Mac\"]'）。"""
    short_norm = _normalize_platforms_short(platforms_short)
    if not short_norm:
        return "[]"
    names = [
        _PLATFORM_TO_DB_NAME[tok]
        for tok in short_norm.split(",")
        if tok in _PLATFORM_TO_DB_NAME
    ]
    return json.dumps(names, ensure_ascii=False)


def sanitize_link(raw_url: str | None) -> str:
    """將商品連結脫敏為相對路徑 `/store/...`（非白名單或異常網址強制清空）。"""
    text = html.unescape(str(raw_url or "")).strip()
    if not text or len(text) > MAX_URL_LEN or _CONTROL_CHAR_RE.search(text):
        return ""
    if "\\" in text or ".." in text:
        return ""

    if text.startswith("/"):
        if text.startswith("//"):
            return ""
        parsed = urlparse(text)
        clean_path = parsed.path
        if clean_path.startswith("/store/") and _SAFE_REL_STORE_PATH_RE.fullmatch(clean_path):
            return clean_path
        return ""

    parsed = urlparse(text)
    if parsed.scheme.lower() in {"https", "http"} and parsed.netloc.lower() in ALLOWED_LINK_HOSTS:
        clean_path = parsed.path
        if clean_path.startswith("/store/") and _SAFE_REL_STORE_PATH_RE.fullmatch(clean_path):
            return clean_path
    return ""


def sanitize_image_url(raw_url: str | None) -> str:
    """將封面圖片網址正規化並限制在 IndieGala 官方白名單網域。"""
    text = html.unescape(str(raw_url or "")).strip()
    if not text or text.lower() == "none" or len(text) > MAX_URL_LEN:
        return ""
    if _CONTROL_CHAR_RE.search(text) or "\\" in text or ".." in text:
        return ""
    if " " in text or "\t" in text:
        return ""

    lower = text.lower()
    if lower.startswith(("javascript:", "data:", "vbscript:", "file:")):
        return ""

    if lower.startswith(("https://", "http://")):
        parsed = urlparse(text)
        host = parsed.netloc.lower()
        if host not in ALLOWED_IMAGE_HOSTS:
            return ""
        if not parsed.path or parsed.path == "/":
            return ""
        rebuilt = f"https://{host}{parsed.path}"
        if parsed.query:
            rebuilt = f"{rebuilt}?{parsed.query}"
        return rebuilt if len(rebuilt) <= MAX_URL_LEN else ""

    if text.startswith("//") or ":" in text:
        return ""

    rebuilt = CDN_BASE_URL + text.lstrip("/")
    return rebuilt if len(rebuilt) <= MAX_URL_LEN else ""


def validate_link_url(raw_url: Any) -> str | None:
    """驗證貢獻檔中的 link 欄位是否符合安全白名單；合法回傳 None，否則回傳錯誤訊息。"""
    if not isinstance(raw_url, str):
        return "link 必須為字串"
    if not raw_url:
        return None
    if len(raw_url) > MAX_URL_LEN:
        return f"link 長度超過上限 ({MAX_URL_LEN})"
    if _CONTROL_CHAR_RE.search(raw_url) or "\\" in raw_url or ".." in raw_url:
        return "link 包含非法控制字元或路徑遍歷字元"
    if any(ch.isspace() for ch in raw_url):
        return "link 不得包含空白字元"

    lower = raw_url.lower()
    if lower.startswith(("javascript:", "data:", "vbscript:", "file:", "http://")):
        return "link 使用受禁止協定（僅允許相對路徑 /store/... 或 https://www.indiegala.com/...）"

    if raw_url.startswith("/"):
        if raw_url.startswith("//"):
            return "link 禁止 scheme-relative URL"
        if not raw_url.startswith("/store/") or not _SAFE_REL_STORE_PATH_RE.fullmatch(raw_url):
            return "相對 link 必須以合法 /store/... 路徑開頭"
        return None

    parsed = urlparse(raw_url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in ALLOWED_LINK_HOSTS:
        return "完整 link 僅允許 https://www.indiegala.com/..."
    if not parsed.path.startswith("/store/"):
        return "完整 link 路徑必須以 /store/ 開頭"
    return None


def validate_image_url(raw_url: Any) -> str | None:
    """驗證貢獻檔中的 image_url 是否符合安全白名單；合法回傳 None，否則回傳錯誤訊息。"""
    if not isinstance(raw_url, str):
        return "image_url 必須為字串"
    if not raw_url:
        return None
    if len(raw_url) > MAX_URL_LEN:
        return f"image_url 長度超過上限 ({MAX_URL_LEN})"
    if _CONTROL_CHAR_RE.search(raw_url) or "\\" in raw_url or ".." in raw_url:
        return "image_url 包含非法控制字元或路徑遍歷字元"
    if any(ch.isspace() for ch in raw_url):
        return "image_url 不得包含空白字元"

    lower = raw_url.lower()
    if lower.startswith(("javascript:", "data:", "vbscript:", "file:", "http://")):
        return "image_url 使用受禁止協定（僅允許 https://www.indiegalacdn.com/... 或 https://www.indiegala.com/...）"

    parsed = urlparse(raw_url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in ALLOWED_IMAGE_HOSTS:
        return "image_url 僅允許 https://www.indiegalacdn.com/... 或 https://www.indiegala.com/..."
    if not parsed.path or parsed.path == "/":
        return "image_url 缺少有效路徑"
    return None


def _to_db_full_link(link: str) -> str:
    """將貢獻檔相對路徑 `/store/...` 還原為主庫標準完整網址 `https://www.indiegala.com/store/...`。"""
    clean = (link or "").strip()
    if not clean:
        return ""
    if clean.startswith("/store/"):
        return SITE_BASE_URL + clean
    return clean


def _sanitize_text_field(raw: Any, max_len: int) -> str:
    text = html.unescape(str(raw or "")).strip()
    text = _CONTROL_CHAR_RE.sub(" ", text)
    text = " ".join(text.split())
    if len(text) > max_len:
        text = text[:max_len].rstrip()
    return text


def _detect_region_lock_hint(
    game_id: str,
    title: str,
    banned_regions: set[str],
) -> str:
    gid = (game_id or "").strip()
    t = (title or "").strip()
    for label, id_pat, title_pat in _SKU_LOCK_PATTERNS:
        if id_pat.search(gid) or title_pat.search(t):
            return label
    if banned_regions:
        return "RESTRICTED"
    return "WORLDWIDE"


def canonicalize_games_for_hash(games: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """建立跨格式一致（JSON / SQLite 同值同雜湊）的標準化遊戲價格物件。"""
    canonical: dict[str, Any] = {}
    for gid in sorted(games.keys()):
        g = games[gid]
        raw_prices = g.get("prices") or {}
        norm_prices: dict[str, Any] = {}
        for cur in sorted(raw_prices.keys()):
            p = raw_prices[cur]
            cur_u = str(cur).strip().upper()
            norm_prices[cur_u] = {
                "base": round(float(p["base"]), 6),
                "final": round(float(p["final"]), 6),
                "discount_pct": round(float(p["discount_pct"]), 2),
                "on_sale": bool(p["on_sale"]),
                "stock_available": bool(p["stock_available"]),
                "region_blocked": bool(p["region_blocked"]),
            }
        canonical[str(gid)] = {
            "title": str(g.get("title") or ""),
            "sku": str(g.get("sku") or ""),
            "publisher": str(g.get("publisher") or ""),
            "link": str(g.get("link") or ""),
            "image_url": str(g.get("image_url") or ""),
            "drm": str(g.get("drm") or ""),
            "platforms": _normalize_platforms_short(g.get("platforms") or ""),
            "is_dlc": 1 if int(g.get("is_dlc") or 0) else 0,
            "data_source": str(g.get("data_source") or "catalog"),
            "prices": norm_prices,
        }
    return canonical


def compute_games_sha256(games: dict[str, dict[str, Any]]) -> str:
    """計算標準化 `games` 內容之 SHA-256 完整性校驗碼（64 位小寫十六進位）。"""
    canonical = canonicalize_games_for_hash(games)
    encoded = json.dumps(
        canonical,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def is_contrib_file(path: Path) -> bool:
    """判斷路徑是否為支援之貢獻檔副檔名（`.igpack.json.gz` / `.igpack.json` / `.db` / `.sqlite`）。"""
    name_low = path.name.lower()
    if name_low.endswith(".tmp") or name_low.startswith("."):
        return False
    return name_low.endswith((".igpack.json.gz", ".igpack.json", ".db", ".sqlite"))


def detect_contrib_file_kind(path: Path) -> str | None:
    """依檔名副檔名判斷貢獻檔型別：'pack_gz' | 'pack_json' | 'sqlite' | None。"""
    name_low = path.name.lower()
    if name_low.endswith(".igpack.json.gz"):
        return "pack_gz"
    if name_low.endswith(".igpack.json"):
        return "pack_json"
    if name_low.endswith((".db", ".sqlite")):
        return "sqlite"
    return None


def discover_contrib_files(paths: list[Path | str]) -> list[Path]:
    """展開檔案與目錄清單，回傳去重排序後的貢獻檔路徑列表。

    - 若傳入目錄（例如 `contrib/`），僅收集符合支援副檔名的檔案，忽略 `README.md` 等說明檔。
    - 若傳入明確檔案路徑（即使副檔名非法），仍原樣保留以便交給 `validate` 明確報錯。
    """
    found: list[Path] = []
    seen: set[Path] = set()
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.iterdir(), key=lambda x: x.name.lower()):
                if child.is_file() and is_contrib_file(child):
                    resolved = child.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        found.append(child)
        else:
            resolved = p.resolve()
            if resolved not in seen:
                seen.add(resolved)
                found.append(p)
    return found


def _build_regions_metadata(
    currencies: set[str],
    country_overrides: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    overrides = country_overrides or {}
    regions: list[dict[str, Any]] = []
    for cur in sorted(currencies):
        cinfo = get_currency_info(cur)
        cc = overrides.get(cur)
        if not cc:
            ccodes = cinfo.get("country_codes") or []
            cc = str(ccodes[0]).upper() if ccodes else ""
        regions.append(
            {
                "country": cc,
                "currency": cur,
                "symbol": str(cinfo["symbol"]),
                "decimals": int(cinfo["decimals"]),
            }
        )
    return regions


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def _open_sqlite_readonly(path: Path) -> sqlite3.Connection:
    """以嚴格唯讀與停用 trusted_schema 模式開啟外部 SQLite 檔案。"""
    resolved = path.resolve()
    uri = f"{resolved.as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON;")
    conn.execute("PRAGMA trusted_schema = OFF;")
    return conn


# ---------------------------------------------------------------------------
# 資料來源載入與組裝（export）
# ---------------------------------------------------------------------------


def _build_pack_payload(
    games: dict[str, dict[str, Any]],
    *,
    source: str,
    contributor_note: str = "",
    exported_at: str | None = None,
    country_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """將脫敏後的 `games` 字典組裝為完整 schema v1 貢獻包 payload。"""
    clean_note = _sanitize_text_field(contributor_note, MAX_NOTE_LEN)
    note_leak = _find_sensitive_leak(clean_note)
    if note_leak is not None:
        raise ValueError(f"contributor_note 含有疑似敏感資訊（規則：{note_leak}），已拒絕寫入。")

    clean_source = _sanitize_text_field(source, MAX_SOURCE_LEN) or "indiegala_contrib"
    source_leak = _find_sensitive_leak(clean_source)
    if source_leak is not None:
        raise ValueError(f"source 含有疑似敏感資訊（規則：{source_leak}），已拒絕寫入。")

    canonical_games = canonicalize_games_for_hash(games)
    currencies: set[str] = set()
    price_count = 0
    for g in canonical_games.values():
        pdict = g["prices"]
        price_count += len(pdict)
        currencies.update(pdict.keys())

    if not canonical_games or price_count <= 0:
        raise ValueError("可導出的有效商品或價格筆數為 0，無法產出空貢獻檔。")

    regions = _build_regions_metadata(currencies, country_overrides=country_overrides)
    sha256_hex = compute_games_sha256(canonical_games)

    return {
        "format": PACK_FORMAT,
        "schema_version": SCHEMA_VERSION,
        "exported_at": exported_at or _now_iso(),
        "source": clean_source,
        "contributor_note": clean_note,
        "regions": regions,
        "stats": {
            "game_count": len(canonical_games),
            "price_count": price_count,
        },
        "sha256": sha256_hex,
        "games": canonical_games,
    }


def _collect_games_from_main_db(
    db_path: Path,
    *,
    currencies: list[str] | None = None,
    catalog_only: bool = False,
    in_stock_only: bool = False,
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """從主庫讀取商品與價格，並自動脫敏為乾淨貢獻資料結構。"""
    if not db_path.is_file():
        raise FileNotFoundError(f"找不到來源資料庫：{db_path}")

    cur_filter: set[str] | None = None
    if currencies:
        cur_filter = set()
        for raw_c in currencies:
            c = raw_c.strip().upper()
            if not c:
                continue
            if c not in VALID_CURRENCIES:
                raise ValueError(f"不支援的幣別代碼：{c}")
            cur_filter.add(c)
        if not cur_filter:
            cur_filter = None

    conn = _open_sqlite_readonly(db_path)
    try:
        game_where: list[str] = []
        game_params: list[Any] = []
        if catalog_only:
            game_where.append("data_source != 'rss'")

        where_sql = f"WHERE {' AND '.join(game_where)}" if game_where else ""
        game_rows = conn.execute(
            f"""
            SELECT
                id, sku, title, publisher, link, image_url,
                drm, platforms, is_dlc, data_source, not_available_regions
            FROM games
            {where_sql}
            ORDER BY id ASC
            """,
            game_params,
        ).fetchall()

        games_meta: dict[str, dict[str, Any]] = {}
        banned_by_game: dict[str, set[str]] = {}
        for r in game_rows:
            gid = str(r["id"] or "").strip()
            if not gid or not _SAFE_GAME_ID_RE.fullmatch(gid):
                continue
            raw_ds = str(r["data_source"] or "catalog").strip().lower()
            ds = raw_ds if raw_ds in VALID_DATA_SOURCES else "catalog"
            banned: set[str] = set()
            try:
                parsed_ban = json.loads(r["not_available_regions"] or "[]")
                if isinstance(parsed_ban, list):
                    banned = {str(x).strip().upper() for x in parsed_ban if str(x).strip()}
            except ValueError:
                banned = set()
            banned_by_game[gid] = banned
            games_meta[gid] = {
                "title": _sanitize_text_field(r["title"], MAX_TITLE_LEN) or gid,
                "sku": _sanitize_text_field(r["sku"], MAX_SKU_LEN),
                "publisher": _sanitize_text_field(r["publisher"], MAX_PUBLISHER_LEN),
                "link": sanitize_link(r["link"]),
                "image_url": sanitize_image_url(r["image_url"]),
                "drm": _sanitize_text_field(r["drm"], MAX_DRM_LEN),
                "platforms": _normalize_platforms_short(r["platforms"]),
                "is_dlc": 1 if int(r["is_dlc"] or 0) else 0,
                "data_source": ds,
                "prices": {},
            }

        if not games_meta:
            return {}, {}

        price_where: list[str] = []
        price_params: list[Any] = []
        if cur_filter:
            placeholders = ",".join("?" for _ in cur_filter)
            price_where.append(f"currency IN ({placeholders})")
            price_params.extend(sorted(cur_filter))
        if in_stock_only:
            price_where.append("stock_available = 1")

        p_where_sql = f"WHERE {' AND '.join(price_where)}" if price_where else ""
        price_rows = conn.execute(
            f"""
            SELECT game_id, currency, base_price, final_price, discount_pct, stock_available
            FROM prices
            {p_where_sql}
            ORDER BY game_id ASC, currency ASC
            """,
            price_params,
        ).fetchall()

        for pr in price_rows:
            gid = str(pr["game_id"] or "").strip()
            gobj = games_meta.get(gid)
            if gobj is None:
                continue
            cur = str(pr["currency"] or "").strip().upper()
            if cur not in VALID_CURRENCIES:
                continue
            try:
                base_f = float(pr["base_price"])
                final_f = float(pr["final_price"])
            except (TypeError, ValueError):
                continue
            if (
                not math.isfinite(base_f)
                or not math.isfinite(final_f)
                or base_f < 0
                or final_f < 0
                or base_f > MAX_PRICE_AMOUNT
                or final_f > MAX_PRICE_AMOUNT
            ):
                continue
            if final_f > base_f * 1.001 + 0.02:
                base_f = max(base_f, final_f)

            if base_f > 0 and final_f < base_f:
                disc_pct = round((1.0 - final_f / base_f) * 100.0, 1)
                on_sale = True
            else:
                disc_pct = 0.0
                on_sale = False

            stock_avail = bool(int(pr["stock_available"] or 0))
            cinfo = CURRENCY_MAP[cur]
            ccodes = cinfo["country_codes"]
            banned = banned_by_game.get(gid) or set()
            region_blocked = bool(ccodes and all(cc in banned for cc in ccodes))
            if region_blocked:
                stock_avail = False

            gobj["prices"][cur] = {
                "base": round(base_f, 6),
                "final": round(final_f, 6),
                "discount_pct": disc_pct,
                "on_sale": on_sale,
                "stock_available": stock_avail,
                "region_blocked": region_blocked,
            }

        filtered_games = {gid: g for gid, g in games_meta.items() if g["prices"]}
        return filtered_games, {}
    finally:
        conn.close()


def _load_rss_ids_from_db(db_path: Path) -> set[str]:
    if not db_path.is_file():
        return set()
    conn = _open_sqlite_readonly(db_path)
    try:
        rows = conn.execute("SELECT id FROM games WHERE data_source = 'rss'").fetchall()
        return {str(r["id"]) for r in rows}
    except sqlite3.Error:
        return set()
    finally:
        conn.close()


def _collect_games_from_region_json(
    region_json_path: Path,
    *,
    currencies: list[str] | None = None,
    catalog_only: bool = False,
    reference_db: Path | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, str], str]:
    """從 `data/catalog_regions/<CC>_<CUR>.json` 載入並自動脫敏為標準貢獻結構。"""
    if not region_json_path.is_file():
        raise FileNotFoundError(f"找不到地區快照 JSON：{region_json_path}")

    raw = json.loads(region_json_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        raise ValueError(f"地區快照 JSON 格式無效：{region_json_path}")

    currency = str(raw.get("currency") or "").strip().upper()
    country = str(raw.get("country") or "").strip().upper()
    if currency not in VALID_CURRENCIES:
        raise ValueError(f"地區快照幣別不在白名單內：{currency!r}")

    if currencies:
        wanted = {c.strip().upper() for c in currencies if c.strip()}
        if wanted and currency not in wanted:
            raise ValueError(
                f"地區快照幣別為 {currency}，與指定 --currencies {sorted(wanted)} 不符。"
            )

    if country and not _ISO_COUNTRY_RE.fullmatch(country):
        country = ""

    rss_ids: set[str] = set()
    if catalog_only:
        ref = reference_db if reference_db is not None else DEFAULT_DB_PATH
        if ref.is_file():
            rss_ids = _load_rss_ids_from_db(ref)

    exported_at = str(raw.get("fetched_at") or "").strip()
    if _parse_iso_utc(exported_at) is None:
        exported_at = _now_iso()

    games: dict[str, dict[str, Any]] = {}
    for item in raw["items"]:
        if not isinstance(item, dict):
            continue
        gid = str(item.get("id") or "").strip()
        if not gid or not _SAFE_GAME_ID_RE.fullmatch(gid):
            continue
        if catalog_only and gid in rss_ids:
            continue

        try:
            base_f = float(item.get("base_price"))
            final_f = float(item.get("final_price"))
        except (TypeError, ValueError):
            continue
        if (
            not math.isfinite(base_f)
            or not math.isfinite(final_f)
            or base_f < 0
            or final_f < 0
            or base_f > MAX_PRICE_AMOUNT
            or final_f > MAX_PRICE_AMOUNT
        ):
            continue
        if final_f > base_f * 1.001 + 0.02:
            base_f = max(base_f, final_f)

        if base_f > 0 and final_f < base_f:
            disc_pct = round((1.0 - final_f / base_f) * 100.0, 1)
            on_sale = True
        else:
            disc_pct = 0.0
            on_sale = False
            base_f = max(base_f, final_f)

        title = _sanitize_text_field(item.get("title") or gid, MAX_TITLE_LEN) or gid
        sku = _sanitize_text_field(item.get("slug") or item.get("sku") or "", MAX_SKU_LEN)
        publisher = _sanitize_text_field(item.get("publisher") or "", MAX_PUBLISHER_LEN)
        link = sanitize_link(item.get("link"))
        image_url = sanitize_image_url(item.get("image_url"))
        drm = _sanitize_text_field(item.get("drm") or "Other", MAX_DRM_LEN) or "Other"
        platforms = _normalize_platforms_short(item.get("platforms"))

        games[gid] = {
            "title": title,
            "sku": sku,
            "publisher": publisher,
            "link": link,
            "image_url": image_url,
            "drm": drm,
            "platforms": platforms,
            "is_dlc": 1 if int(item.get("is_dlc") or 0) else 0,
            "data_source": "catalog",
            "prices": {
                currency: {
                    "base": round(base_f, 6),
                    "final": round(final_f, 6),
                    "discount_pct": disc_pct,
                    "on_sale": on_sale,
                    "stock_available": True,
                    "region_blocked": False,
                }
            },
        }

    overrides = {currency: country} if country else {}
    return games, overrides, exported_at


def write_contrib_pack(
    payload: dict[str, Any],
    out_path: Path,
    *,
    compress: bool = True,
) -> Path:
    """將貢獻包 payload 原子寫出為 `.igpack.json.gz` 或 `.igpack.json`。"""
    out_path = Path(out_path)
    raw = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=False,
    ).encode("utf-8")
    if compress:
        data = gzip.compress(raw, compresslevel=9, mtime=0)
    else:
        data = raw
    _atomic_write_bytes(out_path, data)
    return out_path


def write_contrib_sqlite(payload: dict[str, Any], out_path: Path) -> Path:
    """將貢獻資料原子寫出為獨立精簡脫敏 SQLite 額外 DB（含 VACUUM）。"""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.name + ".tmp")
    for p in (tmp_path, Path(f"{tmp_path}-wal"), Path(f"{tmp_path}-shm")):
        if p.exists():
            p.unlink()

    games: dict[str, dict[str, Any]] = payload["games"]
    regions: list[dict[str, Any]] = payload["regions"]
    currencies = sorted({str(r["currency"]).upper() for r in regions})

    conn = sqlite3.connect(str(tmp_path), timeout=30.0)
    try:
        conn.execute("PRAGMA journal_mode = DELETE;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(CONTRIB_DB_SCHEMA_SQL)

        manifest_rows = [
            ("format", DB_FORMAT),
            ("schema_version", str(payload["schema_version"])),
            ("exported_at", str(payload["exported_at"])),
            ("source", str(payload["source"])),
            ("currencies", json.dumps(currencies, ensure_ascii=False, separators=(",", ":"))),
            ("regions", json.dumps(regions, ensure_ascii=False, separators=(",", ":"))),
            ("game_count", str(payload["stats"]["game_count"])),
            ("price_count", str(payload["stats"]["price_count"])),
            ("sha256", str(payload["sha256"])),
            ("contributor_note", str(payload.get("contributor_note") or "")),
        ]
        conn.executemany(
            "INSERT INTO contrib_manifest (key, value) VALUES (?, ?)",
            manifest_rows,
        )

        game_rows: list[tuple[Any, ...]] = []
        price_rows: list[tuple[Any, ...]] = []
        for gid in sorted(games.keys()):
            g = games[gid]
            game_rows.append(
                (
                    gid,
                    g["sku"],
                    g["title"],
                    g["publisher"],
                    g["link"],
                    g["image_url"],
                    g["drm"],
                    g["platforms"],
                    1 if int(g["is_dlc"]) else 0,
                    g["data_source"],
                )
            )
            for cur in sorted(g["prices"].keys()):
                p = g["prices"][cur]
                price_rows.append(
                    (
                        gid,
                        cur,
                        float(p["base"]),
                        float(p["final"]),
                        float(p["discount_pct"]),
                        1 if p["on_sale"] else 0,
                        1 if p["stock_available"] else 0,
                        1 if p["region_blocked"] else 0,
                    )
                )

        conn.executemany(
            """
            INSERT INTO games (
                id, sku, title, publisher, link, image_url,
                drm, platforms, is_dlc, data_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            game_rows,
        )
        conn.executemany(
            """
            INSERT INTO prices (
                game_id, currency, base_price, final_price, discount_pct,
                on_sale, stock_available, region_blocked
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            price_rows,
        )
        conn.commit()
        conn.execute("VACUUM;")
    except Exception:
        conn.close()
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    else:
        conn.close()

    os.replace(tmp_path, out_path)
    return out_path


def export_contribution(
    out_path: Path | str | None = None,
    *,
    from_db: Path | str | None = None,
    from_region_json: Path | str | None = None,
    scan_current_region: bool = False,
    currencies: list[str] | None = None,
    catalog_only: bool = False,
    in_stock_only: bool = False,
    output_format: str | None = None,
    note: str = "",
    workers: int = 6,
    max_pages: int | None = None,
    reference_db: Path | str | None = None,
) -> dict[str, Any]:
    """導出脫敏貢獻包（`.igpack.json.gz` / `.igpack.json`）或額外 SQLite DB（`.db`）。

    產出後強制執行 `validate_contrib_file()` 自檢；若未通過立即清除輸出並拋出例外。
    """
    source_modes = sum(
        bool(x) for x in (from_db is not None, from_region_json is not None, scan_current_region)
    )
    if source_modes > 1:
        raise ValueError(
            "--from-db、--from-region-json 與 --scan-current-region 僅能擇一指定。"
        )
    if source_modes == 0:
        from_db = DEFAULT_DB_PATH

    exported_at: str | None = None
    country_overrides: dict[str, str] = {}
    if scan_current_region:
        import catalog_sync

        with tempfile.TemporaryDirectory(prefix="ig_contrib_scan_") as tmp_dir:
            snap_path = catalog_sync.sync_catalog_region(
                out_dir=Path(tmp_dir),
                workers=workers,
                max_pages=max_pages,
            )
            games, country_overrides, exported_at = _collect_games_from_region_json(
                snap_path,
                currencies=currencies,
                catalog_only=catalog_only,
                reference_db=Path(reference_db) if reference_db else DEFAULT_DB_PATH,
            )
        source_label = "catalog_ajax"
    elif from_region_json is not None:
        games, country_overrides, exported_at = _collect_games_from_region_json(
            Path(from_region_json),
            currencies=currencies,
            catalog_only=catalog_only,
            reference_db=Path(reference_db) if reference_db else DEFAULT_DB_PATH,
        )
        source_label = "catalog_ajax"
    else:
        assert from_db is not None
        games, country_overrides = _collect_games_from_main_db(
            Path(from_db),
            currencies=currencies,
            catalog_only=catalog_only,
            in_stock_only=in_stock_only,
        )
        source_label = "catalog_db" if catalog_only else "indiegala_db"

    payload = _build_pack_payload(
        games,
        source=source_label,
        contributor_note=note,
        exported_at=exported_at,
        country_overrides=country_overrides,
    )

    # 決定輸出格式與檔名
    eff_format = (output_format or "").strip().lower()
    target_path = Path(out_path) if out_path is not None else None
    if not eff_format:
        if target_path is not None:
            kind = detect_contrib_file_kind(target_path)
            if kind == "sqlite":
                eff_format = "sqlite"
            elif kind == "pack_json":
                eff_format = "json"
            else:
                eff_format = "pack"
        else:
            eff_format = "pack"

    if eff_format not in {"pack", "json", "sqlite"}:
        raise ValueError(f"不支援的 --format 值：{eff_format!r}（可選 pack / json / sqlite）")

    if target_path is None:
        regs = payload["regions"]
        if len(regs) == 1 and regs[0]["country"]:
            tag = f"{regs[0]['country']}_{regs[0]['currency']}"
        elif len(regs) <= 3:
            tag = "_".join(r["currency"] for r in regs)
        else:
            tag = f"multi_{len(regs)}cur"
        date_stamp = payload["exported_at"][:10].replace("-", "")
        ext = (
            ".db"
            if eff_format == "sqlite"
            else (".igpack.json" if eff_format == "json" else ".igpack.json.gz")
        )
        target_path = Path(f"{tag}_{date_stamp}{ext}")

    if eff_format == "sqlite":
        written = write_contrib_sqlite(payload, target_path)
    elif eff_format == "json":
        written = write_contrib_pack(payload, target_path, compress=False)
    else:
        written = write_contrib_pack(payload, target_path, compress=True)

    # 產出後強制自檢
    check = validate_contrib_file(written)
    if not check.ok:
        if written.exists():
            written.unlink()
        raise ValueError(
            "導出檔案未通過脫敏與完整性自檢，已中止寫出：" + "; ".join(check.errors)
        )

    return {
        "path": str(written),
        "format": check.file_format,
        "bytes": written.stat().st_size,
        "exported_at": payload["exported_at"],
        "source": payload["source"],
        "regions": payload["regions"],
        "game_count": payload["stats"]["game_count"],
        "price_count": payload["stats"]["price_count"],
        "sha256": payload["sha256"],
        "validated": True,
    }


# ---------------------------------------------------------------------------
# 嚴格安全與防投毒校驗（validate）
# ---------------------------------------------------------------------------


def _read_gzip_bounded(path: Path, max_bytes: int = MAX_DECOMPRESSED_BYTES) -> bytes:
    chunks: list[bytes] = []
    total = 0
    with gzip.open(path, "rb") as fh:
        while True:
            buf = fh.read(65536)
            if not buf:
                break
            total += len(buf)
            if total > max_bytes:
                raise ValueError(f"解壓後大小超過安全上限 ({max_bytes} bytes)")
            chunks.append(buf)
    return b"".join(chunks)


def _validate_normalized_payload(
    path: Path,
    file_format: str,
    raw_obj: dict[str, Any],
) -> ValidationResult:
    """針對已載入的貢獻物件執行完整防投毒、URL、價格、個資與 SHA-256 校驗。"""
    errors: list[str] = []
    warnings: list[str] = []

    expected_format = raw_obj.get("format")
    if expected_format not in {PACK_FORMAT, DB_FORMAT}:
        errors.append(f"不支援的 format 標頭：{expected_format!r}")

    schema_ver = raw_obj.get("schema_version")
    if isinstance(schema_ver, bool) or schema_ver != SCHEMA_VERSION:
        errors.append(f"不支援的 schema_version：{schema_ver!r}（僅支援 {SCHEMA_VERSION}）")

    exported_at = raw_obj.get("exported_at")
    if not isinstance(exported_at, str) or _parse_iso_utc(exported_at) is None:
        errors.append(f"exported_at 非合法 ISO-8601 UTC 時間：{exported_at!r}")

    source = raw_obj.get("source")
    if (
        not isinstance(source, str)
        or not source.strip()
        or len(source) > MAX_SOURCE_LEN
        or _CONTROL_CHAR_RE.search(source)
    ):
        errors.append(f"source 欄位無效：{source!r}")
    else:
        leak = _find_sensitive_leak(source)
        if leak:
            errors.append(f"source 包含敏感資訊（規則：{leak}）")

    note = raw_obj.get("contributor_note", "")
    if not isinstance(note, str) or len(note) > MAX_NOTE_LEN:
        errors.append(f"contributor_note 必須為字串且長度不超過 {MAX_NOTE_LEN}")
    else:
        leak = _find_sensitive_leak(note)
        if leak:
            errors.append(f"contributor_note 包含敏感資訊（規則：{leak}）")

    sha_declared = raw_obj.get("sha256")
    if not isinstance(sha_declared, str) or not _SHA256_RE.fullmatch(sha_declared):
        errors.append("sha256 必須為 64 位小寫十六進位雜湊字串")

    regions = raw_obj.get("regions")
    if not isinstance(regions, list):
        errors.append("regions 必須為陣列")
        region_currencies: set[str] = set()
    else:
        region_currencies = set()
        for idx, reg in enumerate(regions):
            if not isinstance(reg, dict):
                errors.append(f"regions[{idx}] 必須為物件")
                continue
            rcur = reg.get("currency")
            if not isinstance(rcur, str) or rcur not in VALID_CURRENCIES:
                errors.append(f"regions[{idx}].currency 不在官方白名單內：{rcur!r}")
            else:
                region_currencies.add(rcur)
            rcc = reg.get("country", "")
            if not isinstance(rcc, str) or (rcc and not _ISO_COUNTRY_RE.fullmatch(rcc)):
                errors.append(f"regions[{idx}].country 非合法兩碼國碼：{rcc!r}")
            rdec = reg.get("decimals", 2)
            if isinstance(rdec, bool) or not isinstance(rdec, int) or not (0 <= rdec <= 4):
                errors.append(f"regions[{idx}].decimals 必須為 0..4 整數")

    stats = raw_obj.get("stats")
    if not isinstance(stats, dict):
        errors.append("stats 必須為物件")
        declared_games = -1
        declared_prices = -1
    else:
        dg = stats.get("game_count")
        dp = stats.get("price_count")
        if isinstance(dg, bool) or not isinstance(dg, int) or dg < 1:
            errors.append(f"stats.game_count 必須為正整數：{dg!r}")
            declared_games = -1
        else:
            declared_games = dg
        if isinstance(dp, bool) or not isinstance(dp, int) or dp < 1:
            errors.append(f"stats.price_count 必須為正整數：{dp!r}")
            declared_prices = -1
        else:
            declared_prices = dp

    games = raw_obj.get("games")
    if not isinstance(games, dict) or not games:
        errors.append("games 必須為非空物件")
        return ValidationResult(path=path, ok=False, file_format=file_format, errors=errors)

    max_detail_errors = 30
    actual_price_count = 0
    observed_currencies: set[str] = set()
    normalized_games: dict[str, dict[str, Any]] = {}

    def _add_err(msg: str) -> None:
        if len(errors) < max_detail_errors:
            errors.append(msg)
        elif len(errors) == max_detail_errors:
            errors.append("（錯誤數量過多，後續項目已省略）")

    for gid, gval in games.items():
        if not isinstance(gid, str) or not _SAFE_GAME_ID_RE.fullmatch(gid):
            _add_err(f"無效的 game_id：{gid!r}")
            continue
        if not isinstance(gval, dict):
            _add_err(f"games[{gid}] 必須為物件")
            continue

        title = gval.get("title")
        if (
            not isinstance(title, str)
            or not title.strip()
            or len(title) > MAX_TITLE_LEN
            or _CONTROL_CHAR_RE.search(title)
        ):
            _add_err(f"games[{gid}].title 無效")
            continue

        sku = gval.get("sku", "")
        publisher = gval.get("publisher", "")
        drm = gval.get("drm", "")
        link = gval.get("link", "")
        image_url = gval.get("image_url", "")
        platforms_raw = gval.get("platforms", "")
        is_dlc = gval.get("is_dlc", 0)
        data_source = gval.get("data_source", "catalog")

        if not isinstance(sku, str) or len(sku) > MAX_SKU_LEN or _CONTROL_CHAR_RE.search(sku):
            _add_err(f"games[{gid}].sku 無效")
        if (
            not isinstance(publisher, str)
            or len(publisher) > MAX_PUBLISHER_LEN
            or _CONTROL_CHAR_RE.search(publisher)
        ):
            _add_err(f"games[{gid}].publisher 無效")
        if not isinstance(drm, str) or len(drm) > MAX_DRM_LEN or _CONTROL_CHAR_RE.search(drm):
            _add_err(f"games[{gid}].drm 無效")
        if isinstance(is_dlc, bool) or is_dlc not in (0, 1):
            _add_err(f"games[{gid}].is_dlc 必須為 0 或 1")
        if not isinstance(data_source, str) or data_source not in VALID_DATA_SOURCES:
            _add_err(f"games[{gid}].data_source 非白名單值：{data_source!r}")

        if not isinstance(platforms_raw, (str, list)):
            _add_err(f"games[{gid}].platforms 必須為字串或清單")
            platforms_norm = ""
        else:
            if isinstance(platforms_raw, str) and len(platforms_raw) > 64:
                _add_err(f"games[{gid}].platforms 過長")
            platforms_norm = _normalize_platforms_short(platforms_raw)

        link_err = validate_link_url(link)
        if link_err:
            _add_err(f"games[{gid}].link 安全驗證失敗：{link_err}")
        img_err = validate_image_url(image_url)
        if img_err:
            _add_err(f"games[{gid}].image_url 安全驗證失敗：{img_err}")

        # 檢查全部字串欄位零敏感個資／本機路徑
        for fname, fval in (
            ("title", title),
            ("sku", sku),
            ("publisher", publisher),
            ("link", link),
            ("image_url", image_url),
            ("drm", drm),
        ):
            if isinstance(fval, str):
                leak = _find_sensitive_leak(fval)
                if leak:
                    _add_err(f"games[{gid}].{fname} 包含敏感資訊（規則：{leak}）")

        prices = gval.get("prices")
        if not isinstance(prices, dict) or not prices:
            _add_err(f"games[{gid}].prices 必須為非空物件")
            continue

        norm_prices: dict[str, dict[str, Any]] = {}
        for cur, pval in prices.items():
            if not isinstance(cur, str) or cur != cur.upper() or cur not in VALID_CURRENCIES:
                _add_err(f"games[{gid}].prices 含非白名單幣別：{cur!r}")
                continue
            if not isinstance(pval, dict):
                _add_err(f"games[{gid}].prices[{cur}] 必須為物件")
                continue

            base_v = pval.get("base")
            final_v = pval.get("final")
            disc_v = pval.get("discount_pct", 0.0)
            on_sale_v = pval.get("on_sale", False)
            stock_v = pval.get("stock_available", True)
            blocked_v = pval.get("region_blocked", False)

            if not _is_real_number(base_v) or not _is_real_number(final_v):
                _add_err(f"games[{gid}].prices[{cur}] base/final 必須為有限數值")
                continue
            if not _is_real_number(disc_v):
                _add_err(f"games[{gid}].prices[{cur}] discount_pct 必須為有限數值")
                continue

            base_f = float(base_v)
            final_f = float(final_v)
            disc_f = float(disc_v)

            if base_f < 0 or final_f < 0:
                _add_err(f"games[{gid}].prices[{cur}] 價格不得為負數 (base={base_f}, final={final_f})")
                continue
            if base_f > MAX_PRICE_AMOUNT or final_f > MAX_PRICE_AMOUNT:
                _add_err(f"games[{gid}].prices[{cur}] 價格超過合理上限 ({MAX_PRICE_AMOUNT})")
                continue
            if final_f > base_f * 1.001 + 0.02:
                _add_err(
                    f"games[{gid}].prices[{cur}] final ({final_f}) 超過 base ({base_f}) 容許範圍"
                )
                continue
            if not (0.0 <= disc_f <= 100.0):
                _add_err(f"games[{gid}].prices[{cur}] discount_pct 超出 0..100：{disc_f}")
                continue
            if base_f > 0:
                expected_disc = max(0.0, (1.0 - final_f / base_f) * 100.0)
                if abs(disc_f - expected_disc) > 2.0:
                    _add_err(
                        f"games[{gid}].prices[{cur}] discount_pct ({disc_f}) 與實際價差 ({expected_disc:.1f}%) 不符"
                    )
                    continue

            if not isinstance(on_sale_v, bool):
                _add_err(f"games[{gid}].prices[{cur}].on_sale 必須為布林值")
                continue
            if not isinstance(stock_v, bool):
                _add_err(f"games[{gid}].prices[{cur}].stock_available 必須為布林值")
                continue
            if not isinstance(blocked_v, bool):
                _add_err(f"games[{gid}].prices[{cur}].region_blocked 必須為布林值")
                continue

            actual_price_count += 1
            observed_currencies.add(cur)
            norm_prices[cur] = {
                "base": round(base_f, 6),
                "final": round(final_f, 6),
                "discount_pct": round(disc_f, 2),
                "on_sale": on_sale_v,
                "stock_available": stock_v,
                "region_blocked": blocked_v,
            }

        if norm_prices:
            normalized_games[gid] = {
                "title": title,
                "sku": sku if isinstance(sku, str) else "",
                "publisher": publisher if isinstance(publisher, str) else "",
                "link": link if isinstance(link, str) else "",
                "image_url": image_url if isinstance(image_url, str) else "",
                "drm": drm if isinstance(drm, str) else "",
                "platforms": platforms_norm,
                "is_dlc": int(is_dlc) if not isinstance(is_dlc, bool) and is_dlc in (0, 1) else 0,
                "data_source": data_source if data_source in VALID_DATA_SOURCES else "catalog",
                "prices": norm_prices,
            }

    if declared_games >= 0 and len(games) != declared_games:
        errors.append(
            f"stats.game_count ({declared_games}) 與實際商品數 ({len(games)}) 不符"
        )
    if declared_prices >= 0 and actual_price_count != declared_prices:
        errors.append(
            f"stats.price_count ({declared_prices}) 與實際價格筆數 ({actual_price_count}) 不符"
        )

    if region_currencies and not observed_currencies.issubset(region_currencies):
        missing_in_regions = sorted(observed_currencies - region_currencies)
        warnings.append(f"部分幣別未列於 regions 標頭：{missing_in_regions}")

    # 最後檢核 SHA-256 完整性防竄改
    if isinstance(sha_declared, str) and _SHA256_RE.fullmatch(sha_declared) and not errors:
        actual_sha = compute_games_sha256(normalized_games)
        if not hmac.compare_digest(sha_declared, actual_sha):
            errors.append(
                f"SHA-256 完整性校驗失敗（宣告 {sha_declared[:16]}...，實際 {actual_sha[:16]}...）"
            )
    elif isinstance(sha_declared, str) and _SHA256_RE.fullmatch(sha_declared):
        # 即使前面有錯誤，也計算一次以便明確報告是否被竄改
        try:
            actual_sha = compute_games_sha256(normalized_games)
            if not hmac.compare_digest(sha_declared, actual_sha):
                errors.append(
                    f"SHA-256 完整性校驗失敗（宣告 {sha_declared[:16]}...，實際 {actual_sha[:16]}...）"
                )
        except Exception:
            pass

    if errors:
        return ValidationResult(
            path=path,
            ok=False,
            file_format=file_format,
            errors=errors,
            warnings=warnings,
            payload=None,
        )

    normalized_payload = {
        "format": expected_format,
        "schema_version": SCHEMA_VERSION,
        "exported_at": exported_at,
        "source": source,
        "contributor_note": note,
        "regions": regions if regions else _build_regions_metadata(observed_currencies),
        "stats": {
            "game_count": len(normalized_games),
            "price_count": actual_price_count,
        },
        "sha256": sha_declared,
        "games": normalized_games,
    }
    return ValidationResult(
        path=path,
        ok=True,
        file_format=file_format,
        errors=[],
        warnings=warnings,
        payload=normalized_payload,
    )


def _load_sqlite_contrib_as_raw_payload(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """安全唯讀載入獨立額外 SQLite 資料庫並轉換成統一驗證結構。"""
    errors: list[str] = []
    try:
        header = path.read_bytes()[:16]
    except OSError as exc:
        return None, [f"無法讀取 SQLite 檔案：{exc}"]
    if header != _SQLITE_HEADER_MAGIC:
        return None, ["檔案標頭非有效 SQLite 3 格式"]

    try:
        conn = _open_sqlite_readonly(path)
    except sqlite3.Error as exc:
        return None, [f"開啟 SQLite 失敗：{exc}"]

    try:
        master_rows = conn.execute(
            "SELECT type, name, tbl_name FROM sqlite_master"
        ).fetchall()
        found_tables: set[str] = set()
        for mr in master_rows:
            obj_type = str(mr["type"] or "").lower()
            obj_name = str(mr["name"] or "")
            if obj_type in {"trigger", "view"}:
                errors.append(f"SQLite 額外 DB 禁止包含 {obj_type}：{obj_name}")
            elif obj_type == "table" and not obj_name.startswith("sqlite_"):
                found_tables.add(obj_name)
                if obj_name not in _ALLOWED_CONTRIB_TABLES:
                    errors.append(f"SQLite 額外 DB 含有非預期資料表：{obj_name}")

        missing_tables = _ALLOWED_CONTRIB_TABLES - found_tables
        if missing_tables:
            errors.append(f"SQLite 額外 DB 缺少必要資料表：{sorted(missing_tables)}")
            return None, errors

        if errors:
            return None, errors

        manifest_rows = conn.execute("SELECT key, value FROM contrib_manifest").fetchall()
        manifest: dict[str, str] = {}
        for mr in manifest_rows:
            k = str(mr["key"] or "")
            v = str(mr["value"] or "")
            manifest[k] = v
            leak = _find_sensitive_leak(v)
            if leak:
                errors.append(f"contrib_manifest[{k}] 包含敏感資訊（規則：{leak}）")

        if manifest.get("format") != DB_FORMAT:
            errors.append(f"contrib_manifest.format 必須為 {DB_FORMAT!r}，實際為 {manifest.get('format')!r}")

        try:
            schema_ver = int(manifest.get("schema_version", ""))
        except ValueError:
            schema_ver = -1

        try:
            decl_games = int(manifest.get("game_count", ""))
        except ValueError:
            decl_games = -1

        try:
            decl_prices = int(manifest.get("price_count", ""))
        except ValueError:
            decl_prices = -1

        # 讀取 regions 或由 currencies 推導
        regions: list[dict[str, Any]] = []
        raw_regions = manifest.get("regions")
        if raw_regions:
            try:
                parsed_regs = json.loads(raw_regions)
                if isinstance(parsed_regs, list):
                    regions = parsed_regs
            except ValueError:
                errors.append("contrib_manifest.regions 非合法 JSON")
        elif manifest.get("currencies"):
            raw_curs = manifest["currencies"].strip()
            cur_list: list[str] = []
            if raw_curs.startswith("["):
                try:
                    parsed_c = json.loads(raw_curs)
                    if isinstance(parsed_c, list):
                        cur_list = [str(x).strip().upper() for x in parsed_c if str(x).strip()]
                except ValueError:
                    errors.append("contrib_manifest.currencies 非合法 JSON")
            else:
                cur_list = [x.strip().upper() for x in raw_curs.split(",") if x.strip()]
            for c in cur_list:
                if c in VALID_CURRENCIES:
                    cinfo = CURRENCY_MAP[c]
                    cc = cinfo["country_codes"][0] if cinfo["country_codes"] else ""
                    regions.append(
                        {
                            "country": cc,
                            "currency": c,
                            "symbol": cinfo["symbol"],
                            "decimals": cinfo["decimals"],
                        }
                    )
                else:
                    regions.append({"country": "", "currency": c, "symbol": c, "decimals": 2})

        if errors:
            return None, errors

        game_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(games)").fetchall()
        }
        required_game_cols = {
            "id",
            "sku",
            "title",
            "publisher",
            "link",
            "image_url",
            "drm",
            "platforms",
            "is_dlc",
            "data_source",
        }
        if not required_game_cols.issubset(game_cols):
            return None, [
                f"games 表缺少必要欄位：{sorted(required_game_cols - game_cols)}"
            ]

        price_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(prices)").fetchall()
        }
        required_price_cols = {
            "game_id",
            "currency",
            "base_price",
            "final_price",
            "discount_pct",
            "on_sale",
            "stock_available",
            "region_blocked",
        }
        if not required_price_cols.issubset(price_cols):
            return None, [
                f"prices 表缺少必要欄位：{sorted(required_price_cols - price_cols)}"
            ]

        games_dict: dict[str, dict[str, Any]] = {}
        for gr in conn.execute(
            """
            SELECT id, sku, title, publisher, link, image_url, drm, platforms, is_dlc, data_source
            FROM games
            ORDER BY id ASC
            """
        ):
            gid = gr["id"]
            games_dict[gid] = {
                "title": gr["title"],
                "sku": gr["sku"],
                "publisher": gr["publisher"],
                "link": gr["link"],
                "image_url": gr["image_url"],
                "drm": gr["drm"],
                "platforms": gr["platforms"],
                "is_dlc": gr["is_dlc"],
                "data_source": gr["data_source"],
                "prices": {},
            }

        for pr in conn.execute(
            """
            SELECT
                game_id, currency, base_price, final_price, discount_pct,
                on_sale, stock_available, region_blocked
            FROM prices
            ORDER BY game_id ASC, currency ASC
            """
        ):
            gid = pr["game_id"]
            if gid not in games_dict:
                errors.append(f"prices 參照不存在的 game_id：{gid!r}")
                continue
            on_sale_raw = pr["on_sale"]
            stock_raw = pr["stock_available"]
            blocked_raw = pr["region_blocked"]
            if on_sale_raw not in (0, 1) or stock_raw not in (0, 1) or blocked_raw not in (0, 1):
                errors.append(f"prices[{gid}, {pr['currency']}] 布林旗標必須為 0 或 1")
                continue
            games_dict[gid]["prices"][pr["currency"]] = {
                "base": pr["base_price"],
                "final": pr["final_price"],
                "discount_pct": pr["discount_pct"],
                "on_sale": bool(on_sale_raw),
                "stock_available": bool(stock_raw),
                "region_blocked": bool(blocked_raw),
            }

        if errors:
            return None, errors

        return (
            {
                "format": manifest.get("format"),
                "schema_version": schema_ver,
                "exported_at": manifest.get("exported_at"),
                "source": manifest.get("source"),
                "contributor_note": manifest.get("contributor_note", ""),
                "regions": regions,
                "stats": {
                    "game_count": decl_games,
                    "price_count": decl_prices,
                },
                "sha256": manifest.get("sha256"),
                "games": games_dict,
            },
            [],
        )
    except sqlite3.Error as exc:
        return None, [f"讀取 SQLite 內容失敗：{exc}"]
    finally:
        conn.close()


def validate_contrib_file(path: Path | str) -> ValidationResult:
    """嚴格驗證單一貢獻包（`.igpack.json.gz` / `.igpack.json`）或額外 SQLite DB（`.db` / `.sqlite`）。"""
    p = Path(path)
    if not p.exists() or not p.is_file():
        return ValidationResult(path=p, ok=False, errors=[f"檔案不存在或非一般檔案：{p}"])

    size = p.stat().st_size
    if size == 0:
        return ValidationResult(path=p, ok=False, errors=["檔案大小為 0 bytes"])
    if size > MAX_RAW_FILE_BYTES:
        return ValidationResult(
            path=p,
            ok=False,
            errors=[f"檔案體積超過安全上限 ({MAX_RAW_FILE_BYTES} bytes)"],
        )

    kind = detect_contrib_file_kind(p)
    if kind is None:
        return ValidationResult(
            path=p,
            ok=False,
            errors=[
                f"不支援的副檔名：{p.name}（僅支援 .igpack.json.gz、.igpack.json、.db、.sqlite）"
            ],
        )

    if kind == "sqlite":
        raw_obj, load_errors = _load_sqlite_contrib_as_raw_payload(p)
        if load_errors or raw_obj is None:
            return ValidationResult(
                path=p,
                ok=False,
                file_format=DB_FORMAT,
                errors=load_errors or ["無法解析 SQLite 額外 DB"],
            )
        return _validate_normalized_payload(p, DB_FORMAT, raw_obj)

    # JSON / Gzip JSON
    try:
        if kind == "pack_gz":
            raw_bytes = _read_gzip_bounded(p)
        else:
            raw_bytes = p.read_bytes()
        raw_obj = json.loads(raw_bytes.decode("utf-8"))
    except (OSError, gzip.BadGzipFile, UnicodeDecodeError, ValueError) as exc:
        return ValidationResult(
            path=p,
            ok=False,
            file_format=PACK_FORMAT,
            errors=[f"無法解析貢獻包 JSON：{exc}"],
        )

    if not isinstance(raw_obj, dict):
        return ValidationResult(
            path=p,
            ok=False,
            file_format=PACK_FORMAT,
            errors=["貢獻包頂層必須為 JSON 物件"],
        )

    return _validate_normalized_payload(p, PACK_FORMAT, raw_obj)


# ---------------------------------------------------------------------------
# 唯讀預覽分析（inspect）
# ---------------------------------------------------------------------------


def inspect_contribution(
    path: Path | str,
    *,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """驗證並回傳單一貢獻檔摘要；若提供主庫則以唯讀模式計算新增／補齊預覽。"""
    p = Path(path)
    vres = validate_contrib_file(p)
    if not vres.ok or vres.payload is None:
        raise ValueError(f"檔案未通過校驗 ({p})：" + "; ".join(vres.errors))

    payload = vres.payload
    games: dict[str, dict[str, Any]] = payload["games"]

    per_currency: dict[str, dict[str, int]] = {}
    source_dist: dict[str, int] = {}
    for g in games.values():
        ds = g["data_source"]
        source_dist[ds] = source_dist.get(ds, 0) + 1
        for cur, pr in g["prices"].items():
            stat = per_currency.setdefault(
                cur, {"prices": 0, "on_sale": 0, "in_stock": 0, "blocked": 0}
            )
            stat["prices"] += 1
            if pr["on_sale"]:
                stat["on_sale"] += 1
            if pr["stock_available"]:
                stat["in_stock"] += 1
            if pr["region_blocked"]:
                stat["blocked"] += 1

    report: dict[str, Any] = {
        "path": str(p),
        "bytes": p.stat().st_size,
        "validated": True,
        "format": payload["format"],
        "schema_version": payload["schema_version"],
        "exported_at": payload["exported_at"],
        "source": payload["source"],
        "contributor_note": payload.get("contributor_note") or "",
        "sha256": payload["sha256"],
        "regions": payload["regions"],
        "game_count": payload["stats"]["game_count"],
        "price_count": payload["stats"]["price_count"],
        "data_source_distribution": source_dist,
        "per_currency": dict(sorted(per_currency.items())),
        "warnings": list(vres.warnings),
    }

    if db_path is not None:
        db_p = Path(db_path)
        if not db_p.is_file():
            raise FileNotFoundError(f"找不到目標主庫：{db_p}")
        conn = _open_sqlite_readonly(db_p)
        try:
            existing_games: dict[str, str] = {
                str(r["id"]): str(r["data_source"] or "rss")
                for r in conn.execute("SELECT id, data_source FROM games")
            }
            existing_prices: set[tuple[str, str]] = {
                (str(r["game_id"]), str(r["currency"]))
                for r in conn.execute("SELECT game_id, currency FROM prices")
            }

            new_games = 0
            existing_games_touched = 0
            new_prices_for_new_games = 0
            new_prices_for_existing_games = 0
            rss_existing_overlaps = 0
            non_rss_existing_overlaps = 0

            for gid, g in games.items():
                ex_ds = existing_games.get(gid)
                if ex_ds is None:
                    new_games += 1
                    new_prices_for_new_games += len(g["prices"])
                else:
                    touched = False
                    for cur in g["prices"].keys():
                        if (gid, cur) not in existing_prices:
                            new_prices_for_existing_games += 1
                            touched = True
                        elif ex_ds == "rss":
                            rss_existing_overlaps += 1
                        else:
                            non_rss_existing_overlaps += 1
                            touched = True
                    if touched:
                        existing_games_touched += 1

            report["db_preview"] = {
                "db_path": str(db_p),
                "new_games": new_games,
                "existing_games_touched": existing_games_touched,
                "new_prices_for_new_games": new_prices_for_new_games,
                "new_prices_for_existing_games": new_prices_for_existing_games,
                "total_new_prices": new_prices_for_new_games + new_prices_for_existing_games,
                "rss_protected_overlaps": rss_existing_overlaps,
                "non_rss_updatable_overlaps": non_rss_existing_overlaps,
            }
        finally:
            conn.close()

    return report


# ---------------------------------------------------------------------------
# 交易原子、冪等拼入主庫（merge）與衍生欄位重算
# ---------------------------------------------------------------------------


def _load_contrib_state(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(
        "SELECT value FROM meta WHERE key = 'contrib_state_json'"
    ).fetchone()
    if row is None or not row["value"]:
        return {"packs": {}, "item_ts": {}}
    try:
        data = json.loads(row["value"])
        if isinstance(data, dict):
            packs = data.get("packs") if isinstance(data.get("packs"), dict) else {}
            raw_item_ts = data.get("item_ts")
            item_ts: dict[tuple[str, str], str] = {}
            if isinstance(raw_item_ts, dict):
                # 支援緊湊結構 {ts: {cur: [gid, ...]}} 與扁平相容結構
                for ts_str, cur_map in raw_item_ts.items():
                    if isinstance(cur_map, dict):
                        for cur, gids in cur_map.items():
                            if isinstance(gids, list):
                                for gid in gids:
                                    item_ts[(str(gid), str(cur))] = str(ts_str)
            return {"packs": packs, "item_ts": item_ts}
    except ValueError:
        pass
    return {"packs": {}, "item_ts": {}}


def _serialize_contrib_state(
    packs: dict[str, Any],
    item_ts: dict[tuple[str, str], str],
) -> str:
    grouped: dict[str, dict[str, list[str]]] = {}
    for (gid, cur), ts_str in item_ts.items():
        grouped.setdefault(ts_str, {}).setdefault(cur, []).append(gid)
    for cur_map in grouped.values():
        for gids in cur_map.values():
            gids.sort()
    return json.dumps(
        {"packs": packs, "item_ts": grouped},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def _load_fallback_fx_rates(fx_cache_path: Path | None) -> dict[str, float]:
    if fx_cache_path is None or not fx_cache_path.is_file():
        return {}
    try:
        data = json.loads(fx_cache_path.read_text(encoding="utf-8"))
        rates = data.get("rates") if isinstance(data, dict) else None
        if not isinstance(rates, dict):
            return {}
        out: dict[str, float] = {}
        for k, v in rates.items():
            try:
                fv = float(v)
                if math.isfinite(fv) and fv > 0:
                    out[str(k).upper()] = fv
            except (TypeError, ValueError):
                continue
        return out
    except (OSError, ValueError):
        return {}


def _ensure_currencies_present(
    conn: sqlite3.Connection,
    needed_currencies: set[str],
    fallback_rates: dict[str, float],
) -> dict[str, dict[str, Any]]:
    """載入主庫 currencies 設定；若有缺少的合法幣別則自動補建以維持外鍵完整。"""
    cur_map: dict[str, dict[str, Any]] = {}
    for row in conn.execute(
        """
        SELECT
            currency, name_zh, usd_rate, symbol, decimals,
            country_codes, tier, default_selected, is_anomaly_fx
        FROM currencies
        """
    ):
        cc_list: list[str] = []
        try:
            parsed = json.loads(row["country_codes"] or "[]")
            if isinstance(parsed, list):
                cc_list = [str(x).upper() for x in parsed if str(x).strip()]
        except ValueError:
            cc_list = []
        cur_map[str(row["currency"]).upper()] = {
            "currency": str(row["currency"]).upper(),
            "name_zh": str(row["name_zh"] or ""),
            "usd_rate": float(row["usd_rate"]) if row["usd_rate"] is not None else None,
            "symbol": str(row["symbol"] or ""),
            "decimals": int(row["decimals"] if row["decimals"] is not None else 2),
            "country_codes": cc_list,
            "tier": str(row["tier"] or "other"),
            "default_selected": bool(int(row["default_selected"] or 0)),
            "is_anomaly_fx": bool(int(row["is_anomaly_fx"] or 0)),
        }

    insert_rows: list[tuple[Any, ...]] = []
    for code in sorted(needed_currencies):
        if code in cur_map:
            if cur_map[code]["usd_rate"] is None and code in fallback_rates:
                cur_map[code]["usd_rate"] = fallback_rates[code]
                conn.execute(
                    "UPDATE currencies SET usd_rate = ? WHERE currency = ?",
                    (fallback_rates[code], code),
                )
            continue
        info = get_currency_info(code)
        rate = fallback_rates.get(code)
        if code == "USD" and rate is None:
            rate = 1.0
        cur_map[code] = {
            **info,
            "usd_rate": rate,
        }
        insert_rows.append(
            (
                code,
                info["name_zh"],
                rate,
                info["symbol"],
                int(info["decimals"]),
                json.dumps(info["country_codes"], ensure_ascii=False),
                info["tier"],
                1 if info["default_selected"] else 0,
                1 if info["is_anomaly_fx"] else 0,
            )
        )

    if insert_rows:
        conn.executemany(
            """
            INSERT INTO currencies (
                currency, name_zh, usd_rate, symbol, decimals,
                country_codes, tier, default_selected, is_anomaly_fx
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            insert_rows,
        )
    return cur_map


def _price_row_equals(existing: sqlite3.Row, base_f: float, final_f: float, disc_f: float, stock_i: int) -> bool:
    return (
        abs(float(existing["base_price"]) - base_f) <= 1e-6
        and abs(float(existing["final_price"]) - final_f) <= 1e-6
        and abs(float(existing["discount_pct"]) - disc_f) <= 1e-2
        and int(existing["stock_available"]) == stock_i
    )


def _recompute_affected_games(
    conn: sqlite3.Connection,
    affected_game_ids: set[str],
    usd_touched_games: set[str],
    cur_map: dict[str, dict[str, Any]],
) -> None:
    """針對受拼入影響的遊戲，完整重算 prices 衍生欄位、games 彙總欄位與 games_fts。"""
    if not affected_game_ids:
        return

    for gid in sorted(affected_game_ids):
        grow = conn.execute("SELECT * FROM games WHERE id = ?", (gid,)).fetchone()
        if grow is None:
            continue

        prows = conn.execute(
            """
            SELECT currency, base_price, final_price, discount_pct, stock_available
            FROM prices
            WHERE game_id = ?
            ORDER BY currency ASC
            """,
            (gid,),
        ).fetchall()

        data_source = str(grow["data_source"] or "rss")
        usd_base: float | None = (
            float(grow["usd_base"]) if grow["usd_base"] is not None else None
        )
        usd_final: float | None = (
            float(grow["usd_final"]) if grow["usd_final"] is not None else None
        )
        usd_discount_pct: float = float(grow["usd_discount_pct"] or 0.0)
        on_sale: int = int(grow["on_sale"] or 0)

        prices_by_cur: dict[str, dict[str, Any]] = {}
        for pr in prows:
            c = str(pr["currency"]).upper()
            prices_by_cur[c] = {
                "currency": c,
                "base_price": float(pr["base_price"]),
                "final_price": float(pr["final_price"]),
                "discount_pct": float(pr["discount_pct"]),
                "stock_available": int(pr["stock_available"] or 0),
            }

        # 決定美區基準價（若原本缺 USD 而貢獻包補齊，或非 RSS 具真實 USD 價，直接更新）
        if "USD" in prices_by_cur and (
            gid in usd_touched_games or usd_final is None or data_source != "rss"
        ):
            up = prices_by_cur["USD"]
            usd_base = up["base_price"]
            usd_final = up["final_price"]
            if usd_base > 0 and usd_final < usd_base:
                on_sale = 1
                usd_discount_pct = round((1.0 - usd_final / usd_base) * 100.0, 1)
            else:
                on_sale = 0
                usd_discount_pct = 0.0
        elif usd_final is None:
            # 尚無 USD 基準價時，挑選首個非異常匯率且有庫存之幣別折算 USD 參考價
            fallback_order = sorted(
                prices_by_cur.values(),
                key=lambda x: (
                    0 if x["stock_available"] == 1 else 1,
                    1 if cur_map.get(x["currency"], {}).get("is_anomaly_fx") else 0,
                    0 if cur_map.get(x["currency"], {}).get("default_selected") else 1,
                    x["currency"],
                ),
            )
            for pinfo in fallback_order:
                cmeta = cur_map.get(pinfo["currency"])
                rate = cmeta["usd_rate"] if cmeta else None
                if rate is not None and rate > 0:
                    usd_base = round(pinfo["base_price"] / rate, 2)
                    usd_final = round(pinfo["final_price"] / rate, 2)
                    if pinfo["base_price"] > 0 and pinfo["final_price"] < pinfo["base_price"]:
                        on_sale = 1
                        usd_discount_pct = round(
                            (1.0 - pinfo["final_price"] / pinfo["base_price"]) * 100.0, 1
                        )
                    else:
                        on_sale = 0
                        usd_discount_pct = 0.0
                    break
        elif data_source != "rss" and "USD" not in prices_by_cur:
            # 非 RSS 且無真實 USD 時，若任何有庫存幣別正在特價，保持 on_sale 正確反映
            sale_discs = [
                p["discount_pct"]
                for p in prices_by_cur.values()
                if p["stock_available"] == 1
                and p["base_price"] > 0
                and p["final_price"] < p["base_price"]
            ]
            if sale_discs:
                on_sale = 1
                if usd_discount_pct <= 0:
                    usd_discount_pct = max(sale_discs)
            else:
                on_sale = 0
                usd_discount_pct = 0.0

        banned_regions: set[str] = set()
        stock_regions: set[str] = set()
        try:
            banned_regions = {
                str(x).upper()
                for x in json.loads(grow["not_available_regions"] or "[]")
                if str(x).strip()
            }
        except ValueError:
            banned_regions = set()
        try:
            stock_regions = {
                str(x).upper()
                for x in json.loads(grow["region_stock_available"] or "[]")
                if str(x).strip()
            }
        except ValueError:
            stock_regions = set()

        tw_available = 1 if is_currency_available("TWD", stock_regions, banned_regions) else 0
        twd_base: float | None = None
        twd_final: float | None = None
        twd_usd: float | None = None

        best_candidate: tuple[float, int, str, dict[str, Any]] | None = None
        catalog_fallback: tuple[float, str, dict[str, Any]] | None = None
        price_updates: list[tuple[Any, ...]] = []

        for code, pinfo in prices_by_cur.items():
            cmeta = cur_map.get(code) or get_currency_info(code)
            rate = cmeta.get("usd_rate")
            base_price = pinfo["base_price"]
            final_price = pinfo["final_price"]
            stock_avail = pinfo["stock_available"]

            if rate is not None and rate > 0:
                final_usd: float | None = round(final_price / rate, 6)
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

            price_updates.append((final_usd, ratio_to_usd, save_usd, gid, code))

            if code == "TWD":
                twd_base = base_price
                twd_final = final_price
                twd_usd = final_usd
                if stock_avail == 1 and "TW" not in banned_regions:
                    tw_available = 1
                elif stock_avail == 0:
                    tw_available = 0

            # 嚴格排除無庫存、RUB 與異常匯率幣別！
            is_anomaly = bool(cmeta.get("is_anomaly_fx")) or (code in ANOMALY_FX_CURRENCIES)
            is_excluded_major = code in EXCLUDED_DEFAULT_MAJOR
            if stock_avail == 1 and final_usd is not None and not is_anomaly and not is_excluded_major:
                price_obj = {
                    "currency": code,
                    "symbol": cmeta["symbol"],
                    "decimals": int(cmeta["decimals"]),
                    "base_price": base_price,
                    "final_price": final_price,
                    "final_usd": final_usd,
                    "ratio_to_usd": ratio_to_usd,
                    "save_usd": save_usd,
                }
                if cmeta.get("default_selected"):
                    cand_key = (final_usd, 0 if code == "USD" else 1, code)
                    if best_candidate is None or cand_key < best_candidate[:3]:
                        best_candidate = (cand_key[0], cand_key[1], cand_key[2], price_obj)
                elif data_source != "rss":
                    fb_key = (final_usd, code)
                    if catalog_fallback is None or fb_key < catalog_fallback[:2]:
                        catalog_fallback = (fb_key[0], fb_key[1], price_obj)

        if price_updates:
            conn.executemany(
                """
                UPDATE prices
                SET final_usd = ?, ratio_to_usd = ?, save_usd = ?
                WHERE game_id = ? AND currency = ?
                """,
                price_updates,
            )

        if best_candidate is not None:
            best = best_candidate[3]
        elif data_source != "rss" and catalog_fallback is not None:
            best = catalog_fallback[2]
        else:
            best = None

        currency_count = len(prices_by_cur)

        # 重算 is_nsfw（若主庫先前已依 Steam content_descriptorids 標記為 1，予以保留）
        existing_tag_ids = [
            int(r["tag_id"])
            for r in conn.execute(
                "SELECT tag_id FROM game_tags WHERE game_id = ?", (gid,)
            )
        ]
        computed_nsfw = compute_is_nsfw(
            game_id=gid,
            sku=str(grow["sku"] or ""),
            link=str(grow["link"] or ""),
            image_url=str(grow["image_url"] or ""),
            tagids=existing_tag_ids,
        )
        is_nsfw_flag = 1 if (int(grow["is_nsfw"] or 0) == 1 or computed_nsfw) else 0

        conn.execute(
            """
            UPDATE games
            SET
                on_sale = ?,
                usd_base = ?,
                usd_final = ?,
                usd_discount_pct = ?,
                twd_base = ?,
                twd_final = ?,
                twd_usd = ?,
                tw_available = ?,
                currency_count = ?,
                best_major_currency = ?,
                best_major_symbol = ?,
                best_major_decimals = ?,
                best_major_base = ?,
                best_major_local = ?,
                best_major_usd = ?,
                best_major_ratio = ?,
                best_major_save_usd = ?,
                is_nsfw = ?
            WHERE id = ?
            """,
            (
                on_sale,
                usd_base,
                usd_final,
                usd_discount_pct,
                twd_base,
                twd_final,
                twd_usd,
                tw_available,
                currency_count,
                best["currency"] if best else None,
                best["symbol"] if best else None,
                best["decimals"] if best else None,
                best["base_price"] if best else None,
                best["final_price"] if best else None,
                best["final_usd"] if best else None,
                best["ratio_to_usd"] if best else None,
                best["save_usd"] if best else None,
                is_nsfw_flag,
                gid,
            ),
        )

        # 同步刷新 games_fts（先刪後插避免重複索引）
        conn.execute("DELETE FROM games_fts WHERE id = ?", (gid,))
        conn.execute(
            """
            INSERT INTO games_fts (
                id, title, title_zh, publisher, steam_publisher, developer, sku, tags_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                gid,
                str(grow["title"] or ""),
                str(grow["title_zh"] or ""),
                str(grow["publisher"] or ""),
                str(grow["steam_publisher"] or ""),
                str(grow["developer"] or ""),
                str(grow["sku"] or ""),
                str(grow["tags_text"] or ""),
            ),
        )


def _refresh_meta_statistics(
    conn: sqlite3.Connection,
    *,
    contrib_packs_state: dict[str, Any],
    item_ts: dict[tuple[str, str], str],
    merged_regions_labels: set[str],
) -> dict[str, Any]:
    """精確重算並寫回主庫 `meta` 表統計欄位。"""
    total_games = int(conn.execute("SELECT COUNT(*) FROM games").fetchone()[0])
    total_prices = int(conn.execute("SELECT COUNT(*) FROM prices").fetchone()[0])
    multi_currency_games = int(
        conn.execute("SELECT COUNT(*) FROM games WHERE currency_count > 3").fetchone()[0]
    )
    on_sale_games = int(
        conn.execute("SELECT COUNT(*) FROM games WHERE on_sale = 1").fetchone()[0]
    )
    base_games_count = int(
        conn.execute("SELECT COUNT(*) FROM games WHERE is_dlc = 0").fetchone()[0]
    )
    dlc_games_count = int(
        conn.execute("SELECT COUNT(*) FROM games WHERE is_dlc = 1").fetchone()[0]
    )
    sfw_games_count = int(
        conn.execute("SELECT COUNT(*) FROM games WHERE is_nsfw = 0").fetchone()[0]
    )
    nsfw_games_count = int(
        conn.execute("SELECT COUNT(*) FROM games WHERE is_nsfw = 1").fetchone()[0]
    )
    catalog_only_games = int(
        conn.execute(
            "SELECT COUNT(*) FROM games WHERE data_source IN ('catalog', 'contrib')"
        ).fetchone()[0]
    )

    # 合併 catalog_regions
    existing_cr_row = conn.execute(
        "SELECT value FROM meta WHERE key = 'catalog_regions'"
    ).fetchone()
    catalog_regions: list[str] = []
    seen_cr: set[str] = set()
    if existing_cr_row and existing_cr_row["value"]:
        try:
            for item in json.loads(existing_cr_row["value"]):
                lbl = str(item).strip()
                if lbl and lbl not in seen_cr:
                    seen_cr.add(lbl)
                    catalog_regions.append(lbl)
        except ValueError:
            pass
    for lbl in sorted(merged_regions_labels):
        if lbl and lbl not in seen_cr:
            seen_cr.add(lbl)
            catalog_regions.append(lbl)

    contrib_currencies: set[str] = set()
    for pmeta in contrib_packs_state.values():
        for c in pmeta.get("currencies") or []:
            contrib_currencies.add(str(c).upper())
    sorted_contrib_currencies = sorted(contrib_currencies)
    contrib_packs_merged = len(contrib_packs_state)

    meta_updates = [
        ("total_games", str(total_games)),
        ("total_prices", str(total_prices)),
        ("multi_currency_games", str(multi_currency_games)),
        ("on_sale_games", str(on_sale_games)),
        ("base_games_count", str(base_games_count)),
        ("dlc_games_count", str(dlc_games_count)),
        ("sfw_games_count", str(sfw_games_count)),
        ("nsfw_games_count", str(nsfw_games_count)),
        ("catalog_only_games", str(catalog_only_games)),
        ("catalog_regions", json.dumps(catalog_regions, ensure_ascii=False)),
        ("contrib_packs_merged", str(contrib_packs_merged)),
        (
            "contrib_currencies",
            json.dumps(sorted_contrib_currencies, ensure_ascii=False, separators=(",", ":")),
        ),
        (
            "contrib_state_json",
            _serialize_contrib_state(contrib_packs_state, item_ts),
        ),
    ]
    conn.executemany(
        "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
        meta_updates,
    )

    return {
        "total_games": total_games,
        "total_prices": total_prices,
        "multi_currency_games": multi_currency_games,
        "on_sale_games": on_sale_games,
        "base_games_count": base_games_count,
        "dlc_games_count": dlc_games_count,
        "sfw_games_count": sfw_games_count,
        "nsfw_games_count": nsfw_games_count,
        "catalog_only_games": catalog_only_games,
        "catalog_regions": catalog_regions,
        "contrib_packs_merged": contrib_packs_merged,
        "contrib_currencies": sorted_contrib_currencies,
    }


def merge_contributions(
    paths: list[Path | str],
    *,
    db_path: Path | str = DEFAULT_DB_PATH,
    conflict: str = "smart",
    dry_run: bool = False,
    allow_empty: bool = False,
    fx_cache_path: Path | str | None = DEFAULT_FX_CACHE_PATH,
) -> dict[str, Any]:
    """驗證並以單一 SQLite 交易原子、冪等地將貢獻包／額外 DB 拼入主庫。"""
    if conflict not in VALID_CONFLICT_MODES:
        raise ValueError(
            f"不支援的 conflict 策略：{conflict!r}（可選：{sorted(VALID_CONFLICT_MODES)}）"
        )

    files = discover_contrib_files(paths)
    if not files:
        if allow_empty:
            return {
                "dry_run": dry_run,
                "conflict": conflict,
                "files_processed": 0,
                "games_added": 0,
                "prices_added": 0,
                "prices_updated": 0,
                "prices_skipped_rss": 0,
                "prices_skipped_older": 0,
                "prices_skipped_existing": 0,
                "prices_skipped_idempotent": 0,
                "affected_games": 0,
                "currencies_merged": [],
                "meta": {},
            }
        raise FileNotFoundError("指定的路徑中找不到任何支援的貢獻包或額外 SQLite DB。")

    # Step 1: 全數前置校驗（任一檔案非法即中止，絕不碰主庫！）
    validated_packs: list[tuple[Path, dict[str, Any], datetime]] = []
    validation_failures: list[str] = []
    for fpath in files:
        res = validate_contrib_file(fpath)
        if not res.ok or res.payload is None:
            validation_failures.append(f"{fpath}: {'; '.join(res.errors)}")
        else:
            dt = _parse_iso_utc(res.payload["exported_at"])
            assert dt is not None
            validated_packs.append((fpath, res.payload, dt))

    if validation_failures:
        raise ValueError(
            "拼入中止：以下貢獻檔未通過安全與完整性校驗：\n"
            + "\n".join(f"  - {line}" for line in validation_failures)
        )

    # 依 (exported_at, filename) 舊到新排序，確保多份同區包合併時較新者勝出
    validated_packs.sort(key=lambda x: (x[2], x[0].name.lower()))

    db_target = Path(db_path)
    if not db_target.is_file():
        raise FileNotFoundError(f"找不到目標主庫：{db_target}")

    # Dry-run：嚴格唯讀開啟，絕不寫入主庫任何位元組
    if dry_run:
        return _simulate_merge_readonly(db_target, validated_packs, conflict=conflict)

    needed_currencies: set[str] = set()
    for _, payload, _ in validated_packs:
        for g in payload["games"].values():
            needed_currencies.update(g["prices"].keys())

    fallback_rates = _load_fallback_fx_rates(
        Path(fx_cache_path) if fx_cache_path is not None else None
    )

    conn = get_connection(db_target)
    try:
        init_schema(conn)
        # 確保單一交易保護（失敗自動 rollback）
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE;")
        try:
            cur_map = _ensure_currencies_present(conn, needed_currencies, fallback_rates)

            # 讀取主庫建立時間與既有的 contrib 狀態
            fetched_row = conn.execute(
                "SELECT value FROM meta WHERE key = 'fetched_at'"
            ).fetchone()
            db_base_ts_str = str(fetched_row["value"] or "") if fetched_row else ""
            db_base_dt = _parse_iso_utc(db_base_ts_str) or datetime.fromtimestamp(
                0, tz=timezone.utc
            )

            contrib_state = _load_contrib_state(conn)
            contrib_packs_state: dict[str, Any] = contrib_state["packs"]
            item_ts: dict[tuple[str, str], str] = contrib_state["item_ts"]

            existing_games: dict[str, dict[str, Any]] = {}
            for r in conn.execute(
                """
                SELECT
                    id, data_source, publisher, link, image_url, drm, platforms,
                    not_available_regions, region_stock_available
                FROM games
                """
            ):
                try:
                    ban_set = {
                        str(x).upper()
                        for x in json.loads(r["not_available_regions"] or "[]")
                        if str(x).strip()
                    }
                except ValueError:
                    ban_set = set()
                try:
                    stk_set = {
                        str(x).upper()
                        for x in json.loads(r["region_stock_available"] or "[]")
                        if str(x).strip()
                    }
                except ValueError:
                    stk_set = set()
                existing_games[str(r["id"])] = {
                    "data_source": str(r["data_source"] or "rss"),
                    "publisher": str(r["publisher"] or ""),
                    "link": str(r["link"] or ""),
                    "image_url": str(r["image_url"] or ""),
                    "drm": str(r["drm"] or ""),
                    "platforms": str(r["platforms"] or "[]"),
                    "banned_regions": ban_set,
                    "stock_regions": stk_set,
                }

            existing_prices: dict[tuple[str, str], sqlite3.Row] = {
                (str(r["game_id"]), str(r["currency"]).upper()): r
                for r in conn.execute(
                    """
                    SELECT game_id, currency, base_price, final_price, discount_pct, stock_available
                    FROM prices
                    """
                )
            }

            games_added = 0
            prices_added = 0
            prices_updated = 0
            prices_skipped_rss = 0
            prices_skipped_older = 0
            prices_skipped_existing = 0
            prices_skipped_idempotent = 0
            affected_games: set[str] = set()
            usd_touched_games: set[str] = set()
            merged_currencies: set[str] = set()
            merged_region_labels: set[str] = set()

            for _, payload, pack_dt in validated_packs:
                pack_ts_str = str(payload["exported_at"])
                pack_sha = str(payload["sha256"])
                pack_regions = payload.get("regions") or []
                pack_country_by_cur: dict[str, str] = {}
                pack_curs: set[str] = set()

                for reg in pack_regions:
                    rcur = str(reg.get("currency") or "").upper()
                    rcc = str(reg.get("country") or "").upper()
                    if rcur:
                        pack_curs.add(rcur)
                        if rcc:
                            pack_country_by_cur[rcur] = rcc
                            merged_region_labels.add(f"{rcc}/{rcur}")
                        else:
                            merged_region_labels.add(rcur)

                for gid, g in payload["games"].items():
                    ex_game = existing_games.get(gid)
                    if ex_game is None:
                        # 新增主庫原無的遊戲
                        ds = g["data_source"] if g["data_source"] != "rss" else "contrib"
                        full_link = _to_db_full_link(g["link"])
                        platforms_json = _platforms_short_to_db_json(g["platforms"])
                        stk_regions: set[str] = set()
                        ban_regions: set[str] = set()
                        for cur, pinfo in g["prices"].items():
                            cc = pack_country_by_cur.get(cur)
                            if not cc:
                                ccodes = cur_map.get(cur, {}).get("country_codes") or []
                                cc = ccodes[0] if ccodes else ""
                            if cc:
                                if pinfo["region_blocked"]:
                                    ban_regions.add(cc)
                                elif pinfo["stock_available"]:
                                    stk_regions.add(cc)

                        lock_hint = _detect_region_lock_hint(gid, g["title"], ban_regions)
                        is_nsfw_val = (
                            1
                            if compute_is_nsfw(
                                game_id=gid,
                                sku=g["sku"],
                                link=full_link,
                                image_url=g["image_url"],
                            )
                            else 0
                        )
                        conn.execute(
                            """
                            INSERT INTO games (
                                id, sku, title, publisher, link, image_url, image_small_url,
                                drm, platforms, is_dlc, parent_game_id, state, release_date,
                                on_sale, discount_start, discount_end,
                                usd_base, usd_final, usd_discount_pct,
                                twd_base, twd_final, twd_usd, tw_available,
                                currency_count, region_lock_hint,
                                not_available_regions, region_stock_available,
                                data_source, hist_status, is_nsfw
                            ) VALUES (
                                ?, ?, ?, ?, ?, ?, ?,
                                ?, ?, ?, '', '', '',
                                0, '', '',
                                NULL, NULL, 0.0,
                                NULL, NULL, NULL, 0,
                                0, ?,
                                ?, ?,
                                ?, 'baseline', ?
                            )
                            """,
                            (
                                gid,
                                g["sku"],
                                g["title"],
                                g["publisher"],
                                full_link,
                                g["image_url"],
                                g["image_url"],
                                g["drm"] or "Other",
                                platforms_json,
                                int(g["is_dlc"]),
                                lock_hint,
                                json.dumps(sorted(ban_regions), ensure_ascii=False),
                                json.dumps(sorted(stk_regions), ensure_ascii=False),
                                ds,
                                is_nsfw_val,
                            ),
                        )
                        ex_game = {
                            "data_source": ds,
                            "publisher": g["publisher"],
                            "link": full_link,
                            "image_url": g["image_url"],
                            "drm": g["drm"] or "Other",
                            "platforms": platforms_json,
                            "banned_regions": ban_regions,
                            "stock_regions": stk_regions,
                        }
                        existing_games[gid] = ex_game
                        games_added += 1
                        affected_games.add(gid)
                    else:
                        # 既有遊戲僅填補主庫為空的純描述欄位（不覆蓋 RSS / Steam 既有值）
                        patch_cols: list[str] = []
                        patch_vals: list[Any] = []
                        if not ex_game["publisher"] and g["publisher"]:
                            patch_cols.append("publisher = ?")
                            patch_vals.append(g["publisher"])
                            ex_game["publisher"] = g["publisher"]
                        if not ex_game["link"] and g["link"]:
                            full_link = _to_db_full_link(g["link"])
                            patch_cols.append("link = ?")
                            patch_vals.append(full_link)
                            ex_game["link"] = full_link
                        if not ex_game["image_url"] and g["image_url"]:
                            patch_cols.append("image_url = ?")
                            patch_vals.append(g["image_url"])
                            patch_cols.append("image_small_url = ?")
                            patch_vals.append(g["image_url"])
                            ex_game["image_url"] = g["image_url"]
                        if ex_game["platforms"] in {"", "[]"} and g["platforms"]:
                            pjson = _platforms_short_to_db_json(g["platforms"])
                            patch_cols.append("platforms = ?")
                            patch_vals.append(pjson)
                            ex_game["platforms"] = pjson
                        if patch_cols:
                            patch_vals.append(gid)
                            conn.execute(
                                f"UPDATE games SET {', '.join(patch_cols)} WHERE id = ?",
                                patch_vals,
                            )
                            affected_games.add(gid)

                    is_rss_game = ex_game["data_source"] == "rss"
                    region_sets_changed = False

                    for cur, pinfo in g["prices"].items():
                        key = (gid, cur)
                        base_f = float(pinfo["base"])
                        final_f = float(pinfo["final"])
                        disc_f = float(pinfo["discount_pct"])
                        stock_i = (
                            0
                            if pinfo["region_blocked"]
                            else (1 if pinfo["stock_available"] else 0)
                        )
                        ex_pr = existing_prices.get(key)

                        should_write = False
                        is_new_price = ex_pr is None

                        if is_new_price:
                            should_write = True
                        elif conflict == "keep-existing":
                            prices_skipped_existing += 1
                        elif conflict == "prefer-contrib":
                            if _price_row_equals(ex_pr, base_f, final_f, disc_f, stock_i):
                                prices_skipped_idempotent += 1
                            else:
                                should_write = True
                        else:
                            # smart 衝突策略
                            if is_rss_game:
                                prices_skipped_rss += 1
                            else:
                                prev_ts_str = item_ts.get(key)
                                prev_dt = (
                                    _parse_iso_utc(prev_ts_str)
                                    if prev_ts_str
                                    else db_base_dt
                                )
                                if prev_dt is None:
                                    prev_dt = db_base_dt
                                if pack_dt < prev_dt:
                                    prices_skipped_older += 1
                                elif pack_dt == prev_dt or _price_row_equals(
                                    ex_pr, base_f, final_f, disc_f, stock_i
                                ):
                                    prices_skipped_idempotent += 1
                                else:
                                    should_write = True

                        if not should_write:
                            continue

                        if is_new_price:
                            conn.execute(
                                """
                                INSERT INTO prices (
                                    game_id, currency, base_price, final_price, discount_pct,
                                    final_usd, ratio_to_usd, save_usd, stock_available
                                ) VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, ?)
                                """,
                                (gid, cur, base_f, final_f, disc_f, stock_i),
                            )
                            prices_added += 1
                        else:
                            conn.execute(
                                """
                                UPDATE prices
                                SET base_price = ?, final_price = ?, discount_pct = ?, stock_available = ?
                                WHERE game_id = ? AND currency = ?
                                """,
                                (base_f, final_f, disc_f, stock_i, gid, cur),
                            )
                            prices_updated += 1

                        # 同步記憶體快取以支援同輪多份貢獻包接續比對
                        existing_prices[key] = conn.execute(
                            """
                            SELECT game_id, currency, base_price, final_price, discount_pct, stock_available
                            FROM prices WHERE game_id = ? AND currency = ?
                            """,
                            (gid, cur),
                        ).fetchone()
                        item_ts[key] = pack_ts_str
                        affected_games.add(gid)
                        merged_currencies.add(cur)
                        if cur == "USD":
                            usd_touched_games.add(gid)

                        # 更新該遊戲之地區庫存／禁售集合（不清除 RSS 官方禁售國）
                        cc = pack_country_by_cur.get(cur)
                        if not cc:
                            ccodes = cur_map.get(cur, {}).get("country_codes") or []
                            cc = ccodes[0] if ccodes else ""
                        if cc:
                            if pinfo["region_blocked"]:
                                if cc not in ex_game["banned_regions"]:
                                    ex_game["banned_regions"].add(cc)
                                    region_sets_changed = True
                                if cc in ex_game["stock_regions"]:
                                    ex_game["stock_regions"].discard(cc)
                                    region_sets_changed = True
                            elif stock_i == 1:
                                if cc not in ex_game["stock_regions"]:
                                    ex_game["stock_regions"].add(cc)
                                    region_sets_changed = True
                                if not is_rss_game and cc in ex_game["banned_regions"]:
                                    ex_game["banned_regions"].discard(cc)
                                    region_sets_changed = True

                    if region_sets_changed:
                        conn.execute(
                            """
                            UPDATE games
                            SET not_available_regions = ?, region_stock_available = ?
                            WHERE id = ?
                            """,
                            (
                                json.dumps(sorted(ex_game["banned_regions"]), ensure_ascii=False),
                                json.dumps(sorted(ex_game["stock_regions"]), ensure_ascii=False),
                                gid,
                            ),
                        )

                # 記錄已拼入包（依 sha256 去重保持冪等）
                contrib_packs_state[pack_sha] = {
                    "exported_at": pack_ts_str,
                    "source": payload["source"],
                    "format": payload["format"],
                    "currencies": sorted(pack_curs),
                }

            # Step 2: 重算受影響遊戲的全部衍生欄位與 FTS5 全文索引
            _recompute_affected_games(conn, affected_games, usd_touched_games, cur_map)

            # Step 3: 更新 meta 表統計
            meta_stats = _refresh_meta_statistics(
                conn,
                contrib_packs_state=contrib_packs_state,
                item_ts=item_ts,
                merged_regions_labels=merged_region_labels,
            )

            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
    finally:
        conn.close()

    return {
        "dry_run": False,
        "conflict": conflict,
        "files_processed": len(validated_packs),
        "games_added": games_added,
        "prices_added": prices_added,
        "prices_updated": prices_updated,
        "prices_skipped_rss": prices_skipped_rss,
        "prices_skipped_older": prices_skipped_older,
        "prices_skipped_existing": prices_skipped_existing,
        "prices_skipped_idempotent": prices_skipped_idempotent,
        "affected_games": len(affected_games),
        "currencies_merged": sorted(merged_currencies),
        "meta": meta_stats,
    }


def _simulate_merge_readonly(
    db_target: Path,
    validated_packs: list[tuple[Path, dict[str, Any], datetime]],
    *,
    conflict: str,
) -> dict[str, Any]:
    """純唯讀記憶體試算 `--dry-run`，不寫入主庫任何位元組。"""
    conn = _open_sqlite_readonly(db_target)
    try:
        fetched_row = conn.execute(
            "SELECT value FROM meta WHERE key = 'fetched_at'"
        ).fetchone()
        db_base_ts_str = str(fetched_row["value"] or "") if fetched_row else ""
        db_base_dt = _parse_iso_utc(db_base_ts_str) or datetime.fromtimestamp(
            0, tz=timezone.utc
        )
        contrib_state = _load_contrib_state(conn)
        item_ts: dict[tuple[str, str], str] = dict(contrib_state["item_ts"])

        existing_games: dict[str, str] = {
            str(r["id"]): str(r["data_source"] or "rss")
            for r in conn.execute("SELECT id, data_source FROM games")
        }
        existing_prices: dict[tuple[str, str], dict[str, Any]] = {
            (str(r["game_id"]), str(r["currency"]).upper()): {
                "base_price": float(r["base_price"]),
                "final_price": float(r["final_price"]),
                "discount_pct": float(r["discount_pct"]),
                "stock_available": int(r["stock_available"]),
            }
            for r in conn.execute(
                "SELECT game_id, currency, base_price, final_price, discount_pct, stock_available FROM prices"
            )
        }
    finally:
        conn.close()

    games_added = 0
    prices_added = 0
    prices_updated = 0
    prices_skipped_rss = 0
    prices_skipped_older = 0
    prices_skipped_existing = 0
    prices_skipped_idempotent = 0
    affected_games: set[str] = set()
    merged_currencies: set[str] = set()

    for _, payload, pack_dt in validated_packs:
        pack_ts_str = str(payload["exported_at"])
        for gid, g in payload["games"].items():
            ds = existing_games.get(gid)
            if ds is None:
                ds = g["data_source"] if g["data_source"] != "rss" else "contrib"
                existing_games[gid] = ds
                games_added += 1
                affected_games.add(gid)
            is_rss_game = ds == "rss"

            for cur, pinfo in g["prices"].items():
                key = (gid, cur)
                base_f = float(pinfo["base"])
                final_f = float(pinfo["final"])
                disc_f = float(pinfo["discount_pct"])
                stock_i = (
                    0
                    if pinfo["region_blocked"]
                    else (1 if pinfo["stock_available"] else 0)
                )
                ex_pr = existing_prices.get(key)

                if ex_pr is None:
                    prices_added += 1
                    existing_prices[key] = {
                        "base_price": base_f,
                        "final_price": final_f,
                        "discount_pct": disc_f,
                        "stock_available": stock_i,
                    }
                    item_ts[key] = pack_ts_str
                    affected_games.add(gid)
                    merged_currencies.add(cur)
                    continue

                same_vals = (
                    abs(ex_pr["base_price"] - base_f) <= 1e-6
                    and abs(ex_pr["final_price"] - final_f) <= 1e-6
                    and abs(ex_pr["discount_pct"] - disc_f) <= 1e-2
                    and ex_pr["stock_available"] == stock_i
                )

                if conflict == "keep-existing":
                    prices_skipped_existing += 1
                elif conflict == "prefer-contrib":
                    if same_vals:
                        prices_skipped_idempotent += 1
                    else:
                        prices_updated += 1
                        existing_prices[key] = {
                            "base_price": base_f,
                            "final_price": final_f,
                            "discount_pct": disc_f,
                            "stock_available": stock_i,
                        }
                        item_ts[key] = pack_ts_str
                        affected_games.add(gid)
                        merged_currencies.add(cur)
                else:
                    if is_rss_game:
                        prices_skipped_rss += 1
                    else:
                        prev_ts_str = item_ts.get(key)
                        prev_dt = (
                            _parse_iso_utc(prev_ts_str) if prev_ts_str else db_base_dt
                        ) or db_base_dt
                        if pack_dt < prev_dt:
                            prices_skipped_older += 1
                        elif pack_dt == prev_dt or same_vals:
                            prices_skipped_idempotent += 1
                        else:
                            prices_updated += 1
                            existing_prices[key] = {
                                "base_price": base_f,
                                "final_price": final_f,
                                "discount_pct": disc_f,
                                "stock_available": stock_i,
                            }
                            item_ts[key] = pack_ts_str
                            affected_games.add(gid)
                            merged_currencies.add(cur)

    return {
        "dry_run": True,
        "conflict": conflict,
        "files_processed": len(validated_packs),
        "games_added": games_added,
        "prices_added": prices_added,
        "prices_updated": prices_updated,
        "prices_skipped_rss": prices_skipped_rss,
        "prices_skipped_older": prices_skipped_older,
        "prices_skipped_existing": prices_skipped_existing,
        "prices_skipped_idempotent": prices_skipped_idempotent,
        "affected_games": len(affected_games),
        "currencies_merged": sorted(merged_currencies),
        "meta": {},
    }


# ---------------------------------------------------------------------------
# CLI 入口（export / validate / inspect / merge）
# ---------------------------------------------------------------------------


def _parse_currencies_arg(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    parts = [p.strip().upper() for p in raw.split(",") if p.strip()]
    return parts or None


def _cmd_export(args: argparse.Namespace) -> int:
    result = export_contribution(
        out_path=args.out,
        from_db=args.from_db,
        from_region_json=args.from_region_json,
        scan_current_region=args.scan_current_region,
        currencies=_parse_currencies_arg(args.currencies),
        catalog_only=args.catalog_only,
        in_stock_only=args.in_stock_only,
        output_format=args.format,
        note=args.note or "",
        workers=args.workers,
        max_pages=args.pages,
        reference_db=args.reference_db,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        kb = result["bytes"] / 1024.0
        curs = ", ".join(r["currency"] for r in result["regions"])
        print(
            f"[OK] 已導出並通過脫敏自檢：{result['path']}\n"
            f"  格式：{result['format']} | 體積：{kb:.1f} KiB\n"
            f"  幣別：{curs} | 商品數：{result['game_count']} | 價格筆數：{result['price_count']}\n"
            f"  匯出時間：{result['exported_at']} | SHA-256：{result['sha256']}"
        )
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    files = discover_contrib_files(args.paths)
    if not files:
        if args.allow_empty:
            if args.json:
                print(
                    json.dumps(
                        {"ok": True, "files": [], "message": "目錄中目前無貢獻檔（--allow-empty 通過）"},
                        ensure_ascii=False,
                        indent=2,
                    )
                )
            else:
                print("[OK] 未發現任何貢獻檔（已啟用 --allow-empty，安全通過）。")
            return 0
        print("[FAIL] 指定路徑中找不到任何貢獻包或額外 SQLite DB。", file=sys.stderr)
        return 1

    results = [validate_contrib_file(f) for f in files]
    all_ok = all(r.ok for r in results)

    if args.json:
        print(
            json.dumps(
                {"ok": all_ok, "files": [r.to_summary_dict() for r in results]},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for r in results:
            if r.ok and r.payload is not None:
                st = r.payload["stats"]
                curs = sorted({reg["currency"] for reg in r.payload["regions"]})
                print(
                    f"[PASS] {r.path} ({r.file_format}) — "
                    f"{st['game_count']} games, {st['price_count']} prices, "
                    f"currencies={','.join(curs)}, sha256={r.payload['sha256'][:12]}..."
                )
                for w in r.warnings:
                    print(f"  [WARN] {w}")
            else:
                print(f"[FAIL] {r.path}", file=sys.stderr)
                for err in r.errors:
                    print(f"  - {err}", file=sys.stderr)

    return 0 if all_ok else 1


def _cmd_inspect(args: argparse.Namespace) -> int:
    report = inspect_contribution(args.path, db_path=args.db)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    kb = report["bytes"] / 1024.0
    print(f"檔案：{report['path']} ({kb:.1f} KiB)")
    print(
        f"格式：{report['format']} (schema v{report['schema_version']}) | "
        f"來源：{report['source']} | 匯出時間：{report['exported_at']}"
    )
    if report["contributor_note"]:
        print(f"備註：{report['contributor_note']}")
    print(f"SHA-256：{report['sha256']} (校驗通過)")
    print(
        f"總計：{report['game_count']} 款商品、{report['price_count']} 筆價格"
        f"（來源分布：{report['data_source_distribution']}）"
    )
    for cur, st in report["per_currency"].items():
        print(
            f"  - {cur}: {st['prices']} 筆價格（有庫存 {st['in_stock']}、特價中 {st['on_sale']}、鎖區 {st['blocked']}）"
        )
    preview = report.get("db_preview")
    if preview:
        print(f"\n對照主庫預覽（{preview['db_path']}）：")
        print(f"  - 將新增遊戲：{preview['new_games']} 款")
        print(f"  - 既有遊戲受影響：{preview['existing_games_touched']} 款")
        print(
            f"  - 將補齊主庫原缺價格：{preview['total_new_prices']} 筆"
            f"（新遊戲 {preview['new_prices_for_new_games']} + 既有遊戲補幣別 {preview['new_prices_for_existing_games']}）"
        )
        print(
            f"  - 與主庫既有價格重疊：RSS 保護 {preview['rss_protected_overlaps']} 筆、"
            f"非 RSS 可依時間更新 {preview['non_rss_updatable_overlaps']} 筆"
        )
    return 0


def _cmd_merge(args: argparse.Namespace) -> int:
    summary = merge_contributions(
        args.paths,
        db_path=args.db,
        conflict=args.conflict,
        dry_run=args.dry_run,
        allow_empty=args.allow_empty,
    )
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    prefix = "[DRY-RUN]" if summary["dry_run"] else "[MERGED]"
    curs = ", ".join(summary["currencies_merged"]) or "(無變動)"
    print(
        f"{prefix} 已處理 {summary['files_processed']} 份貢獻檔（策略：{summary['conflict']}）\n"
        f"  新增遊戲：{summary['games_added']} | 新增價格：{summary['prices_added']} | 更新價格：{summary['prices_updated']}\n"
        f"  略過統計：RSS保護={summary['prices_skipped_rss']}, 較舊={summary['prices_skipped_older']}, "
        f"保留現有={summary['prices_skipped_existing']}, 冪等相同={summary['prices_skipped_idempotent']}\n"
        f"  受影響遊戲：{summary['affected_games']} | 拼入幣別：{curs}"
    )
    if summary.get("meta"):
        m = summary["meta"]
        print(
            f"  主庫最新統計：{m['total_games']} 款遊戲、{m['total_prices']} 筆價格、"
            f"特價 {m['on_sale_games']}、已拼入貢獻包 {m['contrib_packs_merged']} 份"
        )
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="contrib_db.py",
        description="IndieGala 社群額外 DB 與輕量貢獻包（.igpack.json.gz / .igpack.json / .db）導出、校驗、預覽與拼入工具",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # export
    p_exp = sub.add_parser("export", help="導出脫敏貢獻包或獨立 SQLite 額外 DB")
    src_group = p_exp.add_mutually_exclusive_group()
    src_group.add_argument(
        "--from-db",
        type=Path,
        default=None,
        help=f"從本機 SQLite 主庫導出（若未指定其他來源，預設：{DEFAULT_DB_PATH}）",
    )
    src_group.add_argument(
        "--from-region-json",
        type=Path,
        default=None,
        help="從 data/catalog_regions/<CC>_<CUR>.json 直接轉為脫敏貢獻包／額外 DB",
    )
    src_group.add_argument(
        "--scan-current-region",
        action="store_true",
        help="立即呼叫 catalog_sync 掃描當前出口 IP / VPN 地區之全站目錄並一步導出",
    )
    p_exp.add_argument(
        "--currencies",
        type=str,
        default=None,
        help="僅匯出指定幣別（逗號分隔，如 UAH,TWD）",
    )
    p_exp.add_argument(
        "--catalog-only",
        action="store_true",
        help="僅匯出非 RSS 批發目錄商品（大幅縮減檔案體積）",
    )
    p_exp.add_argument(
        "--in-stock-only",
        action="store_true",
        help="僅匯出有庫存價格（搭配 --from-db 使用）",
    )
    p_exp.add_argument(
        "--format",
        choices=("pack", "json", "sqlite"),
        default=None,
        help="輸出格式：pack (.igpack.json.gz)、json (.igpack.json)、sqlite (.db)；預設依 --out 副檔名判斷",
    )
    p_exp.add_argument(
        "--out",
        type=Path,
        default=None,
        help="輸出檔案路徑（例如 contrib/UA_UAH.igpack.json.gz 或 extra_UA_UAH.db）",
    )
    p_exp.add_argument(
        "--note",
        type=str,
        default="",
        help="選填脫敏貢獻備註（禁止含個人信箱、路徑或私網 IP）",
    )
    p_exp.add_argument(
        "--workers",
        type=int,
        default=6,
        help="搭配 --scan-current-region 使用的掃描併發執行緒數（預設 6）",
    )
    p_exp.add_argument(
        "--pages",
        type=int,
        default=None,
        help="搭配 --scan-current-region 僅掃描前 N 頁（除錯用）",
    )
    p_exp.add_argument(
        "--reference-db",
        type=Path,
        default=None,
        help="搭配 --from-region-json / --scan-current-region 與 --catalog-only 過濾 RSS 既有遊戲之參考主庫",
    )
    p_exp.add_argument("--json", action="store_true", help="以 JSON 格式輸出結果")
    p_exp.set_defaults(func=_cmd_export)

    # validate
    p_val = sub.add_parser("validate", help="嚴格校驗貢獻包／額外 DB 之格式、SHA-256 與安全性")
    p_val.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="單一或多個檔案／目錄路徑（例如 contrib/）",
    )
    p_val.add_argument(
        "--allow-empty",
        action="store_true",
        help="若指定目錄尚無任何貢獻檔時視為安全通過（回傳 0）",
    )
    p_val.add_argument("--json", action="store_true", help="以 JSON 格式輸出校驗報告")
    p_val.set_defaults(func=_cmd_validate)

    # inspect
    p_ins = sub.add_parser("inspect", help="唯讀檢視貢獻檔摘要並可對照主庫預覽新增／補齊筆數")
    p_ins.add_argument("path", type=Path, help="貢獻包或額外 DB 路徑")
    p_ins.add_argument(
        "--db",
        type=Path,
        default=None,
        help="選填主庫路徑（如 data/indiegala.db），唯讀試算新增遊戲與補齊幣別數量",
    )
    p_ins.add_argument("--json", action="store_true", help="以 JSON 格式輸出預覽報告")
    p_ins.set_defaults(func=_cmd_inspect)

    # merge
    p_mrg = sub.add_parser("merge", help="驗證並以原子交易、冪等方式拼入主庫")
    p_mrg.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="單一或多個檔案／目錄路徑（可混傳 .db、.igpack.json.gz、.igpack.json 與目錄）",
    )
    p_mrg.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"目標主庫 SQLite 路徑（預設：{DEFAULT_DB_PATH}）",
    )
    p_mrg.add_argument(
        "--conflict",
        choices=("smart", "keep-existing", "prefer-contrib"),
        default="smart",
        help="價格衝突策略：smart（預設，保護 RSS 價並依 exported_at 更新非 RSS）、keep-existing、prefer-contrib",
    )
    p_mrg.add_argument(
        "--dry-run",
        action="store_true",
        help="僅唯讀試算拼入結果，不寫入任何變更至主庫",
    )
    p_mrg.add_argument(
        "--allow-empty",
        action="store_true",
        help="若指定目錄尚無貢獻檔時安全略過並回傳 0",
    )
    p_mrg.add_argument("--json", action="store_true", help="以 JSON 格式輸出拼入摘要")
    p_mrg.set_defaults(func=_cmd_merge)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:  # noqa: BLE001
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
