#!/usr/bin/env python3
"""IndieGala 全站區域比價系統：單元測試、整合測試與端到端驗收測試。

僅使用 Python 3.12 標準庫 unittest，涵蓋：
1. currency_map 規則驗證（109 幣別、RUB default_selected=False、異常匯率、區域可用判斷）
2. 模擬 RSS XML 解析與建庫單元測試（過期折扣、國碼正規化與禁售、RUB 預設排除、ZMK 缺匯率、HTML entity）
3. 真實 data/indiegala.db 整合驗證（總筆數、109 幣別、FTS5 延遲、Port Royale 4、烏克蘭檢核組）
4. server.py 端到端 HTTP API / CSV BOM / 靜態資源 / 路徑穿越防護驗證
5. 前端 static/* 現代網頁規範合規與 XSS 防護檢查
"""

from __future__ import annotations

import csv
import http.client
import io
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.parse import urlencode
from urllib.request import urlopen

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

REAL_DB_PATH = PROJECT_ROOT / "data" / "indiegala.db"
STATIC_DIR = PROJECT_ROOT / "static"

SAMPLE_FX_DATA = {
    "result": "success",
    "time_last_update_utc": "Mon, 30 Nov 2026 00:02:32 +0000",
    "base_code": "USD",
    "rates": {
        "USD": 1.0,
        "EUR": 0.914315,
        "GBP": 0.763443,
        "TWD": 32.964764,
        "UAH": 45.032714,
        "ARS": 1600.8752,
        "RUB": 82.184399,
        "CNY": 6.663913,
        "TRY": 50.794201,
        "JPY": 159.541396,
        # 刻意缺漏 ZMK 以測試缺漏匯率防呆
    },
}

SYNTHETIC_RSS_XML = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
  <channel>
    <title>Indiegala store</title>
    <lastBuildDate>Nov. 30, 2026, 3:55 a.m.</lastBuildDate>
    <currentPage>1</currentPage>
    <totalPages>1</totalPages>
    <totalGames>5</totalGames>
    <browse>
      <item>
        <title>Expired Sale Sample</title>
        <sku>expired-sale-sample</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/expired-sale-sample/expired_01</link>
        <publisher>Test Publisher A</publisher>
        <discountStart>2024-11-06T02:00:00Z</discountStart>
        <discountEnd>2024-12-03T00:59:00Z</discountEnd>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>49.99</base>
            <discountPercent>74.41</discountPercent>
            <final>49.99</final>
          </price>
          <price currency="EUR" symbol="€" decimals="2">
            <base>49.98</base>
            <discountPercent>74.41</discountPercent>
            <final>49.98</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>1800.00</base>
            <discountPercent>74.41</discountPercent>
            <final>1800.00</final>
          </price>
          <price currency="TWD" symbol="NT$" decimals="0">
            <base>1649.0</base>
            <discountPercent>74.0</discountPercent>
            <final>1649.0</final>
          </price>
        </prices>
        <notAvailableRegions>None</notAvailableRegions>
        <regionStockAvailable>US,DE,UA,TW</regionStockAvailable>
        <boximg>store-img_game/games/medium/expired_01.jpg</boximg>
        <drminfo>Steam key</drminfo>
      </item>
      <item>
        <title>Port Royale 4</title>
        <sku>port-royale-4</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/port-royale-4/1024650</link>
        <publisher>Kalypso Media UK Ltd</publisher>
        <discountEnd>2025-01-01T00:00:00Z</discountEnd>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>39.99</base>
            <discountPercent>85.0</discountPercent>
            <final>39.99</final>
          </price>
          <price currency="ARS" symbol="AR$" decimals="2">
            <base>481.89</base>
            <discountPercent>0</discountPercent>
            <final>481.89</final>
          </price>
          <price currency="CNY" symbol="CN¥" decimals="2">
            <base>10.00</base>
            <discountPercent>0</discountPercent>
            <final>10.00</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>479.0</base>
            <discountPercent>85.0</discountPercent>
            <final>479.0</final>
          </price>
          <price currency="TWD" symbol="NT$" decimals="0">
            <base>568.0</base>
            <discountPercent>85.0</discountPercent>
            <final>568.0</final>
          </price>
          <price currency="ZMK" symbol="ZK" decimals="0">
            <base>359958.0</base>
            <discountPercent>85.0</discountPercent>
            <final>359958.0</final>
          </price>
        </prices>
        <notAvailableRegions>cn, None,  ar , RU</notAvailableRegions>
        <regionStockAvailable>us, tw, ua, cn, None</regionStockAvailable>
        <boximg>store-img_game/games/medium/1024650.jpg</boximg>
        <drminfo>Steam key</drminfo>
      </item>
      <item>
        <title>Clive &#x27;N&#x27; Wrench</title>
        <sku>clive-n-wrench</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/clive-n-wrench/1094720</link>
        <publisher>Numskull Games</publisher>
        <discountEnd>2026-12-31T23:59:00Z</discountEnd>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>29.99</base>
            <discountPercent>79.69</discountPercent>
            <final>6.09</final>
          </price>
          <price currency="RUB" symbol="RUB" decimals="2">
            <base>515.0</base>
            <discountPercent>79.69</discountPercent>
            <final>104.59</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>379.0</base>
            <discountPercent>79.69</discountPercent>
            <final>76.97</final>
          </price>
          <price currency="TWD" symbol="NT$" decimals="0">
            <base>438.0</base>
            <discountPercent>79.0</discountPercent>
            <final>91.0</final>
          </price>
          <price currency="ZMK" symbol="ZK" decimals="0">
            <base>269946.0</base>
            <discountPercent>79.0</discountPercent>
            <final>56688.0</final>
          </price>
        </prices>
        <notAvailableRegions>None</notAvailableRegions>
        <regionStockAvailable>US,RU,UA,TW,ZM</regionStockAvailable>
        <boximg>store-img_game/games/medium/1094720.jpg</boximg>
        <drminfo>Steam key</drminfo>
      </item>
      <item>
        <title>Heroes &amp; Villains (US)</title>
        <sku>heroes-villains-us</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/heroes-villains-us/99001_us</link>
        <publisher>US Only Studio</publisher>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>19.99</base>
            <discountPercent>50.0</discountPercent>
            <final>9.99</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>400.0</base>
            <discountPercent>50.0</discountPercent>
            <final>200.0</final>
          </price>
        </prices>
        <notAvailableRegions>TW,DE,JP</notAvailableRegions>
        <regionStockAvailable>US,UA</regionStockAvailable>
        <boximg>https://cdn.example.com/custom.jpg</boximg>
        <drminfo>Epic</drminfo>
      </item>
      <item>
        <title>Three Currency Pack</title>
        <sku>three-currency-pack</sku>
        <platforms><platform>Windows</platform><platform>Linux</platform></platforms>
        <link>https://www.indiegala.com/store/game/three-currency-pack/00001_ig</link>
        <publisher>Classic Pub</publisher>
        <prices>
          <price currency="EUR" symbol="€" decimals="2">
            <base>10.00</base>
            <discountPercent>0</discountPercent>
            <final>10.00</final>
          </price>
          <price currency="GBP" symbol="£" decimals="2">
            <base>8.50</base>
            <discountPercent>0</discountPercent>
            <final>8.50</final>
          </price>
          <price currency="USD" symbol="$" decimals="2">
            <base>10.00</base>
            <discountPercent>0</discountPercent>
            <final>10.00</final>
          </price>
        </prices>
        <notAvailableRegions>None</notAvailableRegions>
        <regionStockAvailable>US,DE,GB,TW</regionStockAvailable>
        <boximg>store-img_game/games/medium/00001_ig.jpg</boximg>
        <drminfo>Steam key</drminfo>
      </item>
    </browse>
  </channel>
