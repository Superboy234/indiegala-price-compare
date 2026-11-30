"""SQLite 資料庫存取與查詢層（僅使用 Python 3.12 標準庫）。"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from currency_map import DEFAULT_SELECTED_CURRENCIES

DEFAULT_DB_PATH: Path = Path(__file__).resolve().parent / "data" / "indiegala.db"

EXPORT_MAX_ROWS: int = 20000

_ALLOWED_MODES: frozenset[str] = frozenset({"multi", "single"})
_ALLOWED_ORDERS: frozenset[str] = frozenset({"asc", "desc"})
_ALLOWED_SORTS: frozenset[str] = frozenset(
    {
        "ratio",
        "target_usd",
        "save_usd",
        "usd_final",
        "usd_discount_pct",
        "twd_final",
        "title",
    }
)

_FTS_TOKEN_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)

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
    is_dlc TEXT NOT NULL DEFAULT '',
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
    best_major_save_usd REAL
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

CREATE INDEX IF NOT EXISTS idx_games_best_ratio
    ON games(best_major_ratio, best_major_usd);
CREATE INDEX IF NOT EXISTS idx_games_usd_final
    ON games(usd_final);
CREATE INDEX IF NOT EXISTS idx_games_on_sale
    ON games(on_sale, best_major_ratio);
CREATE INDEX IF NOT EXISTS idx_games_flags
    ON games(on_sale, tw_available, currency_count, region_lock_hint);
CREATE INDEX IF NOT EXISTS idx_prices_cur_stock_ratio
    ON prices(currency, stock_available, ratio_to_usd, final_usd);
CREATE INDEX IF NOT EXISTS idx_prices_cur_stock_usd
    ON prices(currency, stock_available, final_usd);
CREATE INDEX IF NOT EXISTS idx_prices_game_stock_usd
    ON prices(game_id, stock_available, final_usd);

CREATE VIRTUAL TABLE IF NOT EXISTS games_fts USING fts5(
    id UNINDEXED,
    title,
    publisher,
    sku,
    tokenize='unicode61 remove_diacritics 2'
);
"""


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


def init_schema(conn: sqlite3.Connection) -> None:
    """初始化所有資料表、索引與 FTS5 虛擬表。"""
    conn.executescript(SCHEMA_SQL)
    conn.commit()


