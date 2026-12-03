#!/usr/bin/env python3
"""IndieGala 跨區比價本機 HTTP 伺服器與 REST API。

僅使用 Python 3.12 標準庫，無任何外部套件依賴。
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import gzip
import io
import json
import math
import mimetypes
import socketserver
import sys
import threading
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qs, unquote, urlsplit
import webbrowser

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = (BASE_DIR / "static").resolve()

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from db import (  # noqa: E402
    ALLOWED_CONTENT_TYPES,
    ALLOWED_NSFW_MODES,
    ALLOWED_PRICE_TRENDS,
    ALLOWED_SORTS,
    DEFAULT_DB_PATH,
    MAX_GAME_IDS,
    get_connection,
    get_game_detail,
    get_meta,
    iter_export_rows,
    normalize_home_region,
    pick_lucky_game,
    query_games,
)

ALLOWED_MODES = frozenset({"multi", "single"})
ALLOWED_ORDERS = frozenset({"asc", "desc"})
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off", ""})

HIST_STATUS_CSV_LABELS: dict[str, str] = {
    "new_low": "破新史低",
    "dropped": "今日降價",
    "at_low": "平史低",
    "normal": "持平/回漲",
    "baseline": "首日基準",
}

STATIC_MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}

GZIP_MIN_BYTES = 1024
COMPRESSIBLE_STATIC_EXTS = frozenset(
    {".html", ".htm", ".css", ".js", ".mjs", ".json", ".svg", ".txt"}
)

CSV_COLUMNS: tuple[tuple[str, str], ...] = (
    ("id", "商品ID"),
    ("title", "遊戲名稱"),
    ("title_zh", "繁中譯名"),
    ("publisher", "發行商"),
    ("developer", "開發商"),
    ("steam_positive_pct", "Steam好評率(%)"),
    ("steam_review_count", "Steam評論數"),
    ("steam_review_label", "Steam評價"),
    ("tags", "類型標籤"),
    ("is_dlc", "內容類型"),
    ("is_nsfw", "分級(SFW/NSFW)"),
    ("drm", "DRM"),
    ("platforms", "平台"),
    ("on_sale", "特價中"),
    ("discount_end", "特價結束"),
    ("usd_base", "美區原價(USD)"),
    ("usd_final", "美區實價(USD)"),
    ("usd_discount_pct", "美區折扣(%)"),
    ("target_currency", "目標幣別"),
    ("target_base", "目標原價"),
    ("target_local", "目標實價"),
    ("target_usd", "目標折合(USD)"),
    ("ratio", "佔美區比例"),
    ("save_usd", "省下金額(USD)"),
    ("hist_low_usd", "歷史最低(USD)"),
    ("hist_low_cur", "史低幣別"),
    ("hist_low_date", "史低日期"),
    ("hist_status", "價格動態"),
    ("price_drop_pct", "今日降幅(%)"),
    ("twd_final", "台區實價(TWD)"),
    ("twd_usd", "台區折合(USD)"),
    ("tw_available", "台灣可售"),
    ("currency_count", "計價幣別數"),
    ("region_lock_hint", "鎖區提示"),
    ("data_source", "資料來源"),
    ("steamdb_packages_url", "SteamDB Packages連結"),
    ("link", "IndieGala連結"),
)


class BadRequestError(ValueError):
    """HTTP 400 參數錯誤。"""


@contextlib.contextmanager
def open_db(db_path: Path) -> Iterator[Any]:
    """為單一請求開啟獨立短生命週期 SQLite 連線並確保關閉。"""
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


def _first_param(params: dict[str, list[str]], name: str, default: str = "") -> str:
    values = params.get(name)
    if not values:
        return default
    return values[0]


def _parse_bool(params: dict[str, list[str]], name: str) -> bool:
    raw = _first_param(params, name, "").strip().lower()
    if raw in TRUE_VALUES:
        return True
    if raw in FALSE_VALUES:
        return False
    raise BadRequestError(f"參數 {name} 布林值無效：{raw!r}")


def _parse_optional_float(params: dict[str, list[str]], name: str) -> float | None:
    raw = _first_param(params, name, "").strip()
    if raw == "":
        return None
    try:
        val = float(raw)
    except ValueError as exc:
        raise BadRequestError(f"參數 {name} 必須為數值：{raw!r}") from exc
    if not math.isfinite(val) or val < 0:
        raise BadRequestError(f"參數 {name} 必須為大於等於 0 的有限數值：{raw!r}")
    return val


def _parse_int(
    params: dict[str, list[str]],
    name: str,
    default: int,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    raw = _first_param(params, name, "").strip()
    if raw == "":
        return default
    try:
        val = int(raw)
    except ValueError as exc:
        raise BadRequestError(f"參數 {name} 必須為整數：{raw!r}") from exc
    if minimum is not None and val < minimum:
        raise BadRequestError(f"參數 {name} 不可小於 {minimum}：{val}")
    if maximum is not None and val > maximum:
        raise BadRequestError(f"參數 {name} 不可大於 {maximum}：{val}")
    return val


def _parse_optional_int(
    params: dict[str, list[str]],
    name: str,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int | None:
    raw = _first_param(params, name, "").strip()
    if raw == "":
        return None
    try:
        val = int(raw)
    except ValueError as exc:
        raise BadRequestError(f"參數 {name} 必須為整數：{raw!r}") from exc
    if minimum is not None and val < minimum:
        raise BadRequestError(f"參數 {name} 不可小於 {minimum}：{val}")
    if maximum is not None and val > maximum:
        raise BadRequestError(f"參數 {name} 不可大於 {maximum}：{val}")
    return val


def _parse_currencies(params: dict[str, list[str]]) -> list[str] | None:
    raw_values = params.get("currencies")
    if not raw_values:
        return None
    seen: set[str] = set()
    result: list[str] = []
    for chunk in raw_values:
        for item in chunk.split(","):
            code = item.strip().upper()
            if code and code not in seen:
                seen.add(code)
                result.append(code)
    return result or None


def _parse_tags(params: dict[str, list[str]]) -> list[int] | None:
    raw_values = params.get("tags")
    if not raw_values:
        return None
    seen: set[int] = set()
    result: list[int] = []
    for chunk in raw_values:
        for item in chunk.split(","):
            token = item.strip()
            if not token:
                continue
            try:
                tag_id = int(token)
            except ValueError as exc:
                raise BadRequestError(f"參數 tags 包含無效整數：{token!r}") from exc
            if tag_id <= 0:
                raise BadRequestError(f"參數 tags 的 tag_id 必須為正整數：{tag_id}")
            if tag_id not in seen:
                seen.add(tag_id)
                result.append(tag_id)
    return result or None


def _parse_game_ids(params: dict[str, list[str]]) -> list[str] | None:
    watch_later_empty = _parse_bool(params, "watch_later_empty")
    has_ids_param = "ids" in params
    if not has_ids_param and not watch_later_empty:
        return None

    seen: set[str] = set()
    result: list[str] = []
    for chunk in params.get("ids") or []:
        for item in chunk.split(","):
            gid = item.strip()
            if gid and gid not in seen:
                seen.add(gid)
                result.append(gid)
                if len(result) > MAX_GAME_IDS:
                    raise BadRequestError(
                        f"參數 ids 數量不可超過 {MAX_GAME_IDS} 筆，請縮減稍後觀看清單後再試"
                    )
    if watch_later_empty:
        return []
    return result


def parse_common_filters(params: dict[str, list[str]]) -> dict[str, Any]:
    """解析 /api/games、/api/export.csv 與 /api/lucky 共用的篩選參數。"""
    mode = _first_param(params, "mode", "multi").strip().lower() or "multi"
    if mode not in ALLOWED_MODES:
        raise BadRequestError(f"參數 mode 必須為 multi 或 single：{mode!r}")

    currency = _first_param(params, "currency", "UAH").strip().upper() or "UAH"
    currencies = _parse_currencies(params)
    q = _first_param(params, "q", "").strip()
    if not q:
        link_q = _first_param(params, "link", "").strip()
        if link_q:
            q = link_q
        else:
            app_val = _parse_optional_int(params, "app", minimum=1, maximum=99_999_999)
            if app_val is not None:
                q = f"steam:{app_val}"

    min_ratio = _parse_optional_float(params, "min_ratio")
    max_ratio = _parse_optional_float(params, "max_ratio")
    if min_ratio is not None and max_ratio is not None and min_ratio > max_ratio:
        min_ratio, max_ratio = max_ratio, min_ratio

    min_usd = _parse_optional_float(params, "min_usd")
    max_usd = _parse_optional_float(params, "max_usd")
    if min_usd is not None and max_usd is not None and min_usd > max_usd:
        min_usd, max_usd = max_usd, min_usd

    on_sale = _parse_bool(params, "on_sale")
    steam_only = _parse_bool(params, "steam_only")
    tw_only = _parse_bool(params, "tw_only")
    home_only = _parse_bool(params, "home_only")

    raw_home_currency = _first_param(params, "home_currency", "").strip()
    raw_home_country = _first_param(params, "home_country", "").strip()
    try:
        home_currency, home_country, _ = normalize_home_region(
            home_currency=raw_home_currency or "TWD",
            home_country=raw_home_country or None,
        )
    except ValueError as exc:
        raise BadRequestError(f"參數 home_currency / home_country 無效：{exc}") from exc

    exclude_locked_sku = _parse_bool(params, "exclude_locked_sku")
    exclude_three_currency = _parse_bool(params, "exclude_three_currency")

    min_positive_pct = _parse_optional_int(
        params, "min_positive_pct", minimum=0, maximum=100
    )
    max_positive_pct = _parse_optional_int(
        params, "max_positive_pct", minimum=0, maximum=100
    )
    if (
        min_positive_pct is not None
        and max_positive_pct is not None
        and min_positive_pct > max_positive_pct
    ):
        min_positive_pct, max_positive_pct = max_positive_pct, min_positive_pct

    min_reviews = _parse_optional_int(params, "min_reviews", minimum=0)
    max_reviews = _parse_optional_int(params, "max_reviews", minimum=0)
    if (
        min_reviews is not None
        and max_reviews is not None
        and min_reviews > max_reviews
    ):
        min_reviews, max_reviews = max_reviews, min_reviews

    content_type = _first_param(params, "content_type", "all").strip().lower() or "all"
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise BadRequestError(
            f"參數 content_type 必須為 all、game 或 dlc：{content_type!r}"
        )

    nsfw_mode = _first_param(params, "nsfw_mode", "all").strip().lower() or "all"
    if nsfw_mode not in ALLOWED_NSFW_MODES:
        raise BadRequestError(
            f"參數 nsfw_mode 必須為 all、sfw 或 nsfw：{nsfw_mode!r}"
        )

    price_trend = _first_param(params, "price_trend", "all").strip().lower() or "all"
    if price_trend not in ALLOWED_PRICE_TRENDS:
        raise BadRequestError(
            f"參數 price_trend 必須為 all、any_drop、new_low、dropped 或 at_low：{price_trend!r}"
        )

    high_rated = _parse_bool(params, "high_rated")
    tags = _parse_tags(params)
    game_ids = _parse_game_ids(params)

    return {
        "mode": mode,
        "currency": currency,
        "currencies": currencies,
        "q": q,
        "min_ratio": min_ratio,
        "max_ratio": max_ratio,
        "min_usd": min_usd,
        "max_usd": max_usd,
        "on_sale": on_sale,
        "steam_only": steam_only,
        "tw_only": tw_only,
        "home_currency": home_currency,
        "home_country": home_country,
        "home_only": home_only,
        "exclude_locked_sku": exclude_locked_sku,
        "exclude_three_currency": exclude_three_currency,
        "min_positive_pct": min_positive_pct,
        "max_positive_pct": max_positive_pct,
        "min_reviews": min_reviews,
        "max_reviews": max_reviews,
        "content_type": content_type,
        "nsfw_mode": nsfw_mode,
        "price_trend": price_trend,
        "high_rated": high_rated,
        "tags": tags,
        "game_ids": game_ids,
    }


def parse_game_filters(params: dict[str, list[str]]) -> dict[str, Any]:
    """解析 /api/games 與 /api/export.csv 共用的查詢與排序參數。"""
    filters = parse_common_filters(params)

    sort = _first_param(params, "sort", "ratio").strip().lower() or "ratio"
    if sort not in ALLOWED_SORTS:
        raise BadRequestError(
            f"參數 sort 不在允許清單中：{sort!r}（允許：{', '.join(sorted(ALLOWED_SORTS))}）"
        )

    order = _first_param(params, "order", "asc").strip().lower() or "asc"
    if order not in ALLOWED_ORDERS:
        raise BadRequestError(f"參數 order 必須為 asc 或 desc：{order!r}")

    filters["sort"] = sort
    filters["order"] = order
    return filters


def _format_csv_cell(key: str, value: Any) -> Any:
    if value is None:
        return ""
    if key in {"on_sale", "tw_available"}:
        return "是" if bool(value) else "否"
    if key == "is_dlc":
        if isinstance(value, str):
            low = value.strip().lower()
            return "DLC" if low not in {"", "0", "false", "none"} else "本體"
        return "DLC" if bool(value) else "本體"
    if key == "is_nsfw":
        if isinstance(value, str):
            low = value.strip().lower()
            return "NSFW" if low not in {"", "0", "false", "none", "sfw"} else "SFW"
        return "NSFW" if bool(value) else "SFW"
    if key == "hist_status":
        code = str(value or "").strip().lower()
        return HIST_STATUS_CSV_LABELS.get(code, code)
    if key == "tags":
        if isinstance(value, str):
            return value
        if isinstance(value, (list, tuple)):
            names: list[str] = []
            for item in value:
                if isinstance(item, dict):
                    name = str(item.get("name") or "").strip()
                    if name:
                        names.append(name)
                elif item is not None:
                    text = str(item).strip()
                    if text:
                        names.append(text)
            return "/".join(names)
    if isinstance(value, (list, tuple)):
        return "/".join(str(v) for v in value)
    return value


def build_csv_bytes(rows: Iterator[dict[str, Any]]) -> bytes:
    """將匯出列序列化為帶 UTF-8 BOM 的 CSV 位元組。"""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([header for _, header in CSV_COLUMNS])
    for row in rows:
        writer.writerow([_format_csv_cell(key, row.get(key)) for key, _ in CSV_COLUMNS])
    return buf.getvalue().encode("utf-8")


def resolve_static_file(raw_path: str, static_dir: Path = STATIC_DIR) -> tuple[Path | None, int]:
    """將請求路徑安全對應至 static/ 目錄內檔案，防止路徑穿越攻擊。

    回傳 (檔案路徑或 None, HTTP 狀態碼；200 表示安全且檔案存在)。
    """
    if "\x00" in raw_path or "\\" in raw_path:
        return None, HTTPStatus.FORBIDDEN

    decoded_once = unquote(raw_path)
    decoded_twice = unquote(decoded_once)
    for candidate in (raw_path, decoded_once, decoded_twice):
        if "\x00" in candidate or "\\" in candidate:
            return None, HTTPStatus.FORBIDDEN
        segments = candidate.split("/")
        if any(seg in {"..", "."} for seg in segments if seg != ""):
            return None, HTTPStatus.FORBIDDEN

    if decoded_once == "/":
        rel_path = "index.html"
    elif decoded_once.startswith("/static/"):
        rel_path = decoded_once[len("/static/") :]
    else:
        rel_path = decoded_once.lstrip("/")

    if not rel_path or rel_path.endswith("/"):
        return None, HTTPStatus.NOT_FOUND

    static_root = static_dir.resolve()
    try:
        target = (static_root / rel_path).resolve()
    except OSError:
        return None, HTTPStatus.BAD_REQUEST

    if not target.is_relative_to(static_root):
        return None, HTTPStatus.FORBIDDEN

    if not target.is_file():
        return None, HTTPStatus.NOT_FOUND

    return target, HTTPStatus.OK


def guess_content_type(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    if ext in STATIC_MIME_TYPES:
        return STATIC_MIME_TYPES[ext]
    guessed, _ = mimetypes.guess_type(str(file_path))
    return guessed or "application/octet-stream"


def accepts_gzip(header_value: str | None) -> bool:
    """檢查 HTTP Accept-Encoding 標頭是否允許 gzip（排除 q=0）。"""
    if not header_value:
        return False
    for part in header_value.split(","):
        token = part.strip().lower()
        if not token:
            continue
        encoding, *params = [seg.strip() for seg in token.split(";")]
        if encoding not in {"gzip", "x-gzip"}:
            continue
        q_val = 1.0
        for param in params:
            if param.startswith("q="):
                try:
                    q_val = float(param[2:].strip())
                except ValueError:
                    q_val = 0.0
        if q_val > 0.0:
            return True
    return False


_FileFingerprint = tuple[int, int, int]
_DbFingerprint = tuple[_FileFingerprint | None, _FileFingerprint | None]


class PriceCompareHTTPServer(ThreadingHTTPServer):
    """攜帶資料庫與靜態目錄設定的多執行緒 HTTP 伺服器。"""

    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 64

    def __init__(
        self,
        server_address: tuple[str, int],
        db_path: Path = DEFAULT_DB_PATH,
        static_dir: Path = STATIC_DIR,
    ) -> None:
        self.db_path = Path(db_path).resolve()
        self.static_dir = Path(static_dir).resolve()
        self._meta_lock = threading.Lock()
        self._meta_cache_key: _DbFingerprint | None = None
        self._meta_cache_value: dict[str, Any] | None = None
        self._meta_cache_json: bytes | None = None
        self._static_lock = threading.Lock()
        # key: resolved Path -> (fingerprint, raw_bytes, gzip_bytes | None)
        self._static_cache: dict[Path, tuple[_FileFingerprint, bytes, bytes | None]] = {}
        super().__init__(server_address, PriceCompareHandler)

    def server_bind(self) -> None:
        """略過 HTTPServer.server_bind 預設的 socket.getfqdn()，避免 Windows 綁定時反向 DNS 卡頓。"""
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host or "127.0.0.1"
        self.server_port = port

    @staticmethod
    def _file_fingerprint(path: Path) -> _FileFingerprint | None:
        try:
            st = path.stat()
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size, st.st_ino)

    def _db_fingerprint(self) -> _DbFingerprint:
        wal_path = self.db_path.with_name(f"{self.db_path.name}-wal")
        return (
            self._file_fingerprint(self.db_path),
            self._file_fingerprint(wal_path),
        )

    def _refresh_meta_locked(self) -> tuple[dict[str, Any], bytes]:
        fp = self._db_fingerprint()
        if (
            self._meta_cache_key == fp
            and self._meta_cache_value is not None
            and self._meta_cache_json is not None
        ):
            return self._meta_cache_value, self._meta_cache_json

        with open_db(self.db_path) as conn:
            data = get_meta(conn)
        payload_bytes = json.dumps(data, ensure_ascii=False).encode("utf-8")

        fp_after = self._db_fingerprint()
        if fp_after != fp:
            # 讀取過程若觸發 WAL 初始化或碰巧外部更新 DB，再重讀一次以對齊指紋
            with open_db(self.db_path) as conn:
                data = get_meta(conn)
            payload_bytes = json.dumps(data, ensure_ascii=False).encode("utf-8")
            fp = self._db_fingerprint()

        self._meta_cache_key = fp
        self._meta_cache_value = data
        self._meta_cache_json = payload_bytes
        return data, payload_bytes

    def get_cached_meta(self) -> dict[str, Any]:
        """以 (db_path, -wal) 檔案指紋作 key 執行緒安全快取 db.get_meta(conn) 結果。"""
        with self._meta_lock:
            data, _ = self._refresh_meta_locked()
            return data

    def get_cached_meta_json(self) -> bytes:
        """回傳與 get_cached_meta() 同步快取的 UTF-8 JSON 位元組。"""
        with self._meta_lock:
            _, payload_bytes = self._refresh_meta_locked()
            return payload_bytes

    def get_static_asset(self, target: Path, *, want_gzip: bool) -> tuple[bytes, bool]:
        """讀取靜態檔並依檔案指紋快取；可壓縮且超過 1KB 且用戶端支援 gzip 時回傳壓縮結果。"""
        fp = self._file_fingerprint(target)
        if fp is None:
            raise FileNotFoundError(target)
        compressible = (
            target.suffix.lower() in COMPRESSIBLE_STATIC_EXTS and fp[1] > GZIP_MIN_BYTES
        )

        with self._static_lock:
            cached = self._static_cache.get(target)
            if cached is not None and cached[0] == fp:
                _, raw_bytes, gz_bytes = cached
                if want_gzip and compressible:
                    if gz_bytes is None:
                        gz_bytes = gzip.compress(raw_bytes, compresslevel=5)
                        self._static_cache[target] = (fp, raw_bytes, gz_bytes)
                    return gz_bytes, True
                return raw_bytes, False

        raw_bytes = target.read_bytes()
        fp_after = self._file_fingerprint(target)
        compressible = (
            target.suffix.lower() in COMPRESSIBLE_STATIC_EXTS and len(raw_bytes) > GZIP_MIN_BYTES
        )
        gz_bytes = (
            gzip.compress(raw_bytes, compresslevel=5) if (want_gzip and compressible) else None
        )

        if fp_after == fp:
            with self._static_lock:
                if len(self._static_cache) >= 64 and target not in self._static_cache:
                    self._static_cache.clear()
                self._static_cache[target] = (fp, raw_bytes, gz_bytes)

        if gz_bytes is not None:
            return gz_bytes, True
        return raw_bytes, False


class PriceCompareHandler(BaseHTTPRequestHandler):
    """處理 REST API 與靜態資源請求。"""

    server: PriceCompareHTTPServer
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def address_string(self) -> str:
        """直接回傳來源 IP，避免 Windows 下執行反向 DNS (socket.getfqdn) 造成請求卡頓。"""
        return str(self.client_address[0])

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        sys.stderr.write(f"[HTTP] {self.address_string()} - {format % args}\n")

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch(send_body=False)

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch(send_body=True)

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        extra_headers: dict[str, str] | None = None,
        send_body: bool = True,
    ) -> None:
        self.close_connection = True
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for k, v in extra_headers.items():
                    if k.lower() == "connection":
                        continue
                    self.send_header(k, v)
            self.end_headers()
            if send_body and body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def _send_json(self, status: int, payload: Any, *, send_body: bool = True) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(
            status,
            body,
            "application/json; charset=utf-8",
            extra_headers={"Cache-Control": "no-store"},
            send_body=send_body,
        )

    def _dispatch(self, *, send_body: bool) -> None:
        self.close_connection = True
        parsed = urlsplit(self.path)
        raw_path = parsed.path

        try:
            if raw_path == "/api/meta":
                self._handle_meta(send_body=send_body)
            elif raw_path == "/api/games":
                self._handle_games(parsed.query, send_body=send_body)
            elif raw_path.startswith("/api/games/"):
                self._handle_game_detail(raw_path, send_body=send_body)
            elif raw_path == "/api/lucky":
                self._handle_lucky(parsed.query, send_body=send_body)
            elif raw_path == "/api/export.csv":
                self._handle_export_csv(parsed.query, send_body=send_body)
            elif raw_path.startswith("/api/"):
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "not_found", "message": f"未知的 API 端點：{raw_path}"},
                    send_body=send_body,
                )
            else:
                self._handle_static(raw_path, send_body=send_body)
        except BadRequestError as exc:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "bad_request", "message": str(exc)},
                send_body=send_body,
            )
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc(file=sys.stderr)
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {
                    "error": "internal_server_error",
                    "message": f"伺服器內部錯誤：{type(exc).__name__}",
                },
                send_body=send_body,
            )

    def _handle_meta(self, *, send_body: bool) -> None:
        body = self.server.get_cached_meta_json()
        self._send_bytes(
            HTTPStatus.OK,
            body,
            "application/json; charset=utf-8",
            extra_headers={"Cache-Control": "no-store"},
            send_body=send_body,
        )

    def _handle_games(self, query_string: str, *, send_body: bool) -> None:
        params = parse_qs(query_string, keep_blank_values=True)
        filters = parse_game_filters(params)
        page = _parse_int(params, "page", 1, minimum=1)
        page_size = _parse_int(params, "page_size", 50, minimum=1, maximum=MAX_GAME_IDS)

        with open_db(self.server.db_path) as conn:
            data = query_games(conn, **filters, page=page, page_size=page_size)
        self._send_json(HTTPStatus.OK, data, send_body=send_body)

    def _handle_game_detail(self, raw_path: str, *, send_body: bool) -> None:
        raw_id = raw_path[len("/api/games/") :]
        if not raw_id:
            raise BadRequestError("缺少遊戲 ID")
        if "/" in raw_id:
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": "not_found", "message": f"無效的遊戲路徑：{raw_path}"},
                send_body=send_body,
            )
            return

        game_id = unquote(raw_id).strip()
        if not game_id:
            raise BadRequestError("遊戲 ID 不可為空白")

        with open_db(self.server.db_path) as conn:
            detail = get_game_detail(conn, game_id)

        if detail is None:
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": "not_found", "message": f"找不到遊戲：{game_id}"},
                send_body=send_body,
            )
            return

        self._send_json(HTTPStatus.OK, detail, send_body=send_body)

    def _handle_lucky(self, query_string: str, *, send_body: bool) -> None:
        params = parse_qs(query_string, keep_blank_values=True)
        filters = parse_common_filters(params)

        with open_db(self.server.db_path) as conn:
            result = pick_lucky_game(conn, **filters)

        if not result:
            payload: dict[str, Any] = {"pool_size": 0, "picked": None, "reel": []}
        else:
            payload = {
                "pool_size": int(result.get("pool_size", 0)),
                "picked": result.get("picked"),
                "reel": result.get("reel") or [],
            }
        self._send_json(HTTPStatus.OK, payload, send_body=send_body)

    def _handle_export_csv(self, query_string: str, *, send_body: bool) -> None:
        params = parse_qs(query_string, keep_blank_values=True)
        filters = parse_game_filters(params)

        with open_db(self.server.db_path) as conn:
            csv_bytes = build_csv_bytes(iter_export_rows(conn, **filters))

        self.close_connection = True
        self._send_bytes(
            HTTPStatus.OK,
            csv_bytes,
            "text/csv; charset=utf-8",
            extra_headers={
                "Cache-Control": "no-store",
                "Connection": "close",
                "Content-Disposition": 'attachment; filename="indiegala_prices.csv"',
            },
            send_body=send_body,
        )

    def _handle_static(self, raw_path: str, *, send_body: bool) -> None:
        target, status = resolve_static_file(raw_path, self.server.static_dir)
        if status != HTTPStatus.OK or target is None:
            if raw_path == "/favicon.ico" and status == HTTPStatus.NOT_FOUND:
                self._send_bytes(HTTPStatus.NO_CONTENT, b"", "image/x-icon", send_body=False)
                return
            msg = "禁止存取該路徑" if status == HTTPStatus.FORBIDDEN else "找不到請求的檔案"
            self._send_json(
                status,
                {"error": "forbidden" if status == HTTPStatus.FORBIDDEN else "not_found", "message": msg},
                send_body=send_body,
            )
            return

        want_gzip = accepts_gzip(self.headers.get("Accept-Encoding"))
        content, is_gzip = self.server.get_static_asset(target, want_gzip=want_gzip)
        content_type = guess_content_type(target)
        extra_headers: dict[str, str] = {"Cache-Control": "no-cache"}
        if target.suffix.lower() in COMPRESSIBLE_STATIC_EXTS:
            extra_headers["Vary"] = "Accept-Encoding"
        if is_gzip:
            extra_headers["Content-Encoding"] = "gzip"
            extra_headers["Vary"] = "Accept-Encoding"
        self._send_bytes(
            HTTPStatus.OK,
            content,
            content_type,
            extra_headers=extra_headers,
            send_body=send_body,
        )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="啟動 IndieGala 全球跨區比價本機 Web 伺服器",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="監聽位址（預設：127.0.0.1）",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="監聽連接埠，設為 0 由系統自動分配（預設：8765）",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"SQLite 資料庫路徑（預設：{DEFAULT_DB_PATH}）",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="啟動後不自動開啟預設瀏覽器",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    db_path = Path(args.db).resolve()
    if not db_path.is_file():
        print(
            f"[錯誤] 找不到資料庫檔案：{db_path}\n"
            "請先執行以下命令抓取 IndieGala 全站商品與即時匯率以建立本機資料庫：\n"
            "    python fetch_data.py\n"
            "建庫完成後，再重新執行 python server.py（或雙擊 start.bat）。",
            file=sys.stderr,
        )
        return 1

    if not STATIC_DIR.is_dir():
        print(
            f"[警告] 找不到靜態檔案目錄：{STATIC_DIR}（仍將提供 /api/* 端點服務）",
            file=sys.stderr,
        )

    try:
        httpd = PriceCompareHTTPServer((args.host, args.port), db_path=db_path)
    except OSError as exc:
        print(
            f"[錯誤] 無法綁定 {args.host}:{args.port}：{exc}\n"
            "請確認連接埠未被佔用，或改用 --port 指定其他埠號（例如 python server.py --port 8766）。",
            file=sys.stderr,
        )
        return 1

    bound_host, bound_port = httpd.server_address[:2]
    display_host = "127.0.0.1" if bound_host in {"0.0.0.0", ""} else bound_host
    url = f"http://{display_host}:{bound_port}/"

    print(f"IndieGala 跨區比價伺服器已啟動：{url}", flush=True)
    print(f"使用資料庫：{db_path}", flush=True)
    print("按 Ctrl+C 停止伺服器。", flush=True)

    timer: threading.Timer | None = None
    if not args.no_open:
        timer = threading.Timer(0.4, webbrowser.open, args=(url,))
        timer.daemon = True
        timer.start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n正在關閉伺服器...", flush=True)
    finally:
        if timer is not None:
            timer.cancel()
        httpd.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