</rss>
"""


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _get_currency_dict(currency_map_mod) -> dict[str, dict]:
    """相容不同命名慣例，從 currency_map 取得 109 幣別定義字典。"""
    for attr in ("CURRENCIES", "CURRENCY_MAP", "CURRENCY_INFO", "CURRENCY_META"):
        val = getattr(currency_map_mod, attr, None)
        if isinstance(val, dict) and "USD" in val and "RUB" in val:
            return val
    for name, val in vars(currency_map_mod).items():
        if not name.startswith("_") and isinstance(val, dict) and "USD" in val and "RUB" in val:
            return val
    raise AssertionError("currency_map 中找不到包含 USD 與 RUB 的幣別定義字典")


def _extract_field(entry, key: str):
    if isinstance(entry, dict):
        return entry[key]
    return getattr(entry, key)


def _build_temp_db_via_fetch_data(tmp_dir: Path, xml_text: str, fx_data: dict) -> Path:
    """使用 fetch_data.build_database 在隔離暫存目錄建庫（絕不觸碰正式 data/）。"""
    import fetch_data  # noqa: E402

    raw_rss_dir = tmp_dir / "raw_rss"
    raw_rss_dir.mkdir(parents=True, exist_ok=True)
    xml_path = raw_rss_dir / "page_01.xml"
    xml_path.write_text(xml_text, encoding="utf-8")

    db_path = tmp_dir / "test_indiegala.db"
    fetch_data.build_database([xml_path], fx_data, db_path=db_path)
    return db_path


class TestCurrencyMap(unittest.TestCase):
    """驗證 currency_map.py 規則與區域庫存判定。"""

    def setUp(self) -> None:
        import currency_map  # noqa: E402

        self.cm = currency_map
        self.currencies = _get_currency_dict(currency_map)

    def test_total_currencies_and_rub_default_excluded(self) -> None:
        self.assertEqual(len(self.currencies), 109, "應定義完整 109 種 IndieGala 幣別")
        self.assertIn("RUB", self.currencies)
        self.assertFalse(
            bool(_extract_field(self.currencies["RUB"], "default_selected")),
            "RUB 必須設定 default_selected=False",
        )
        self.assertTrue(
            bool(_extract_field(self.currencies["UAH"], "default_selected")),
            "UAH 應為主力預設幣別",
        )
        self.assertTrue(
            bool(_extract_field(self.currencies["USD"], "default_selected")),
            "USD 應為主力預設幣別",
        )

    def test_anomaly_currencies_marked_and_excluded(self) -> None:
        # IndieGala 109 幣別內之異常/廢止幣別
        for code in ("ZMK", "IRR", "LBP", "SDG", "YER", "AFN", "IQD", "LYD", "MMK", "UZS"):
            self.assertIn(code, self.currencies, f"缺少異常匯率幣別 {code}")
            entry = self.currencies[code]
            self.assertTrue(
                bool(_extract_field(entry, "is_anomaly_fx")),
                f"{code} 必須標記 is_anomaly_fx=True",
            )
            self.assertFalse(
                bool(_extract_field(entry, "default_selected")),
                f"{code} 必須設定 default_selected=False",
            )
        # 非 RSS 109 內但仍列於異常清單之 SYP，透過 get_currency_info 亦應標記異常
        syp_info = self.cm.get_currency_info("SYP")
        self.assertTrue(bool(syp_info["is_anomaly_fx"]))
        self.assertFalse(bool(syp_info["default_selected"]))

    def test_is_currency_available_logic(self) -> None:
        fn = self.cm.is_currency_available
        # 單國幣別：在 stock 且非 banned -> True
        self.assertTrue(fn("UAH", {"UA", "US"}, set()))
        # 單國幣別：在 banned -> False（即使同時出現在 stock）
        self.assertFalse(fn("ARS", {"AR", "US"}, {"AR"}))
        # 單國幣別：不在 stock -> False
        self.assertFalse(fn("ARS", {"US", "UA"}, set()))
        # 歐元區多國幣別：只要至少一個歐元國可買 -> True
        self.assertTrue(fn("EUR", {"DE", "FR"}, {"FR"}))
        # 歐元區全數禁售 -> False
        eur_countries = set(_extract_field(self.currencies["EUR"], "country_codes"))
        self.assertFalse(fn("EUR", eur_countries, eur_countries))


class TestSyntheticXmlPipeline(unittest.TestCase):
    """使用模擬 RSS XML 驗證解析防呆與資料庫查詢邏輯。"""

    tmp_ctx: tempfile.TemporaryDirectory
    db_path: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_ctx = tempfile.TemporaryDirectory(prefix="ig_test_")
        cls.db_path = _build_temp_db_via_fetch_data(
            Path(cls.tmp_ctx.name),
            SYNTHETIC_RSS_XML,
            SAMPLE_FX_DATA,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp_ctx.cleanup()

    def setUp(self) -> None:
        import db  # noqa: E402

        self.db = db
        self.conn = db.get_connection(self.db_path)

    def tearDown(self) -> None:
        self.conn.close()

    def test_expired_discount_guard(self) -> None:
        """a) 過期折扣防呆：final == base 時 on_sale=0、usd_discount_pct=0。"""
        expired = self.db.get_game_detail(self.conn, "expired_01")
        self.assertIsNotNone(expired)
        self.assertEqual(int(expired["on_sale"]), 0)
        self.assertEqual(float(expired["usd_discount_pct"]), 0.0)

        pr4 = self.db.get_game_detail(self.conn, "1024650")
        self.assertIsNotNone(pr4)
        self.assertEqual(int(pr4["on_sale"]), 0)
        self.assertEqual(float(pr4["usd_discount_pct"]), 0.0)

        # 對照組：真實特價商品
        clive = self.db.get_game_detail(self.conn, "1094720")
        self.assertIsNotNone(clive)
        self.assertEqual(int(clive["on_sale"]), 1)
        self.assertAlmostEqual(float(clive["usd_discount_pct"]), 79.7, places=1)

    def test_region_normalization_and_ars_ban(self) -> None:
        """b) 小寫國碼轉大寫、None 過濾、Port Royale 4 AR 禁售故 ARS 不可推薦。"""
        pr4 = self.db.get_game_detail(self.conn, "1024650")
        self.assertIsNotNone(pr4)
        banned = pr4["not_available_regions"]
        stock = pr4["region_stock_available"]

        self.assertIn("CN", banned)
        self.assertIn("AR", banned)
        self.assertNotIn("cn", banned)
        self.assertNotIn("ar", banned)
        self.assertNotIn("None", banned)
        self.assertNotIn("NONE", banned)
        self.assertNotIn("", banned)

        self.assertIn("US", stock)
        self.assertIn("TW", stock)
        self.assertIn("UA", stock)
        self.assertNotIn("None", stock)
        self.assertNotIn("NONE", stock)

        prices_by_cur = {p["currency"]: p for p in pr4["prices"]}
        self.assertEqual(int(prices_by_cur["ARS"]["stock_available"]), 0)
        self.assertEqual(int(prices_by_cur["CNY"]["stock_available"]), 0)
        self.assertEqual(int(prices_by_cur["UAH"]["stock_available"]), 1)

        # 預設 multi 查詢中，1024650 絕不能推薦 ARS 或 CNY，應為 UAH
        res = self.db.query_games(self.conn, mode="multi", q="Port Royale 4")
        self.assertEqual(res["total"], 1)
        item = res["items"][0]
        self.assertEqual(item["id"], "1024650")
        self.assertEqual(item["target_currency"], "UAH")

    def test_rub_excluded_from_default_multi_query(self) -> None:
        """c) RUB 預設 default_selected=False，預設多區查詢不會出現 RUB。"""
        meta = self.db.get_meta(self.conn)
        cur_map = {c["currency"]: c for c in meta["currencies"]}
        self.assertFalse(bool(cur_map["RUB"]["default_selected"]))

        # 1094720 的 RUB ($1.27) 比 UAH ($1.71) 低且有庫存，但預設多區查詢必排除 RUB
        default_multi = self.db.query_games(self.conn, mode="multi", page_size=50)
        for item in default_multi["items"]:
            self.assertNotEqual(item["target_currency"], "RUB")

        clive_default = next(i for i in default_multi["items"] if i["id"] == "1094720")
        self.assertEqual(clive_default["target_currency"], "UAH")

        # 手動指定包含 RUB 時應可選到 RUB
        with_rub = self.db.query_games(self.conn, mode="multi", currencies=["RUB", "UAH"])
        clive_rub = next(i for i in with_rub["items"] if i["id"] == "1094720")
        self.assertEqual(clive_rub["target_currency"], "RUB")

        single_rub = self.db.query_games(self.conn, mode="single", currency="RUB")
        self.assertIn("1094720", [i["id"] for i in single_rub["items"]])

    def test_missing_fx_zmk_safe_and_clean_sorting(self) -> None:
        """d) ZMK 缺漏匯率不拋例外且不汙染排序。"""
        meta = self.db.get_meta(self.conn)
        cur_map = {c["currency"]: c for c in meta["currencies"]}
        self.assertIn("ZMK", cur_map)
        self.assertIsNone(cur_map["ZMK"]["usd_rate"])

        clive = self.db.get_game_detail(self.conn, "1094720")
        zmk_row = next(p for p in clive["prices"] if p["currency"] == "ZMK")
        self.assertIsNone(zmk_row["final_usd"])
        self.assertIsNone(zmk_row["ratio_to_usd"])

        # 依 ratio 升冪排序時不拋錯、不出現 ZMK，且比例嚴格非遞減
        res = self.db.query_games(self.conn, mode="multi", sort="ratio", order="asc")
        ratios = [i["ratio"] for i in res["items"]]
        self.assertTrue(all(r is not None for r in ratios))
        self.assertEqual(ratios, sorted(ratios))
        self.assertTrue(all(i["target_currency"] != "ZMK" for i in res["items"]))

        # 單區查 ZMK 不拋錯且因無有效 USD 換算價不回傳汙染結果
        zmk_single = self.db.query_games(self.conn, mode="single", currency="ZMK")
        self.assertEqual(zmk_single["total"], 0)

    def test_html_entity_boximg_and_sku_filters(self) -> None:
        """e) HTML entity 解碼、boximg 相對路徑補全、鎖區與三幣別篩選。"""
        clive = self.db.get_game_detail(self.conn, "1094720")
        self.assertEqual(clive["title"], "Clive 'N' Wrench")
        self.assertEqual(
            clive["image_url"],
            "https://www.indiegalacdn.com/store-img_game/games/medium/1094720.jpg",
        )

        locked = self.db.get_game_detail(self.conn, "99001_us")
        self.assertEqual(locked["title"], "Heroes & Villains (US)")
        self.assertEqual(locked["region_lock_hint"], "US_SKU")
        self.assertEqual(locked["image_url"], "https://cdn.example.com/custom.jpg")

        no_locked = self.db.query_games(self.conn, mode="multi", exclude_locked_sku=True)
        self.assertNotIn("99001_us", [i["id"] for i in no_locked["items"]])

        no_three = self.db.query_games(self.conn, mode="multi", exclude_three_currency=True)
        self.assertNotIn("00001_ig", [i["id"] for i in no_three["items"]])

        # 驗證所有允許排序鍵與 iter_export_rows 不拋例外
        for sort_key in (
            "ratio",
            "target_usd",
            "save_usd",
            "usd_final",
            "usd_discount_pct",
            "twd_final",
            "title",
        ):
            for order in ("asc", "desc"):
                sorted_res = self.db.query_games(
                    self.conn, mode="multi", sort=sort_key, order=order
                )
                self.assertGreater(sorted_res["total"], 0)

        exported = list(self.db.iter_export_rows(self.conn, mode="multi"))
        self.assertEqual(len(exported), 5)


class TestRealDatabaseIntegration(unittest.TestCase):
    """驗證真實建庫產出 data/indiegala.db 的完整資料、FTS5 搜尋與檢核樣本。"""

    def setUp(self) -> None:
        self.assertTrue(
            REAL_DB_PATH.is_file(),
            f"找不到真實資料庫 {REAL_DB_PATH}，請先完成 fetch_data.py 建庫",
        )
        import db  # noqa: E402

        self.db = db
        self.conn = db.get_connection(REAL_DB_PATH)

    def tearDown(self) -> None:
        self.conn.close()

    def test_real_db_counts_and_meta(self) -> None:
        meta_payload = self.db.get_meta(self.conn)
        meta = meta_payload["meta"]
        currencies = meta_payload["currencies"]

        self.assertGreaterEqual(int(meta["total_games"]), 9000, "真實全站商品數應約 9,387 筆")
        self.assertEqual(len(currencies), 109, "資料庫應包含完整 109 種幣別")
        self.assertGreater(int(meta["total_prices"]), 500000)
        self.assertGreater(float(meta["twd_rate"]), 20.0)

        cur_by_code = {c["currency"]: c for c in currencies}
        self.assertFalse(bool(cur_by_code["RUB"]["default_selected"]))
        self.assertIsNone(cur_by_code["ZMK"]["usd_rate"])
        self.assertTrue(bool(cur_by_code["ZMK"]["is_anomaly_fx"]))

    def test_real_port_royale_4_ars_ban_and_no_rub_in_default(self) -> None:
        pr4 = self.db.get_game_detail(self.conn, "1024650")
        self.assertIsNotNone(pr4, "真實 DB 應包含 Port Royale 4 (1024650)")
        self.assertIn("AR", pr4["not_available_regions"])
        ars = next(p for p in pr4["prices"] if p["currency"] == "ARS")
        self.assertEqual(int(ars["stock_available"]), 0)

        pr4_multi = self.db.query_games(self.conn, mode="multi", q="Port Royale 4")
        pr4_item = next(i for i in pr4_multi["items"] if i["id"] == "1024650")
        self.assertNotEqual(pr4_item["target_currency"], "ARS")
        self.assertNotEqual(pr4_item["target_currency"], "RUB")

        # 預設前 200 筆多區結果完全不可出現 RUB
        top_multi = self.db.query_games(self.conn, mode="multi", page_size=200)
        self.assertEqual(len(top_multi["items"]), 200)
        for item in top_multi["items"]:
            self.assertNotEqual(item["target_currency"], "RUB")

    def test_real_ukraine_benchmark_set(self) -> None:
        res = self.db.query_games(
            self.conn,
            mode="single",
            currency="UAH",
            max_ratio=0.35,
            page_size=200,
        )
        by_id = {item["id"]: item for item in res["items"]}

        expected = {
            "1094720": ("Clive 'N' Wrench", 76.97),
            "1101790": ("War Mongrels", 529.0),
            "1082710": ("Bug Fables", 75.21),
        }
        for gid, (title_part, expected_uah) in expected.items():
            self.assertIn(gid, by_id, f"UAH <= 35% 檢核組遺漏 {gid} ({title_part})")
            row = by_id[gid]
            self.assertIn(title_part, row["title"])
            self.assertEqual(row["target_currency"], "UAH")
            self.assertAlmostEqual(float(row["target_local"]), expected_uah, places=2)
            self.assertLessEqual(float(row["ratio"]), 0.35)
            # 驗證 ratio 計算精度一致
            expected_ratio = float(row["target_usd"]) / float(row["usd_final"])
            self.assertAlmostEqual(float(row["ratio"]), expected_ratio, places=3)

    def test_real_fts5_search_and_query_latency(self) -> None:
        t0 = time.perf_counter()
        fts_res = self.db.query_games(self.conn, mode="multi", q="Clive")
        fts_ms = (time.perf_counter() - t0) * 1000.0
        self.assertIn("1094720", [i["id"] for i in fts_res["items"]])
        self.assertLess(fts_ms, 500.0, f"FTS5 搜尋過慢：{fts_ms:.1f}ms")

        t1 = time.perf_counter()
        multi_res = self.db.query_games(self.conn, mode="multi", max_ratio=0.5, page=1, page_size=50)
        multi_ms = (time.perf_counter() - t1) * 1000.0
        self.assertGreater(multi_res["total"], 0)
        self.assertLess(multi_ms, 500.0, f"預設多區查詢過慢：{multi_ms:.1f}ms")

        t2 = time.perf_counter()
        single_res = self.db.query_games(
            self.conn, mode="single", currency="UAH", max_ratio=0.35, page=1, page_size=50
        )
        single_ms = (time.perf_counter() - t2) * 1000.0
        self.assertGreater(single_res["total"], 0)
        self.assertLess(single_ms, 500.0, f"單區 UAH 查詢過慢：{single_ms:.1f}ms")

        # 特殊字元 / FTS5 保留字不得觸發語法例外
        for tricky_q in ("Clive 'N' Wrench", "OR NOT AND", 'foo:bar', '"unclosed', "C++", "***"):
            r = self.db.query_games(self.conn, mode="multi", q=tricky_q, page_size=5)
            self.assertIsInstance(r["items"], list)

    def test_real_db_global_data_hygiene(self) -> None:
        """全庫資料防呆：過期折扣、RUB/無庫存推薦、圖片 URL、HTML entity、ZMK 匯率。"""
        bad_sale = self.conn.execute(
            "SELECT COUNT(*) FROM games WHERE on_sale = 1 AND (usd_final IS NULL OR usd_base IS NULL OR usd_final >= usd_base)"
        ).fetchone()[0]
        self.assertEqual(bad_sale, 0)

        bad_disc = self.conn.execute(
            "SELECT COUNT(*) FROM games WHERE on_sale = 0 AND usd_discount_pct != 0"
        ).fetchone()[0]
        self.assertEqual(bad_disc, 0)

        bad_rub = self.conn.execute(
            "SELECT COUNT(*) FROM games WHERE best_major_currency = 'RUB'"
        ).fetchone()[0]
        self.assertEqual(bad_rub, 0)

        bad_oos = self.conn.execute(
            """
            SELECT COUNT(*) FROM games g
            JOIN prices p ON p.game_id = g.id AND p.currency = g.best_major_currency
            WHERE p.stock_available = 0
            """
        ).fetchone()[0]
        self.assertEqual(bad_oos, 0)

        bad_img = self.conn.execute(
            "SELECT COUNT(*) FROM games WHERE image_url != '' AND image_url NOT LIKE 'http%'"
        ).fetchone()[0]
        self.assertEqual(bad_img, 0)

        raw_entities = self.conn.execute(
            "SELECT COUNT(*) FROM games WHERE title LIKE '%&#%' OR title LIKE '%&amp;%' OR title LIKE '%&quot;%'"
        ).fetchone()[0]
        self.assertEqual(raw_entities, 0)

        zmk_non_null = self.conn.execute(
            "SELECT COUNT(*) FROM prices WHERE currency = 'ZMK' AND final_usd IS NOT NULL"
        ).fetchone()[0]
        self.assertEqual(zmk_non_null, 0)


class TestServerE2E(unittest.TestCase):
    """啟動真實 server.py 程序進行端到端 HTTP API、CSV 與資安驗證。"""

    proc: subprocess.Popen | None = None
    port: int = 0
    base_url: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        if not REAL_DB_PATH.is_file():
            raise AssertionError(f"找不到真實資料庫 {REAL_DB_PATH}")
        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.proc = subprocess.Popen(
            [
                sys.executable,
                str(PROJECT_ROOT / "server.py"),
                "--host",
                "127.0.0.1",
                "--port",
                str(cls.port),
                "--no-open",
            ],
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        # 等待伺服器就緒（最長 10 秒）
        deadline = time.time() + 10.0
        last_err: Exception | None = None
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                out, err = cls.proc.communicate(timeout=2)
                raise AssertionError(
                    f"server.py 提早退出 (rc={cls.proc.returncode})\nSTDOUT:\n{out}\nSTDERR:\n{err}"
                )
            try:
                with urlopen(f"{cls.base_url}/api/meta", timeout=1.5) as resp:
                    if resp.status == 200:
                        return
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(0.15)
        cls._stop_server()
        raise AssertionError(f"server.py 未在 10 秒內就緒：{last_err}")

    @classmethod
    def _stop_server(cls) -> None:
        if cls.proc is None:
            return
        if cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=5)
        if cls.proc.stdout:
            cls.proc.stdout.close()
        if cls.proc.stderr:
            cls.proc.stderr.close()
        cls.proc = None

    @classmethod
    def tearDownClass(cls) -> None:
        cls._stop_server()

    def _get_json(self, path: str) -> tuple[int, dict, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            raw = resp.read()
            headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, headers, json.loads(raw.decode("utf-8"))
        finally:
            conn.close()

    def _get_raw(self, raw_path: str) -> tuple[int, dict, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("GET", raw_path)
            resp = conn.getresponse()
            raw = resp.read()
            headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, headers, raw
        finally:
            conn.close()

    def test_api_meta(self) -> None:
        status, headers, data = self._get_json("/api/meta")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("content-type", ""))
        self.assertEqual(headers.get("cache-control"), "no-store")
        self.assertEqual(len(data["currencies"]), 109)
        rub = next(c for c in data["currencies"] if c["currency"] == "RUB")
        self.assertFalse(bool(rub["default_selected"]))

    def test_api_games_ukraine_benchmark(self) -> None:
        query = urlencode(
            {"mode": "single", "currency": "UAH", "max_ratio": "0.35", "page_size": "200"}
        )
        status, headers, data = self._get_json(f"/api/games?{query}")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("cache-control"), "no-store")

        items = data["items"]
        by_id = {item["id"]: item for item in items}
        for gid, title_sub, uah_val in (
            ("1094720", "Clive 'N' Wrench", 76.97),
            ("1101790", "War Mongrels", 529.0),
            ("1082710", "Bug Fables", 75.21),
        ):
            self.assertIn(gid, by_id, f"/api/games 烏克蘭檢核組遺漏 {gid}")
            self.assertIn(title_sub, by_id[gid]["title"])
            self.assertAlmostEqual(float(by_id[gid]["target_local"]), uah_val, places=2)
            self.assertLessEqual(float(by_id[gid]["ratio"]), 0.35)

    def test_api_game_detail_and_error_handling(self) -> None:
        status, _, detail = self._get_json("/api/games/1094720")
        self.assertEqual(status, 200)
        self.assertEqual(detail["id"], "1094720")
        self.assertEqual(detail["title"], "Clive 'N' Wrench")
        self.assertIsInstance(detail["prices"], list)
        self.assertGreaterEqual(len(detail["prices"]), 100)

        status_404, _, err_404 = self._get_json("/api/games/__does_not_exist_999__")
        self.assertEqual(status_404, 404)
        self.assertIn("error", err_404)

        status_400, _, err_400 = self._get_json("/api/games?page=not_int")
        self.assertEqual(status_400, 400)
        self.assertIn("error", err_400)

        status_400_sort, _, _ = self._get_json("/api/games?sort=DROP_TABLE")
        self.assertEqual(status_400_sort, 400)

    def test_api_export_csv_bom_and_columns(self) -> None:
        status, headers, raw = self._get_raw(
            "/api/export.csv?mode=single&currency=UAH&max_ratio=0.35"
        )
        self.assertEqual(status, 200)
        self.assertIn("text/csv", headers.get("content-type", ""))
        self.assertIn("indiegala_prices.csv", headers.get("content-disposition", ""))
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "CSV 必須以 UTF-8 BOM (EF BB BF) 開頭")

        text = raw.decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertGreaterEqual(len(rows), 3)
        ids = {r["商品ID"] for r in rows}
        self.assertTrue({"1094720", "1101790", "1082710"}.issubset(ids))

    def test_static_files_and_path_traversal_protection(self) -> None:
        for path, expected_mime in (
            ("/", "text/html"),
            ("/style.css", "text/css"),
            ("/app.js", "javascript"),
            ("/static/style.css", "text/css"),
        ):
            status, headers, body = self._get_raw(path)
            self.assertEqual(status, 200, f"靜態資源 {path} 應回 200")
            self.assertIn(expected_mime, headers.get("content-type", "").lower())
            self.assertGreater(len(body), 0)

        traversal_payloads = [
            "/../../server.py",
            "/static/../../server.py",
            "/%2e%2e/server.py",
            "/static/%2e%2e/%2e%2e/server.py",
            "/%252e%252e/server.py",
            "/static/..\\server.py",
            "/static/%5c..%5cserver.py",
            "/C:/Windows/win.ini",
        ]
        for payload in traversal_payloads:
            status, _, body = self._get_raw(payload)
            self.assertIn(
                status,
                (400, 403, 404),
                f"路徑穿越 payload {payload!r} 未被攔截，回傳 {status}",
            )
            self.assertNotIn(b"ThreadingHTTPServer", body, f"路徑穿越洩漏 server.py: {payload!r}")
            self.assertNotIn(b"DEFAULT_DB_PATH", body, f"路徑穿越洩漏 server.py: {payload!r}")

    def test_server_missing_db_exits_gracefully(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(PROJECT_ROOT / "server.py"),
                "--db",
                str(PROJECT_ROOT / "data" / "__nonexistent_test__.db"),
                "--no-open",
            ],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("fetch_data.py", proc.stderr + proc.stdout)


class TestFrontendModernWebCompliance(unittest.TestCase):
    """驗證 static/index.html、style.css、app.js 的現代網頁標準與 XSS 防護。"""

    def setUp(self) -> None:
        self.index_path = STATIC_DIR / "index.html"
        self.css_path = STATIC_DIR / "style.css"
        self.js_path = STATIC_DIR / "app.js"
        for p in (self.index_path, self.css_path, self.js_path):
            self.assertTrue(p.is_file(), f"缺少前端檔案：{p}")
        self.html = self.index_path.read_text(encoding="utf-8")
        self.css = self.css_path.read_text(encoding="utf-8")
        self.js = self.js_path.read_text(encoding="utf-8")

    def test_html_modern_standards_and_offline(self) -> None:
        # <meta name="color-scheme" content="light dark">
        self.assertRegex(
            self.html,
            r'<meta\b[^>]*name=["\']color-scheme["\'][^>]*content=["\']light dark["\']',
            "index.html 缺少 <meta name=\"color-scheme\" content=\"light dark\">",
        )
        # sortable-table 容器與語意標籤
        self.assertIn('role="region"', self.html)
        self.assertIn('tabindex="0"', self.html)
        self.assertIn("<caption", self.html)
        self.assertIn('role="status"', self.html)
        # Invoker Commands 排序按鈕
        self.assertRegex(
            self.html,
            r'<button\b[^>]*command=["\']--sort["\']',
            "排序欄標題應使用 <button command=\"--sort\">",
        )
        self.assertRegex(
            self.html,
            r'<button\b[^>]*commandfor=["\'][^"\']+["\']',
            "排序按鈕應設定 commandfor 屬性",
        )
        # 原生 dialog + closedby="any" + aria-labelledby
        self.assertRegex(
            self.html,
            r'<dialog\b[^>]*closedby=["\']any["\']',
            "詳情彈窗應使用 <dialog closedby=\"any\">",
        )
        self.assertRegex(
            self.html,
            r'<dialog\b[^>]*aria-labelledby=["\'][^"\']+["\']',
            "詳情彈窗應設定 aria-labelledby",
        )
        # 零外部 CDN
        self.assertNotRegex(
            self.html,
            r'<(?:script|link)\b[^>]*(?:src|href)=["\']https?://',
            "前端不應依賴外部 CDN 腳本或樣式表",
        )

    def test_css_dark_mode_fallback_and_accessibility(self) -> None:
        self.assertRegex(self.css, r"color-scheme\s*:\s*light\s+dark")
        self.assertRegex(self.css, r"@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)")
        self.assertRegex(self.css, r"@supports\s*\(\s*color\s*:\s*light-dark\(")
        self.assertRegex(self.css, r"clip-path\s*:\s*inset\(\s*50%\s*\)")
        self.assertIn("tabular-nums", self.css)

    def test_js_fallbacks_and_no_unsafe_innerhtml(self) -> None:
        # Invoker command 事件與 fallback
        self.assertRegex(self.js, r"addEventListener\(\s*['\"]command['\"]")
        self.assertIn("commandForElement", self.js)
        # Dialog showModal 與 closedBy fallback
        self.assertIn("showModal", self.js)
        self.assertIn("closedBy", self.js)
        # 嚴格檢查不安全的 DOM 注入 API
        self.assertNotRegex(self.js, r"\bouterHTML\b", "不可使用 outerHTML")
        self.assertNotRegex(self.js, r"\binsertAdjacentHTML\b", "不可使用 insertAdjacentHTML")
        self.assertNotRegex(self.js, r"\bdocument\.write\b", "不可使用 document.write")
        # 檢查 innerHTML：禁止任何非空字串賦值（最好完全不使用 innerHTML）
        inner_matches = re.findall(r"\.innerHTML\s*=\s*([^\n;]+)", self.js)
        unsafe = [m.strip() for m in inner_matches if m.strip() not in {"''", '""', "``"}]
        self.assertEqual(
            unsafe,
            [],
            f"偵測到不安全的 innerHTML 動態賦值：{unsafe}",
        )
        # 驗證 region_lock_hint 正確排除 WORLDWIDE（不可對全球版遊戲誤顯示鎖區警告）
        self.assertIn(
            "WORLDWIDE",
            self.js,
            "app.js 必須對 region_lock_hint === 'WORLDWIDE' 做過濾，避免全球無禁售商品誤顯示鎖區徽章/警告",
        )
        # 若環境有 node，驗證 app.js 語法零錯誤
        try:
            proc = subprocess.run(
                ["node", "--check", str(self.js_path)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"app.js 語法檢查失敗：\n{proc.stderr}",
            )
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