def _parse_json_list(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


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


def get_meta(conn: sqlite3.Connection) -> dict[str, Any]:
    """讀取資料庫中繼資料與完整幣別清單。"""
    meta_rows = conn.execute("SELECT key, value FROM meta").fetchall()
    raw_meta = {row["key"]: row["value"] for row in meta_rows}

    twd_rate = _to_float_or_none(raw_meta.get("twd_rate"))
    if twd_rate is None:
        twd_row = conn.execute(
            "SELECT usd_rate FROM currencies WHERE currency = 'TWD'"
        ).fetchone()
        if twd_row is not None:
            twd_rate = twd_row["usd_rate"]

    meta_dict: dict[str, Any] = {
        "fetched_at": raw_meta.get("fetched_at"),
        "rss_build_date": raw_meta.get("rss_build_date"),
        "fx_updated_at": raw_meta.get("fx_updated_at"),
        "total_games": _to_int(raw_meta.get("total_games"), 0),
        "multi_currency_games": _to_int(raw_meta.get("multi_currency_games"), 0),
        "on_sale_games": _to_int(raw_meta.get("on_sale_games"), 0),
        "total_prices": _to_int(raw_meta.get("total_prices"), 0),
        "twd_rate": twd_rate,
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

    return {
        "meta": meta_dict,
        "currencies": currencies,
    }


def _normalize_currencies_param(
    currencies: Iterable[str] | str | None,
) -> list[str]:
    if currencies is None:
        return []
    if isinstance(currencies, str):
        raw_items = currencies.split(",")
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


def _build_fts_match(q: str) -> str | None:
    tokens = _FTS_TOKEN_RE.findall(q)
    if not tokens:
        return None
    return " ".join(f'"{tok}"*' for tok in tokens)


def _row_to_list_item(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "publisher": row["publisher"],
        "link": row["link"],
        "image_url": row["image_url"],
        "drm": row["drm"],
        "platforms": _parse_json_list(row["platforms"]),
        "on_sale": bool(row["on_sale"]),
        "discount_end": row["discount_end"],
        "usd_base": row["usd_base"],
        "usd_final": row["usd_final"],
        "usd_discount_pct": row["usd_discount_pct"],
        "twd_final": row["twd_final"],
        "twd_usd": row["twd_usd"],
        "tw_available": bool(row["tw_available"]),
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
    }


def _build_games_query(
    *,
    mode: str = "multi",
    currency: str = "UAH",
    currencies: Iterable[str] | str | None = None,
    q: str = "",
    max_ratio: float | None = None,
    min_usd: float | None = None,
    max_usd: float | None = None,
    on_sale: bool = False,
    steam_only: bool = False,
    tw_only: bool = False,
    exclude_locked_sku: bool = False,
    exclude_three_currency: bool = False,
    sort: str = "ratio",
    order: str = "asc",
) -> tuple[str, str, str, list[Any], str]:
    """組合 (base_sql, window_sql, count_sql, params, order_by_sql)。"""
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

    norm_currency = (currency or "UAH").strip().upper()
    norm_currencies = _normalize_currencies_param(currencies)

    cte_sql = ""
    params: list[Any] = []
    where_clauses: list[str] = []

    if norm_mode == "single":
        from_sql = """
            FROM games g
            JOIN prices p ON p.game_id = g.id
            JOIN currencies c ON c.currency = p.currency
        """
        where_clauses.append("p.currency = ?")
        params.append(norm_currency)
        where_clauses.append("p.stock_available = 1")
        where_clauses.append("p.final_usd IS NOT NULL")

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
        from_sql = "FROM games g"
        where_clauses.append("g.best_major_usd IS NOT NULL")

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
        # 利用 SQLite GROUP BY + MIN(final_usd) bare-column 保證，直接命中 idx_prices_game_stock_usd
        placeholders = ",".join("?" for _ in norm_currencies)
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
                WHERE p.currency IN ({placeholders})
                  AND p.stock_available = 1
                  AND p.final_usd IS NOT NULL
                GROUP BY p.game_id
            )
        """
        params.extend(norm_currencies)
        from_sql = """
            FROM best_prices rp
            JOIN games g ON g.id = rp.game_id
            JOIN currencies c ON c.currency = rp.currency
        """

        col_target_currency = "rp.currency"
        col_target_symbol = "c.symbol"
        col_target_decimals = "c.decimals"
        col_target_base = "rp.base_price"
        col_target_local = "rp.final_price"
        col_target_usd = "rp.final_usd"
        col_ratio = "rp.ratio_to_usd"
        col_save_usd = "rp.save_usd"

    # 篩選條件
    q_clean = (q or "").strip()
    if q_clean:
        fts_query = _build_fts_match(q_clean)
        like_pat = f"%{q_clean}%"
        if fts_query:
            where_clauses.append(
                "(g.id = ? OR g.id LIKE ? OR g.id IN "
                "(SELECT id FROM games_fts WHERE games_fts MATCH ?))"
            )
            params.extend([q_clean, like_pat, fts_query])
        else:
            where_clauses.append(
                "(g.id LIKE ? OR g.title LIKE ? OR g.publisher LIKE ?)"
            )
            params.extend([like_pat, like_pat, like_pat])

    if max_ratio is not None:
        where_clauses.append(f"{col_ratio} IS NOT NULL AND {col_ratio} <= ?")
        params.append(float(max_ratio))

    if min_usd is not None:
        where_clauses.append("g.usd_final IS NOT NULL AND g.usd_final >= ?")
        params.append(float(min_usd))

    if max_usd is not None:
        where_clauses.append("g.usd_final IS NOT NULL AND g.usd_final <= ?")
        params.append(float(max_usd))

    if on_sale:
        where_clauses.append("g.on_sale = 1")

    if steam_only:
        where_clauses.append("LOWER(g.drm) LIKE '%steam%'")

    if tw_only:
        where_clauses.append("g.tw_available = 1")

    if exclude_locked_sku:
        where_clauses.append("g.region_lock_hint NOT LIKE '%_SKU'")

    if exclude_three_currency:
        where_clauses.append("g.currency_count > 3")

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""

    select_cols = f"""
        g.id,
        g.title,
        g.publisher,
        g.link,
        g.image_url,
        g.drm,
        g.platforms,
        g.on_sale,
        g.discount_end,
        g.usd_base,
        g.usd_final,
        g.usd_discount_pct,
        g.twd_final,
        g.twd_usd,
        g.tw_available,
        g.currency_count,
        g.region_lock_hint,
        {col_target_currency} AS target_currency,
        {col_target_symbol} AS target_symbol,
        {col_target_decimals} AS target_decimals,
        {col_target_base} AS target_base,
        {col_target_local} AS target_local,
        {col_target_usd} AS target_usd,
        {col_ratio} AS ratio,
        {col_save_usd} AS save_usd
    """

    sort_map = {
        "ratio": f"{col_ratio} {order_dir} NULLS LAST, {col_target_usd} ASC NULLS LAST, g.id ASC",
        "target_usd": f"{col_target_usd} {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "save_usd": f"{col_save_usd} {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "usd_final": f"g.usd_final {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "usd_discount_pct": f"g.usd_discount_pct {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "twd_final": f"g.twd_final {order_dir} NULLS LAST, {col_ratio} ASC NULLS LAST, g.id ASC",
        "title": f"g.title COLLATE NOCASE {order_dir}, g.id ASC",
    }
    order_by_sql = f"ORDER BY {sort_map[norm_sort]}"

    base_sql = f"{cte_sql}\nSELECT {select_cols}\n{from_sql}\n{where_sql}"
    window_sql = f"{cte_sql}\nSELECT COUNT(*) OVER() AS _total, {select_cols}\n{from_sql}\n{where_sql}"
    count_sql = f"{cte_sql}\nSELECT COUNT(*) AS cnt\n{from_sql}\n{where_sql}"
    return base_sql, window_sql, count_sql, params, order_by_sql


def query_games(
    conn: sqlite3.Connection,
    *,
    mode: str = "multi",
    currency: str = "UAH",
    currencies: Iterable[str] | str | None = None,
    q: str = "",
    max_ratio: float | None = None,
    min_usd: float | None = None,
    max_usd: float | None = None,
    on_sale: bool = False,
    steam_only: bool = False,
    tw_only: bool = False,
    exclude_locked_sku: bool = False,
    exclude_three_currency: bool = False,
    sort: str = "ratio",
    order: str = "asc",
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """分頁查詢跨區比價遊戲清單。"""
    norm_page = max(1, int(page))
    norm_page_size = max(1, min(200, int(page_size)))
    offset = (norm_page - 1) * norm_page_size

    _, window_sql, count_sql, params, order_by_sql = _build_games_query(
        mode=mode,
        currency=currency,
        currencies=currencies,
        q=q,
        max_ratio=max_ratio,
        min_usd=min_usd,
        max_usd=max_usd,
        on_sale=on_sale,
        steam_only=steam_only,
        tw_only=tw_only,
        exclude_locked_sku=exclude_locked_sku,
        exclude_three_currency=exclude_three_currency,
        sort=sort,
        order=order,
    )

    data_sql = f"{window_sql}\n{order_by_sql}\nLIMIT ? OFFSET ?"
    rows = conn.execute(data_sql, [*params, norm_page_size, offset]).fetchall()
    if rows:
        total = int(rows[0]["_total"])
    elif norm_page == 1:
        total = 0
    else:
        total_row = conn.execute(count_sql, params).fetchone()
        total = int(total_row["cnt"]) if total_row is not None else 0

    total_pages = math.ceil(total / norm_page_size) if total > 0 else 0
    items = [_row_to_list_item(row) for row in rows]

    return {
        "total": total,
        "page": norm_page,
        "page_size": norm_page_size,
        "total_pages": total_pages,
        "items": items,
    }


def get_game_detail(conn: sqlite3.Connection, game_id: str) -> dict[str, Any] | None:
    """取得單一遊戲完整資料與全部幣別價格矩陣（依庫存與折合 USD 排序）。"""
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

    return {
        "id": row["id"],
        "sku": row["sku"],
        "title": row["title"],
        "publisher": row["publisher"],
        "link": row["link"],
        "image_url": row["image_url"],
        "image_small_url": row["image_small_url"],
        "drm": row["drm"],
        "platforms": _parse_json_list(row["platforms"]),
        "is_dlc": row["is_dlc"],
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

    base_sql, _, _, params, order_by_sql = _build_games_query(
        mode=filters.get("mode", "multi"),
        currency=filters.get("currency", "UAH"),
        currencies=filters.get("currencies"),
        q=filters.get("q", ""),
        max_ratio=filters.get("max_ratio"),
        min_usd=filters.get("min_usd"),
        max_usd=filters.get("max_usd"),
        on_sale=bool(filters.get("on_sale", False)),
        steam_only=bool(filters.get("steam_only", False)),
        tw_only=bool(filters.get("tw_only", False)),
        exclude_locked_sku=bool(filters.get("exclude_locked_sku", False)),
        exclude_three_currency=bool(filters.get("exclude_three_currency", False)),
        sort=filters.get("sort", "ratio"),
        order=filters.get("order", "asc"),
    )

    sql = f"{base_sql}\n{order_by_sql}\nLIMIT ?"
    cursor = conn.execute(sql, [*params, limit])
    try:
        while True:
            batch = cursor.fetchmany(500)
            if not batch:
                break
            for row in batch:
                yield _row_to_list_item(row)
    finally:
        cursor.close()
