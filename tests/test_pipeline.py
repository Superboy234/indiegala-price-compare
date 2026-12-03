#!/usr/bin/env python3
"""IndieGala 全站區域比價系統 v2.0：單元測試、整合測試與端到端驗收測試。

僅使用 Python 3.12 標準庫 unittest，涵蓋：
1. currency_map 規則驗證（109 幣別、RUB default_selected=False、異常匯率、區域可用判斷）
2. 模擬 RSS XML、Steam 元資料補齊、商店全目錄補錄與 catalog_sync 解析單元測試
3. 真實 data/indiegala.db 整合驗證（全站 13,000+ 商品、商店補錄 Persona、Shiravune 發行商修復、
   繁中譯名搜尋、SteamDB Packages 連結、雙頭區間篩選、高評價推薦與分類、幸運挑選、烏克蘭檢核組與防呆）
4. server.py 端到端 HTTP API（/api/meta, /api/games, /api/games/<id>, /api/lucky, /api/export.csv）與資安防護驗證
5. 前端 static/* v2.0 現代網頁規範、純 SVG Sprite、雙頭拉桿、Apple 26 Liquid Glass、幾何背景、
   自訂游標 <dialog open> 防隱形保護與 XSS 防護檢查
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
from typing import Any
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

SAMPLE_STEAM_TAGS = {
    "19": "動作",
    "21": "冒險",
    "122": "角色扮演",
    "492": "獨立",
    "1625": "平台",
    "3799": "視覺小說",
    "12095": "色情內容",
}

SAMPLE_STEAM_META = {
    "1094720": {
        "appid": 1094720,
        "valid": True,
        "name_zh": "Clive 'N' Wrench",
        "publishers": ["Numskull Games"],
        "developers": ["Dinosaur Bytes Studio"],
        "short_desc_zh": "經典 3D 平台跳躍冒險遊戲。",
        "review_count": 320,
        "positive_pct": 88,
        "review_score": 8,
        "review_label": "極度好評",
        "tagids": [1625, 21, 492],
    },
    "2399220": {
        "appid": 2399220,
        "valid": True,
        "name_zh": "拔作島",
        "publishers": ["Shiravune"],
        "developers": ["Qruppo"],
        "short_desc_zh": "青藍島反抗物語視覺小說。",
        "review_count": 2150,
        "positive_pct": 97,
        "review_score": 9,
        "review_label": "壓倒性好評",
        "tagids": [3799, 12095],
    },
    "1113000": {
        "appid": 1113000,
        "valid": True,
        "app_type": 0,
        "name_zh": "女神異聞錄４ 黃金版",
        "publishers": ["SEGA"],
        "developers": ["ATLUS"],
        "short_desc_zh": "人氣日系角色扮演經典名作。",
        "review_count": 72000,
        "positive_pct": 97,
        "review_score": 9,
        "review_label": "壓倒性好評",
        "tagids": [122, 21],
    },
    "1067770": {
        "appid": 1067770,
        "valid": True,
        "app_type": 4,
        "name_zh": "煮過頭 2 季票",
        "publishers": ["Team17"],
        "developers": ["Ghost Town Games"],
        "short_desc_zh": "擴充關卡與廚師季票 DLC。",
        "review_count": 480,
        "positive_pct": 78,
        "review_score": 6,
        "review_label": "大多好評",
        "tagids": [19, 492],
    },
}

SAMPLE_CATALOG_SNAPSHOTS = [
    {
        "country": "TW",
        "currency": "TWD",
        "symbol": "NT$",
        "fetched_at": "2026-11-30T13:00:00Z",
        "items": [
            {
                "id": "1113000_m",
                "slug": "persona-4-golden",
                "title": "Persona 4 Golden",
                "link": "https://www.indiegala.com/store/game/persona-4-golden/1113000_m",
                "image_url": "store-img_game/games/medium/1113000_m.jpg",
                "drm": "Steam key",
                "platforms": ["Windows"],
                "is_adult": False,
                "base_price": 590.0,
                "final_price": 354.0,
                "discount_pct": 40.0,
                "on_sale": True,
            },
            # 刻意重複 RSS 既有商品，驗證不會覆蓋 RSS 109 幣別與禁售清單
            {
                "id": "1094720",
                "slug": "clive-n-wrench",
                "title": "Clive 'N' Wrench",
                "link": "https://www.indiegala.com/store/game/clive-n-wrench/1094720",
                "image_url": "store-img_game/games/medium/1094720.jpg",
                "drm": "Steam key",
                "platforms": ["Windows"],
                "is_adult": False,
                "base_price": 999.0,
                "final_price": 999.0,
                "discount_pct": 0.0,
                "on_sale": False,
            },
        ],
    }
]

SYNTHETIC_RSS_XML = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
  <channel>
    <title>Indiegala store</title>
    <lastBuildDate>Nov. 30, 2026, 3:55 a.m.</lastBuildDate>
    <currentPage>1</currentPage>
    <totalPages>1</totalPages>
    <totalGames>6</totalGames>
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
        <title>NUKITASHI</title>
        <sku>nukitashi</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/nukitashi/2399220</link>
        <publisher>883</publisher>
        <discountEnd>2026-12-31T23:59:00Z</discountEnd>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>19.99</base>
            <discountPercent>20.0</discountPercent>
            <final>15.99</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>415.0</base>
            <discountPercent>20.0</discountPercent>
            <final>200.0</final>
          </price>
          <price currency="TWD" symbol="NT$" decimals="0">
            <base>328.0</base>
            <discountPercent>20.0</discountPercent>
            <final>262.0</final>
          </price>
        </prices>
        <notAvailableRegions>None</notAvailableRegions>
        <regionStockAvailable>US,UA,TW</regionStockAvailable>
        <boximg>store-img_game/games/medium/2399220.jpg</boximg>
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
      <item>
        <title>Overcooked! 2 - Season Pass</title>
        <sku>overcooked-2-season-pass</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/overcooked-2-season-pass/1067770</link>
        <publisher>Team17</publisher>
        <isDLC>728880</isDLC>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>19.99</base>
            <discountPercent>50.0</discountPercent>
            <final>9.99</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>279.0</base>
            <discountPercent>50.0</discountPercent>
            <final>139.5</final>
          </price>
          <price currency="TWD" symbol="NT$" decimals="0">
            <base>318.0</base>
            <discountPercent>50.0</discountPercent>
            <final>159.0</final>
          </price>
        </prices>
        <notAvailableRegions>None</notAvailableRegions>
        <regionStockAvailable>US,UA,TW</regionStockAvailable>
        <boximg>store-img_game/games/medium/1067770.jpg</boximg>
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


def _build_temp_db_via_fetch_data(
    tmp_dir: Path,
    xml_text: str,
    fx_data: dict,
    *,
    steam_meta: dict | None = None,
    steam_tags: dict | None = None,
    catalog_snapshots: list[dict] | None = None,
) -> Path:
    """使用 fetch_data.build_database 在隔離暫存目錄建庫（絕不觸碰正式 data/）。"""
    import fetch_data  # noqa: E402

    raw_rss_dir = tmp_dir / "raw_rss"
    raw_rss_dir.mkdir(parents=True, exist_ok=True)
    xml_path = raw_rss_dir / "page_01.xml"
    xml_path.write_text(xml_text, encoding="utf-8")

    db_path = tmp_dir / "test_indiegala.db"
    fetch_data.build_database(
        [xml_path],
        fx_data,
        db_path=db_path,
        steam_meta=steam_meta,
        steam_tags=steam_tags,
        steam_updated_at="2026-11-30T13:00:00Z" if steam_meta else "",
        catalog_snapshots=catalog_snapshots,
    )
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
        self.assertTrue(fn("UAH", {"UA", "US"}, set()))
        self.assertFalse(fn("ARS", {"AR", "US"}, {"AR"}))
        self.assertFalse(fn("ARS", {"US", "UA"}, set()))
        self.assertTrue(fn("EUR", {"DE", "FR"}, {"FR"}))
        eur_countries = set(_extract_field(self.currencies["EUR"], "country_codes"))
        self.assertFalse(fn("EUR", eur_countries, eur_countries))


class TestCatalogSyncUnit(unittest.TestCase):
    """驗證 catalog_sync.py 價格數字抽取與 AJAX HTML 卡片解析邏輯。"""

    def setUp(self) -> None:
        import catalog_sync  # noqa: E402

        self.cs = catalog_sync

    def test_parse_price_number_variants(self) -> None:
        cases = [
            ("NT$612", 612.0),
            ("$19.99", 19.99),
            ("NT$1,646", 1646.0),
            ("€19,99", 19.99),
            ("R$ 1.234,56", 1234.56),
            ("US$ 1,234.56", 1234.56),
            ("Free", 0.0),
            ("", None),
            (None, None),
        ]
        for raw, expected in cases:
            self.assertEqual(
                self.cs.parse_price_number(raw),
                expected,
                f"parse_price_number({raw!r}) 預期 {expected}",
            )

    def test_parse_catalog_page_html(self) -> None:
        sample_html = """
        <div class="page-link-cont">13,478 items</div>
        <a href="/games/ajax/all/alphabetically/375">375</a>
        <div class="main-list-results-item" data-prod-id="1113000_m"
             data-prod-slugged="persona-4-golden" data-prod-title="Persona 4 Golden">
          <a href="/store/game/persona-4-golden/1113000_m">
            <img data-img-src="store-img_game/games/medium/1113000_m.jpg"/>
          </a>
          <div class="main-list-results-item-data-platforms">
            <i class="fa fa-steam"></i><i class="fa fa-windows"></i>
          </div>
          <div class="main-list-results-item-price-old">NT$590</div>
          <div class="main-list-results-item-price-new">NT$354</div>
        </div>
        """
        items, total_pages, total_items = self.cs.parse_catalog_page_html(sample_html)
        self.assertEqual(total_pages, 375)
        self.assertEqual(total_items, 13478)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["id"], "1113000_m")
        self.assertEqual(item["title"], "Persona 4 Golden")
        self.assertEqual(item["drm"], "Steam key")
        self.assertEqual(item["platforms"], ["Windows"])
        self.assertEqual(item["base_price"], 590.0)
        self.assertEqual(item["final_price"], 354.0)
        self.assertTrue(item["on_sale"])
        self.assertAlmostEqual(item["discount_pct"], 40.0, places=1)


class TestSyntheticXmlPipeline(unittest.TestCase):
    """使用模擬 RSS XML + Steam 元資料 + 商店目錄快照驗證解析防呆與 v2.0 資料庫查詢邏輯。"""

    tmp_ctx: tempfile.TemporaryDirectory
    db_path: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_ctx = tempfile.TemporaryDirectory(prefix="ig_test_")
        cls.db_path = _build_temp_db_via_fetch_data(
            Path(cls.tmp_ctx.name),
            SYNTHETIC_RSS_XML,
            SAMPLE_FX_DATA,
            steam_meta=SAMPLE_STEAM_META,
            steam_tags=SAMPLE_STEAM_TAGS,
            catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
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

        default_multi = self.db.query_games(self.conn, mode="multi", page_size=50)
        for item in default_multi["items"]:
            self.assertNotEqual(item["target_currency"], "RUB")

        clive_default = next(i for i in default_multi["items"] if i["id"] == "1094720")
        self.assertEqual(clive_default["target_currency"], "UAH")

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

        res = self.db.query_games(self.conn, mode="multi", sort="ratio", order="asc")
        ratios = [i["ratio"] for i in res["items"]]
        self.assertTrue(all(r is not None for r in ratios))
        self.assertEqual(ratios, sorted(ratios))
        self.assertTrue(all(i["target_currency"] != "ZMK" for i in res["items"]))

        zmk_single = self.db.query_games(self.conn, mode="single", currency="ZMK")
        self.assertEqual(zmk_single["total"], 0)

    def test_v2_steam_enrichment_catalog_merge_and_lucky(self) -> None:
        """e) v2.0/v2.1 單元驗收：發行商修復、商店補錄、雙源 DLC、雙向評價/評論區間與幸運挑選。"""
        meta_payload = self.db.get_meta(self.conn)
        meta = meta_payload["meta"]
        self.assertEqual(int(meta["total_games"]), 8)
        self.assertEqual(int(meta["base_games_count"]), 7)
        self.assertEqual(int(meta["dlc_games_count"]), 1)
        self.assertEqual(int(meta["catalog_only_games"]), 1)
        self.assertEqual(meta["catalog_regions"], ["TW/TWD"])
        self.assertEqual(int(meta["steam_enriched_games"]), 4)
        self.assertEqual(int(meta["high_rated_games"]), 3)
        self.assertGreater(len(meta_payload["categories"]), 0)

        # 驗證 DLC 與本體區分
        dlc_item = self.db.get_game_detail(self.conn, "1067770")
        self.assertIsNotNone(dlc_item)
        self.assertTrue(dlc_item["is_dlc"])
        self.assertEqual(dlc_item["parent_game_id"], "728880")

        only_dlc = self.db.query_games(self.conn, mode="multi", content_type="dlc")
        self.assertEqual([i["id"] for i in only_dlc["items"]], ["1067770"])
        self.assertTrue(only_dlc["items"][0]["is_dlc"])

        only_base = self.db.query_games(self.conn, mode="multi", content_type="game")
        self.assertEqual(only_base["total"], 7)
        self.assertTrue(all(not i["is_dlc"] for i in only_base["items"]))

        # 好評率雙向區間與評論數雙向區間（含反向自動交換）
        pct_range = self.db.query_games(
            self.conn, mode="multi", min_positive_pct=75, max_positive_pct=90
        )
        self.assertEqual({i["id"] for i in pct_range["items"]}, {"1067770", "1094720"})
        pct_swapped = self.db.query_games(
            self.conn, mode="multi", min_positive_pct=90, max_positive_pct=75
        )
        self.assertEqual(pct_swapped["total"], pct_range["total"])

        rev_range = self.db.query_games(self.conn, mode="multi", min_reviews=300, max_reviews=500)
        self.assertEqual({i["id"] for i in rev_range["items"]}, {"1067770", "1094720"})
        rev_swapped = self.db.query_games(self.conn, mode="multi", min_reviews=500, max_reviews=300)
        self.assertEqual(rev_swapped["total"], rev_range["total"])

        # 發行商 '883' 修復為 'Shiravune'，且搜尋 Shiravune 與 拔作島 皆命中
        nukitashi = self.db.get_game_detail(self.conn, "2399220")
        self.assertIsNotNone(nukitashi)
        self.assertEqual(nukitashi["publisher"], "Shiravune")
        self.assertEqual(nukitashi["title_zh"], "拔作島")
        self.assertEqual(nukitashi["data_source"], "rss")
        self.assertEqual(
            nukitashi["steamdb_packages_url"], "https://steamdb.info/app/2399220/subs/"
        )
        self.assertEqual(
            nukitashi["steam_store_url"], "https://store.steampowered.com/app/2399220/"
        )

        shira_res = self.db.query_games(self.conn, mode="multi", q="Shiravune")
        self.assertEqual([i["id"] for i in shira_res["items"]], ["2399220"])
        zh_res = self.db.query_games(self.conn, mode="multi", q="拔作島")
        self.assertEqual([i["id"] for i in zh_res["items"]], ["2399220"])

        # 商店目錄補錄 Persona 4 Golden：data_source='catalog' 且保留 RSS 1094720 不被覆蓋
        p4g = self.db.get_game_detail(self.conn, "1113000_m")
        self.assertIsNotNone(p4g)
        self.assertEqual(p4g["data_source"], "catalog")
        self.assertFalse(p4g["is_dlc"])
        self.assertEqual(p4g["publisher"], "SEGA")
        self.assertEqual(p4g["developer"], "ATLUS")
        self.assertEqual(p4g["title_zh"], "女神異聞錄４ 黃金版")
        self.assertEqual(p4g["steamdb_packages_url"], "https://steamdb.info/app/1113000/subs/")

        clive = self.db.get_game_detail(self.conn, "1094720")
        self.assertEqual(clive["data_source"], "rss")
        self.assertFalse(clive["is_dlc"])
        self.assertEqual(clive["title"], "Clive 'N' Wrench")
        self.assertEqual(
            clive["image_url"],
            "https://www.indiegalacdn.com/store-img_game/games/medium/1094720.jpg",
        )

        # 非 Steam / 無有效 AppID 安全連結退回搜尋頁
        epic_game = self.db.get_game_detail(self.conn, "99001_us")
        self.assertIsNone(epic_game["steam_appid"])
        self.assertIsNone(epic_game["steam_store_url"])
        self.assertTrue(
            epic_game["steamdb_packages_url"].startswith("https://steamdb.info/search/?a=sub&q=")
        )
        self.assertEqual(epic_game["title"], "Heroes & Villains (US)")
        self.assertEqual(epic_game["region_lock_hint"], "US_SKU")
        self.assertEqual(epic_game["image_url"], "https://cdn.example.com/custom.jpg")

        # 排除鎖區與三幣別
        no_locked = self.db.query_games(self.conn, mode="multi", exclude_locked_sku=True)
        self.assertNotIn("99001_us", [i["id"] for i in no_locked["items"]])
        no_three = self.db.query_games(self.conn, mode="multi", exclude_three_currency=True)
        self.assertNotIn("00001_ig", [i["id"] for i in no_three["items"]])

        # 全部 10 種排序鍵皆可正常執行不報錯
        for sort_key in self.db.ALLOWED_SORTS:
            for order in ("asc", "desc"):
                sorted_res = self.db.query_games(
                    self.conn, mode="multi", sort=sort_key, order=order
                )
                self.assertGreater(sorted_res["total"], 0)

        # 幸運挑選（命中與空池）
        lucky = self.db.pick_lucky_game(self.conn, mode="multi", high_rated=True)
        self.assertIsNotNone(lucky)
        self.assertEqual(lucky["pool_size"], 3)
        self.assertIn(lucky["picked"]["id"], {"1094720", "2399220", "1113000_m"})
        self.assertIn("short_desc_zh", lucky["picked"])
        self.assertGreaterEqual(len(lucky["reel"]), 1)

        empty_lucky = self.db.pick_lucky_game(self.conn, mode="multi", q="no_such_title_xyz")
        self.assertIsNone(empty_lucky)

        exported = list(self.db.iter_export_rows(self.conn, mode="multi"))
        self.assertEqual(len(exported), 8)

    def test_watch_later_game_ids_filter_security_and_limits(self) -> None:
        """f) 驗證 db.py game_ids 篩選（多 ID、空清單 0 筆、三路徑、組合條件、防 SQL 注入與 500 上限）。"""
        # 1. 多 ID（預設多區、自訂幣別多區、單區三條 SQL 路徑）
        multi_res = self.db.query_games(
            self.conn, mode="multi", game_ids=["1094720", "2399220", "1094720"]
        )
        self.assertEqual(multi_res["total"], 2)
        self.assertEqual({i["id"] for i in multi_res["items"]}, {"1094720", "2399220"})

        custom_res = self.db.query_games(
            self.conn, mode="multi", currencies=["UAH", "TWD"], game_ids=["1094720", "2399220"]
        )
        self.assertEqual(custom_res["total"], 2)
        self.assertEqual({i["id"] for i in custom_res["items"]}, {"1094720", "2399220"})

        single_res = self.db.query_games(
            self.conn, mode="single", currency="UAH", game_ids=["1094720", "1067770"]
        )
        self.assertEqual(single_res["total"], 2)
        self.assertEqual({i["id"] for i in single_res["items"]}, {"1094720", "1067770"})

        # 2. 明確空清單安全回 0 筆
        for empty_ids in ([], "", " , "):
            empty_res = self.db.query_games(self.conn, mode="multi", game_ids=empty_ids)
            self.assertEqual(empty_res["total"], 0)
            self.assertEqual(empty_res["items"], [])

        # 3. 組合 content_type / nsfw_mode / price_trend
        combo_dlc = self.db.query_games(
            self.conn,
            mode="multi",
            game_ids=["1094720", "1067770"],
            content_type="dlc",
            nsfw_mode="sfw",
            price_trend="all",
        )
        self.assertEqual([i["id"] for i in combo_dlc["items"]], ["1067770"])

        # 4. pick_lucky_game 與 iter_export_rows 支援 game_ids
        lucky = self.db.pick_lucky_game(self.conn, mode="multi", game_ids=["1094720", "2399220"])
        self.assertIsNotNone(lucky)
        self.assertEqual(lucky["pool_size"], 2)
        self.assertIn(lucky["picked"]["id"], {"1094720", "2399220"})
        self.assertIsNone(self.db.pick_lucky_game(self.conn, mode="multi", game_ids=[]))

        exp_rows = list(self.db.iter_export_rows(self.conn, mode="multi", game_ids=["1094720", "2399220"]))
        self.assertEqual({r["id"] for r in exp_rows}, {"1094720", "2399220"})
        self.assertEqual(list(self.db.iter_export_rows(self.conn, mode="multi", game_ids=[])), [])

        # 5. 惡意 SQL 注入字串採參數化查詢安全防禦
        sqli_ids = ["1094720' OR '1'='1", "1094720; DROP TABLE games; --", "' UNION SELECT * FROM games --"]
        sqli_res = self.db.query_games(self.conn, mode="multi", game_ids=sqli_ids)
        self.assertEqual(sqli_res["total"], 0)
        self.assertEqual(
            int(self.conn.execute("SELECT COUNT(*) FROM games").fetchone()[0]),
            8,
            "SQL 注入嘗試不應破壞 games 資料表",
        )

        # 6. 超過 500 上限拋 ValueError
        over_limit = [f"fake_id_{i}" for i in range(self.db.MAX_GAME_IDS + 1)]
        with self.assertRaises(ValueError):
            self.db.query_games(self.conn, mode="multi", game_ids=over_limit)
        with self.assertRaises(ValueError):
            self.db.pick_lucky_game(self.conn, mode="multi", game_ids=over_limit)
        with self.assertRaises(ValueError):
            list(self.db.iter_export_rows(self.conn, mode="multi", game_ids=over_limit))


class TestRealDatabaseIntegration(unittest.TestCase):
    """驗證真實建庫產出 data/indiegala.db 的 v2.0 完整資料、搜尋、篩選與防呆回歸。"""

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

    def test_real_db_counts_catalog_and_meta(self) -> None:
        meta_payload = self.db.get_meta(self.conn)
        meta = meta_payload["meta"]
        currencies = meta_payload["currencies"]
        categories = meta_payload["categories"]

        self.assertGreaterEqual(int(meta["total_games"]), 13000, "含商店全目錄補錄應達 13,000+ 款")
        self.assertGreater(int(meta["base_games_count"]), 9000, "本體遊戲應 > 9,000 款")
        self.assertGreater(int(meta["dlc_games_count"]), 1500, "DLC 內容應 > 1,500 款")
        self.assertEqual(
            int(meta["base_games_count"]) + int(meta["dlc_games_count"]),
            int(meta["total_games"]),
            "base_games_count + dlc_games_count 必須等於 total_games",
        )
        self.assertGreaterEqual(int(meta["catalog_only_games"]), 3000, "商店補錄非 RSS 商品應 ≥ 3,000 款")
        self.assertIsInstance(meta["catalog_regions"], list)
        self.assertGreaterEqual(len(meta["catalog_regions"]), 1, "應至少有一個已掃描商店目錄地區")
        self.assertEqual(len(currencies), 109, "資料庫應包含完整 109 種幣別")
        self.assertGreater(int(meta["total_prices"]), 500000)
        self.assertGreater(float(meta["twd_rate"]), 20.0)
        self.assertGreaterEqual(int(meta["steam_enriched_games"]), 9000)
        self.assertGreaterEqual(int(meta["high_rated_games"]), 1500)

        # 驗證 categories 精選類型結構與 SVG icon key 合法性
        self.assertGreaterEqual(len(categories), 20)
        valid_icons = set(self.db.TAG_ICON_MAP.values()) | {"tag"}
        for cat in categories:
            self.assertIsInstance(cat["tag_id"], int)
            self.assertGreater(cat["tag_id"], 0)
            self.assertTrue(bool(cat["name"]))
            self.assertGreater(int(cat["count"]), 0)
            self.assertIn(cat["icon"], valid_icons)

        cur_by_code = {c["currency"]: c for c in currencies}
        self.assertFalse(bool(cur_by_code["RUB"]["default_selected"]))
        self.assertIsNone(cur_by_code["ZMK"]["usd_rate"])
        self.assertTrue(bool(cur_by_code["ZMK"]["is_anomaly_fx"]))

    def test_real_shiravune_publisher_fix_and_zh_search(self) -> None:
        """驗證 Shiravune 發行商數字 ID 修復（≥ 50 款）與繁中譯名搜尋。"""
        shira = self.db.query_games(self.conn, mode="multi", q="Shiravune", page_size=200)
        self.assertGreaterEqual(
            shira["total"], 50, f"q=Shiravune 應命中 ≥ 50 款，實際 {shira['total']}"
        )
        by_id = {i["id"]: i for i in shira["items"]}
        for gid in ("2399220", "2614070"):
            self.assertIn(gid, by_id, f"q=Shiravune 遺漏 {gid}")
            self.assertNotEqual(by_id[gid]["publisher"], "883")
            self.assertIn("shiravune", by_id[gid]["publisher"].lower())

        # 全庫不得殘留 publisher='883'
        rem_883 = self.conn.execute(
            "SELECT COUNT(*) FROM games WHERE publisher = '883'"
        ).fetchone()[0]
        self.assertEqual(rem_883, 0, "全庫不應再殘留未修復的 publisher='883'")

        # 繁中譯名搜尋驗證
        bug_fables = self.db.query_games(self.conn, mode="multi", q="蟲蟲寓言", page_size=50)
        self.assertIn("1082710", [i["id"] for i in bug_fables["items"]])

        war_mongrels = self.db.query_games(self.conn, mode="multi", q="被遺忘的我們", page_size=50)
        self.assertIn("1101790", [i["id"] for i in war_mongrels["items"]])

    def test_real_catalog_persona_enrichment(self) -> None:
        """驗證商店全目錄補齊：Persona 系列 ≥ 10 款、data_source='catalog' 與 Steam/SteamDB 欄位。"""
        persona = self.db.query_games(self.conn, mode="multi", q="Persona", page_size=100)
        self.assertGreaterEqual(
            persona["total"], 10, f"q=Persona 應命中 ≥ 10 款，實際 {persona['total']}"
        )
        by_id = {i["id"]: i for i in persona["items"]}
        for gid, appid in (("1113000_m", 1113000), ("1382330_m", 1382330)):
            self.assertIn(gid, by_id, f"q=Persona 遺漏 {gid}")
            row = by_id[gid]
            self.assertEqual(row["data_source"], "catalog")
            self.assertEqual(row["steam_appid"], appid)
            self.assertIsNotNone(row["steam_positive_pct"])
            self.assertGreater(int(row["steam_review_count"]), 0)
            self.assertEqual(
                row["steamdb_packages_url"], f"https://steamdb.info/app/{appid}/subs/"
            )

        zh_persona = self.db.query_games(self.conn, mode="multi", q="女神異聞錄", page_size=50)
        self.assertGreaterEqual(zh_persona["total"], 5)

    def test_real_steamdb_package_links(self) -> None:
        """驗證有效 Steam AppID 回傳 /app/<appid>/subs/，無效/非 Steam 安全退回搜尋頁。"""
        for gid in ("1094720", "2399220"):
            detail = self.db.get_game_detail(self.conn, gid)
            self.assertIsNotNone(detail)
            self.assertEqual(detail["steam_appid"], int(gid))
            self.assertEqual(
                detail["steamdb_packages_url"], f"https://steamdb.info/app/{gid}/subs/"
            )
            self.assertEqual(
                detail["steam_store_url"], f"https://store.steampowered.com/app/{gid}/"
            )

        non_steam_rows = self.conn.execute(
            "SELECT id FROM games WHERE steam_appid IS NULL LIMIT 5"
        ).fetchall()
        self.assertGreater(len(non_steam_rows), 0)
        for row in non_steam_rows:
            detail = self.db.get_game_detail(self.conn, row["id"])
            self.assertIsNotNone(detail)
            self.assertIsNone(detail["steam_store_url"])
            self.assertTrue(
                detail["steamdb_packages_url"].startswith("https://steamdb.info/search/?a=sub&q="),
                f"無有效 AppID 商品 {row['id']} 應退回安全 SteamDB 搜尋連結，實際：{detail['steamdb_packages_url']}",
            )

    def test_real_dual_range_filters_strict_bounds(self) -> None:
        """驗證雙頭拉桿區間篩選：min_ratio/max_ratio 與 min_usd/max_usd 嚴格閉區間。"""
        ratio_res = self.db.query_games(
            self.conn, mode="multi", min_ratio=0.25, max_ratio=0.35, page_size=200
        )
        self.assertGreater(ratio_res["total"], 0)
        for item in ratio_res["items"]:
            self.assertGreaterEqual(float(item["ratio"]), 0.25)
            self.assertLessEqual(float(item["ratio"]), 0.35)

        usd_res = self.db.query_games(
            self.conn, mode="multi", min_usd=10.0, max_usd=30.0, page_size=200
        )
        self.assertGreater(usd_res["total"], 0)
        for item in usd_res["items"]:
            self.assertGreaterEqual(float(item["usd_final"]), 10.0)
            self.assertLessEqual(float(item["usd_final"]), 30.0)

        # 上下限反傳應自動正規化交換
        swapped = self.db.query_games(
            self.conn, mode="multi", min_ratio=0.35, max_ratio=0.25, page_size=20
        )
        self.assertEqual(swapped["total"], ratio_res["total"])

    def test_real_v21_positive_reviews_ranges_and_dlc_filter(self) -> None:
        """驗證 v2.1 好評率雙向區間、評論數雙向區間與雙源本體/DLC 精準篩選。"""
        # 1. 好評率雙向區間 [70, 85] 與反向交換
        pct_res = self.db.query_games(
            self.conn, mode="multi", min_positive_pct=70, max_positive_pct=85, page_size=100
        )
        self.assertGreater(pct_res["total"], 100)
        for item in pct_res["items"]:
            self.assertIsNotNone(item["steam_positive_pct"])
            self.assertGreaterEqual(int(item["steam_positive_pct"]), 70)
            self.assertLessEqual(int(item["steam_positive_pct"]), 85)
        pct_swapped = self.db.query_games(
            self.conn, mode="multi", min_positive_pct=85, max_positive_pct=70, page_size=10
        )
        self.assertEqual(pct_swapped["total"], pct_res["total"])

        # 2. 評論數雙向區間 [50, 500] 與僅設 max_reviews=200（須含 steam_appid）
        rev_res = self.db.query_games(
            self.conn, mode="multi", min_reviews=50, max_reviews=500, page_size=100
        )
        self.assertGreater(rev_res["total"], 100)
        for item in rev_res["items"]:
            self.assertIsNotNone(item["steam_appid"])
            self.assertGreaterEqual(int(item["steam_review_count"]), 50)
            self.assertLessEqual(int(item["steam_review_count"]), 500)
        rev_swapped = self.db.query_games(
            self.conn, mode="multi", min_reviews=500, max_reviews=50, page_size=10
        )
        self.assertEqual(rev_swapped["total"], rev_res["total"])

        max_rev_only = self.db.query_games(
            self.conn, mode="multi", max_reviews=200, page_size=100
        )
        self.assertGreater(max_rev_only["total"], 100)
        for item in max_rev_only["items"]:
            self.assertIsNotNone(item["steam_appid"])
            self.assertLessEqual(int(item["steam_review_count"]), 200)

        # 3. 本體 / DLC 精準篩選與指定樣本驗證
        for dlc_id in ("1067770", "1004916"):
            detail = self.db.get_game_detail(self.conn, dlc_id)
            self.assertIsNotNone(detail, f"實庫缺少 DLC 樣本 {dlc_id}")
            self.assertTrue(detail["is_dlc"], f"{dlc_id} 應為 DLC (is_dlc=True)")
        for base_id in ("1094720", "1113000_m"):
            detail = self.db.get_game_detail(self.conn, base_id)
            self.assertIsNotNone(detail, f"實庫缺少本體樣本 {base_id}")
            self.assertFalse(detail["is_dlc"], f"{base_id} 應為本體 (is_dlc=False)")

        dlc_res = self.db.query_games(self.conn, mode="multi", content_type="dlc", page_size=100)
        self.assertGreater(dlc_res["total"], 1000)
        for item in dlc_res["items"]:
            self.assertTrue(item["is_dlc"])

        game_res = self.db.query_games(self.conn, mode="multi", content_type="game", page_size=100)
        self.assertGreater(game_res["total"], 5000)
        for item in game_res["items"]:
            self.assertFalse(item["is_dlc"])

    def test_real_high_rated_sorts_tags_and_lucky(self) -> None:
        """驗證高評價推薦、排序（review_pct/value_score）、類型標籤與幸運挑選。"""
        hr_res = self.db.query_games(
            self.conn, mode="multi", high_rated=True, sort="review_pct", order="desc", page_size=100
        )
        self.assertGreater(hr_res["total"], 100)
        pcts = []
        for item in hr_res["items"]:
            self.assertIsNotNone(item["steam_positive_pct"])
            self.assertGreaterEqual(int(item["steam_positive_pct"]), 85)
            self.assertGreaterEqual(int(item["steam_review_count"]), 100)
            pcts.append(int(item["steam_positive_pct"]))
        self.assertEqual(pcts, sorted(pcts, reverse=True))

        val_res = self.db.query_games(
            self.conn, mode="multi", high_rated=True, sort="value_score", order="desc", page_size=50
        )
        self.assertGreater(val_res["total"], 0)
        self.assertIsNotNone(val_res["items"][0]["steam_positive_pct"])

        # 類型標籤單選與交集篩選
        categories = self.db.get_meta(self.conn)["categories"]
        tag_id = int(categories[0]["tag_id"])
        tagged = self.db.query_games(self.conn, mode="multi", tags=[tag_id], page_size=30)
        self.assertGreater(tagged["total"], 0)
        for item in tagged["items"][:10]:
            has_tag = self.conn.execute(
                "SELECT 1 FROM game_tags WHERE game_id = ? AND tag_id = ?",
                (item["id"], tag_id),
            ).fetchone()
            self.assertIsNotNone(has_tag, f"遊戲 {item['id']} 缺少篩選的 tag_id={tag_id}")

        # 幸運挑選 pool_size 必須與 query_games total 一致
        lucky = self.db.pick_lucky_game(self.conn, mode="multi", high_rated=True, max_ratio=0.5)
        expected_pool = self.db.query_games(
            self.conn, mode="multi", high_rated=True, max_ratio=0.5, page_size=1
        )["total"]
        self.assertIsNotNone(lucky)
        self.assertEqual(lucky["pool_size"], expected_pool)
        self.assertGreater(len(lucky["reel"]), 0)
        self.assertLessEqual(len(lucky["reel"]), 12)

        self.assertIsNone(
            self.db.pick_lucky_game(self.conn, mode="multi", q="__nonexistent_lucky_pool_99999__")
        )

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

        for tricky_q in ("Clive 'N' Wrench", "OR NOT AND", "foo:bar", '"unclosed', "C++", "***"):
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
    """啟動真實 server.py 程序進行端到端 v2.0 HTTP API、CSV 與資安驗證。"""

    proc: subprocess.Popen | None = None
    _log_file: Any = None
    port: int = 0
    base_url: str = ""

    @classmethod
    def setUpClass(cls) -> None:
        if not REAL_DB_PATH.is_file():
            raise AssertionError(f"找不到真實資料庫 {REAL_DB_PATH}")
        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        # 導向暫存檔而非 PIPE，避免 Windows 4KB pipe buffer 在多請求下塞滿導致子行程死鎖
        cls._log_file = tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace")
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
            stdout=cls._log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.time() + 10.0
        last_err: Exception | None = None
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                cls._log_file.seek(0)
                logs = cls._log_file.read()
                cls._stop_server()
                raise AssertionError(
                    f"server.py 提早退出 (rc={cls.proc.returncode if cls.proc else '?'})\nLOGS:\n{logs}"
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
        if cls.proc is not None:
            if cls.proc.poll() is None:
                cls.proc.terminate()
                try:
                    cls.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    cls.proc.kill()
                    cls.proc.wait(timeout=5)
            cls.proc = None
        if cls._log_file is not None:
            cls._log_file.close()
            cls._log_file = None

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

    def test_api_meta_v2(self) -> None:
        status, headers, data = self._get_json("/api/meta")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("content-type", ""))
        self.assertEqual(headers.get("cache-control"), "no-store")
        self.assertEqual(len(data["currencies"]), 109)
        rub = next(c for c in data["currencies"] if c["currency"] == "RUB")
        self.assertFalse(bool(rub["default_selected"]))

        meta = data["meta"]
        self.assertGreaterEqual(int(meta["total_games"]), 13000)
        self.assertGreater(int(meta["base_games_count"]), 9000)
        self.assertGreater(int(meta["dlc_games_count"]), 1500)
        self.assertEqual(
            int(meta["base_games_count"]) + int(meta["dlc_games_count"]),
            int(meta["total_games"]),
        )
        self.assertGreaterEqual(int(meta["catalog_only_games"]), 3000)
        self.assertIsInstance(meta["catalog_regions"], list)
        self.assertGreaterEqual(len(meta["catalog_regions"]), 1)
        self.assertGreaterEqual(int(meta["steam_enriched_games"]), 9000)
        self.assertGreaterEqual(int(meta["high_rated_games"]), 1500)
        self.assertIsInstance(data.get("categories"), list)
        self.assertGreaterEqual(len(data["categories"]), 20)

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

    def test_api_games_v2_search_ranges_ratings_and_tags(self) -> None:
        # 1. Shiravune & 繁中譯名 & Persona 商店補錄
        st, _, shira = self._get_json("/api/games?q=Shiravune&page_size=200")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(shira["total"], 50)
        shira_by_id = {i["id"]: i for i in shira["items"]}
        self.assertIn("2399220", shira_by_id)
        self.assertIn("2614070", shira_by_id)
        self.assertNotEqual(shira_by_id["2399220"]["publisher"], "883")

        st, _, zh_bug = self._get_json(f"/api/games?{urlencode({'q': '蟲蟲寓言'})}")
        self.assertEqual(st, 200)
        self.assertIn("1082710", [i["id"] for i in zh_bug["items"]])

        st, _, persona = self._get_json("/api/games?q=Persona&page_size=100")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(persona["total"], 10)
        p_by_id = {i["id"]: i for i in persona["items"]}
        self.assertIn("1113000_m", p_by_id)
        self.assertIn("1382330_m", p_by_id)
        self.assertEqual(p_by_id["1113000_m"]["data_source"], "catalog")
        self.assertEqual(
            p_by_id["1113000_m"]["steamdb_packages_url"],
            "https://steamdb.info/app/1113000/subs/",
        )

        # 2. 雙頭拉桿區間篩選（嚴格閉區間）
        st, _, ratio_data = self._get_json(
            "/api/games?min_ratio=0.25&max_ratio=0.35&page_size=100"
        )
        self.assertEqual(st, 200)
        self.assertGreater(ratio_data["total"], 0)
        for item in ratio_data["items"]:
            self.assertGreaterEqual(float(item["ratio"]), 0.25)
            self.assertLessEqual(float(item["ratio"]), 0.35)

        st, _, usd_data = self._get_json("/api/games?min_usd=10&max_usd=30&page_size=100")
        self.assertEqual(st, 200)
        self.assertGreater(usd_data["total"], 0)
        for item in usd_data["items"]:
            self.assertGreaterEqual(float(item["usd_final"]), 10.0)
            self.assertLessEqual(float(item["usd_final"]), 30.0)

        # 3. 高評價推薦與排序（review_pct / value_score）
        st, _, hr_data = self._get_json(
            "/api/games?high_rated=1&sort=review_pct&order=desc&page_size=50"
        )
        self.assertEqual(st, 200)
        self.assertGreater(hr_data["total"], 0)
        for item in hr_data["items"]:
            self.assertGreaterEqual(int(item["steam_positive_pct"]), 85)
            self.assertGreaterEqual(int(item["steam_review_count"]), 100)

        st, _, val_data = self._get_json(
            "/api/games?high_rated=1&sort=value_score&order=desc&page_size=20"
        )
        self.assertEqual(st, 200)
        self.assertGreater(val_data["total"], 0)

        # 4. 類型分類篩選
        _, _, meta_data = self._get_json("/api/meta")
        first_tag = meta_data["categories"][0]["tag_id"]
        st, _, tag_data = self._get_json(f"/api/games?tags={first_tag}&page_size=20")
        self.assertEqual(st, 200)
        self.assertGreater(tag_data["total"], 0)

        # 5. v2.1 好評率雙向區間、評論數雙向區間與本體/DLC 篩選
        st, _, pct_data = self._get_json(
            "/api/games?min_positive_pct=70&max_positive_pct=85&page_size=50"
        )
        self.assertEqual(st, 200)
        self.assertGreater(pct_data["total"], 0)
        for item in pct_data["items"]:
            self.assertGreaterEqual(int(item["steam_positive_pct"]), 70)
            self.assertLessEqual(int(item["steam_positive_pct"]), 85)

        st, _, rev_data = self._get_json("/api/games?min_reviews=50&max_reviews=500&page_size=50")
        self.assertEqual(st, 200)
        self.assertGreater(rev_data["total"], 0)
        for item in rev_data["items"]:
            self.assertIsNotNone(item["steam_appid"])
            self.assertGreaterEqual(int(item["steam_review_count"]), 50)
            self.assertLessEqual(int(item["steam_review_count"]), 500)

        st, _, dlc_data = self._get_json("/api/games?content_type=dlc&page_size=50")
        self.assertEqual(st, 200)
        self.assertGreater(dlc_data["total"], 1000)
        self.assertTrue(all(item["is_dlc"] for item in dlc_data["items"]))

        st, _, base_data = self._get_json("/api/games?content_type=game&page_size=50")
        self.assertEqual(st, 200)
        self.assertGreater(base_data["total"], 5000)
        self.assertTrue(all(not item["is_dlc"] for item in base_data["items"]))

    def test_api_lucky_hit_and_empty(self) -> None:
        """驗證 GET /api/lucky 命中池（含 DLC 篩選）與空池皆正常回傳 200 OK。"""
        st, headers, hit = self._get_json("/api/lucky?high_rated=1&max_ratio=0.5")
        self.assertEqual(st, 200)
        self.assertEqual(headers.get("cache-control"), "no-store")
        self.assertGreater(int(hit["pool_size"]), 0)
        self.assertIsInstance(hit["picked"], dict)
        self.assertIn("steamdb_packages_url", hit["picked"])
        self.assertIn("data_source", hit["picked"])
        self.assertIn("is_dlc", hit["picked"])
        self.assertIsInstance(hit["reel"], list)
        self.assertGreater(len(hit["reel"]), 0)
        self.assertLessEqual(len(hit["reel"]), 12)

        st_dlc, _, hit_dlc = self._get_json("/api/lucky?content_type=dlc")
        self.assertEqual(st_dlc, 200)
        self.assertGreater(int(hit_dlc["pool_size"]), 0)
        self.assertTrue(hit_dlc["picked"]["is_dlc"])

        st_empty, _, empty = self._get_json("/api/lucky?q=__no_matching_game_999999__")
        self.assertEqual(st_empty, 200)
        self.assertEqual(int(empty["pool_size"]), 0)
        self.assertIsNone(empty["picked"])
        self.assertEqual(empty["reel"], [])

    def test_api_game_detail_and_error_handling(self) -> None:
        status, _, detail = self._get_json("/api/games/1094720")
        self.assertEqual(status, 200)
        self.assertEqual(detail["id"], "1094720")
        self.assertEqual(detail["title"], "Clive 'N' Wrench")
        self.assertFalse(detail["is_dlc"])
        self.assertEqual(detail["steamdb_packages_url"], "https://steamdb.info/app/1094720/subs/")
        self.assertIsInstance(detail["prices"], list)
        self.assertGreaterEqual(len(detail["prices"]), 100)

        st_dlc, _, dlc_detail = self._get_json("/api/games/1067770")
        self.assertEqual(st_dlc, 200)
        self.assertTrue(dlc_detail["is_dlc"])

        st_p4, _, p4_detail = self._get_json("/api/games/1113000_m")
        self.assertEqual(st_p4, 200)
        self.assertEqual(p4_detail["data_source"], "catalog")
        self.assertFalse(p4_detail["is_dlc"])
        self.assertEqual(
            p4_detail["steamdb_packages_url"], "https://steamdb.info/app/1113000/subs/"
        )

        status_404, _, err_404 = self._get_json("/api/games/__does_not_exist_999__")
        self.assertEqual(status_404, 404)
        self.assertIn("error", err_404)

        for bad_url in (
            "/api/games?page=not_int",
            "/api/games?sort=DROP_TABLE",
            "/api/games?min_ratio=-0.1",
            "/api/games?min_ratio=not_float",
            "/api/games?min_positive_pct=101",
            "/api/games?max_positive_pct=120",
            "/api/games?min_reviews=-1",
            "/api/games?max_reviews=-5",
            "/api/games?content_type=invalid",
            "/api/games?nsfw_mode=invalid",
            "/api/games?price_trend=invalid",
            "/api/games?tags=abc",
            "/api/games?tags=0",
            "/api/lucky?tags=-5",
            "/api/lucky?content_type=bad",
            "/api/lucky?nsfw_mode=bad",
            "/api/lucky?price_trend=bad",
        ):
            st_bad, _, err_body = self._get_json(bad_url)
            self.assertEqual(st_bad, 400, f"{bad_url} 應回 400，實際 {st_bad}")
            self.assertIn("error", err_body)

    def test_api_nsfw_mode_price_trend_sort_and_detail_history(self) -> None:
        """驗證 server.py 新增之 nsfw_mode、price_trend、price_drop_pct 排序與詳情 price_history。"""
        st_all, _, res_all = self._get_json("/api/games?nsfw_mode=all&page_size=1")
        st_sfw, _, res_sfw = self._get_json("/api/games?nsfw_mode=sfw&page_size=20")
        st_nsfw, _, res_nsfw = self._get_json("/api/games?nsfw_mode=nsfw&page_size=20")
        self.assertEqual((st_all, st_sfw, st_nsfw), (200, 200, 200))
        self.assertGreater(res_sfw["total"], 10000)
        self.assertGreater(res_nsfw["total"], 100)
        self.assertEqual(res_sfw["total"] + res_nsfw["total"], res_all["total"])
        self.assertTrue(all(not item["is_nsfw"] for item in res_sfw["items"]))
        self.assertTrue(all(item["is_nsfw"] for item in res_nsfw["items"]))

        for trend in ("all", "any_drop", "new_low", "dropped", "at_low"):
            st_t, _, res_t = self._get_json(f"/api/games?price_trend={trend}&page_size=10")
            self.assertEqual(st_t, 200, f"price_trend={trend} 應回 200")
            self.assertIsInstance(res_t["items"], list)

        st_sort, _, res_sort = self._get_json("/api/games?sort=price_drop_pct&order=desc&page_size=20")
        self.assertEqual(st_sort, 200)
        drops = [float(item["price_drop_pct"]) for item in res_sort["items"]]
        self.assertEqual(drops, sorted(drops, reverse=True))

        st_d, _, detail = self._get_json("/api/games/1094720")
        self.assertEqual(st_d, 200)
        self.assertIn("is_nsfw", detail)
        self.assertIn("hist_low_usd", detail)
        self.assertIn("hist_status", detail)
        self.assertIsInstance(detail.get("price_history"), dict)
        ph = detail["price_history"]
        self.assertGreaterEqual(int(ph["tracked_days"]), 1)
        self.assertIsInstance(ph["points"], list)
        self.assertGreaterEqual(len(ph["points"]), 1)

    def test_api_export_csv_bom_and_v2_columns(self) -> None:
        status, headers, raw = self._get_raw(
            "/api/export.csv?mode=single&currency=UAH&max_ratio=0.35"
        )
        self.assertEqual(status, 200)
        self.assertIn("text/csv", headers.get("content-type", ""))
        self.assertIn("indiegala_prices.csv", headers.get("content-disposition", ""))
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "CSV 必須以 UTF-8 BOM (EF BB BF) 開頭")

        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        fieldnames = set(reader.fieldnames or [])
        required_v2_cols = {
            "商品ID",
            "遊戲名稱",
            "繁中譯名",
            "發行商",
            "開發商",
            "Steam好評率(%)",
            "Steam評論數",
            "Steam評價",
            "類型標籤",
            "內容類型",
            "分級(SFW/NSFW)",
            "歷史最低(USD)",
            "史低幣別",
            "史低日期",
            "價格動態",
            "今日降幅(%)",
            "SteamDB Packages連結",
            "資料來源",
        }
        self.assertTrue(
            required_v2_cols.issubset(fieldnames),
            f"CSV 缺少必要欄位：{required_v2_cols - fieldnames}",
        )

        rows = list(reader)
        self.assertGreaterEqual(len(rows), 3)
        ids = {r["商品ID"] for r in rows}
        self.assertTrue({"1094720", "1101790", "1082710"}.issubset(ids))
        clive_row = next(r for r in rows if r["商品ID"] == "1094720")
        self.assertEqual(clive_row["內容類型"], "本體")
        self.assertEqual(clive_row["分級(SFW/NSFW)"], "SFW")
        self.assertTrue(bool(clive_row["歷史最低(USD)"]))
        self.assertTrue(bool(clive_row["史低日期"]))

        # 驗證商店補錄商品匯出之資料來源欄位為 catalog 且內容類型為本體
        st_p, _, raw_p = self._get_raw("/api/export.csv?q=Persona")
        self.assertEqual(st_p, 200)
        p_rows = list(csv.DictReader(io.StringIO(raw_p.decode("utf-8-sig"))))
        p4_row = next(r for r in p_rows if r["商品ID"] == "1113000_m")
        self.assertEqual(p4_row["資料來源"], "catalog")
        self.assertEqual(p4_row["內容類型"], "本體")
        self.assertEqual(
            p4_row["SteamDB Packages連結"], "https://steamdb.info/app/1113000/subs/"
        )

        # 驗證 DLC 商品匯出之內容類型欄位為 DLC
        st_d, _, raw_d = self._get_raw("/api/export.csv?q=1067770")
        self.assertEqual(st_d, 200)
        d_rows = list(csv.DictReader(io.StringIO(raw_d.decode("utf-8-sig"))))
        dlc_row = next(r for r in d_rows if r["商品ID"] == "1067770")
        self.assertEqual(dlc_row["內容類型"], "DLC")

    def test_api_watch_later_ids_filter_lucky_csv_and_limits(self) -> None:
        """驗證 /api/games、/api/lucky、/api/export.csv 的 ids / watch_later_empty / page_size=500 與 500 上限 400 防護。"""
        # 1. 多 ID + page_size=500 即時拉取
        st, _, res = self._get_json("/api/games?ids=1094720,1082710,1067770&page_size=500")
        self.assertEqual(st, 200)
        self.assertEqual(res["total"], 3)
        self.assertEqual(res["page_size"], 500)
        self.assertEqual({i["id"] for i in res["items"]}, {"1094720", "1082710", "1067770"})

        # 2. 明確傳空 ids= 或 watch_later_empty=1 皆安全回 0 筆
        for empty_q in ("/api/games?ids=", "/api/games?ids=,,", "/api/games?watch_later_empty=1"):
            st_e, _, res_e = self._get_json(empty_q)
            self.assertEqual(st_e, 200, f"{empty_q} 應回 200")
            self.assertEqual(res_e["total"], 0)
            self.assertEqual(res_e["items"], [])

        # 3. 組合 nsfw_mode 與 price_trend
        st_combo, _, res_combo = self._get_json(
            "/api/games?ids=1094720,1067770&content_type=game&nsfw_mode=sfw&price_trend=all"
        )
        self.assertEqual(st_combo, 200)
        self.assertEqual([i["id"] for i in res_combo["items"]], ["1094720"])

        # 4. 含 SQL 注入字串安全參數化回 0 筆
        sqli_qs = urlencode({"ids": "1094720' OR '1'='1,1;DROP TABLE games;--"})
        st_sqli, _, res_sqli = self._get_json(f"/api/games?{sqli_qs}")
        self.assertEqual(st_sqli, 200)
        self.assertEqual(res_sqli["total"], 0)

        # 5. /api/lucky 與 /api/export.csv 聯動 ids / watch_later_empty
        st_lk, _, res_lk = self._get_json("/api/lucky?ids=1094720,1082710")
        self.assertEqual(st_lk, 200)
        self.assertEqual(res_lk["pool_size"], 2)
        self.assertIn(res_lk["picked"]["id"], {"1094720", "1082710"})

        st_lk_empty, _, res_lk_empty = self._get_json("/api/lucky?watch_later_empty=1")
        self.assertEqual(st_lk_empty, 200)
        self.assertEqual(res_lk_empty["pool_size"], 0)
        self.assertIsNone(res_lk_empty["picked"])

        st_csv, _, raw_csv = self._get_raw("/api/export.csv?ids=1094720,1082710")
        self.assertEqual(st_csv, 200)
        self.assertTrue(raw_csv.startswith(b"\xef\xbb\xbf"))
        csv_rows = list(csv.DictReader(io.StringIO(raw_csv.decode("utf-8-sig"))))
        self.assertEqual({r["商品ID"] for r in csv_rows}, {"1094720", "1082710"})

        st_csv_e, _, raw_csv_e = self._get_raw("/api/export.csv?ids=")
        self.assertEqual(st_csv_e, 200)
        self.assertEqual(list(csv.DictReader(io.StringIO(raw_csv_e.decode("utf-8-sig")))), [])

        # 6. 超過 500 個 ID 回 400 Bad Request 繁中錯誤訊息
        too_many_ids = ",".join(f"id_{i}" for i in range(501))
        for endpoint in ("/api/games", "/api/lucky", "/api/export.csv"):
            st_400, _, err_400 = self._get_json(f"{endpoint}?ids={too_many_ids}")
            self.assertEqual(st_400, 400, f"{endpoint} 超過 500 個 ID 應回 400")
            self.assertEqual(err_400.get("error"), "bad_request")
            self.assertIn("500", err_400.get("message", ""))

    def test_static_files_and_path_traversal_protection(self) -> None:
        for path, expected_mime in (
            ("/", "text/html"),
            ("/style.css", "text/css"),
            ("/app.js", "javascript"),
            ("/favicon.svg", "image/svg+xml"),
            ("/static/style.css", "text/css"),
            ("/static/favicon.svg", "image/svg+xml"),
        ):
            status, headers, body = self._get_raw(path)
            self.assertEqual(status, 200, f"靜態資源 {path} 應回 200")
            self.assertIn(expected_mime, headers.get("content-type", "").lower())
            self.assertGreater(len(body), 0)
            if path.endswith("favicon.svg"):
                self.assertIn(b"<svg", body)
                self.assertIn(b'viewBox="0 0 64 64"', body)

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

    def test_server_perf_cache_connection_close_and_gzip(self) -> None:
        """驗證反向 DNS 停用、Connection: close、/api/meta 指紋快取自動失效與靜態檔 gzip。"""
        import gzip  # noqa: PLC0415
        import sqlite3  # noqa: PLC0415
        from unittest import mock  # noqa: PLC0415

        import server  # noqa: PLC0415

        # 1. 所有回應（API、靜態檔、CSV）皆回傳 Connection: close
        _, meta_headers, _ = self._get_json("/api/meta")
        self.assertEqual(meta_headers.get("connection", "").lower(), "close")
        _, csv_headers, _ = self._get_raw("/api/export.csv?q=1094720")
        self.assertEqual(csv_headers.get("connection", "").lower(), "close")

        # 2. 靜態檔支援 Accept-Encoding: gzip（> 1KB 壓縮並附 Content-Encoding / Vary），且 q=0 不壓縮
        for path, fname in (("/", "index.html"), ("/style.css", "style.css"), ("/app.js", "app.js")):
            disk_bytes = (STATIC_DIR / fname).read_bytes()
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            try:
                conn.request("GET", path, headers={"Accept-Encoding": "gzip, deflate, br"})
                resp = conn.getresponse()
                gz_body = resp.read()
                hdrs = {k.lower(): v for k, v in resp.getheaders()}
            finally:
                conn.close()
            self.assertEqual(resp.status, 200)
            self.assertEqual(hdrs.get("content-encoding"), "gzip")
            self.assertIn("accept-encoding", hdrs.get("vary", "").lower())
            self.assertEqual(hdrs.get("connection", "").lower(), "close")
            self.assertLess(len(gz_body), len(disk_bytes))
            self.assertEqual(gzip.decompress(gz_body), disk_bytes)

        self.assertFalse(server.accepts_gzip("gzip;q=0"))
        self.assertTrue(server.accepts_gzip("deflate, gzip;q=0.8"))

        # 3. 驗證 server_bind 與 address_string 絕不呼叫 socket.getfqdn，且 get_cached_meta 隨 DB/-wal 自動失效
        with tempfile.TemporaryDirectory(prefix="ig_meta_cache_") as td:
            tmp_dir = Path(td)
            tmp_db = _build_temp_db_via_fetch_data(
                tmp_dir,
                SYNTHETIC_RSS_XML,
                SAMPLE_FX_DATA,
                steam_meta=SAMPLE_STEAM_META,
                steam_tags=SAMPLE_STEAM_TAGS,
            )
            tiny_dir = tmp_dir / "static"
            tiny_dir.mkdir(parents=True, exist_ok=True)
            tiny_file = tiny_dir / "tiny.txt"
            tiny_file.write_text("hello", encoding="utf-8")

            with mock.patch("socket.getfqdn", side_effect=AssertionError("不可呼叫 getfqdn")):
                httpd = server.PriceCompareHTTPServer(
                    ("127.0.0.1", 0), db_path=tmp_db, static_dir=tiny_dir
                )
            try:
                dummy_handler = object.__new__(server.PriceCompareHandler)
                dummy_handler.client_address = ("127.0.0.1", 54321)
                with mock.patch("socket.getfqdn", side_effect=AssertionError("不可呼叫 getfqdn")):
                    self.assertEqual(dummy_handler.address_string(), "127.0.0.1")

                # 小於 1KB 檔案不啟用 gzip
                tiny_data, is_gz = httpd.get_static_asset(tiny_file, want_gzip=True)
                self.assertFalse(is_gz)
                self.assertEqual(tiny_data, b"hello")

                # 首次載入與快取命中
                first_meta = httpd.get_cached_meta()
                t0 = time.perf_counter()
                second_meta = httpd.get_cached_meta()
                hit_ms = (time.perf_counter() - t0) * 1000.0
                self.assertIs(first_meta, second_meta, "DB 未變時應命中進程內快取")
                self.assertLess(hit_ms, 5.0, f"快取命中耗時過長：{hit_ms:.2f}ms")

                # 修改暫存 DB（產生 DB 或 -wal 指紋異動）後立即自動刷新
                conn_w = sqlite3.connect(str(tmp_db))
                try:
                    conn_w.execute("PRAGMA journal_mode = WAL;")
                    conn_w.execute(
                        "INSERT OR REPLACE INTO meta(key, value) VALUES ('fetched_at', ?)",
                        ("2099-01-01T00:00:00Z",),
                    )
                    conn_w.commit()
                finally:
                    conn_w.close()

                refreshed_meta = httpd.get_cached_meta()
                self.assertIsNot(refreshed_meta, first_meta)
                self.assertEqual(refreshed_meta["meta"]["fetched_at"], "2099-01-01T00:00:00Z")
            finally:
                httpd.server_close()


class TestFrontendModernWebCompliance(unittest.TestCase):
    """驗證 static/index.html、style.css、app.js 的 v2.0 現代規範、純 SVG 美術、Liquid Glass 與 XSS 防護。"""

    def setUp(self) -> None:
        self.index_path = STATIC_DIR / "index.html"
        self.css_path = STATIC_DIR / "style.css"
        self.js_path = STATIC_DIR / "app.js"
        self.i18n_path = STATIC_DIR / "i18n.js"
        for p in (self.index_path, self.css_path, self.js_path, self.i18n_path):
            self.assertTrue(p.is_file(), f"缺少前端檔案：{p}")
        self.html = self.index_path.read_text(encoding="utf-8")
        self.html_no_comments = re.sub(r"<!--.*?-->", "", self.html, flags=re.DOTALL)
        self.css = self.css_path.read_text(encoding="utf-8")
        self.css_no_comments = re.sub(r"/\*.*?\*/", "", self.css, flags=re.DOTALL)
        self.js = self.js_path.read_text(encoding="utf-8")
        self.i18n_js = self.i18n_path.read_text(encoding="utf-8")

    def test_html_modern_standards_svg_sprite_and_offline(self) -> None:
        # <meta name="color-scheme" content="light dark">
        self.assertRegex(
            self.html_no_comments,
            r'<meta\b[^>]*name=["\']color-scheme["\'][^>]*content=["\']light dark["\']',
        )
        # sortable-table 容器與語意標籤
        self.assertIn('role="region"', self.html_no_comments)
        self.assertIn('tabindex="0"', self.html_no_comments)
        self.assertIn("<caption", self.html_no_comments)
        self.assertIn('role="status"', self.html_no_comments)
        self.assertRegex(self.html_no_comments, r'<button\b[^>]*command=["\']--sort["\']')
        self.assertRegex(self.html_no_comments, r'<button\b[^>]*commandfor=["\'][^"\']+["\']')

        # 三個原生 dialog（詳情、幸運挑選、稍後觀看）+ closedby="any" + aria-labelledby
        dialogs = re.findall(r"<dialog\b[^>]*>", self.html_no_comments)
        self.assertGreaterEqual(len(dialogs), 3, "應包含詳情、幸運挑選與稍後觀看三個原生 <dialog>")
        for dlg in dialogs:
            self.assertRegex(dlg, r'closedby=["\']any["\']')
            self.assertRegex(dlg, r'aria-labelledby=["\'][^"\']+["\']')

        # 稍後觀看入口、管理彈窗、高評價推薦卡片區、多語言與本地地區選擇器檢核
        for wl_token in (
            'id="btn-watch-later"',
            'id="watch-later-badge"',
            'id="watch-later-drop-dot"',
            'id="watch-later-dialog"',
            'id="detail-bookmark-btn"',
            'id="lucky-bookmark-btn"',
            'id="high-rated-showcase"',
            'id="high-rated-cards"',
            'id="glass-toast"',
            'id="wl-filter-main-btn"',
            'id="wl-export-json-btn"',
            'id="wl-import-json-btn"',
            'id="wl-export-csv-btn"',
            'id="wl-clear-all-btn"',
            'id="lang-select"',
            'id="user-region-select"',
            'id="display-currency-local-btn"',
            'id="home-col-label"',
            'id="filter-home-only-text"',
            'id="ig-icon-globe"',
            'id="ig-icon-pin"',
        ):
            self.assertIn(wl_token, self.html_no_comments, f"index.html 缺少必要前端元件：{wl_token}")

        # 4 組雙頭原生 <input type="range">（共 8 顆滑塊）+ aria-label + aria-valuetext
        for rid in (
            "ratio-min-range",
            "ratio-max-range",
            "usd-min-range",
            "usd-max-range",
            "positive-min-range",
            "positive-max-range",
            "reviews-min-range",
            "reviews-max-range",
        ):
            m = re.search(rf"<input\b[^>]*\bid=[\"']{rid}[\"'][^>]*>", self.html_no_comments, re.DOTALL)
            self.assertIsNotNone(m, f"缺少原生雙頭拉桿 #{rid}")
            tag = m.group(0)
            self.assertRegex(tag, r'type=["\']range["\']')
            self.assertIn("aria-label=", tag)
            self.assertIn("aria-valuetext=", tag)

        # <title>、<link rel="icon">、深淺 theme-color 與 favicon.svg 品牌檢核
        self.assertIn("<title>IndieGala 比價</title>", self.html_no_comments)
        self.assertRegex(
            self.html_no_comments,
            r'<link\b[^>]*rel=["\']icon["\'][^>]*type=["\']image/svg\+xml["\'][^>]*href=["\']favicon\.svg["\']',
        )
        self.assertIn('media="(prefers-color-scheme: light)"', self.html_no_comments)
        self.assertIn('media="(prefers-color-scheme: dark)"', self.html_no_comments)

        favicon_path = STATIC_DIR / "favicon.svg"
        self.assertTrue(favicon_path.is_file(), "缺少自訂品牌 static/favicon.svg")
        favicon_svg = favicon_path.read_text(encoding="utf-8")
        self.assertIn('viewBox="0 0 64 64"', favicon_svg)
        self.assertIn("<defs>", favicon_svg)
        self.assertNotIn("var(--", favicon_svg, "favicon.svg 應完全自含色彩，不可依賴 CSS 變數")
        self.assertNotRegex(favicon_svg, r"<(?:filter|feGaussianBlur)\b")

        # 內容類型分段器、SFW/NSFW 分段器、歷史動態分段器、進階篩選收折與全局 Liquid Glass Tooltip
        self.assertIn('data-content-type="game"', self.html_no_comments)
        self.assertIn('data-content-type="dlc"', self.html_no_comments)
        self.assertIn('id="nsfw-mode-group"', self.html_no_comments)
        self.assertIn('data-nsfw-mode="sfw"', self.html_no_comments)
        self.assertIn('data-nsfw-mode="nsfw"', self.html_no_comments)
        self.assertIn('id="price-trend-group"', self.html_no_comments)
        self.assertIn('data-price-trend="any_drop"', self.html_no_comments)
        self.assertIn('data-price-trend="new_low"', self.html_no_comments)
        self.assertIn('data-price-trend="at_low"', self.html_no_comments)
        self.assertIn('id="detail-history-section"', self.html_no_comments)
        self.assertRegex(
            self.html_no_comments,
            r'<div\b[^>]*\bid=["\']glass-tooltip["\'][^>]*role=["\']tooltip["\'][^>]*popover=["\']manual["\']',
            "缺少全局 Liquid Glass Tooltip <div id=\"glass-tooltip\" role=\"tooltip\" popover=\"manual\">",
        )
        self.assertIn("data-tooltip=", self.html_no_comments)
        self.assertIn("data-tip=", self.html_no_comments)
        self.assertEqual(
            re.findall(r"<[a-z][^>]*\stitle=[\"']", self.html_no_comments, re.IGNORECASE),
            [],
            "index.html 不應殘留會彈出黑框的瀏覽器原生 title 屬性",
        )

        # 純 SVG Sprite (<symbol> / <use>) 完整一致性與 24 類分類圖示對齊 db.py
        import db  # noqa: E402

        symbols = set(re.findall(r'<symbol\b[^>]*\bid=["\']([^"\']+)["\']', self.html_no_comments))
        self.assertGreaterEqual(len(symbols), 40, "應具備完整純 SVG Sprite 符號庫")
        html_uses = set(re.findall(r'<use\b[^>]*\bhref=["\']#([^"\']+)["\']', self.html_no_comments))
        js_uses = set(re.findall(r"svgIcon\(['\"](ig-[a-z0-9_-]+)['\"]", self.js))
        missing_syms = (html_uses | js_uses) - symbols
        self.assertEqual(missing_syms, set(), f"引用了未定義的 SVG symbol：{missing_syms}")

        required_cat_syms = {f"ig-cat-{k}" for k in set(db.TAG_ICON_MAP.values()) | {"tag"}}
        self.assertTrue(
            required_cat_syms.issubset(symbols),
            f"缺少分類 SVG symbol：{required_cat_syms - symbols}",
        )
        required_wl_syms = {
            "ig-icon-bookmark-outline",
            "ig-icon-bookmark",
            "ig-icon-upload",
            "ig-icon-trash",
            "ig-icon-note",
            "ig-icon-filter",
            "ig-icon-empty-bookmark",
        }
        self.assertTrue(
            required_wl_syms.issubset(symbols),
            f"缺少稍後觀看純 SVG symbol：{required_wl_syms - symbols}",
        )

        # HTML / JS DOM ID 100% 吻合
        html_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', self.html_no_comments))
        js_ids = set(re.findall(r"getElementById\(['\"]([^'\"]+)['\"]\)", self.js))
        self.assertEqual(js_ids - html_ids, set(), f"app.js 引用了不存在的 DOM ID：{js_ids - html_ids}")

        # 強化低耗能純 SVG 動態幾何背景（等距網格 + ≥14 個立體幾何體、零 <filter>/feGaussianBlur）
        self.assertIn('class="bg-geo-layer"', self.html_no_comments)
        self.assertIn("bg-geo-grid-svg", self.html_no_comments)
        geo_shapes = re.findall(r'class="[^"]*\bbg-geo-shape\b', self.html_no_comments)
        self.assertGreaterEqual(len(geo_shapes), 14, f"幾何背景應具 ≥14 個純 SVG 幾何體，實際 {len(geo_shapes)}")
        self.assertNotRegex(
            self.html_no_comments,
            r"<(?:filter|feGaussianBlur)\b",
            "幾何背景嚴禁使用高耗能 SVG <filter> / feGaussianBlur",
        )

        # 雙切面水晶幾何摺紙純 SVG 鼠標＋1:1 像素雙層極光流光軌跡＋中鍵液態玻璃錨點＋獨立背景貓咪圖層
        self.assertIn("fx-cursor-crystal", self.html_no_comments)
        self.assertIn("fx-cursor-tip-beacon", self.html_no_comments)
        self.assertIn("fx-trail-glow-segments", self.html_no_comments)
        self.assertIn("fx-trail-segments", self.html_no_comments)
        self.assertIn("fx-autoscroll-anchor", self.html_no_comments)
        self.assertIn('id="fx-cat-layer"', self.html_no_comments)
        self.assertNotIn("fx-cursor-ring", self.html_no_comments)
        self.assertNotIn("fx-cursor-hand", self.html_no_comments)
        self.assertIn('href="style.css"', self.html_no_comments)
        self.assertIn('src="app.js"', self.html_no_comments)
        self.assertNotIn('href="/style.css"', self.html_no_comments)
        self.assertNotIn('src="/app.js"', self.html_no_comments)

        # 驗證 #fx-cat-layer 位於 .bg-geo-layer 之後與 <header> 之前，且 #fx-cat-svg 位於 #fx-cat-layer 內
        bg_pos = self.html_no_comments.find('class="bg-geo-layer"')
        cat_layer_pos = self.html_no_comments.find('id="fx-cat-layer"')
        cat_svg_pos = self.html_no_comments.find('id="fx-cat-svg"')
        header_pos = self.html_no_comments.find("<header")
        overlay_pos = self.html_no_comments.find('id="fx-overlay"')
        self.assertTrue(
            0 <= bg_pos < cat_layer_pos < cat_svg_pos < overlay_pos < header_pos,
            "背景貓咪圖層 #fx-cat-layer / #fx-cat-svg 必須位於 .bg-geo-layer 之後、#fx-overlay 與 <header> 之前",
        )
        fx_overlay_match = re.search(
            r'<div\b[^>]*\bid=["\']fx-overlay["\'][\s\S]*?</div>',
            self.html_no_comments,
        )
        self.assertIsNotNone(fx_overlay_match, "缺少 #fx-overlay 容器")
        self.assertNotIn("fx-cat-svg", fx_overlay_match.group(0), "#fx-cat-svg 不應留在前景 #fx-overlay 內")
        self.assertIn("fx-autoscroll-anchor", fx_overlay_match.group(0), "#fx-autoscroll-anchor 應位於 #fx-overlay 內")
        self.assertNotIn(
            'preserveAspectRatio="none"',
            fx_overlay_match.group(0),
            "#fx-trail-svg / #fx-burst-svg 不可使用 preserveAspectRatio=\"none\" 以確保 1:1 像素對齊",
        )

        # 零外部 CDN 與零 emoji 替代美術
        self.assertNotRegex(
            self.html_no_comments,
            r'<(?:script|link)\b[^>]*(?:src|href)=["\']https?://',
            "前端不應依賴外部 CDN 腳本或樣式表",
        )
        emoji_re = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        self.assertEqual(emoji_re.findall(self.html_no_comments), [], "index.html 不應以 emoji 取代純 SVG 美術")
        self.assertEqual(emoji_re.findall(self.js), [], "app.js 不應以 emoji 取代純 SVG 美術")

    def test_css_liquid_glass_dual_slider_geo_bg_and_cursor_guard(self) -> None:
        # 雙主題規範與無障礙
        self.assertRegex(self.css, r"color-scheme\s*:\s*light\s+dark")
        self.assertRegex(self.css, r"@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)")
        self.assertRegex(self.css, r"@supports\s*\(\s*color\s*:\s*light-dark\(")
        self.assertRegex(self.css, r"clip-path\s*:\s*inset\(\s*50%\s*\)")
        self.assertIn("tabular-nums", self.css)

        # 雙頭拉桿 WebKit 與 Firefox 規則完整且嚴格分離（絕不合併選擇器）
        self.assertIn("::-webkit-slider-runnable-track", self.css_no_comments)
        self.assertIn("::-webkit-slider-thumb", self.css_no_comments)
        self.assertIn("::-moz-range-track", self.css_no_comments)
        self.assertIn("::-moz-range-thumb", self.css_no_comments)
        for block in self.css_no_comments.split("}"):
            sel = block.split("{")[0]
            self.assertFalse(
                "webkit-slider" in sel and "moz-range" in sel,
                f"WebKit 與 Firefox slider 偽元素不可合併在同一選擇器：{sel.strip()}",
            )

        # Apple 26 Liquid Glass：backdrop-filter + -webkit 前綴 + 鏡面內高光 + 氣泡 Tooltip + 嚴禁套用於 tbody tr
        self.assertIn("backdrop-filter:", self.css_no_comments)
        self.assertIn("-webkit-backdrop-filter:", self.css_no_comments)
        self.assertRegex(self.css_no_comments, r"@supports\s*\([^)]*backdrop-filter")
        self.assertIn("inset 0 1px 0", self.css_no_comments)
        self.assertIn(".glass-tooltip", self.css_no_comments)
        for block in self.css_no_comments.split("}"):
            if "{" not in block:
                continue
            sel, body = block.split("{", 1)
            if "backdrop-filter" in body:
                self.assertNotRegex(
                    sel,
                    r"\btr\b",
                    f"效能紅線：絕不可對表格列 tr 套用 backdrop-filter：{sel.strip()}",
                )

        # [hidden] 強制覆蓋 flex/grid 規則、背景貓咪圖層與中鍵自動捲動錨點樣式
        self.assertRegex(
            self.css_no_comments,
            r"\[hidden\]\s*\{[^}]*display\s*:\s*none\s*!important",
            "style.css 必須定義 [hidden] { display: none !important; } 防止 flex/grid 蓋掉隱藏屬性",
        )
        self.assertIn(".fx-cat-layer", self.css_no_comments)
        self.assertIn(".fx-autoscroll-anchor", self.css_no_comments)

        # 低耗能純 SVG 幾何背景層與降級／暫停保護
        self.assertIn(".bg-geo-layer", self.css_no_comments)
        self.assertIn(".bg-geo-grid-svg", self.css_no_comments)
        self.assertIn("contain: strict", self.css_no_comments)
        self.assertIn('html[data-fx="off"]', self.css_no_comments)
        self.assertIn("is-tab-hidden", self.css_no_comments)
        self.assertRegex(self.css_no_comments, r"@media\s*\(\s*prefers-reduced-motion\s*:\s*reduce\s*\)")
        self.assertRegex(self.css_no_comments, r"@media\s*\(\s*pointer\s*:\s*coarse\s*\)")

        # 經典指尖熱點 (2, 2) 游標對齊與 <dialog open> Top-Layer 指標保護
        self.assertIn("margin-left: -2px", self.css_no_comments)
        self.assertIn("margin-top: -2px", self.css_no_comments)
        self.assertIn("transform-origin: 2px 2px", self.css_no_comments)
        self.assertIn(":has(dialog[open])", self.css_no_comments)
        self.assertIn("has-open-dialog", self.css_no_comments)

    def test_js_v2_features_cursor_guard_and_no_unsafe_innerhtml(self) -> None:
        # Invoker command & dialog closedBy fallback
        self.assertRegex(self.js, r"addEventListener\(\s*['\"]command['\"]")
        self.assertIn("commandForElement", self.js)
        self.assertIn("showModal", self.js)
        self.assertIn("closedBy", self.js)

        # v2.0 / v2.1 核心互動邏輯與 Liquid Glass Tooltip 檢查
        for required_token in (
            "aria-valuetext",
            "--range-start",
            "--range-end",
            "max_positive_pct",
            "max_reviews",
            "content_type",
            "is_dlc",
            "REVIEW_STOPS",
            "/api/lucky",
            "prefers-reduced-motion",
            "visibilitychange",
            "has-open-dialog",
            "MutationObserver",
            "createElementNS",
            "data_source",
            "catalog_only_games",
            "data-tooltip",
            "data-tip",
            "nsfw_mode",
            "price_trend",
            "price_drop_pct",
            "price_history.json.gz",
            "expandCompactHistoryEntry",
            "buildPriceHistoryChartSpec",
            "aria-describedby",
            "showPopover",
            "hidePopover",
            "WORLDWIDE",
            "DecompressionStream",
            "./data/manifest.json",
            "staticQueryGames",
            "staticGetGameDetail",
            "staticPickLucky",
            "buildStaticCsvString",
            "CAT_MAX_SPEED = 456",
            "CAT_FOLLOW_OFFSET_X = 26",
            "CAT_FOLLOW_OFFSET_Y = 20",
            "CAT_RUN_START_DIST = 42",
            "BURST_DURATION_MS = 780",
            "AUTOSCROLL_DEADZONE",
            "startAutoScroll",
            "stopAutoScroll",
            "fx-autoscroll-anchor",
            "window.scrollBy",
            "handleMouseDown",
            "ig_watch_later_v1",
            "onlyWatchLater",
            "watch_later_empty",
            "computeWatchLaterDiff",
            "importWatchLaterJsonText",
            "buildWatchLaterCsvString",
            "addEventListener('storage'",
        ):
            self.assertIn(required_token, self.js, f"app.js 缺少必要邏輯標記：{required_token}")

        # 嚴格禁止原生阻斷對話框與不安全 DOM 注入 API 與動態原生 title 殘留
        self.assertNotRegex(
            self.js,
            r"\b(?:window\.)?(?:confirm|alert|prompt)\s*\(",
            "嚴禁使用原生阻斷視窗 window.confirm / alert / prompt",
        )
        self.assertNotRegex(self.js, r"\bouterHTML\b", "不可使用 outerHTML")
        self.assertNotRegex(self.js, r"\binsertAdjacentHTML\b", "不可使用 insertAdjacentHTML")
        self.assertNotRegex(self.js, r"\bdocument\.write\b", "不可使用 document.write")
        self.assertEqual(
            re.findall(r"el\([^;]*?\btitle\s*:", self.js),
            [],
            "app.js 動態 DOM 不應再使用原生 title 屬性，應全面使用 data-tooltip",
        )
        self.assertEqual(
            re.findall(r"(?:\.title\s*=|setAttribute\(\s*['\"]title['\"])", self.js),
            [],
            "app.js 不應透過 .title 或 setAttribute('title') 設定原生黑框提示",
        )
        inner_matches = re.findall(r"\.innerHTML\s*=\s*([^\n;]+)", self.js)
        unsafe = [m.strip() for m in inner_matches if m.strip() not in {"''", '""', "``"}]
        self.assertEqual(unsafe, [], f"偵測到不安全的 innerHTML 動態賦值：{unsafe}")

        # static/i18n.js 合規檢核：零 emoji、零阻斷彈窗、零外部 IP/CDN API、零 .title 賦值與零 innerHTML
        self.assertNotRegex(
            self.i18n_js,
            r"[\U0001F300-\U0001FAFF\u2600-\u27BF]",
            "i18n.js 不可包含 emoji",
        )
        self.assertNotRegex(
            self.i18n_js,
            r"\b(?:window\.)?(?:confirm|alert|prompt)\s*\(",
            "i18n.js 嚴禁使用原生阻斷視窗",
        )
        self.assertNotRegex(
            self.i18n_js,
            r"(?:\.title\s*=|setAttribute\(\s*['\"]title['\"])",
            "i18n.js 不應透過 .title 或 setAttribute('title') 設定原生黑框提示",
        )
        self.assertNotRegex(
            self.i18n_js,
            r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b",
            "i18n.js 不可使用不安全 DOM 注入 API",
        )
        self.assertNotRegex(
            self.i18n_js + "\n" + self.js,
            r"(?:ipapi\.co|ipinfo\.io|ip-api\.com|geoip|freegeoip|cdn\.jsdelivr|unpkg\.com|cdnjs\.cloudflare|fonts\.googleapis)",
            "前端嚴禁呼叫外部 IP 地理定位 API 或外部 CDN",
        )

        # 強制以 node --check 驗證 i18n.js 與 app.js 語法零錯誤
        for script_path in (self.i18n_path, self.js_path):
            proc = subprocess.run(
                ["node", "--check", str(script_path)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0, f"node --check {script_path.name} 失敗：\n{proc.stderr}")


class TestStaticSiteBuilderAndSearchPerf(unittest.TestCase):
    """驗證 build_static_site.py 靜態打包結構、資料一致性與 db.py 搜尋加速效能。"""

    def test_build_static_site_synthetic_schema_and_files(self) -> None:
        import gzip  # noqa: PLC0415

        import build_static_site as bss  # noqa: PLC0415
        import db  # noqa: PLC0415

        with tempfile.TemporaryDirectory(prefix="ig_static_build_") as td:
            tmp_dir = Path(td)
            tmp_db = _build_temp_db_via_fetch_data(
                tmp_dir,
                SYNTHETIC_RSS_XML,
                SAMPLE_FX_DATA,
                steam_meta=SAMPLE_STEAM_META,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
            )
            out_dir = tmp_dir / "dist"
            summary = bss.build_static_site(db_path=tmp_db, out_dir=out_dir, static_dir=STATIC_DIR)

            # 1. 核心前端資產（含 favicon.svg）、.nojekyll 與資料檔全數存在
            for rel in (
                "index.html",
                "style.css",
                "app.js",
                "favicon.svg",
                ".nojekyll",
                "data/manifest.json",
                "data/catalog.json.gz",
                "data/prices_major.json.gz",
                "data/prices_all.json.gz",
                "data/details_extra.json.gz",
                "data/price_history.json.gz",
            ):
                self.assertTrue((out_dir / rel).is_file(), f"靜態輸出缺少檔案：{rel}")

            manifest = json.loads((out_dir / "data" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["mode"], "static")
            self.assertTrue(bool(manifest["version"]))
            self.assertEqual(
                set(manifest["files"].keys()),
                {"catalog", "prices_major", "prices_all", "details_extra", "price_history"},
            )

            catalog = json.loads(gzip.decompress((out_dir / "data" / "catalog.json.gz").read_bytes()).decode("utf-8"))
            prices_major = json.loads(
                gzip.decompress((out_dir / "data" / "prices_major.json.gz").read_bytes()).decode("utf-8")
            )
            prices_all = json.loads(
                gzip.decompress((out_dir / "data" / "prices_all.json.gz").read_bytes()).decode("utf-8")
            )
            details_extra = json.loads(
                gzip.decompress((out_dir / "data" / "details_extra.json.gz").read_bytes()).decode("utf-8")
            )
            price_history_gz = json.loads(
                gzip.decompress((out_dir / "data" / "price_history.json.gz").read_bytes()).decode("utf-8")
            )
            self.assertEqual(price_history_gz["v"], 1)
            self.assertEqual(len(price_history_gz["days"]), 1)
            self.assertIn("1094720", price_history_gz["games"])
            self.assertEqual(len(price_history_gz["games"]["1094720"]), 6)

            self.assertEqual(summary["counts"]["games"], 8)
            self.assertEqual(len(catalog["games"]), 8)
            self.assertEqual(len(bss.CATALOG_FIELDS), 40)
            self.assertEqual(len(catalog["cur_list"]), 109)
            self.assertEqual(len(prices_major["cur_list"]), 37)
            self.assertIn("RUB", prices_major["cur_list"])
            self.assertEqual(prices_all["cur_list"], catalog["cur_list"])

            # 2. 檢查 40 欄長度與 URL 前綴壓縮 / 例外保留 / 歷史與 NSFW 欄位
            by_id = {row[0]: row for row in catalog["games"]}
            for row in catalog["games"]:
                self.assertEqual(len(row), len(bss.CATALOG_FIELDS))

            clive = by_id["1094720"]
            self.assertEqual(clive[5], "clive-n-wrench/1094720")
            self.assertEqual(clive[6], "medium/1094720.jpg")
            self.assertEqual(catalog["cur_list"][clive[27]], "UAH")

            # 非預設 CDN 圖片 URL 應完整保留
            epic_game = by_id["99001_us"]
            self.assertEqual(epic_game[6], "https://cdn.example.com/custom.jpg")

            # DLC 標記與 details_extra 欄位對齊 DB
            dlc_row = by_id["1067770"]
            self.assertEqual(dlc_row[9], 1)
            self.assertEqual(details_extra["1067770"][3], "728880")
            self.assertIn("AR", details_extra["1024650"][1].split(","))

            # 3. 驗證 prices_major 僅含有庫存之主力幣別（Port Royale 4 禁售 ARS 不得出現於 prices_major）
            pr4_major_curs = {
                prices_major["cur_list"][entry[0]] for entry in prices_major["prices"].get("1024650", [])
            }
            self.assertNotIn("ARS", pr4_major_curs)
            self.assertIn("UAH", pr4_major_curs)

            # 4. 驗證 prices_all 含無庫存條目並正確標記 stock_flag=0
            pr4_all = {
                prices_all["cur_list"][entry[0]]: entry for entry in prices_all["prices"].get("1024650", [])
            }
            self.assertIn("ARS", pr4_all)
            self.assertEqual(pr4_all["ARS"][3], 0)
            self.assertEqual(pr4_all["UAH"][3], 1)

            conn = db.get_connection(tmp_db)
            try:
                db_meta = db.get_meta(conn)
                self.assertEqual(catalog["meta"]["total_games"], db_meta["meta"]["total_games"])
            finally:
                conn.close()

    def test_build_static_site_seo_assets_and_metadata(self) -> None:
        """驗證靜態站點建置產出的 canonical、OG/Twitter、JSON-LD、robots.txt 與 sitemap.xml。"""
        import xml.etree.ElementTree as ET  # noqa: PLC0415

        import build_static_site as bss  # noqa: PLC0415

        with tempfile.TemporaryDirectory(prefix="ig_static_seo_") as td:
            tmp_dir = Path(td)
            tmp_db = _build_temp_db_via_fetch_data(
                tmp_dir,
                SYNTHETIC_RSS_XML,
                SAMPLE_FX_DATA,
                steam_meta=SAMPLE_STEAM_META,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
            )

            # 1. 預設 GitHub Pages 網址產出驗證
            out_dir = tmp_dir / "dist"
            summary = bss.build_static_site(db_path=tmp_db, out_dir=out_dir, static_dir=STATIC_DIR)
            self.assertEqual(summary["site_url"], bss.DEFAULT_SITE_URL)

            for rel in ("favicon.svg", "og-image.png", "robots.txt", "sitemap.xml"):
                self.assertTrue((out_dir / rel).is_file(), f"靜態 SEO 輸出缺少檔案：{rel}")

            og_png = (out_dir / "og-image.png").read_bytes()
            self.assertTrue(og_png.startswith(b"\x89PNG\r\n\x1a\n"), "og-image.png 應為合法 PNG")

            html_text = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'<link rel="canonical" href="{bss.DEFAULT_SITE_URL}">', html_text)
            self.assertNotIn(bss.CANONICAL_PLACEHOLDER, html_text)
            for token in (
                'name="description"',
                'property="og:type" content="website"',
                f'property="og:url" content="{bss.DEFAULT_SITE_URL}"',
                f'property="og:image" content="{bss.DEFAULT_SITE_URL}og-image.png"',
                'name="twitter:card" content="summary_large_image"',
                f'name="twitter:image" content="{bss.DEFAULT_SITE_URL}og-image.png"',
                'rel="icon" type="image/svg+xml" href="favicon.svg"',
            ):
                self.assertIn(token, html_text, f"dist/index.html 缺少 SEO 標記：{token}")

            # 驗證內聯 JSON-LD 為合法 JSON 且 @type 為 WebApplication
            ld_match = re.search(
                r'<script\s+type="application/ld\+json">\s*(\{[\s\S]*?\})\s*</script>',
                html_text,
            )
            self.assertIsNotNone(ld_match, "dist/index.html 缺少 JSON-LD 結構化資料")
            ld_data = json.loads(ld_match.group(1))
            self.assertEqual(ld_data.get("@context"), "https://schema.org")
            self.assertEqual(ld_data.get("@type"), "WebApplication")
            self.assertEqual(ld_data.get("url"), bss.DEFAULT_SITE_URL)

            # 驗證 robots.txt 與 sitemap.xml
            robots_text = (out_dir / "robots.txt").read_text(encoding="utf-8")
            self.assertIn("User-agent: *", robots_text)
            self.assertIn("Allow: /", robots_text)
            self.assertIn(f"Sitemap: {bss.DEFAULT_SITE_URL}sitemap.xml", robots_text)

            sitemap_root = ET.fromstring((out_dir / "sitemap.xml").read_text(encoding="utf-8"))
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            loc_el = sitemap_root.find("sm:url/sm:loc", ns)
            lastmod_el = sitemap_root.find("sm:url/sm:lastmod", ns)
            self.assertIsNotNone(loc_el)
            self.assertIsNotNone(lastmod_el)
            self.assertEqual(loc_el.text, bss.DEFAULT_SITE_URL)
            self.assertRegex(lastmod_el.text or "", r"^\d{4}-\d{2}-\d{2}$")

            # 2. 自訂 --site-url 產出驗證（無尾斜線自動補齊）
            custom_out = tmp_dir / "dist_custom"
            custom_url = "https://example.com/ig-compare"
            bss.build_static_site(
                db_path=tmp_db,
                out_dir=custom_out,
                static_dir=STATIC_DIR,
                site_url=custom_url,
            )
            custom_html = (custom_out / "index.html").read_text(encoding="utf-8")
            self.assertIn('<link rel="canonical" href="https://example.com/ig-compare/">', custom_html)
            self.assertIn('property="og:url" content="https://example.com/ig-compare/"', custom_html)
            self.assertIn(
                "Sitemap: https://example.com/ig-compare/sitemap.xml",
                (custom_out / "robots.txt").read_text(encoding="utf-8"),
            )
            self.assertIn(
                "<loc>https://example.com/ig-compare/</loc>",
                (custom_out / "sitemap.xml").read_text(encoding="utf-8"),
            )

    def test_real_db_search_and_custom_currencies_perf(self) -> None:
        """驗證 db.py filtered_games CTE 與 ASCII FTS5 覆蓋索引加速效果與查詢一致性。"""
        self.assertTrue(REAL_DB_PATH.is_file(), f"找不到真實資料庫 {REAL_DB_PATH}")
        import db  # noqa: PLC0415

        custom_15 = [
            "UAH", "TRY", "ARS", "BRL", "INR",
            "JPY", "TWD", "KRW", "CNY", "HKD",
            "MXN", "PLN", "CLP", "COP", "USD",
        ]
        conn = db.get_connection(REAL_DB_PATH)
        try:
            # 1. q='persona' + 15 自訂幣別極速路徑
            t0 = time.perf_counter()
            res_p = db.query_games(conn, mode="multi", currencies=custom_15, q="persona", page_size=50)
            ms_p = (time.perf_counter() - t0) * 1000.0
            self.assertGreater(res_p["total"], 0)
            self.assertLess(ms_p, 120.0, f"q='persona' + 15 自訂幣別過慢：{ms_p:.2f}ms")
            for item in res_p["items"]:
                self.assertIn(item["target_currency"], custom_15)

            # 2. q='Shiravune' 預設多區極速路徑
            t1 = time.perf_counter()
            res_s = db.query_games(conn, mode="multi", q="Shiravune", page_size=200)
            ms_s = (time.perf_counter() - t1) * 1000.0
            self.assertGreaterEqual(res_s["total"], 50)
            self.assertLess(ms_s, 120.0, f"q='Shiravune' 搜尋過慢：{ms_s:.2f}ms")

            # 3. high_rated + 15 自訂幣別 CTE 縮減候選集驗證
            t2 = time.perf_counter()
            res_hr = db.query_games(conn, mode="multi", currencies=custom_15, high_rated=True, page_size=50)
            ms_hr = (time.perf_counter() - t2) * 1000.0
            self.assertGreater(res_hr["total"], 100)
            self.assertLess(ms_hr, 500.0, f"high_rated + 15 自訂幣別過慢：{ms_hr:.2f}ms")
            for item in res_hr["items"]:
                self.assertIn(item["target_currency"], custom_15)
                self.assertGreaterEqual(int(item["steam_positive_pct"]), 85)
                self.assertGreaterEqual(int(item["steam_review_count"]), 100)
        finally:
            conn.close()


class TestPriceHistoryAndNsfwDualMode(unittest.TestCase):
    """驗證多日歷史價格引擎、SFW/NSFW 分級規則與 Node VM 前後端雙模一致性。"""

    def test_multi_day_history_engine_idempotency_and_http_seed(self) -> None:
        """Day 1 基準 → Day 2 降價/破史低 → Day 3 再破新史低/下架保留 → Day 4 回漲/降價＋同日冪等＋HTTP .json.gz seed 含 404。"""
        import gzip  # noqa: PLC0415
        import threading  # noqa: PLC0415
        from http.server import BaseHTTPRequestHandler, HTTPServer  # noqa: PLC0415

        import price_history as ph  # noqa: PLC0415

        # Day 1: 基準建立
        day1_rows = [
            {"id": "g_drop", "best_major_usd": 10.0, "best_major_currency": "UAH", "usd_final": 20.0, "on_sale": False},
            {"id": "g_flat", "best_major_usd": 5.0, "best_major_currency": "TRY", "usd_final": 15.0, "on_sale": True},
            {"id": "g_delist", "best_major_usd": 8.0, "best_major_currency": "BRL", "usd_final": 12.0, "on_sale": False},
        ]
        h1, s1 = ph.update_history(None, "2026-11-30", day1_rows)
        self.assertEqual(h1["days"], ["2026-11-30"])
        self.assertEqual(s1["g_drop"]["hist_status"], "baseline")
        self.assertIsNone(s1["g_drop"]["prev_best_usd"])

        # Day 1 同日重跑完全冪等
        h1_dup, s1_dup = ph.update_history(h1, "2026-11-30", day1_rows)
        self.assertEqual(h1_dup["days"], ["2026-11-30"])
        self.assertEqual(s1_dup["g_drop"]["hist_status"], "baseline")
        self.assertEqual(len(h1_dup["games"]["g_drop"]["pts"]), 1)

        # Day 2: g_drop 降價破新史低（10 -> 7）；g_flat 維持特價平史低（5 -> 5，事件壓縮不新增 pts）
        day2_rows = [
            {"id": "g_drop", "best_major_usd": 7.0, "best_major_currency": "UAH", "usd_final": 14.0, "on_sale": True},
            {"id": "g_flat", "best_major_usd": 5.0, "best_major_currency": "TRY", "usd_final": 15.0, "on_sale": True},
            {"id": "g_delist", "best_major_usd": 8.0, "best_major_currency": "BRL", "usd_final": 12.0, "on_sale": False},
        ]
        h2, s2 = ph.update_history(h1_dup, "2026-12-01", day2_rows)
        self.assertEqual(h2["days"], ["2026-11-30", "2026-12-01"])
        self.assertEqual(s2["g_drop"]["hist_status"], "new_low")
        self.assertAlmostEqual(s2["g_drop"]["price_drop_usd"], 3.0, places=3)
        self.assertAlmostEqual(s2["g_drop"]["price_drop_pct"], 30.0, places=1)
        self.assertEqual(s2["g_flat"]["hist_status"], "at_low")
        self.assertEqual(len(h2["games"]["g_flat"]["pts"]), 1, "未變動價格應事件壓縮不寫新點")

        # Day 2 同日重跑冪等：不遺失 new_low 與 prev_usd=10.0
        h2_dup, s2_dup = ph.update_history(h2, "2026-12-01", day2_rows)
        self.assertEqual(s2_dup["g_drop"]["hist_status"], "new_low")
        self.assertAlmostEqual(s2_dup["g_drop"]["prev_best_usd"], 10.0, places=3)
        self.assertAlmostEqual(s2_dup["g_drop"]["price_drop_pct"], 30.0, places=1)

        # Day 3: g_drop 再破新史低（7 -> 4.5）；g_delist 暫時下架仍須保留歷史
        day3_rows = [
            {"id": "g_drop", "best_major_usd": 4.5, "best_major_currency": "ARS", "usd_final": 12.0, "on_sale": True},
            {"id": "g_flat", "best_major_usd": 9.0, "best_major_currency": "TRY", "usd_final": 15.0, "on_sale": False},
        ]
        h3, s3 = ph.update_history(h2_dup, "2026-12-02", day3_rows)
        self.assertEqual(s3["g_drop"]["hist_status"], "new_low")
        self.assertEqual(s3["g_drop"]["hist_low_cur"], "ARS")
        self.assertEqual(s3["g_drop"]["hist_low_date"], "2026-12-02")
        self.assertEqual(s3["g_flat"]["hist_status"], "normal")
        self.assertIn("g_delist", h3["games"], "暫時下架商品歷史紀錄必須保留")

        # Day 4: g_drop 回漲（4.5 -> 8.0 => normal）；g_flat 從 9.0 降回 6.0（未破 5.0 史低 => dropped）
        day4_rows = [
            {"id": "g_drop", "best_major_usd": 8.0, "best_major_currency": "UAH", "usd_final": 20.0, "on_sale": False},
            {"id": "g_flat", "best_major_usd": 6.0, "best_major_currency": "TRY", "usd_final": 15.0, "on_sale": True},
        ]
        h4, s4 = ph.update_history(h3, "2026-12-03", day4_rows)
        self.assertEqual(s4["g_drop"]["hist_status"], "normal")
        self.assertAlmostEqual(s4["g_drop"]["hist_low_usd"], 4.5, places=3)
        self.assertEqual(s4["g_flat"]["hist_status"], "dropped")
        self.assertAlmostEqual(s4["g_flat"]["price_drop_pct"], 33.3, places=1)
        self.assertAlmostEqual(s4["g_flat"]["hist_low_usd"], 5.0, places=3)

        # HTTP .json.gz seed 無損還原 + 404 安全回 False
        with tempfile.TemporaryDirectory(prefix="ig_hist_seed_") as td:
            tmp_dir = Path(td)
            gz_path = tmp_dir / "price_history.json.gz"
            ph.export_history_gz(h4, gz_path)
            gz_bytes = gz_path.read_bytes()
            self.assertEqual(gz_bytes[:2], b"\x1f\x8b")
            compact_obj = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
            self.assertEqual(compact_obj["days"], h4["days"])

            class _SeedHandler(BaseHTTPRequestHandler):
                def log_message(self, format: str, *args) -> None:  # noqa: A002
                    return

                def do_GET(self) -> None:  # noqa: N802
                    if self.path == "/data/price_history.json.gz":
                        self.send_response(200)
                        self.send_header("Content-Type", "application/gzip")
                        self.send_header("Content-Length", str(len(gz_bytes)))
                        self.end_headers()
                        self.wfile.write(gz_bytes)
                    else:
                        self.send_response(404)
                        self.end_headers()

            srv = HTTPServer(("127.0.0.1", 0), _SeedHandler)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                seeded_path = tmp_dir / "seeded.json"
                ok_hit = ph.seed_history_from_url(
                    f"http://127.0.0.1:{port}/data/price_history.json.gz", seeded_path
                )
                self.assertTrue(ok_hit)
                restored = ph.load_history(seeded_path)
                self.assertEqual(restored["days"], h4["days"])
                self.assertAlmostEqual(restored["games"]["g_drop"]["lo_usd"], 4.5, places=3)
                self.assertEqual(restored["games"]["g_drop"]["lo_cur"], "ARS")
                self.assertIn("g_delist", restored["games"])

                ok_404 = ph.seed_history_from_url(
                    f"http://127.0.0.1:{port}/missing.json.gz", tmp_dir / "nope.json"
                )
                self.assertFalse(ok_404)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_compute_is_nsfw_rules_and_real_db_aaa_zero_false_positive(self) -> None:
        """驗證 compute_is_nsfw 多訊號規則與 3A 主流作品零誤殺。"""
        import db  # noqa: PLC0415

        # 命中規則 1: _adult 標記
        self.assertTrue(db.compute_is_nsfw(game_id="12345_adult"))
        self.assertTrue(db.compute_is_nsfw(sku="sample_ADULT_sku"))
        self.assertTrue(db.compute_is_nsfw(link="https://www.indiegala.com/store/game/foo/1_adult"))
        self.assertTrue(db.compute_is_nsfw(image_url="store-img_game/games/medium/1_adult.jpg"))

        # 命中規則 2: Steam content_descriptorids 3 / 4
        self.assertTrue(db.compute_is_nsfw(content_descriptorids=[3]))
        self.assertTrue(db.compute_is_nsfw(content_descriptorids=[1, 4]))
        self.assertFalse(db.compute_is_nsfw(content_descriptorids=[1, 2, 5]))

        # 命中規則 3: 強成人標籤或 6650+12095 組合；單獨 6650/12095 不誤殺
        self.assertTrue(db.compute_is_nsfw(tagids=[9130, 3799]))
        self.assertTrue(db.compute_is_nsfw(tagids=[24904]))
        self.assertTrue(db.compute_is_nsfw(tagids=[5611]))
        self.assertTrue(db.compute_is_nsfw(tagids=[6650, 12095, 21]))
        self.assertFalse(db.compute_is_nsfw(tagids=[6650, 19, 21]))
        self.assertFalse(db.compute_is_nsfw(tagids=[12095, 19, 122]))

        # 實庫驗證 SFW/NSFW 互斥總數與 3A 代表零誤殺
        if REAL_DB_PATH.is_file():
            conn = db.get_connection(REAL_DB_PATH)
            try:
                meta = db.get_meta(conn)["meta"]
                self.assertEqual(
                    int(meta["sfw_games_count"]) + int(meta["nsfw_games_count"]),
                    int(meta["total_games"]),
                )
                self.assertGreater(int(meta["nsfw_games_count"]), 100)
                for title_kw in ("Devil May Cry 5", "Resident Evil Village", "NieR:Automata"):
                    rows = conn.execute(
                        "SELECT id, title, is_nsfw FROM games WHERE title LIKE ? LIMIT 5",
                        (f"%{title_kw}%",),
                    ).fetchall()
                    for r in rows:
                        self.assertEqual(
                            int(r["is_nsfw"]),
                            0,
                            f"3A 主流作品不應被誤判為 NSFW：{r['id']} ({r['title']})",
                        )
            finally:
                conn.close()

    def test_static_node_vm_dual_mode_history_and_nsfw(self) -> None:
        """透過 Node 實測 static/app.js 靜態引擎與 db.py / server.py 雙模完全一致（40 欄、歷史展開與走勢圖、NSFW 篩選、CSV）。"""
        import gzip  # noqa: PLC0415

        import build_static_site as bss  # noqa: PLC0415
        import db  # noqa: PLC0415
        import fetch_data  # noqa: PLC0415
        import server  # noqa: PLC0415

        with tempfile.TemporaryDirectory(prefix="ig_dual_vm_") as td:
            tmp_dir = Path(td)
            raw_dir = tmp_dir / "raw_rss"
            raw_dir.mkdir(parents=True, exist_ok=True)
            xml_path = raw_dir / "page_01.xml"
            db_path = tmp_dir / "dual.db"
            hist_path = tmp_dir / "price_history.json"

            # 擴充合成 Steam 元資料：讓 2399220 帶 content_descriptorids=[3] 成 NSFW，其餘 SFW
            steam_meta = json.loads(json.dumps(SAMPLE_STEAM_META))
            steam_meta["2399220"]["content_descriptorids"] = [3]

            # Day 1 (2026-11-30)：建基準
            xml_path.write_text(SYNTHETIC_RSS_XML, encoding="utf-8")
            fetch_data.build_database(
                [xml_path],
                SAMPLE_FX_DATA,
                db_path=db_path,
                steam_meta=steam_meta,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
                history_path=hist_path,
                snapshot_date="2026-11-30",
            )

            # Day 2 (2026-12-01)：讓 1094720 (UAH 76.97 -> 50.00) 破新史低，其餘不變（2399220 特價平史低）
            xml_day2 = SYNTHETIC_RSS_XML.replace("<final>76.97</final>", "<final>50.00</final>")
            xml_path.write_text(xml_day2, encoding="utf-8")
            fetch_data.build_database(
                [xml_path],
                SAMPLE_FX_DATA,
                db_path=db_path,
                steam_meta=steam_meta,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
                history_path=hist_path,
                snapshot_date="2026-12-01",
            )

            # Day 3 (2026-12-02)：維持原價，測試事件壓縮後前端水平延伸至 days[-1]
            fetch_data.build_database(
                [xml_path],
                SAMPLE_FX_DATA,
                db_path=db_path,
                steam_meta=steam_meta,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
                history_path=hist_path,
                snapshot_date="2026-12-02",
            )

            # 打包靜態 dist/
            dist_dir = tmp_dir / "dist"
            bss.build_static_site(db_path=db_path, out_dir=dist_dir, static_dir=STATIC_DIR)
            self.assertTrue((dist_dir / "favicon.svg").is_file())
            self.assertTrue((dist_dir / "data" / "price_history.json.gz").is_file())

            # Python 後端黃金參考答案
            conn = db.get_connection(db_path)
            try:
                py_cases = {
                    "nsfw_sfw": db.query_games(conn, mode="multi", nsfw_mode="sfw", page_size=50),
                    "nsfw_only": db.query_games(conn, mode="multi", nsfw_mode="nsfw", page_size=50),
                    "trend_new_low": db.query_games(conn, mode="multi", price_trend="new_low", page_size=50),
                    "trend_at_low": db.query_games(conn, mode="multi", price_trend="at_low", page_size=50),
                    "sort_drop": db.query_games(
                        conn, mode="multi", sort="price_drop_pct", order="desc", page_size=50
                    ),
                }
                py_detail_1094720 = db.get_game_detail(conn, "1094720")
                py_csv_headers = [h for _, h in server.CSV_COLUMNS]
            finally:
                conn.close()

            self.assertEqual([i["id"] for i in py_cases["nsfw_only"]["items"]], ["2399220"])
            self.assertEqual([i["id"] for i in py_cases["trend_new_low"]["items"]], [])
            self.assertIn("1094720", [i["id"] for i in py_cases["trend_at_low"]["items"]])

            # 以 Node 載入 static/app.js 實測靜態資料包與 SVG 走勢圖規格
            node_script = r"""
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { pathToFileURL } from 'node:url';

globalThis.__IG_TEST_MODE__ = true;
globalThis.window = {
  location: { origin: 'https://example.com', hostname: 'example.com' },
  localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
  matchMedia: () => ({ matches: false }),
};
globalThis.document = {
  getElementById: () => null,
  querySelectorAll: () => [],
  documentElement: { dataset: {} },
};

const appUrl = pathToFileURL(process.argv[2]).href;
const distDir = process.argv[3];
await import(appUrl);
const eng = globalThis.__IG_STATIC_ENGINE__;

const readGz = (rel) => JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(distDir, rel))).toString('utf8'));
const manifest = JSON.parse(fs.readFileSync(path.join(distDir, 'data/manifest.json'), 'utf8'));
const catalog = readGz('data/catalog.json.gz');
const pricesMajor = readGz('data/prices_major.json.gz');
const pricesAll = readGz('data/prices_all.json.gz');
const detailsExtra = readGz('data/details_extra.json.gz');
const priceHistory = readGz('data/price_history.json.gz');

eng.initStaticEngineFromPayloads(catalog, pricesMajor, {
  manifest,
  pricesAllPayload: pricesAll,
  detailsExtraPayload: detailsExtra,
  priceHistoryPayload: priceHistory,
});

const out = {
  nsfw_sfw: await eng.staticQueryGames({ mode: 'multi', nsfw_mode: 'sfw', page_size: 50 }),
  nsfw_only: await eng.staticQueryGames({ mode: 'multi', nsfw_mode: 'nsfw', page_size: 50 }),
  trend_new_low: await eng.staticQueryGames({ mode: 'multi', price_trend: 'new_low', page_size: 50 }),
  trend_at_low: await eng.staticQueryGames({ mode: 'multi', price_trend: 'at_low', page_size: 50 }),
  sort_drop: await eng.staticQueryGames({ mode: 'multi', sort: 'price_drop_pct', order: 'desc', page_size: 50 }),
  detail_1094720: await eng.staticGetGameDetail('1094720'),
  csv_headers: eng.CSV_COLUMNS.map(([, h]) => h),
};

out.chart_multi = eng.buildPriceHistoryChartSpec(out.detail_1094720.price_history);
out.chart_single = eng.buildPriceHistoryChartSpec({
  tracked_days: 1,
  latest_day: '2026-11-30',
  lo_usd: 1.71,
  lo_cur: 'UAH',
  lo_date: '2026-11-30',
  us_lo: 6.09,
  prev_usd: null,
  points: [{ date: '2026-11-30', best_usd: 1.71, best_cur: 'UAH', usd_final: 6.09 }],
});
out.csv_sample = eng.buildStaticCsvString(out.nsfw_only.items);

process.stdout.write(JSON.stringify(out));
"""
            runner = tmp_dir / "verify_static.mjs"
            runner.write_text(node_script, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(runner), str(STATIC_DIR / "app.js"), str(dist_dir)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"Node VM 靜態引擎驗證失敗：\n{proc.stderr}")
            js_out = json.loads(proc.stdout)

            # 雙模查詢與排序 100% 一致
            for key, py_res in py_cases.items():
                js_res = js_out[key]
                self.assertEqual(js_res["total"], py_res["total"], f"{key} total 雙模不一致")
                self.assertEqual(
                    [i["id"] for i in js_res["items"]],
                    [i["id"] for i in py_res["items"]],
                    f"{key} items 排序雙模不一致",
                )

            # 詳情歷史展開與水平延伸至 days[-1] (2026-12-02)
            js_ph = js_out["detail_1094720"]["price_history"]
            self.assertEqual(js_ph["tracked_days"], py_detail_1094720["price_history"]["tracked_days"])
            self.assertEqual(js_ph["latest_day"], "2026-12-02")
            self.assertAlmostEqual(js_ph["lo_usd"], py_detail_1094720["price_history"]["lo_usd"], places=3)

            chart_multi = js_out["chart_multi"]
            self.assertFalse(chart_multi["isSingleDay"])
            self.assertTrue(chart_multi["extended"], "事件壓縮最後一點應水平延伸至最新追蹤日")
            self.assertEqual(chart_multi["samples"][-1]["date"], "2026-12-02")
            self.assertTrue(chart_multi["bestPath"].startswith("M "))
            self.assertIn("H ", chart_multi["bestPath"])
            self.assertTrue(chart_multi["areaPath"].endswith(" Z"))
            self.assertTrue(chart_multi["usPath"].startswith("M "))
            self.assertIsNotNone(chart_multi["lowLineY"])

            chart_single = js_out["chart_single"]
            self.assertTrue(chart_single["isSingleDay"])
            self.assertEqual(len(chart_single["samples"]), 1)
            self.assertIsNotNone(chart_single["lowLineY"])

            # CSV 標頭與分級欄位與 server.py 100% 一致
            self.assertEqual(js_out["csv_headers"], py_csv_headers)
            self.assertIn("NSFW", js_out["csv_sample"])

    def test_static_node_vm_watch_later_storage_diff_import_xss_and_dual_mode(self) -> None:
        """透過 Node VM 驗證稍後觀看持久化存取、降價對比、JSON 匯出與惡意匯入消毒、以及靜態/本機 onlyWatchLater 100% 一致。"""
        import build_static_site as bss  # noqa: PLC0415
        import db  # noqa: PLC0415
        import fetch_data  # noqa: PLC0415

        with tempfile.TemporaryDirectory(prefix="ig_wl_vm_") as td:
            tmp_dir = Path(td)
            raw_dir = tmp_dir / "raw_rss"
            raw_dir.mkdir(parents=True, exist_ok=True)
            xml_path = raw_dir / "page_01.xml"
            db_path = tmp_dir / "wl.db"
            hist_path = tmp_dir / "price_history.json"

            steam_meta = json.loads(json.dumps(SAMPLE_STEAM_META))
            steam_meta["2399220"]["content_descriptorids"] = [3]

            # Day 1 建基準，Day 2 讓 1094720 降價破新史低
            xml_path.write_text(SYNTHETIC_RSS_XML, encoding="utf-8")
            fetch_data.build_database(
                [xml_path],
                SAMPLE_FX_DATA,
                db_path=db_path,
                steam_meta=steam_meta,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
                history_path=hist_path,
                snapshot_date="2026-11-30",
            )
            xml_day2 = SYNTHETIC_RSS_XML.replace("<final>76.97</final>", "<final>50.00</final>")
            xml_path.write_text(xml_day2, encoding="utf-8")
            fetch_data.build_database(
                [xml_path],
                SAMPLE_FX_DATA,
                db_path=db_path,
                steam_meta=steam_meta,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
                history_path=hist_path,
                snapshot_date="2026-12-01",
            )

            dist_dir = tmp_dir / "dist"
            bss.build_static_site(db_path=db_path, out_dir=dist_dir, static_dir=STATIC_DIR)

            # Python 後端黃金參考答案（僅看稍後觀看清單：多 ID、空集、結合 nsfw_mode / price_trend）
            wl_ids = ["1094720", "2399220", "1067770"]
            conn = db.get_connection(db_path)
            try:
                py_all = db.query_games(conn, mode="multi", game_ids=wl_ids, page_size=500)
                py_sfw = db.query_games(
                    conn, mode="multi", game_ids=wl_ids, nsfw_mode="sfw", page_size=500
                )
                py_new_low = db.query_games(
                    conn, mode="multi", game_ids=wl_ids, price_trend="new_low", page_size=500
                )
                py_empty = db.query_games(conn, mode="multi", game_ids=[], page_size=500)
                py_lucky = db.pick_lucky_game(conn, mode="multi", game_ids=["1094720", "2399220"])
            finally:
                conn.close()

            node_script = r"""
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { pathToFileURL } from 'node:url';

const memStorage = new Map();
globalThis.__IG_TEST_MODE__ = true;
globalThis.window = {
  location: { origin: 'https://example.com', hostname: 'example.com' },
  localStorage: {
    getItem: (k) => (memStorage.has(k) ? memStorage.get(k) : null),
    setItem: (k, v) => { memStorage.set(k, String(v)); },
    removeItem: (k) => { memStorage.delete(k); },
  },
  matchMedia: () => ({ matches: false }),
};
globalThis.document = {
  getElementById: () => null,
  querySelectorAll: () => [],
  documentElement: { dataset: {} },
};

const appUrl = pathToFileURL(process.argv[2]).href;
const distDir = process.argv[3];
await import(appUrl);
const eng = globalThis.__IG_STATIC_ENGINE__;

const readGz = (rel) => JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(distDir, rel))).toString('utf8'));
const manifest = JSON.parse(fs.readFileSync(path.join(distDir, 'data/manifest.json'), 'utf8'));
const catalog = readGz('data/catalog.json.gz');
const pricesMajor = readGz('data/prices_major.json.gz');
const pricesAll = readGz('data/prices_all.json.gz');
const detailsExtra = readGz('data/details_extra.json.gz');
const priceHistory = readGz('data/price_history.json.gz');

eng.initStaticEngineFromPayloads(catalog, pricesMajor, {
  manifest,
  pricesAllPayload: pricesAll,
  detailsExtraPayload: detailsExtra,
  priceHistoryPayload: priceHistory,
});

// 1. 破損 JSON 安全復原
window.localStorage.setItem(eng.WATCH_LATER_STORAGE_KEY, '{corrupted json');
const recovered = eng.loadWatchLaterStore();

// 2. 新增、記憶基準價、備註截斷與降價對比
const store = { v: 1, items: {} };
const live1094 = (await eng.staticQueryGames({ mode: 'multi', game_ids: ['1094720'], page_size: 10 })).items[0];
const savedBaseline = {
  ...live1094,
  best_major_usd: 3.0,
  target_usd: 3.0,
};
// 暫時以較高價構造收藏紀錄，模擬收藏後降價
eng.addWatchLaterItem(savedBaseline, { store, persist: true });
store.items['1094720'].savedUsd = 3.0;
const longNote = '等特價再買\n' + 'X'.repeat(200);
const savedNote = eng.updateWatchLaterNote('1094720', longNote, { store, persist: true });
const reloaded = eng.loadWatchLaterStore();

const diffDropped = eng.computeWatchLaterDiff(reloaded.items['1094720'], live1094);
const diffMissing = eng.computeWatchLaterDiff(reloaded.items['1094720'], null);
const diffRisen = eng.computeWatchLaterDiff({ savedUsd: 0.5 }, live1094);

// 3. JSON 匯出與惡意匯入消毒（拒絕 javascript:/data: URL、截斷超長字串、安全保留合法連結）
const exportedJson = eng.exportWatchLaterJsonPayload(reloaded);
const maliciousPayload = JSON.stringify({
  v: 1,
  items: {
    'evil_xss': {
      id: 'evil_xss',
      title: '<script>alert(1)</script>' + 'A'.repeat(300),
      titleZh: '惡意測試\u0007',
      imageUrl: 'javascript:alert(1)',
      link: 'data:text/html,<script>alert(1)</script>',
      savedUsd: 9.99,
      savedCur: 'uah',
      note: '備註\n換行' + 'N'.repeat(200),
    },
    '2399220': {
      id: '2399220',
      title: 'NUKITASHI',
      imageUrl: 'https://www.indiegalacdn.com/store-img_game/games/medium/2399220.jpg',
      link: 'https://www.indiegala.com/store/game/nukitashi/2399220',
      savedUsd: 10.0,
      savedCur: 'UAH',
      note: '等折扣',
    },
  },
});
const importRes = eng.importWatchLaterJsonText(maliciousPayload, reloaded);
const badJsonRes = eng.importWatchLaterJsonText('not-json', reloaded);

const liveMap = new Map([[live1094.id, live1094]]);
const summary = eng.computeWatchLaterSummary(importRes.store, liveMap);
const wlCsv = eng.buildWatchLaterCsvString(importRes.store, liveMap);

// 4. 靜態 onlyWatchLater / game_ids 雙模查詢一致性
const wlIds = ['1094720', '2399220', '1067770'];
const jsAll = await eng.staticQueryGames({ mode: 'multi', game_ids: wlIds, page_size: 500 });
const jsSfw = await eng.staticQueryGames({ mode: 'multi', game_ids: wlIds, nsfw_mode: 'sfw', page_size: 500 });
const jsNewLow = await eng.staticQueryGames({ mode: 'multi', game_ids: wlIds, price_trend: 'new_low', page_size: 500 });
const jsEmpty = await eng.staticQueryGames({ mode: 'multi', game_ids: [], page_size: 500 });
const jsEmptyFlag = await eng.staticQueryGames({ mode: 'multi', watch_later_empty: true, page_size: 500 });
const jsLucky = await eng.staticPickLucky({ mode: 'multi', game_ids: ['1094720', '2399220'] });
const jsLuckyEmpty = await eng.staticPickLucky({ mode: 'multi', game_ids: [] });

process.stdout.write(JSON.stringify({
  recovered,
  savedNote,
  reloadedCount: Object.keys(reloaded.items).length,
  diffDropped,
  diffMissing,
  diffRisen,
  exportedCount: Object.keys(exportedJson.items).length,
  importRes,
  badJsonOk: badJsonRes.ok,
  summary,
  wlCsv,
  jsAll,
  jsSfw,
  jsNewLow,
  jsEmpty,
  jsEmptyFlag,
  jsLucky,
  jsLuckyEmpty,
}));
"""
            runner = tmp_dir / "verify_wl.mjs"
            runner.write_text(node_script, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(runner), str(STATIC_DIR / "app.js"), str(dist_dir)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"Node VM 稍後觀看驗證失敗：\n{proc.stderr}")
            out = json.loads(proc.stdout)

            # 1. 破損 JSON 復原與備註截斷
            self.assertEqual(out["recovered"], {"v": 1, "items": {}})
            self.assertEqual(out["reloadedCount"], 1)
            self.assertEqual(len(out["savedNote"]), 120)
            self.assertNotIn("\n", out["savedNote"])

            # 2. 記憶基準價降價對比、下架偵測與回漲判定
            self.assertTrue(out["diffDropped"]["dropped"])
            self.assertEqual(out["diffDropped"]["status"], "dropped")
            self.assertGreater(out["diffDropped"]["dropUsd"], 1.5)
            self.assertGreater(out["diffDropped"]["dropPct"], 50.0)
            self.assertEqual(out["diffMissing"]["status"], "missing")
            self.assertEqual(out["diffRisen"]["status"], "risen")

            # 3. 匯出/匯入嚴格消毒（零 XSS URL 穿透）
            self.assertEqual(out["exportedCount"], 1)
            self.assertFalse(out["badJsonOk"])
            imp = out["importRes"]
            self.assertTrue(imp["ok"])
            self.assertEqual(imp["stats"]["added"], 2)
            self.assertEqual(imp["stats"]["rejectedUrls"], 2)
            evil_item = imp["store"]["items"]["evil_xss"]
            self.assertEqual(evil_item["imageUrl"], "")
            self.assertEqual(evil_item["link"], "")
            self.assertLessEqual(len(evil_item["title"]), 200)
            self.assertLessEqual(len(evil_item["note"]), 120)
            self.assertNotIn("\u0007", evil_item["titleZh"])
            good_item = imp["store"]["items"]["2399220"]
            self.assertEqual(
                good_item["link"], "https://www.indiegala.com/store/game/nukitashi/2399220"
            )

            # 摘要與 UTF-8 BOM CSV
            self.assertEqual(out["summary"]["totalCount"], 3)
            self.assertEqual(out["summary"]["availableCount"], 1)
            self.assertEqual(out["summary"]["missingCount"], 2)
            self.assertEqual(out["summary"]["droppedSinceSavedCount"], 1)
            self.assertTrue(out["wlCsv"].startswith("\ufeff"))
            self.assertIn("較收藏時降幅(%)", out["wlCsv"])
            self.assertIn("暫未收錄/可能已下架", out["wlCsv"])

            # 4. 靜態與後端雙模查詢 100% 一致
            for name, py_r, js_r in (
                ("all", py_all, out["jsAll"]),
                ("sfw", py_sfw, out["jsSfw"]),
                ("new_low", py_new_low, out["jsNewLow"]),
                ("empty", py_empty, out["jsEmpty"]),
                ("empty_flag", py_empty, out["jsEmptyFlag"]),
            ):
                self.assertEqual(js_r["total"], py_r["total"], f"watch_later {name} total 不一致")
                self.assertEqual(
                    [i["id"] for i in js_r["items"]],
                    [i["id"] for i in py_r["items"]],
                    f"watch_later {name} items 不一致",
                )

            self.assertEqual(out["jsLucky"]["pool_size"], py_lucky["pool_size"])
            self.assertIn(out["jsLucky"]["picked"]["id"], {"1094720", "2399220"})
            self.assertEqual(out["jsLuckyEmpty"]["pool_size"], 0)
            self.assertIsNone(out["jsLuckyEmpty"]["picked"])


REGION_TEST_RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Indiegala store</title>
    <lastBuildDate>Tue, 01 Dec 2026 08:00:00 +0000</lastBuildDate>
    <currentPage>1</currentPage>
    <totalPages>1</totalPages>
    <totalGames>3</totalGames>
    <browse>
      <item>
        <title>Alpha Global Quest</title>
        <sku>alpha-global-quest</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/alpha-global-quest/5001001</link>
        <publisher>Alpha Studio</publisher>
        <discountEnd>2026-12-31T23:59:00Z</discountEnd>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>29.99</base><discountPercent>50.0</discountPercent><final>14.99</final>
          </price>
          <price currency="TWD" symbol="NT$" decimals="0">
            <base>900.0</base><discountPercent>50.0</discountPercent><final>450.0</final>
          </price>
          <price currency="JPY" symbol="¥" decimals="0">
            <base>3200.0</base><discountPercent>50.0</discountPercent><final>1600.0</final>
          </price>
          <price currency="GBP" symbol="£" decimals="2">
            <base>24.99</base><discountPercent>50.0</discountPercent><final>12.49</final>
          </price>
          <price currency="EUR" symbol="€" decimals="2">
            <base>27.99</base><discountPercent>50.0</discountPercent><final>13.99</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>400.0</base><discountPercent>50.0</discountPercent><final>200.0</final>
          </price>
        </prices>
        <notAvailableRegions>DE</notAvailableRegions>
        <regionStockAvailable>US,TW,JP,GB,FR,UA</regionStockAvailable>
        <boximg>store-img_game/games/medium/5001001.jpg</boximg>
        <drminfo>Steam key</drminfo>
      </item>
      <item>
        <title>Beta Tokyo Drift</title>
        <sku>beta-tokyo-drift</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/beta-tokyo-drift/5001002</link>
        <publisher>Beta Works</publisher>
        <discountEnd>2026-12-31T23:59:00Z</discountEnd>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>19.99</base><discountPercent>40.0</discountPercent><final>11.99</final>
          </price>
          <price currency="TWD" symbol="NT$" decimals="0">
            <base>600.0</base><discountPercent>40.0</discountPercent><final>360.0</final>
          </price>
          <price currency="JPY" symbol="¥" decimals="0">
            <base>2000.0</base><discountPercent>40.0</discountPercent><final>1200.0</final>
          </price>
          <price currency="GBP" symbol="£" decimals="2">
            <base>15.99</base><discountPercent>40.0</discountPercent><final>9.59</final>
          </price>
          <price currency="EUR" symbol="€" decimals="2">
            <base>18.99</base><discountPercent>40.0</discountPercent><final>11.39</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>300.0</base><discountPercent>40.0</discountPercent><final>180.0</final>
          </price>
        </prices>
        <notAvailableRegions>TW</notAvailableRegions>
        <regionStockAvailable>US,JP,GB,DE,FR,UA</regionStockAvailable>
        <boximg>store-img_game/games/medium/5001002.jpg</boximg>
        <drminfo>Steam key</drminfo>
      </item>
      <item>
        <title>Gamma Europe Only</title>
        <sku>gamma-europe-only</sku>
        <platforms><platform>Windows</platform></platforms>
        <link>https://www.indiegala.com/store/game/gamma-europe-only/5001003</link>
        <publisher>Gamma Labs</publisher>
        <discountEnd>2026-12-31T23:59:00Z</discountEnd>
        <prices>
          <price currency="USD" symbol="$" decimals="2">
            <base>9.99</base><discountPercent>20.0</discountPercent><final>7.99</final>
          </price>
          <price currency="TWD" symbol="NT$" decimals="0">
            <base>300.0</base><discountPercent>20.0</discountPercent><final>240.0</final>
          </price>
          <price currency="EUR" symbol="€" decimals="2">
            <base>8.99</base><discountPercent>20.0</discountPercent><final>7.19</final>
          </price>
          <price currency="UAH" symbol="₴" decimals="2">
            <base>220.0</base><discountPercent>20.0</discountPercent><final>176.0</final>
          </price>
        </prices>
        <notAvailableRegions>JP,GB</notAvailableRegions>
        <regionStockAvailable>US,TW,DE,FR,UA</regionStockAvailable>
        <boximg>store-img_game/games/medium/5001003.jpg</boximg>
        <drminfo>Steam key</drminfo>
      </item>
    </browse>
  </channel>
</rss>
"""

REGION_TEST_STEAM_META = {
    "5001001": {
        "appid": 5001001,
        "valid": True,
        "name_zh": "阿爾法全球大冒險",
        "publishers": ["Alpha Studio"],
        "developers": ["Alpha Dev"],
        "short_desc_zh": "一款支援多區比價的經典冒險遊戲。",
        "review_count": 500,
        "positive_pct": 92,
        "review_score": 8,
        "review_label": "極度好評",
        "tagids": [19, 21, 122],
        "app_type": "game",
    },
    "5001002": {
        "appid": 5001002,
        "valid": True,
        "name_zh": "貝塔東京飄移",
        "publishers": ["Beta Works"],
        "developers": ["Beta Dev"],
        "short_desc_zh": "日本限定熱血競速作品。",
        "review_count": 260,
        "positive_pct": 89,
        "review_score": 8,
        "review_label": "極度好評",
        "tagids": [699, 19],
        "app_type": "game",
    },
    "5001003": {
        "appid": 5001003,
        "valid": True,
        "name_zh": "伽瑪歐洲物語",
        "publishers": ["Gamma Labs"],
        "developers": ["Gamma Dev"],
        "short_desc_zh": "獨立策略解謎遊戲。",
        "review_count": 150,
        "positive_pct": 86,
        "review_score": 8,
        "review_label": "極度好評",
        "tagids": [9, 1664, 492],
        "app_type": "game",
    },
}


class TestI18nAndUserRegionDualMode(unittest.TestCase):
    """驗證 4 語系零依賴 i18n、3 層時區本地地區偵測、後端 home_* API 及靜態站雙模一致性。"""

    def _build_region_test_db(self, tmp_dir: Path) -> Path:
        import fetch_data  # noqa: PLC0415

        rss_dir = tmp_dir / "raw_rss"
        rss_dir.mkdir(parents=True, exist_ok=True)
        xml_path = rss_dir / "page_01.xml"
        xml_path.write_text(REGION_TEST_RSS_XML, encoding="utf-8")
        db_path = tmp_dir / "region_test.db"
        hist_path = tmp_dir / "price_history.json"
        fetch_data.build_database(
            [xml_path],
            SAMPLE_FX_DATA,
            db_path=db_path,
            steam_meta=REGION_TEST_STEAM_META,
            steam_tags=SAMPLE_STEAM_TAGS,
            catalog_snapshots=[],
            history_path=hist_path,
            snapshot_date="2026-12-01",
        )
        return db_path

    def test_db_and_server_home_region_api_and_backward_compat(self) -> None:
        """驗證 db.py / server.py 的 home_currency / home_country / home_only、禁售國判定、400 防護與舊 tw_only 相容。"""
        import threading  # noqa: PLC0415

        import db  # noqa: PLC0415
        import server  # noqa: PLC0415

        with tempfile.TemporaryDirectory(prefix="ig_region_api_") as tmp:
            db_path = self._build_region_test_db(Path(tmp))
            conn = db.get_connection(db_path)
            try:
                # 1. TWD/TW 預設與 tw_only 向後相容（5001002 在 TW 禁售）
                res_tw = db.query_games(conn, home_currency="TWD", home_country="TW", home_only=True)
                self.assertEqual(res_tw["total"], 2)
                self.assertEqual({i["id"] for i in res_tw["items"]}, {"5001001", "5001003"})
                res_tw_compat = db.query_games(conn, tw_only=True)
                self.assertEqual(res_tw_compat["total"], 2)
                self.assertEqual(
                    [i["id"] for i in res_tw_compat["items"]],
                    [i["id"] for i in res_tw["items"]],
                )
                for item in res_tw["items"]:
                    self.assertEqual(item["home_currency"], "TWD")
                    self.assertEqual(item["home_country"], "TW")
                    self.assertTrue(item["home_available"])
                    self.assertTrue(item["tw_available"])
                    self.assertEqual(item["home_final"], item["twd_final"])

                # 2. JPY/JP + home_only（5001002 TW 禁售但 JP 可售！5001003 JP 禁售）
                res_jp = db.query_games(
                    conn, home_currency="JPY", home_country="JP", home_only=True, sort="home_final", order="asc"
                )
                self.assertEqual(res_jp["total"], 2)
                self.assertEqual([i["id"] for i in res_jp["items"]], ["5001002", "5001001"])
                self.assertEqual(res_jp["items"][0]["home_final"], 1200.0)
                self.assertEqual(res_jp["items"][1]["home_final"], 1600.0)
                self.assertFalse(res_jp["items"][0]["tw_available"])
                self.assertTrue(res_jp["items"][0]["home_available"])

                # 3. EUR/DE 禁售判定（5001001 在 FR 有庫存故 EUR 有價，但 DE 明確列於 notAvailableRegions！）
                res_de_all = db.query_games(conn, home_currency="EUR", home_country="DE")
                by_id_de = {i["id"]: i for i in res_de_all["items"]}
                self.assertFalse(by_id_de["5001001"]["home_available"])
                self.assertTrue(by_id_de["5001001"]["home_banned"])
                self.assertIsNone(by_id_de["5001001"]["home_final"])
                self.assertTrue(by_id_de["5001002"]["home_available"])
                self.assertEqual(by_id_de["5001002"]["home_final"], 11.39)

                res_de_only = db.query_games(conn, home_currency="EUR", home_country="DE", home_only=True)
                self.assertEqual({i["id"] for i in res_de_only["items"]}, {"5001002", "5001003"})

                # 同樣 EUR 但切換為 FR（未禁售），5001001 即恢復可售！
                res_fr_only = db.query_games(conn, home_currency="EUR", home_country="FR", home_only=True)
                self.assertEqual(res_fr_only["total"], 3)

                # 4. USD/US
                res_us = db.query_games(conn, home_currency="USD", home_country="US", home_only=True)
                self.assertEqual(res_us["total"], 3)
                for item in res_us["items"]:
                    self.assertEqual(item["home_currency"], "USD")
                    self.assertEqual(item["home_final"], item["usd_final"])
            finally:
                conn.close()

            # 5. HTTP Server 端到端測試（含 400 非法參數與 /i18n.js 靜態檔）
            httpd = server.PriceCompareHTTPServer(("127.0.0.1", 0), db_path=db_path, static_dir=STATIC_DIR)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                with urlopen(f"{base}/api/games?home_currency=JPY&home_country=JP&home_only=1&sort=home_final&order=asc", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    payload = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual([i["id"] for i in payload["items"]], ["5001002", "5001001"])

                with urlopen(f"{base}/api/games?home_currency=EUR&home_country=DE&home_only=1", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    payload = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual({i["id"] for i in payload["items"]}, {"5001002", "5001003"})

                # 非法幣別與非法國碼皆回 400 BAD_REQUEST
                for bad_qs in ("home_currency=ZZZ", "home_currency=1234", "home_country=Taiwan", "home_country=1A"):
                    conn_http = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn_http.request("GET", f"/api/games?{bad_qs}")
                    resp = conn_http.getresponse()
                    body = json.loads(resp.read().decode("utf-8"))
                    conn_http.close()
                    self.assertEqual(resp.status, 400, f"預期 400：{bad_qs}")
                    self.assertEqual(str(body.get("error", "")).lower(), "bad_request")

                # /api/lucky 支援 home_only
                with urlopen(f"{base}/api/lucky?home_currency=GBP&home_country=GB&home_only=1", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    lucky_data = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(lucky_data["pool_size"], 2)
                    self.assertIn(lucky_data["picked"]["id"], {"5001001", "5001002"})

                # /i18n.js 靜態檔可存取
                with urlopen(f"{base}/i18n.js", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    js_body = resp.read().decode("utf-8")
                    self.assertIn("detectUserRegion", js_body)
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join(timeout=3)

    def test_i18n_js_symmetry_region_detection_and_catalog_coverage(self) -> None:
        """透過 Node 驗證 static/i18n.js 4 語對稱無空值、全站 key 命中、時區/Locale 偵測、37 幣別與 28 標籤完整性。"""
        import currency_map  # noqa: PLC0415

        major_currencies = sorted(
            code for code, cfg in currency_map.CURRENCY_MAP.items() if cfg.get("tier") == "major"
        )
        self.assertEqual(len(major_currencies), 37)

        node_script = r"""
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';

const [i18nPath, appPath, htmlPath, majorJson] = process.argv.slice(2);
const mod = await import(pathToFileURL(i18nPath).href);
const majorCurs = JSON.parse(majorJson);

const {
  SUPPORTED_LANGS,
  MAJOR_REGIONS,
  TIMEZONE_TO_REGION,
  TAG_I18N,
  MESSAGES,
  detectLang,
  detectUserRegion,
  getRegionName,
  getLocalizedCurrencyName,
  getLocalizedTagName,
} = mod;

// 1. 4 語系 key 100% 對稱且無空值
const baseKeys = Object.keys(MESSAGES['zh-Hant']);
const symmetryErrors = [];
for (const lang of SUPPORTED_LANGS) {
  const dict = MESSAGES[lang];
  const ks = new Set(Object.keys(dict));
  for (const k of baseKeys) {
    if (!ks.has(k) || !String(dict[k] || '').trim()) {
      symmetryErrors.push(`${lang}:missing_or_empty:${k}`);
    }
  }
  for (const k of ks) {
    if (!Object.prototype.hasOwnProperty.call(MESSAGES['zh-Hant'], k)) {
      symmetryErrors.push(`${lang}:extra:${k}`);
    }
  }
}

// 2. app.js t('...') 與 index.html data-i18n* 100% 命中
const appSrc = fs.readFileSync(appPath, 'utf8');
const htmlSrc = fs.readFileSync(htmlPath, 'utf8');
const baseSet = new Set(baseKeys);
const missingAppKeys = [];
for (const m of appSrc.matchAll(/\bt\(\s*['"]([^'"]+)['"]/g)) {
  if (!baseSet.has(m[1])) missingAppKeys.push(m[1]);
}
const missingHtmlKeys = [];
for (const m of htmlSrc.matchAll(/data-i18n(?:-[a-z]+)?="([^"]+)"/g)) {
  if (!baseSet.has(m[1])) missingHtmlKeys.push(m[1]);
}

// 3. 37 主力幣別 4 語地區名與幣別名完整覆蓋
const regionCurSet = new Set(MAJOR_REGIONS.map((r) => r.currency));
const missingMajorCurs = majorCurs.filter((c) => !regionCurSet.has(c));
const emptyRegionTranslations = [];
for (const reg of MAJOR_REGIONS) {
  for (const lang of SUPPORTED_LANGS) {
    if (!String(getRegionName(reg.country, lang) || '').trim()) {
      emptyRegionTranslations.push(`${reg.country}:name:${lang}`);
    }
    if (!String(getLocalizedCurrencyName(reg.currency, '', lang) || '').trim()) {
      emptyRegionTranslations.push(`${reg.currency}:cur:${lang}`);
    }
  }
}

// 4. 核心 28+ Steam 標籤 4 語完整
const core28Tags = [
  19, 21, 122, 9, 599, 597, 492, 3799, 12095, 1664, 1667, 1774, 1716, 3959,
  3859, 1685, 1742, 1695, 4085, 699, 701, 1625, 1677, 1662, 3964, 4726, 4106, 3810,
];
const missingTagTrans = [];
for (const tid of core28Tags) {
  if (!TAG_I18N[tid]) {
    missingTagTrans.push(`missing:${tid}`);
    continue;
  }
  for (const lang of SUPPORTED_LANGS) {
    if (!String(getLocalizedTagName(tid, '', lang) || '').trim()) {
      missingTagTrans.push(`empty:${tid}:${lang}`);
    }
  }
}

// 5. detectLang 與 3 層 detectUserRegion 實測
const langChecks = {
  tw: detectLang({ languages: ['zh-TW', 'en-US'], language: 'zh-TW' }),
  hk: detectLang({ languages: ['zh-HK'], language: 'zh-HK' }),
  cn: detectLang({ languages: ['zh-CN'], language: 'zh-CN' }),
  sg: detectLang({ languages: ['zh-SG'], language: 'zh-SG' }),
  ja: detectLang({ languages: ['ja-JP'], language: 'ja' }),
  en: detectLang({ languages: ['en-US'], language: 'en' }),
  frFallback: detectLang({ languages: ['fr-FR'], language: 'fr' }),
};

const regionChecks = {
  override: detectUserRegion({ savedRegion: 'JP', timeZone: 'Asia/Taipei', languages: ['zh-TW'] }),
  tzTw: detectUserRegion({ savedRegion: '', timeZone: 'Asia/Taipei', languages: ['en-US'] }),
  tzJp: detectUserRegion({ savedRegion: '', timeZone: 'Asia/Tokyo', languages: ['en-US'] }),
  tzGb: detectUserRegion({ savedRegion: '', timeZone: 'Europe/London', languages: ['en-US'] }),
  tzDe: detectUserRegion({ savedRegion: '', timeZone: 'Europe/Berlin', languages: ['en-US'] }),
  tzUa: detectUserRegion({ savedRegion: '', timeZone: 'Europe/Kyiv', languages: ['en-US'] }),
  tzUs: detectUserRegion({ savedRegion: '', timeZone: 'America/New_York', languages: ['en-US'] }),
  tzAu: detectUserRegion({ savedRegion: '', timeZone: 'Australia/Sydney', languages: ['en-US'] }),
  locTw: detectUserRegion({ savedRegion: '', timeZone: 'UTC', languages: ['zh-TW'] }),
  locJa: detectUserRegion({ savedRegion: '', timeZone: 'UTC', languages: ['ja-JP'] }),
  locGb: detectUserRegion({ savedRegion: '', timeZone: 'UTC', languages: ['en-GB'] }),
  locDe: detectUserRegion({ savedRegion: '', timeZone: 'UTC', languages: ['de-DE'] }),
  fallbackUs: detectUserRegion({ savedRegion: '', timeZone: 'UTC', languages: ['xx-XX'] }),
};

process.stdout.write(JSON.stringify({
  keyCount: baseKeys.length,
  tzCount: Object.keys(TIMEZONE_TO_REGION).length,
  tagCount: Object.keys(TAG_I18N).length,
  symmetryErrors,
  missingAppKeys,
  missingHtmlKeys,
  missingMajorCurs,
  emptyRegionTranslations,
  missingTagTrans,
  langChecks,
  regionChecks,
}));
"""
        with tempfile.TemporaryDirectory(prefix="ig_i18n_test_") as tmp:
            runner = Path(tmp) / "verify_i18n.mjs"
            runner.write_text(node_script, encoding="utf-8")
            proc = subprocess.run(
                [
                    "node",
                    str(runner),
                    str(STATIC_DIR / "i18n.js"),
                    str(STATIC_DIR / "app.js"),
                    str(STATIC_DIR / "index.html"),
                    json.dumps(major_currencies),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"Node i18n 驗證失敗：\n{proc.stderr}")
            out = json.loads(proc.stdout)

            self.assertGreaterEqual(out["keyCount"], 300)
            self.assertGreaterEqual(out["tzCount"], 60)
            self.assertGreaterEqual(out["tagCount"], 28)
            self.assertEqual(out["symmetryErrors"], [])
            self.assertEqual(out["missingAppKeys"], [])
            self.assertEqual(out["missingHtmlKeys"], [])
            self.assertEqual(out["missingMajorCurs"], [])
            self.assertEqual(out["emptyRegionTranslations"], [])
            self.assertEqual(out["missingTagTrans"], [])

            self.assertEqual(
                out["langChecks"],
                {
                    "tw": "zh-Hant",
                    "hk": "zh-Hant",
                    "cn": "zh-Hans",
                    "sg": "zh-Hans",
                    "ja": "ja",
                    "en": "en",
                    "frFallback": "en",
                },
            )
            rc = out["regionChecks"]
            self.assertEqual((rc["override"]["country"], rc["override"]["currency"], rc["override"]["source"]), ("JP", "JPY", "storage"))
            self.assertEqual((rc["tzTw"]["country"], rc["tzTw"]["currency"], rc["tzTw"]["source"]), ("TW", "TWD", "timezone"))
            self.assertEqual((rc["tzJp"]["country"], rc["tzJp"]["currency"], rc["tzJp"]["source"]), ("JP", "JPY", "timezone"))
            self.assertEqual((rc["tzGb"]["country"], rc["tzGb"]["currency"], rc["tzGb"]["source"]), ("GB", "GBP", "timezone"))
            self.assertEqual((rc["tzDe"]["country"], rc["tzDe"]["currency"], rc["tzDe"]["source"]), ("DE", "EUR", "timezone"))
            self.assertEqual((rc["tzUa"]["country"], rc["tzUa"]["currency"], rc["tzUa"]["source"]), ("UA", "UAH", "timezone"))
            self.assertEqual((rc["tzUs"]["country"], rc["tzUs"]["currency"], rc["tzUs"]["source"]), ("US", "USD", "timezone"))
            self.assertEqual((rc["tzAu"]["country"], rc["tzAu"]["currency"], rc["tzAu"]["source"]), ("AU", "AUD", "timezone"))
            self.assertEqual((rc["locTw"]["country"], rc["locTw"]["currency"], rc["locTw"]["source"]), ("TW", "TWD", "locale"))
            self.assertEqual((rc["locJa"]["country"], rc["locJa"]["currency"], rc["locJa"]["source"]), ("JP", "JPY", "locale"))
            self.assertEqual((rc["locGb"]["country"], rc["locGb"]["currency"], rc["locGb"]["source"]), ("GB", "GBP", "locale"))
            self.assertEqual((rc["locDe"]["country"], rc["locDe"]["currency"], rc["locDe"]["source"]), ("DE", "EUR", "locale"))
            self.assertEqual((rc["fallbackUs"]["country"], rc["fallbackUs"]["currency"], rc["fallbackUs"]["source"]), ("US", "USD", "fallback"))

    def test_static_build_dist_i18n_and_node_vm_region_language_parity(self) -> None:
        """驗證 build_static_site.py 產出 dist/i18n.js，且 Node VM 切換語系與 JP/GB/TW/DE/US 與後端 db.py 100% 一致。"""
        import build_static_site as bss  # noqa: PLC0415
        import db  # noqa: PLC0415

        with tempfile.TemporaryDirectory(prefix="ig_region_vm_") as tmp:
            tmp_dir = Path(tmp)
            db_path = self._build_region_test_db(tmp_dir)
            dist_dir = tmp_dir / "dist"
            bss.build_static_site(db_path=db_path, out_dir=dist_dir, static_dir=STATIC_DIR)

            self.assertTrue((dist_dir / "i18n.js").is_file(), "dist/i18n.js 必須由 build_static_site.py 產出")
            self.assertEqual(
                (dist_dir / "i18n.js").read_text(encoding="utf-8"),
                (STATIC_DIR / "i18n.js").read_text(encoding="utf-8"),
            )

            # 取得 Python 後端在 5 個本地地區下的基準查詢結果
            region_cases = [
                ("tw_all", dict(home_currency="TWD", home_country="TW", home_only=False, sort="home_final", order="asc")),
                ("tw_only", dict(home_currency="TWD", home_country="TW", home_only=True, sort="home_final", order="asc")),
                ("jp_all", dict(home_currency="JPY", home_country="JP", home_only=False, sort="home_final", order="asc")),
                ("jp_only", dict(home_currency="JPY", home_country="JP", home_only=True, sort="home_final", order="asc")),
                ("gb_only", dict(home_currency="GBP", home_country="GB", home_only=True, sort="home_final", order="asc")),
                ("de_all", dict(home_currency="EUR", home_country="DE", home_only=False, sort="home_final", order="asc")),
                ("de_only", dict(home_currency="EUR", home_country="DE", home_only=True, sort="home_final", order="asc")),
                ("us_only", dict(home_currency="USD", home_country="US", home_only=True, sort="home_final", order="asc")),
            ]
            py_results: dict[str, Any] = {}
            conn = db.get_connection(db_path)
            try:
                for key, kwargs in region_cases:
                    py_results[key] = db.query_games(conn, mode="multi", page_size=50, **kwargs)
            finally:
                conn.close()

            node_script = r"""
import fs from 'node:fs';
import zlib from 'node:zlib';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [distDir, casesJson] = process.argv.slice(2);
const cases = JSON.parse(casesJson);
const memStorage = new Map();
globalThis.localStorage = {
  getItem: (k) => (memStorage.has(k) ? memStorage.get(k) : null),
  setItem: (k, v) => { memStorage.set(k, String(v)); },
  removeItem: (k) => { memStorage.delete(k); },
};
globalThis.window = {
  location: { hostname: 'superboy234.github.io', origin: 'https://superboy234.github.io' },
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  addEventListener() {},
};
globalThis.document = {
  documentElement: { dataset: {}, lang: 'zh-Hant' },
  getElementById: () => null,
  querySelector: () => null,
  querySelectorAll: () => [],
};
globalThis.__IG_TEST_MODE__ = true;
await import(pathToFileURL(path.join(distDir, 'app.js')).href);
const eng = globalThis.__IG_STATIC_ENGINE__;

const readGz = (rel) => JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(distDir, rel))).toString('utf8'));
const manifest = JSON.parse(fs.readFileSync(path.join(distDir, 'data/manifest.json'), 'utf8'));
eng.initStaticEngineFromPayloads(
  readGz('data/catalog.json.gz'),
  readGz('data/prices_major.json.gz'),
  {
    manifest,
    pricesAllPayload: readGz('data/prices_all.json.gz'),
    detailsExtraPayload: readGz('data/details_extra.json.gz'),
    priceHistoryPayload: readGz('data/price_history.json.gz'),
  }
);

// 1. 驗證各本地地區查詢與後端 100% 一致
const jsResults = {};
for (const [key, kwargs] of cases) {
  jsResults[key] = await eng.staticQueryGames({ mode: 'multi', page_size: 50, ...kwargs });
}

// 2. 驗證 4 語系切換時標題顯示策略與 CSV 標頭在地化
const sampleGame = jsResults.jp_only.items.find((x) => x.id === '5001001');
const titlesByLang = {};
const csvHeadersByLang = {};
eng.state.userRegion = { country: 'JP', currency: 'JPY', source: 'storage', manual: true };
for (const lang of ['zh-Hant', 'zh-Hans', 'en', 'ja']) {
  eng.i18n.setLang(lang, { persist: false });
  eng.state.lang = lang;
  titlesByLang[lang] = eng.formatDisplayTitle(sampleGame);
  const csvStr = eng.buildStaticCsvString([sampleGame]);
  csvHeadersByLang[lang] = csvStr.replace(/^\uFEFF/, '').split('\r\n')[0];
}

process.stdout.write(JSON.stringify({ jsResults, titlesByLang, csvHeadersByLang }));
"""
            runner = tmp_dir / "verify_region_vm.mjs"
            runner.write_text(node_script, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(runner), str(dist_dir), json.dumps(region_cases)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"Node VM 本地地區與多語驗證失敗：\n{proc.stderr}")
            out = json.loads(proc.stdout)

            # 1. 逐組、逐筆驗證靜態引擎與後端 db.py 100% 吻合
            for key, _ in region_cases:
                py_r = py_results[key]
                js_r = out["jsResults"][key]
                self.assertEqual(js_r["total"], py_r["total"], f"{key} total 不一致")
                self.assertEqual(
                    [i["id"] for i in js_r["items"]],
                    [i["id"] for i in py_r["items"]],
                    f"{key} 排序順序不一致",
                )
                for py_item, js_item in zip(py_r["items"], js_r["items"]):
                    self.assertEqual(js_item["home_currency"], py_item["home_currency"], f"{key}/{py_item['id']} home_currency")
                    self.assertEqual(js_item["home_country"], py_item["home_country"], f"{key}/{py_item['id']} home_country")
                    self.assertEqual(js_item["home_available"], py_item["home_available"], f"{key}/{py_item['id']} home_available")
                    self.assertEqual(js_item["home_banned"], py_item["home_banned"], f"{key}/{py_item['id']} home_banned")
                    self.assertEqual(js_item["home_final"], py_item["home_final"], f"{key}/{py_item['id']} home_final")
                    if py_item["home_usd"] is None:
                        self.assertIsNone(js_item["home_usd"])
                    else:
                        self.assertAlmostEqual(float(js_item["home_usd"]), float(py_item["home_usd"]), places=4)

            # 2. 驗證標題在地化策略：zh-* 顯示中文譯名，en/ja 顯示英文原名
            self.assertEqual(out["titlesByLang"]["zh-Hant"], "阿爾法全球大冒險")
            self.assertEqual(out["titlesByLang"]["zh-Hans"], "阿爾法全球大冒險")
            self.assertEqual(out["titlesByLang"]["en"], "Alpha Global Quest")
            self.assertEqual(out["titlesByLang"]["ja"], "Alpha Global Quest")

            # 3. 驗證 CSV 標頭隨語系與本地地區動態在地化
            self.assertIn("本地實價(JPY)", out["csvHeadersByLang"]["zh-Hant"])
            self.assertIn("本地实价(JPY)", out["csvHeadersByLang"]["zh-Hans"])
            self.assertIn("Title", out["csvHeadersByLang"]["en"])
            self.assertIn("Local Price (JPY)", out["csvHeadersByLang"]["en"])
            self.assertIn("ゲーム名", out["csvHeadersByLang"]["ja"])
            self.assertIn("ローカル価格(JPY)", out["csvHeadersByLang"]["ja"])
            self.assertIn("日本購入可", out["csvHeadersByLang"]["ja"])

    @unittest.skipUnless(REAL_DB_PATH.exists(), "本機尚未建立 data/indiegala.db，略過實庫整合測試")
    def test_real_db_home_region_queries(self) -> None:
        """驗證真實資料庫下多國本地地區實價查詢、禁售過濾與效能。"""
        import db  # noqa: PLC0415

        conn = db.get_connection(REAL_DB_PATH)
        try:
            for cur, cc in (("TWD", "TW"), ("JPY", "JP"), ("EUR", "DE"), ("GBP", "GB"), ("USD", "US")):
                t0 = time.perf_counter()
                res = db.query_games(conn, home_currency=cur, home_country=cc, home_only=True, page_size=20)
                ms = (time.perf_counter() - t0) * 1000.0
                self.assertGreater(res["total"], 1000, f"{cc}/{cur} 可售商品數異常過低")
                self.assertLess(ms, 500.0, f"{cc}/{cur} home_only 查詢過慢：{ms:.1f}ms")
                for item in res["items"]:
                    self.assertEqual(item["home_currency"], cur)
                    self.assertEqual(item["home_country"], cc)
                    self.assertTrue(item["home_available"])
                    self.assertFalse(item["home_banned"])
                    self.assertIsNotNone(item["home_final"])
        finally:
            conn.close()


class TestGlassSelectNoHScrollAndShortcuts(unittest.TestCase):
    """驗證 Apple 26 Liquid Glass 下拉選單（6 個 select）、語言高辨識設計、零橫向捲軸表格與完整鍵盤快捷鍵系統。"""

    def setUp(self) -> None:
        self.html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        self.html_no_comments = re.sub(r"<!--.*?-->", "", self.html, flags=re.DOTALL)
        self.css = (STATIC_DIR / "style.css").read_text(encoding="utf-8")
        self.css_no_comments = re.sub(r"/\*.*?\*/", "", self.css, flags=re.DOTALL)
        self.js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
        self.i18n_js = (STATIC_DIR / "i18n.js").read_text(encoding="utf-8")

    def test_html_glass_select_translate_icon_and_shortcuts_dialog(self) -> None:
        """驗證 #ig-icon-translate、#ig-icon-keyboard、全站 6 個 select 掛載、9 欄表格與 #shortcuts-dialog。"""
        # 1. 純 SVG 圖示存在且有對應引用
        self.assertIn('id="ig-icon-translate"', self.html_no_comments)
        self.assertIn('href="#ig-icon-translate"', self.html_no_comments)
        self.assertIn('id="ig-icon-keyboard"', self.html_no_comments)
        self.assertIn('href="#ig-icon-keyboard"', self.html_no_comments)

        # 2. 6 個 <select> 全數具備 GlassSelect 掛載容器與 data-glass-select 標記
        expected_selects = (
            ("user-region-select", "region"),
            ("lang-select", "lang"),
            ("single-currency-select", "currency"),
            ("quick-sort-select", "sort"),
            ("page-size-select", "pagesize"),
            ("wl-sort-select", "wl-sort"),
        )
        for sid, kind in expected_selects:
            self.assertIn(f'id="{sid}"', self.html_no_comments, f"缺少 <select id=\"{sid}\">")
            self.assertIn(f'data-glass-select="{kind}"', self.html_no_comments, f"缺少 data-glass-select=\"{kind}\"")

        # 3. 語言切換永遠附帶國際共通詞 Language
        lang_match = re.search(r'<select\b[^>]*\bid="lang-select"[^>]*>', self.html_no_comments)
        self.assertIsNotNone(lang_match)
        self.assertIn("Language", lang_match.group(0))

        # 4. 搜尋框鍵帽提示、頂欄快捷鍵鈕與 #shortcuts-dialog（closedby="any" + aria-labelledby）
        self.assertIn('id="search-kbd-hint"', self.html_no_comments)
        self.assertIn('id="btn-shortcuts"', self.html_no_comments)
        sc_dialog = re.search(r'<dialog\b[^>]*\bid="shortcuts-dialog"[^>]*>', self.html_no_comments)
        self.assertIsNotNone(sc_dialog, "缺少 <dialog id=\"shortcuts-dialog\">")
        self.assertRegex(sc_dialog.group(0), r'closedby=["\']any["\']')
        self.assertRegex(sc_dialog.group(0), r'aria-labelledby=["\']shortcuts-dialog-title["\']')

        # 5. 表格精簡為 9 欄（折扣整合至美區實價欄，無獨立 .col-discount）
        self.assertNotIn("col-discount", self.html_no_comments)
        self.assertIn('colspan="9"', self.html_no_comments)

    def test_css_glass_select_scrollbars_and_zero_horizontal_scroll(self) -> None:
        """驗證 GlassSelect 液態玻璃樣式、base-select 漸進增強、標準與 WebKit 捲軸、以及桌機零橫向捲軸規範。"""
        for token in (
            ".glass-select-popover",
            ".glass-select-trigger--lang",
            "appearance: base-select",
            "::picker(select)",
            "scrollbar-width: thin",
            "scrollbar-color: var(--glass-scroll-thumb) transparent",
            "@supports not (scrollbar-color: auto)",
            "::-webkit-scrollbar-thumb",
            "@starting-style",
            ".glass-select-popover:popover-open",
            "has-open-glass-select",
            ".shortcuts-dialog",
            ".kbd-cap",
            ".search-kbd-hint",
            "overflow-x: clip",
        ):
            self.assertIn(token, self.css_no_comments, f"style.css 缺少必要樣式：{token}")

        # 確認 @supports not (scrollbar-color: auto) 內部確實含 scrollbar-width: auto 重設
        webkit_fallback = re.search(
            r"@supports\s+not\s*\(\s*scrollbar-color\s*:\s*auto\s*\)\s*\{([\s\S]*?)\n\}",
            self.css_no_comments,
        )
        self.assertIsNotNone(webkit_fallback, "缺少 @supports not (scrollbar-color: auto) 回退區塊")
        self.assertIn("scrollbar-width: auto", webkit_fallback.group(1))

        # 驗證 .price-table 採用 table-layout: fixed 且無任何會撐爆 1280px 桌機的 min-width（> 1024px）
        price_table_blocks = re.findall(
            r"\.price-table\s*\{([^}]*)\}",
            self.css_no_comments,
        )
        self.assertTrue(price_table_blocks, "找不到 .price-table 規則")
        merged_pt = "\n".join(price_table_blocks)
        self.assertIn("table-layout: fixed", merged_pt)
        self.assertIn("width: 100%", merged_pt)
        for mw in re.findall(r"min-width\s*:\s*(\d+)px", merged_pt):
            self.assertLessEqual(int(mw), 1024, f".price-table min-width 過寬將導致桌機橫向捲軸：{mw}px")

        # 不可對 html 或 body 套用會破壞 position: sticky 的 overflow-x: hidden
        for sel_name in ("html", "body"):
            for blk in re.findall(rf"(?:^|\n){sel_name}\s*\{{([^}}]*)\}}", self.css_no_comments):
                self.assertNotIn("overflow-x: hidden", blk, f"{sel_name} 不可使用 overflow-x: hidden 破壞 sticky")

        # 確認零 SVG <filter>
        self.assertNotRegex(self.html_no_comments, r"<(?:filter|feGaussianBlur)\b")

    def test_glass_select_cursor_visibility_css_and_sync_regression(self) -> None:
        """回歸測試：展開語言選單或任一 GlassSelect 浮層時，禁止 cursor: none 殘留，且強制恢復系統游標並與 JS 精準同步。"""
        def split_top_level_selectors(sel_text: str) -> list[str]:
            parts: list[str] = []
            buf: list[str] = []
            depth = 0
            for ch in sel_text:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth = max(0, depth - 1)
                if ch == "," and depth == 0:
                    item = "".join(buf).strip()
                    if item:
                        parts.append(item)
                    buf = []
                else:
                    buf.append(ch)
            tail = "".join(buf).strip()
            if tail:
                parts.append(tail)
            return parts

        # 1. 所有 cursor: none 的 CSS 規則（含 body.fx-cursor-active 及其子元素）皆必須從源頭排除 GlassSelect 開啟狀態
        cursor_none_selectors: list[str] = []
        cursor_auto_blocks: list[tuple[str, str]] = []
        cursor_pointer_blocks: list[tuple[str, str]] = []
        cursor_text_blocks: list[tuple[str, str]] = []
        hide_fx_cursor_blocks: list[tuple[str, str]] = []

        for raw_block in self.css_no_comments.split("}"):
            if "{" not in raw_block:
                continue
            sel, body = raw_block.rsplit("{", 1)
            sel_clean = sel.strip()
            body_clean = body.strip()
            if re.search(r"\bcursor\s*:\s*none\b", body_clean):
                for s in split_top_level_selectors(sel_clean):
                    cursor_none_selectors.append(s)
            if "has-open-glass-select" in sel_clean and re.search(r"\bcursor\s*:\s*auto\s*!important", body_clean):
                cursor_auto_blocks.append((sel_clean, body_clean))
            if "has-open-glass-select" in sel_clean and re.search(r"\bcursor\s*:\s*pointer\s*!important", body_clean):
                cursor_pointer_blocks.append((sel_clean, body_clean))
            if "has-open-glass-select" in sel_clean and re.search(r"\bcursor\s*:\s*text\s*!important", body_clean):
                cursor_text_blocks.append((sel_clean, body_clean))
            if "has-open-glass-select" in sel_clean and ".fx-cursor-svg" in sel_clean:
                hide_fx_cursor_blocks.append((sel_clean, body_clean))

        self.assertGreaterEqual(
            len(cursor_none_selectors),
            9,
            "應涵蓋 body.fx-cursor-active 本體與 8 類互動元素的 cursor: none 選擇器",
        )
        required_exclusions = (
            ":not(.has-open-dialog)",
            ":not(:has(dialog[open]))",
            ":not(.has-open-glass-select)",
            ":not(:has(.glass-select-popover:popover-open))",
            ":not(:has(.glass-select-popover.is-fallback-open))",
        )
        for sel in cursor_none_selectors:
            self.assertIn("body.fx-cursor-active", sel, f"非預期 cursor: none 選擇器：{sel}")
            for excl in required_exclusions:
                self.assertIn(
                    excl,
                    sel,
                    f"隱藏原生游標的規則遺漏排除條件 {excl}，將導致展開選單時游標消失：{sel}",
                )

        # 2. 開啟 GlassSelect 時恢復系統游標的規則必須具備 !important 且覆蓋三種開啟條件與內外部元素
        self.assertTrue(cursor_auto_blocks, "缺少展開 GlassSelect 時恢復 cursor: auto !important 的規則")
        merged_auto_sel = "\n".join(s for s, _ in cursor_auto_blocks)
        for tok in (
            "body.has-open-glass-select",
            "body:has(.glass-select-popover:popover-open)",
            "body:has(.glass-select-popover.is-fallback-open)",
        ):
            self.assertIn(tok, merged_auto_sel, f"cursor: auto !important 規則缺少條件：{tok}")

        self.assertTrue(cursor_pointer_blocks, "缺少展開 GlassSelect 時恢復 cursor: pointer !important 的規則")
        merged_ptr_sel = "\n".join(s for s, _ in cursor_pointer_blocks)
        for tok in (
            "body.has-open-glass-select",
            "body:has(.glass-select-popover:popover-open)",
            "body:has(.glass-select-popover.is-fallback-open)",
            ".glass-select-trigger",
            ".glass-select-option",
            ".glass-select-search-clear",
            "button",
            "a",
        ):
            self.assertIn(tok, merged_ptr_sel, f"cursor: pointer !important 規則缺少目標：{tok}")

        self.assertTrue(cursor_text_blocks, "缺少展開 GlassSelect 時恢復 cursor: text !important 的規則")
        merged_txt_sel = "\n".join(s for s, _ in cursor_text_blocks)
        for tok in (
            "body.has-open-glass-select",
            "body:has(.glass-select-popover:popover-open)",
            "body:has(.glass-select-popover.is-fallback-open)",
            ".glass-select-search-input",
        ):
            self.assertIn(tok, merged_txt_sel, f"cursor: text !important 規則缺少目標：{tok}")

        self.assertTrue(hide_fx_cursor_blocks, "缺少展開 GlassSelect 時隱藏自訂水晶游標的規則")
        merged_hide_sel = "\n".join(s for s, _ in hide_fx_cursor_blocks)
        self.assertIn(".glass-select-popover:popover-open", merged_hide_sel)
        self.assertIn(".glass-select-popover.is-fallback-open", merged_hide_sel)

        # 3. Node VM 動態實測：原生 Popover 模式與 Fallback 模式下，開合/選選項/Esc/外部關閉/銷毀皆精準同步 has-open-glass-select
        node_script = r"""
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [staticDir] = process.argv.slice(2);

class MiniClassList {
  constructor() { this.set = new Set(); }
  add(...cs) { cs.forEach((c) => c && this.set.add(c)); }
  remove(...cs) { cs.forEach((c) => this.set.delete(c)); }
  toggle(c, force) {
    const next = force === undefined ? !this.set.has(c) : Boolean(force);
    if (next) this.set.add(c); else this.set.delete(c);
    return next;
  }
  contains(c) { return this.set.has(c); }
}

class PopoverEl {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.attributes = new Map();
    this.listeners = new Map();
    this.dataset = {};
    this.style = { setProperty() {} };
    this.classList = new MiniClassList();
    this.hidden = false;
    this.disabled = false;
    this.tabIndex = 0;
    this.value = '';
    this.textContent = '';
    this.isConnected = true;
    this._popoverOpen = false;
  }
  get id() { return this.attributes.get('id') || ''; }
  set id(v) { this.attributes.set('id', String(v)); }
  get popover() { return this.attributes.get('popover') ?? null; }
  set popover(v) { this.attributes.set('popover', String(v)); }
  get className() { return Array.from(this.classList.set).join(' '); }
  set className(v) {
    this.classList = new MiniClassList();
    String(v || '').split(/\s+/).filter(Boolean).forEach((c) => this.classList.add(c));
  }
  get options() {
    return this.children.filter((c) => c.tagName === 'OPTION');
  }
  setAttribute(k, v) {
    this.attributes.set(k, String(v));
    if (k === 'class') this.className = v;
  }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  removeAttribute(k) { this.attributes.delete(k); }
  hasAttribute(k) { return this.attributes.has(k); }
  append(...nodes) {
    for (const n of nodes) {
      if (!n) continue;
      if (n.tagName === '#FRAGMENT') { this.append(...n.children); continue; }
      n.parentNode = this;
      this.children.push(n);
    }
  }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  remove() {
    if (!this.parentNode) return;
    const idx = this.parentNode.children.indexOf(this);
    if (idx >= 0) this.parentNode.children.splice(idx, 1);
    this.parentNode = null;
  }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(fn);
  }
  removeEventListener(type, fn) {
    const arr = this.listeners.get(type);
    if (!arr) return;
    const idx = arr.indexOf(fn);
    if (idx >= 0) arr.splice(idx, 1);
  }
  dispatchEvent(ev) {
    const list = this.listeners.get(ev.type) || [];
    for (const fn of [...list]) fn(ev);
    return true;
  }
  closest(sel) {
    let cur = this;
    while (cur) {
      if (sel === '.glass-select-host' && cur.classList.contains('glass-select-host')) return cur;
      if (sel === 'dialog' && cur.tagName === 'DIALOG') return cur;
      cur = cur.parentNode;
    }
    return null;
  }
  contains(other) {
    let cur = other;
    while (cur) {
      if (cur === this) return true;
      cur = cur.parentNode;
    }
    return false;
  }
  matches(sel) {
    if (sel === ':popover-open') return this._popoverOpen;
    return false;
  }
  showPopover() {
    if (this._failShowPopover) throw new Error('Simulated showPopover failure');
    if (this._popoverOpen) return;
    this.dispatchEvent({ type: 'beforetoggle', oldState: 'closed', newState: 'open' });
    this._popoverOpen = true;
    queueMicrotask(() => {
      this.dispatchEvent({ type: 'toggle', oldState: 'closed', newState: 'open' });
    });
  }
  hidePopover() {
    if (!this._popoverOpen) return;
    this.dispatchEvent({ type: 'beforetoggle', oldState: 'open', newState: 'closed' });
    this._popoverOpen = false;
    queueMicrotask(() => {
      this.dispatchEvent({ type: 'toggle', oldState: 'open', newState: 'closed' });
    });
  }
  focus() {}
  blur() {}
  getBoundingClientRect() { return { left: 900, right: 1060, top: 20, bottom: 52, width: 160, height: 32 }; }
}

const bodyEl = new PopoverEl('body');
const docListeners = new Map();
globalThis.Node = PopoverEl;
globalThis.Element = PopoverEl;
globalThis.HTMLElement = PopoverEl;
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.window = {
  innerWidth: 1280,
  innerHeight: 800,
  location: { hostname: 'superboy234.github.io', origin: 'https://superboy234.github.io' },
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  addEventListener() {},
  removeEventListener() {},
};
globalThis.requestAnimationFrame = (cb) => cb();
globalThis.document = {
  documentElement: { dataset: {}, lang: 'zh-Hant' },
  body: bodyEl,
  activeElement: null,
  createElement: (tag) => new PopoverEl(tag),
  createElementNS: (_ns, tag) => new PopoverEl(tag),
  createDocumentFragment: () => new PopoverEl('#fragment'),
  getElementById: () => null,
  querySelector: () => null,
  querySelectorAll: () => [],
  addEventListener(type, fn) {
    if (!docListeners.has(type)) docListeners.set(type, []);
    docListeners.get(type).push(fn);
  },
  removeEventListener(type, fn) {
    const arr = docListeners.get(type);
    if (!arr) return;
    const idx = arr.indexOf(fn);
    if (idx >= 0) arr.splice(idx, 1);
  },
};

globalThis.__IG_TEST_MODE__ = true;
await import(pathToFileURL(path.join(staticDir, 'app.js')).href);
const eng = globalThis.__IG_STATIC_ENGINE__;

const flush = () => new Promise((r) => setTimeout(r, 0));

const host = new PopoverEl('div');
host.className = 'glass-select-host';
host.dataset.glassSelect = 'lang';
const sel = new PopoverEl('select');
sel.id = 'lang-select';
for (const code of ['zh-Hant', 'zh-Hans', 'en', 'ja']) {
  const o = new PopoverEl('option');
  o.value = code;
  o.textContent = code;
  sel.append(o);
}
sel.value = 'zh-Hant';
host.append(sel);
bodyEl.append(host);

const inst = eng.mountGlassSelect(sel);
const beforeOpen = bodyEl.classList.contains('has-open-glass-select');

// 1. 原生 Popover 開啟 -> 點選選項（英文）收合
inst.open();
const usedNativePopover = inst.popoverEl._popoverOpen === true && !inst.popoverEl.classList.contains('is-fallback-open');
const afterOpenImmediate = bodyEl.classList.contains('has-open-glass-select');
await flush();
const afterOpenToggle = bodyEl.classList.contains('has-open-glass-select');
const enBtn = inst.listEl.children.find((n) => n.dataset?.value === 'en');
enBtn.dispatchEvent({ type: 'click', preventDefault() {}, stopPropagation() {} });
const afterSelectImmediate = bodyEl.classList.contains('has-open-glass-select');
await flush();
const afterSelectToggle = bodyEl.classList.contains('has-open-glass-select');

// 2. 原生 Popover 開啟 -> Esc 關閉
inst.open();
await flush();
const openBeforeEsc = bodyEl.classList.contains('has-open-glass-select');
inst.popoverEl.dispatchEvent({ type: 'keydown', key: 'Escape', preventDefault() {}, stopPropagation() {} });
const afterEscImmediate = bodyEl.classList.contains('has-open-glass-select');
await flush();
const afterEscToggle = bodyEl.classList.contains('has-open-glass-select');

// 3. 原生 Popover 模擬外部點擊 light-dismiss（直接 hidePopover）
inst.open();
await flush();
const openBeforeDismiss = bodyEl.classList.contains('has-open-glass-select');
inst.popoverEl.hidePopover();
await flush();
const afterDismiss = bodyEl.classList.contains('has-open-glass-select');

// 4. Fallback 模式（showPopover 拋錯退回 is-fallback-open）開合與銷毀
inst.popoverEl._failShowPopover = true;
inst.open();
const fallbackOpenBody = bodyEl.classList.contains('has-open-glass-select');
const fallbackIsOpen = inst.isOpen();
inst.close({ restoreFocus: false });
const fallbackClosedBody = bodyEl.classList.contains('has-open-glass-select');
const fallbackClosedIsOpen = inst.isOpen();

// 5. 開啟狀態下直接 destroy() 不可殘留 body class
inst.open();
const openBeforeDestroy = bodyEl.classList.contains('has-open-glass-select');
inst.destroy();
const afterDestroy = bodyEl.classList.contains('has-open-glass-select');

process.stdout.write(JSON.stringify({
  beforeOpen,
  usedNativePopover,
  afterOpenImmediate,
  afterOpenToggle,
  afterSelectImmediate,
  afterSelectToggle,
  selectedValue: sel.value,
  openBeforeEsc,
  afterEscImmediate,
  afterEscToggle,
  openBeforeDismiss,
  afterDismiss,
  fallbackOpenBody,
  fallbackIsOpen,
  fallbackClosedBody,
  fallbackClosedIsOpen,
  openBeforeDestroy,
  afterDestroy,
}));
"""
        with tempfile.TemporaryDirectory(prefix="ig_glass_cursor_") as tmp:
            script_path = Path(tmp) / "test_glass_cursor.mjs"
            script_path.write_text(node_script, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(script_path), str(STATIC_DIR)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
        self.assertEqual(proc.returncode, 0, f"Node VM GlassSelect 游標同步測試失敗：\n{proc.stderr}\n{proc.stdout}")
        out = json.loads(proc.stdout.strip())
        self.assertFalse(out["beforeOpen"])
        self.assertTrue(out["usedNativePopover"])
        self.assertTrue(out["afterOpenImmediate"])
        self.assertTrue(out["afterOpenToggle"])
        self.assertFalse(out["afterSelectImmediate"])
        self.assertFalse(out["afterSelectToggle"])
        self.assertEqual(out["selectedValue"], "en")
        self.assertTrue(out["openBeforeEsc"])
        self.assertFalse(out["afterEscImmediate"])
        self.assertFalse(out["afterEscToggle"])
        self.assertTrue(out["openBeforeDismiss"])
        self.assertFalse(out["afterDismiss"])
        self.assertTrue(out["fallbackOpenBody"])
        self.assertTrue(out["fallbackIsOpen"])
        self.assertFalse(out["fallbackClosedBody"])
        self.assertFalse(out["fallbackClosedIsOpen"])
        self.assertTrue(out["openBeforeDestroy"])
        self.assertFalse(out["afterDestroy"])

    def test_node_vm_glass_select_language_search_sync_and_shortcuts(self) -> None:
        """透過 Node VM 實測 GlassSelect 語言雙語選單、多語搜尋過濾、DOM 同步與全域鍵盤快捷鍵系統。"""
        node_script = r"""
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [staticDir] = process.argv.slice(2);

const memStorage = new Map();
globalThis.localStorage = {
  getItem: (k) => (memStorage.has(k) ? memStorage.get(k) : null),
  setItem: (k, v) => { memStorage.set(k, String(v)); },
  removeItem: (k) => { memStorage.delete(k); },
};

// 輕量模擬 DOM 節點，實測 mountGlassSelect + 切換同步
class MiniClassList {
  constructor() { this.set = new Set(); }
  add(...cs) { cs.forEach((c) => c && this.set.add(c)); }
  remove(...cs) { cs.forEach((c) => this.set.delete(c)); }
  toggle(c, force) {
    if (force === undefined) {
      if (this.set.has(c)) { this.set.delete(c); return false; }
      this.set.add(c); return true;
    }
    if (force) this.set.add(c); else this.set.delete(c);
    return Boolean(force);
  }
  contains(c) { return this.set.has(c); }
}

class MiniEl {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.attributes = new Map();
    this.listeners = new Map();
    this.dataset = {};
    this.style = { setProperty() {} };
    this.classList = new MiniClassList();
    this.hidden = false;
    this.disabled = false;
    this.tabIndex = 0;
    this.value = '';
    this.textContent = '';
    this.isConnected = true;
    this._popoverOpen = false;
  }
  get id() { return this.attributes.get('id') || ''; }
  set id(v) { this.attributes.set('id', String(v)); }
  get className() { return Array.from(this.classList.set).join(' '); }
  set className(v) {
    this.classList = new MiniClassList();
    String(v || '').split(/\s+/).filter(Boolean).forEach((c) => this.classList.add(c));
  }
  get options() {
    const out = [];
    const walk = (n) => {
      for (const ch of n.children) {
        if (ch.tagName === 'OPTION') out.push(ch);
        else if (ch.tagName === 'OPTGROUP') walk(ch);
      }
    };
    walk(this);
    return out;
  }
  setAttribute(k, v) {
    this.attributes.set(k, String(v));
    if (k === 'class') this.className = v;
  }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  removeAttribute(k) { this.attributes.delete(k); }
  hasAttribute(k) { return this.attributes.has(k); }
  append(...nodes) {
    for (const n of nodes) {
      if (!n) continue;
      if (n.tagName === '#FRAGMENT') {
        this.append(...n.children);
        continue;
      }
      n.parentNode = this;
      this.children.push(n);
    }
  }
  replaceChildren(...nodes) {
    this.children = [];
    this.append(...nodes);
  }
  insertBefore(newNode, refNode) {
    const idx = this.children.indexOf(refNode);
    newNode.parentNode = this;
    if (idx >= 0) this.children.splice(idx, 0, newNode);
    else this.children.push(newNode);
  }
  remove() {
    if (!this.parentNode) return;
    const idx = this.parentNode.children.indexOf(this);
    if (idx >= 0) this.parentNode.children.splice(idx, 1);
    this.parentNode = null;
  }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(fn);
  }
  removeEventListener() {}
  dispatchEvent(ev) {
    const list = this.listeners.get(ev.type) || [];
    for (const fn of list) fn(ev);
    return true;
  }
  closest(sel) {
    let cur = this;
    while (cur) {
      if (sel === '.glass-select-host' && cur.classList.contains('glass-select-host')) return cur;
      if (sel === 'dialog' && cur.tagName === 'DIALOG') return cur;
      cur = cur.parentNode;
    }
    return null;
  }
  contains(other) {
    let cur = other;
    while (cur) {
      if (cur === this) return true;
      cur = cur.parentNode;
    }
    return false;
  }
  focus() {}
  blur() {}
  getBoundingClientRect() { return { left: 900, right: 1060, top: 20, bottom: 52, width: 160, height: 32 }; }
  collectText() {
    const parts = [];
    if (this.textContent) parts.push(this.textContent);
    for (const ch of this.children) parts.push(ch.collectText());
    return parts.join(' ').replace(/\s+/g, ' ').trim();
  }
}

const bodyEl = new MiniEl('body');
globalThis.Node = MiniEl;
globalThis.Element = MiniEl;
globalThis.HTMLElement = MiniEl;
globalThis.window = {
  innerWidth: 1280,
  innerHeight: 800,
  location: { hostname: 'superboy234.github.io', origin: 'https://superboy234.github.io' },
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  addEventListener() {},
  removeEventListener() {},
};
globalThis.requestAnimationFrame = (cb) => cb();
globalThis.document = {
  documentElement: { dataset: {}, lang: 'zh-Hant' },
  body: bodyEl,
  activeElement: null,
  createElement: (tag) => new MiniEl(tag),
  createElementNS: (_ns, tag) => new MiniEl(tag),
  createDocumentFragment: () => new MiniEl('#fragment'),
  getElementById: () => null,
  querySelector: () => null,
  querySelectorAll: () => [],
  addEventListener() {},
  removeEventListener() {},
};

globalThis.__IG_TEST_MODE__ = true;
await import(pathToFileURL(path.join(staticDir, 'app.js')).href);
const eng = globalThis.__IG_STATIC_ENGINE__;

// 1. 驗證全站 6 個 <select> 納管與搜尋門檻
const ids = eng.GLASS_SELECT_IDS;
const threshold = eng.GLASS_SELECT_SEARCH_THRESHOLD;

// 2. 驗證 4 語系 topbar.langTip 皆含國際詞 Language，且語言選單 4 項皆含原生名 + 國際英文副標
const langTips = {};
for (const lang of eng.i18n.SUPPORTED_LANGS) {
  langTips[lang] = eng.i18n.t('topbar.langTip', null, lang);
}
const langEntries = eng.buildGlassSelectEntriesFromSelect(null, 'lang');

// 3. 驗證 37 主力區地區選單搜尋（JP / Japan / 日本 / UAH / 烏克蘭 / 無命中）
const regionEntries = eng.buildGlassSelectEntriesFromSelect(null, 'region', {
  lang: 'zh-Hant',
  autoDetected: { country: 'TW', currency: 'TWD', source: 'timezone', manual: false },
});
const regionSearch = {
  total: regionEntries.length,
  firstAuto: regionEntries[0],
  jpByCode: eng.filterGlassSelectEntries(regionEntries, 'JP').map((x) => x.value),
  jpByEn: eng.filterGlassSelectEntries(regionEntries, 'Japan').map((x) => x.value),
  jpByZh: eng.filterGlassSelectEntries(regionEntries, '日本').map((x) => x.value),
  uaByCur: eng.filterGlassSelectEntries(regionEntries, 'UAH').map((x) => x.value),
  uaByZh: eng.filterGlassSelectEntries(regionEntries, '烏克蘭').map((x) => x.value),
  emptyHit: eng.filterGlassSelectEntries(regionEntries, 'NoSuchRegion999').length,
};

// 4. 驗證幣別選單搜尋（含 optgroup 分組過濾與多語匹配）
const fakeCurSelect = new MiniEl('select');
fakeCurSelect.id = 'single-currency-select';
const gMajor = new MiniEl('optgroup');
gMajor.label = '主力幣別';
for (const c of ['UAH', 'JPY', 'TWD', 'USD', 'EUR']) {
  const o = new MiniEl('option');
  o.value = c;
  o.textContent = c;
  gMajor.append(o);
}
fakeCurSelect.append(gMajor);
const curEntries = eng.buildGlassSelectEntriesFromSelect(fakeCurSelect, 'currency', {
  lang: 'zh-Hant',
  currencyMap: new Map([
    ['UAH', { currency: 'UAH', name_zh: '烏克蘭赫里夫納', country_codes: ['UA'], tier: 'major', is_anomaly_fx: false }],
    ['JPY', { currency: 'JPY', name_zh: '日圓', country_codes: ['JP'], tier: 'major', is_anomaly_fx: false }],
    ['TWD', { currency: 'TWD', name_zh: '新台幣', country_codes: ['TW'], tier: 'major', is_anomaly_fx: false }],
    ['USD', { currency: 'USD', name_zh: '美元', country_codes: ['US'], tier: 'major', is_anomaly_fx: false }],
    ['EUR', { currency: 'EUR', name_zh: '歐元', country_codes: ['DE', 'FR'], tier: 'major', is_anomaly_fx: false }],
  ]),
});
const curSearch = {
  uahByZh: eng.filterGlassSelectEntries(curEntries, '烏克蘭').filter((x) => x.type === 'option').map((x) => x.value),
  jpyByEn: eng.filterGlassSelectEntries(curEntries, 'Japan').filter((x) => x.type === 'option').map((x) => x.value),
  eurByDe: eng.filterGlassSelectEntries(curEntries, 'DE').filter((x) => x.type === 'option').map((x) => x.value),
};

// 5. 驗證真實掛載 mountGlassSelect 並切換語言與地區時，底層 <select> 與視覺觸發鈕同步
const hostLang = new MiniEl('div');
hostLang.className = 'glass-select-host';
hostLang.dataset.glassSelect = 'lang';
const selLang = new MiniEl('select');
selLang.id = 'lang-select';
selLang.setAttribute('data-tip', eng.i18n.t('topbar.langTip', null, 'zh-Hant'));
for (const code of ['zh-Hant', 'zh-Hans', 'en', 'ja']) {
  const o = new MiniEl('option');
  o.value = code;
  o.textContent = code;
  selLang.append(o);
}
selLang.value = 'zh-Hant';
hostLang.append(selLang);
bodyEl.append(hostLang);

let langChangeCount = 0;
selLang.addEventListener('change', () => { langChangeCount += 1; });
const langInst = eng.mountGlassSelect(selLang);
const triggerBefore = langInst.triggerBtn.collectText();
selLang.value = 'ja';
selLang.dispatchEvent(new Event('change'));
const triggerAfterJa = langInst.triggerBtn.collectText();
langInst.destroy();

// 5b. 驗證地區選單掛載與點擊選項同步底層 <select> 與視覺觸發鈕
const hostReg = new MiniEl('div');
hostReg.className = 'glass-select-host';
hostReg.dataset.glassSelect = 'region';
const selReg = new MiniEl('select');
selReg.id = 'user-region-select';
for (const code of ['auto', 'TW', 'JP', 'UA']) {
  const o = new MiniEl('option');
  o.value = code;
  o.textContent = code;
  selReg.append(o);
}
selReg.value = 'auto';
hostReg.append(selReg);
bodyEl.append(hostReg);

let regChangeCount = 0;
selReg.addEventListener('change', () => { regChangeCount += 1; });
const regInst = eng.mountGlassSelect(selReg);
const regTriggerAuto = regInst.triggerBtn.collectText();
regInst.open();
const jpBtn = regInst.listEl.children.find((n) => n.dataset && n.dataset.value === 'JP');
jpBtn.dispatchEvent({ type: 'click', preventDefault() {}, stopPropagation() {} });
const regValueAfterClick = selReg.value;
const regTriggerAfterJp = regInst.triggerBtn.collectText();
regInst.destroy();

// 6. 驗證快捷鍵輸入框防誤觸與全部 10 組按鍵派發
const editableChecks = {
  input: eng.isEditableShortcutTarget({ tagName: 'INPUT' }),
  textarea: eng.isEditableShortcutTarget({ tagName: 'TEXTAREA' }),
  select: eng.isEditableShortcutTarget({ tagName: 'SELECT' }),
  contentEditable: eng.isEditableShortcutTarget({ tagName: 'DIV', isContentEditable: true }),
  button: eng.isEditableShortcutTarget({ tagName: 'BUTTON' }),
  body: eng.isEditableShortcutTarget({ tagName: 'BODY' }),
};

const fired = [];
let dialogOpen = false;
let watchLaterOpen = false;
let shortcutsOpen = false;
let selectOpen = false;
let searchFocused = false;
let activeTarget = { tagName: 'BODY' };

const hooks = {
  hasOpenDialog: () => dialogOpen,
  isWatchLaterOpen: () => watchLaterOpen,
  isShortcutsOpen: () => shortcutsOpen,
  hasOpenGlassSelect: () => selectOpen,
  getActiveElement: () => activeTarget,
  focusSearch: () => { fired.push('focus-search'); searchFocused = true; },
  blurSearchIfFocused: () => {
    if (!searchFocused) return false;
    searchFocused = false;
    fired.push('blur-search');
    return true;
  },
  closeGlassSelects: () => { if (selectOpen) { selectOpen = false; fired.push('close-select'); } },
  closeOpenDialogs: () => {
    dialogOpen = false; watchLaterOpen = false; shortcutsOpen = false;
    fired.push('close-dialog');
  },
  toggleAdvanced: () => fired.push('toggle-advanced'),
  toggleWatchLater: () => {
    watchLaterOpen = !watchLaterOpen;
    dialogOpen = watchLaterOpen;
    fired.push('toggle-watch-later');
  },
  openLucky: () => fired.push('open-lucky'),
  resetFilters: () => fired.push('reset-filters'),
  toggleCurrency: () => fired.push('toggle-currency'),
  cycleTheme: () => fired.push('cycle-theme'),
  prevPage: () => fired.push('prev-page'),
  nextPage: () => fired.push('next-page'),
  toggleShortcuts: () => {
    shortcutsOpen = !shortcutsOpen;
    dialogOpen = shortcutsOpen;
    fired.push('toggle-shortcuts');
  },
};

const mkEv = (key, opts = {}) => ({
  key,
  ctrlKey: Boolean(opts.ctrlKey),
  metaKey: Boolean(opts.metaKey),
  altKey: Boolean(opts.altKey),
  shiftKey: Boolean(opts.shiftKey),
  isComposing: Boolean(opts.isComposing),
  target: opts.target || activeTarget,
  preventDefault() {},
});

const shortcutResults = {
  slash: eng.handleGlobalShortcutKeydown(mkEv('/'), hooks),
  escBlurSearch: eng.handleGlobalShortcutKeydown(mkEv('Escape'), hooks),
  ctrlK: eng.handleGlobalShortcutKeydown(mkEv('k', { ctrlKey: true }), hooks),
  escBlurAfterCtrlK: eng.handleGlobalShortcutKeydown(mkEv('Escape'), hooks),
  advA: eng.handleGlobalShortcutKeydown(mkEv('a'), hooks),
  wlOpenW: eng.handleGlobalShortcutKeydown(mkEv('w'), hooks),
  wlCloseW: eng.handleGlobalShortcutKeydown(mkEv('W'), hooks),
  luckyL: eng.handleGlobalShortcutKeydown(mkEv('l'), hooks),
  resetR: eng.handleGlobalShortcutKeydown(mkEv('r'), hooks),
  curC: eng.handleGlobalShortcutKeydown(mkEv('c'), hooks),
  themeT: eng.handleGlobalShortcutKeydown(mkEv('t'), hooks),
  prevArrow: eng.handleGlobalShortcutKeydown(mkEv('ArrowLeft'), hooks),
  nextArrow: eng.handleGlobalShortcutKeydown(mkEv('ArrowRight'), hooks),
  prevBracket: eng.handleGlobalShortcutKeydown(mkEv('['), hooks),
  nextBracket: eng.handleGlobalShortcutKeydown(mkEv(']'), hooks),
  helpOpenQ: eng.handleGlobalShortcutKeydown(mkEv('?', { shiftKey: true }), hooks),
  helpCloseQ: eng.handleGlobalShortcutKeydown(mkEv('?', { shiftKey: true }), hooks),
  // 防誤觸測試：在 input / textarea / contenteditable / composing / Ctrl+R 中必須回 null
  blockedInInput: eng.handleGlobalShortcutKeydown(mkEv('a', { target: { tagName: 'INPUT' } }), hooks),
  blockedInTextarea: eng.handleGlobalShortcutKeydown(mkEv('r', { target: { tagName: 'TEXTAREA' } }), hooks),
  blockedInContentEditable: eng.handleGlobalShortcutKeydown(mkEv('w', { target: { tagName: 'DIV', isContentEditable: true } }), hooks),
  blockedComposing: eng.handleGlobalShortcutKeydown(mkEv('a', { isComposing: true }), hooks),
  blockedCtrlR: eng.handleGlobalShortcutKeydown(mkEv('r', { ctrlKey: true }), hooks),
  blockedAltT: eng.handleGlobalShortcutKeydown(mkEv('t', { altKey: true }), hooks),
};

process.stdout.write(JSON.stringify({
  ids,
  threshold,
  langTips,
  langEntries,
  regionSearch,
  curSearch,
  triggerBefore,
  triggerAfterJa,
  langChangeCount,
  regTriggerAuto,
  regValueAfterClick,
  regTriggerAfterJp,
  regChangeCount,
  editableChecks,
  shortcutResults,
}));
"""
        with tempfile.TemporaryDirectory(prefix="ig_glass_select_") as tmp:
            runner = Path(tmp) / "verify_glass_select.mjs"
            runner.write_text(node_script, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(runner), str(STATIC_DIR)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"Node VM GlassSelect/Shortcuts 驗證失敗：\n{proc.stderr}")
            out = json.loads(proc.stdout)

            # 1. 全站 6 個 <select> 與搜尋門檻
            self.assertEqual(
                out["ids"],
                [
                    "user-region-select",
                    "lang-select",
                    "single-currency-select",
                    "quick-sort-select",
                    "page-size-select",
                    "wl-sort-select",
                ],
            )
            self.assertEqual(out["threshold"], 8)

            # 2. 語言選單 4 項皆含原生名 + 國際英文副標 + 徽章，且 4 語 tip 永遠包含 Language
            for lang, tip in out["langTips"].items():
                self.assertIn("Language", tip, f"{lang} topbar.langTip 必須含國際詞 Language")
            lang_by_code = {x["value"]: x for x in out["langEntries"]}
            self.assertEqual(set(lang_by_code.keys()), {"zh-Hant", "zh-Hans", "en", "ja"})
            self.assertEqual(
                (lang_by_code["zh-Hant"]["badge"], lang_by_code["zh-Hant"]["primaryText"], lang_by_code["zh-Hant"]["subText"]),
                ("繁", "繁體中文", "Traditional Chinese · ZH-TW"),
            )
            self.assertEqual(
                (lang_by_code["zh-Hans"]["badge"], lang_by_code["zh-Hans"]["primaryText"], lang_by_code["zh-Hans"]["subText"]),
                ("简", "简体中文", "Simplified Chinese · ZH-CN"),
            )
            self.assertEqual(
                (lang_by_code["en"]["badge"], lang_by_code["en"]["primaryText"], lang_by_code["en"]["subText"]),
                ("EN", "English", "International · EN"),
            )
            self.assertEqual(
                (lang_by_code["ja"]["badge"], lang_by_code["ja"]["primaryText"], lang_by_code["ja"]["subText"]),
                ("JA", "日本語", "Japanese · JA"),
            )

            # 3. 地區選單（38 項 > 8）與幣別選單即時多語搜尋
            rs = out["regionSearch"]
            self.assertEqual(rs["total"], 38)
            self.assertEqual(rs["firstAuto"]["value"], "auto")
            self.assertEqual(rs["firstAuto"]["badge"], "AUTO")
            self.assertTrue(rs["firstAuto"]["dividerAfter"])
            self.assertIn("JP", rs["jpByCode"])
            self.assertIn("JP", rs["jpByEn"])
            self.assertIn("JP", rs["jpByZh"])
            self.assertIn("UA", rs["uaByCur"])
            self.assertIn("UA", rs["uaByZh"])
            self.assertEqual(rs["emptyHit"], 0)

            cs = out["curSearch"]
            self.assertIn("UAH", cs["uahByZh"])
            self.assertIn("JPY", cs["jpyByEn"])
            self.assertIn("EUR", cs["eurByDe"])

            # 4. DOM 掛載與視覺觸發鈕同步（語言＋地區點選同步底層 <select> 與 change 事件）
            self.assertIn("繁體中文", out["triggerBefore"])
            self.assertIn("ZH-TW", out["triggerBefore"])
            self.assertIn("日本語", out["triggerAfterJa"])
            self.assertIn("JA", out["triggerAfterJa"])
            self.assertEqual(out["langChangeCount"], 1)
            self.assertEqual(out["regValueAfterClick"], "JP")
            self.assertIn("日本", out["regTriggerAfterJp"])
            self.assertIn("JPY", out["regTriggerAfterJp"])
            self.assertEqual(out["regChangeCount"], 1)

            # 5. 快捷鍵防誤觸與全 10 組派發驗證
            self.assertEqual(
                out["editableChecks"],
                {
                    "input": True,
                    "textarea": True,
                    "select": True,
                    "contentEditable": True,
                    "button": False,
                    "body": False,
                },
            )
            sr = out["shortcutResults"]
            self.assertEqual(sr["slash"], "focus-search")
            self.assertEqual(sr["escBlurSearch"], "blur-search")
            self.assertEqual(sr["ctrlK"], "focus-search")
            self.assertEqual(sr["escBlurAfterCtrlK"], "blur-search")
            self.assertEqual(sr["advA"], "toggle-advanced")
            self.assertEqual(sr["wlOpenW"], "toggle-watch-later")
            self.assertEqual(sr["wlCloseW"], "toggle-watch-later")
            self.assertEqual(sr["luckyL"], "open-lucky")
            self.assertEqual(sr["resetR"], "reset-filters")
            self.assertEqual(sr["curC"], "toggle-currency")
            self.assertEqual(sr["themeT"], "cycle-theme")
            self.assertEqual(sr["prevArrow"], "prev-page")
            self.assertEqual(sr["nextArrow"], "next-page")
            self.assertEqual(sr["prevBracket"], "prev-page")
            self.assertEqual(sr["nextBracket"], "next-page")
            self.assertEqual(sr["helpOpenQ"], "toggle-shortcuts")
            self.assertEqual(sr["helpCloseQ"], "toggle-shortcuts")
            for blocked_key in (
                "blockedInInput",
                "blockedInTextarea",
                "blockedInContentEditable",
                "blockedComposing",
                "blockedCtrlR",
                "blockedAltT",
            ):
                self.assertIsNone(sr[blocked_key], f"快捷鍵在 {blocked_key} 情境下應被安全忽略")


class TestSteamRegionFallbackEnrichment(unittest.TestCase):
    """驗證 steam_enrich.py 多國鎖區回補（TW -> US -> GB -> JP）、舊快取自癒與實庫 Silent Hill Homecoming 直連。"""

    def test_is_country_restricted_and_parse_store_item_guards(self) -> None:
        import steam_enrich as se  # noqa: PLC0415

        # 1. 官方拼字 unvailable 與標準拼字 unavailable 皆辨識為鎖區
        self.assertTrue(
            se.is_country_restricted_item(
                {
                    "id": 19000,
                    "success": 15,
                    "visible": False,
                    "unvailable_for_country_restriction": True,
                    "name": "Silent Hill Homecoming",
                    "store_url_path": "app/19000/Silent_Hill_Homecoming",
                }
            )
        )
        self.assertTrue(
            se.is_country_restricted_item(
                {
                    "id": 19000,
                    "unavailable_for_country_restriction": True,
                    "name": "Silent Hill Homecoming",
                }
            )
        )
        self.assertTrue(
            se.is_country_restricted_item(
                {
                    "id": 326350,
                    "visible": False,
                    "store_url_path": "app/326350/Maszyny_Rolnicze_2015/",
                    "name": "Maszyny Rolnicze 2015",
                }
            )
        )

        # 2. 假 ID / PackageID（appid=0, app/0/）不可誤判為鎖區，且即使開啟 fallback 仍維持 valid=False
        fake_raw = {
            "id": 1062,
            "appid": 0,
            "success": 15,
            "visible": False,
            "name": "",
            "store_url_path": "app/0/",
        }
        self.assertFalse(se.is_country_restricted_item(fake_raw))
        parsed_fake = se.parse_store_item(fake_raw, requested_appid=1062, allow_restricted_fallback=True)
        self.assertFalse(parsed_fake["valid"])
        self.assertEqual(parsed_fake.get("region_checked"), se.STEAM_REGION_CHECK_VERSION)

        # 3. 真實鎖區但具備有效 app/<id>/ 路徑與名稱時，開啟 allow_restricted_fallback 回傳最小有效紀錄
        locked_raw = {
            "id": 326350,
            "success": 15,
            "visible": False,
            "unvailable_for_country_restriction": True,
            "name": "Maszyny Rolnicze 2015",
            "store_url_path": "app/326350/Maszyny_Rolnicze_2015/",
        }
        parsed_fallback = se.parse_store_item(
            locked_raw, requested_appid=326350, allow_restricted_fallback=True
        )
        self.assertTrue(parsed_fallback["valid"])
        self.assertTrue(parsed_fallback.get("region_restricted"))
        self.assertEqual(parsed_fallback["appid"], 326350)
        self.assertEqual(parsed_fallback["name_zh"], "Maszyny Rolnicze 2015")

    def test_enrich_multi_region_fallback_chain_and_cache_self_heal(self) -> None:
        from unittest import mock  # noqa: PLC0415
        from urllib.parse import parse_qs, urlparse  # noqa: PLC0415

        import steam_enrich as se  # noqa: PLC0415

        calls: list[tuple[str, str, list[int]]] = []

        def fake_http_get_json(url: str, *, timeout: int = 30, retries: int = 3) -> dict[str, Any]:
            parsed = urlparse(url)
            qs = parse_qs(parsed.query)
            input_json = json.loads(qs["input_json"][0])
            ctx = input_json.get("context") or {}
            cc = str(ctx.get("country_code") or "")
            lang = str(ctx.get("language") or "")
            ids = [int(x["appid"]) for x in input_json.get("ids") or []]
            calls.append((cc, lang, ids))

            store_items = []
            for aid in ids:
                if aid == 19000:
                    if cc == "US":
                        store_items.append(
                            {
                                "id": 19000,
                                "appid": 19000,
                                "success": 1,
                                "visible": True,
                                "type": 0,
                                "name": "Silent Hill Homecoming",
                                "store_url_path": "app/19000/Silent_Hill_Homecoming/",
                                "basic_info": {
                                    "publishers": [{"name": "KONAMI"}],
                                    "developers": [{"name": "Double Helix Games"}],
                                },
                                "tagids": [1667, 21],
                            }
                        )
                    else:
                        store_items.append(
                            {
                                "id": 19000,
                                "success": 15,
                                "visible": False,
                                "unvailable_for_country_restriction": True,
                                "name": "Silent Hill Homecoming",
                                "store_url_path": "app/19000/Silent_Hill_Homecoming/",
                            }
                        )
                elif aid == 106000:
                    if cc == "GB":
                        store_items.append(
                            {
                                "id": 106000,
                                "appid": 106000,
                                "success": 1,
                                "visible": True,
                                "type": 0,
                                "name": "The Cursed Crusade",
                                "store_url_path": "app/106000/The_Cursed_Crusade/",
                                "basic_info": {"publishers": [{"name": "ATLUS USA"}]},
                            }
                        )
                    else:
                        store_items.append(
                            {
                                "id": 106000,
                                "success": 15,
                                "visible": False,
                                "unvailable_for_country_restriction": True,
                                "name": "The Cursed Crusade",
                                "store_url_path": "app/106000/The_Cursed_Crusade/",
                            }
                        )
                elif aid == 777001:
                    if cc == "JP":
                        store_items.append(
                            {
                                "id": 777001,
                                "appid": 777001,
                                "success": 1,
                                "visible": True,
                                "type": 0,
                                "name": "JP Exclusive Visual Novel",
                                "store_url_path": "app/777001/JP_VN/",
                                "basic_info": {"publishers": [{"name": "JP Studio"}]},
                            }
                        )
                    else:
                        store_items.append(
                            {
                                "id": 777001,
                                "success": 15,
                                "visible": False,
                                "unvailable_for_country_restriction": True,
                                "name": "JP Exclusive Visual Novel",
                                "store_url_path": "app/777001/JP_VN/",
                            }
                        )
                elif aid == 326350:
                    store_items.append(
                        {
                            "id": 326350,
                            "success": 15,
                            "visible": False,
                            "unvailable_for_country_restriction": True,
                            "name": "Maszyny Rolnicze 2015",
                            "store_url_path": "app/326350/Maszyny_Rolnicze_2015/",
                        }
                    )
                elif aid == 1062:
                    store_items.append(
                        {
                            "id": 1062,
                            "appid": 0,
                            "success": 15,
                            "visible": False,
                            "name": "",
                            "store_url_path": "app/0/",
                        }
                    )
            return {"response": {"store_items": store_items}}

        with tempfile.TemporaryDirectory(prefix="ig_region_fb_") as tmp:
            tmp_dir = Path(tmp)
            meta_path = tmp_dir / "steam_meta.json"
            tags_path = tmp_dir / "steam_tags.json"

            # 預置舊版無 region_checked 的 valid: False 快取與基本標籤快取
            tags_path.write_text(
                json.dumps({"tags": {str(k): v for k, v in se.FALLBACK_TAG_MAP.items()} | {str(90000 + i): f"T{i}" for i in range(25)}}),
                encoding="utf-8",
            )
            legacy_cache = {
                "updated_at": "2026-11-01T00:00:00Z",
                "items": {
                    "19000": {"appid": 19000, "valid": False},
                    "106000": {"appid": 106000, "valid": False},
                    "777001": {"appid": 777001, "valid": False},
                    "326350": {"appid": 326350, "valid": False},
                    "1062": {"appid": 1062, "valid": False},
                },
            }
            meta_path.write_text(json.dumps(legacy_cache), encoding="utf-8")

            with mock.patch.object(se, "_http_get_json", side_effect=fake_http_get_json), mock.patch.object(
                se.time, "sleep", return_value=None
            ):
                meta_items, _, _ = se.enrich_steam_metadata(
                    [19000, 106000, 777001, 326350, 1062],
                    meta_cache_path=meta_path,
                    tags_cache_path=tags_path,
                    batch_size=100,
                    workers=1,
                )

            # 確認依序呼叫 TW/tchinese -> US/english -> GB/english -> JP/japanese，且假 ID 1062 不送回補
            self.assertEqual(
                [(cc, lang) for cc, lang, _ in calls],
                [("TW", "tchinese"), ("US", "english"), ("GB", "english"), ("JP", "japanese")],
            )
            self.assertNotIn(1062, calls[1][2])
            self.assertNotIn(1062, calls[2][2])
            self.assertNotIn(1062, calls[3][2])

            self.assertTrue(meta_items["19000"]["valid"])
            self.assertEqual(meta_items["19000"]["publishers"], ["KONAMI"])
            self.assertEqual(meta_items["19000"].get("region_fallback"), "US")

            self.assertTrue(meta_items["106000"]["valid"])
            self.assertEqual(meta_items["106000"].get("region_fallback"), "GB")

            self.assertTrue(meta_items["777001"]["valid"])
            self.assertEqual(meta_items["777001"].get("region_fallback"), "JP")

            self.assertTrue(meta_items["326350"]["valid"])
            self.assertTrue(meta_items["326350"].get("region_restricted"))
            self.assertEqual(meta_items["326350"]["name_zh"], "Maszyny Rolnicze 2015")

            self.assertFalse(meta_items["1062"]["valid"])
            self.assertEqual(meta_items["1062"].get("region_checked"), se.STEAM_REGION_CHECK_VERSION)

            # 二次執行必須 0 網路請求（全數命中快取）
            calls.clear()
            with mock.patch.object(se, "_http_get_json", side_effect=fake_http_get_json):
                se.enrich_steam_metadata(
                    [19000, 106000, 777001, 326350, 1062],
                    meta_cache_path=meta_path,
                    tags_cache_path=tags_path,
                )
            self.assertEqual(calls, [], "已自癒完成的快取二次執行應 0 網路請求")

    @unittest.skipUnless(REAL_DB_PATH.exists(), "本機尚未建立 data/indiegala.db，略過實庫整合測試")
    def test_real_db_rescued_region_locked_steam_games_and_fake_id_guards(self) -> None:
        """驗證實庫中 Silent Hill Homecoming (19000/19000_US)、GB/全鎖兜底與假 ID 守門全部正確。"""
        import db  # noqa: PLC0415

        conn = db.get_connection(REAL_DB_PATH)
        try:
            for gid in ("19000", "19000_US"):
                detail = db.get_game_detail(conn, gid)
                self.assertIsNotNone(detail, f"實庫應收錄 {gid}")
                self.assertEqual(detail["steam_appid"], 19000)
                self.assertIn("konami", str(detail.get("publisher") or "").lower())
                raw_row = conn.execute(
                    "SELECT steam_publisher FROM games WHERE id = ?", (gid,)
                ).fetchone()
                self.assertIn("KONAMI", str(raw_row["steam_publisher"] or ""))
                self.assertIn("Double Helix Games", str(detail.get("developer") or ""))
                self.assertEqual(
                    detail["steamdb_packages_url"],
                    "https://steamdb.info/app/19000/subs/",
                )

            cursed = db.get_game_detail(conn, "106000_m")
            if cursed is not None:
                self.assertEqual(cursed["steam_appid"], 106000)
                self.assertEqual(cursed["steamdb_packages_url"], "https://steamdb.info/app/106000/subs/")

            maszyny = db.get_game_detail(conn, "326350")
            if maszyny is not None:
                self.assertEqual(maszyny["steam_appid"], 326350)
                self.assertEqual(maszyny["steamdb_packages_url"], "https://steamdb.info/app/326350/subs/")

            # 撞號與假 ID / PackageID 必須維持 steam_appid=None
            for bad_gid in ("1150220", "1412913_us", "1062", "10026"):
                rec = db.get_game_detail(conn, bad_gid)
                if rec is not None:
                    self.assertIsNone(rec["steam_appid"], f"{bad_gid} 不得誤掛 steam_appid")
                    self.assertTrue(
                        str(rec["steamdb_packages_url"]).startswith("https://steamdb.info/search/?a=sub&q="),
                        f"{bad_gid} 應安全退回 SteamDB 搜尋頁",
                    )
        finally:
            conn.close()


class TestPasteLinkSearchAndPerfMode(unittest.TestCase):
    """驗證直接貼鏈結查價（前後端雙模 100% 一致、安全防注入、隱藏救援）與性能模式（Performance Mode）。"""

    LINK_PARITY_CASES: tuple[tuple[str, dict[str, Any] | None], ...] = (
        (
            "https://www.indiegala.com/store/game/clive-n-wrench/1094720",
            {
                "source": "indiegala",
                "source_label": "IndieGala",
                "mode": "game_id",
                "game_id": "1094720",
                "steam_appid": 1094720,
                "fallback_keywords": "clive n wrench",
                "canonical_query": "ig:1094720",
            },
        ),
        (
            "https://www.indiegala.com/store/game/silent-hill-homecoming/19000_US?ref=promo&utm=1#prices",
            {
                "source": "indiegala",
                "source_label": "IndieGala",
                "mode": "game_id",
                "game_id": "19000_US",
                "steam_appid": 19000,
                "fallback_keywords": "silent hill homecoming",
                "canonical_query": "ig:19000_US",
            },
        ),
        (
            "indiegala.com/store/product/puzzletime-lovely-girls/1062540_adult/",
            {
                "source": "indiegala",
                "source_label": "IndieGala",
                "mode": "game_id",
                "game_id": "1062540_adult",
                "steam_appid": 1062540,
                "fallback_keywords": "puzzletime lovely girls",
                "canonical_query": "ig:1062540_adult",
            },
        ),
        (
            "https://indiegala.com/store/game/persona-5-royal/1687950_m",
            {
                "source": "indiegala",
                "source_label": "IndieGala",
                "mode": "game_id",
                "game_id": "1687950_m",
                "steam_appid": 1687950,
                "fallback_keywords": "persona 5 royal",
                "canonical_query": "ig:1687950_m",
            },
        ),
        (
            "https://store.steampowered.com/app/19000/Silent_Hill_Homecoming/?l=tchinese#reviews",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "Silent Hill Homecoming",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "https://store.steampowered.com/agecheck/app/19000/Silent_Hill_Homecoming/",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "Silent Hill Homecoming",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "steamcommunity.com/app/1094720/discussions/",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 1094720,
                "fallback_keywords": "",
                "canonical_query": "steam:1094720",
            },
        ),
        (
            "https://steamcommunity.com/games/19000/announcements",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "steam://store/19000",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "steam://run/1094720",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 1094720,
                "fallback_keywords": "",
                "canonical_query": "steam:1094720",
            },
        ),
        (
            "steam://rungameid/19000",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "steam://nav/games/details/19000",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "https://steamdb.info/app/2124490/subs/",
            {
                "source": "steamdb",
                "source_label": "SteamDB",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 2124490,
                "fallback_keywords": "",
                "canonical_query": "steam:2124490",
            },
        ),
        (
            "steamdb.info/app/19000/charts/",
            {
                "source": "steamdb",
                "source_label": "SteamDB",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "https://www.protondb.com/app/19000",
            {
                "source": "protondb",
                "source_label": "ProtonDB",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "steamcharts.com/app/1094720",
            {
                "source": "steamcharts",
                "source_label": "SteamCharts",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 1094720,
                "fallback_keywords": "",
                "canonical_query": "steam:1094720",
            },
        ),
        (
            "https://www.steamgriddb.com/steam/19000",
            {
                "source": "steamgriddb",
                "source_label": "SteamGridDB",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "https://www.pcgamingwiki.com/api/appid.php?appid=19000",
            {
                "source": "pcgamingwiki",
                "source_label": "PCGamingWiki",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "https://gg.deals/game/silent-hill-homecoming/",
            {
                "source": "ggdeals",
                "source_label": "GG.deals",
                "mode": "slug",
                "game_id": None,
                "steam_appid": None,
                "fallback_keywords": "silent hill homecoming",
                "canonical_query": "silent hill homecoming",
            },
        ),
        (
            "gg.deals/dlc/overcooked-2-season-pass/",
            {
                "source": "ggdeals",
                "source_label": "GG.deals",
                "mode": "slug",
                "game_id": None,
                "steam_appid": None,
                "fallback_keywords": "overcooked 2 season pass",
                "canonical_query": "overcooked 2 season pass",
            },
        ),
        (
            "https://isthereanydeal.com/game/clive-n-wrench/info/",
            {
                "source": "itad",
                "source_label": "IsThereAnyDeal",
                "mode": "slug",
                "game_id": None,
                "steam_appid": None,
                "fallback_keywords": "clive n wrench",
                "canonical_query": "clive n wrench",
            },
        ),
        (
            "推薦這款 https://store.steampowered.com/app/19000/Silent_Hill_Homecoming/ 超便宜！",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "Silent Hill Homecoming",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "快看這個（steamdb.info/app/1094720/subs/）超划算",
            {
                "source": "steamdb",
                "source_label": "SteamDB",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 1094720,
                "fallback_keywords": "",
                "canonical_query": "steam:1094720",
            },
        ),
        (
            "steam:19000",
            {
                "source": "steam",
                "source_label": "Steam",
                "mode": "steam_appid",
                "game_id": None,
                "steam_appid": 19000,
                "fallback_keywords": "",
                "canonical_query": "steam:19000",
            },
        ),
        (
            "ig:1094720_US",
            {
                "source": "indiegala",
                "source_label": "IndieGala",
                "mode": "game_id",
                "game_id": "1094720_US",
                "steam_appid": 1094720,
                "fallback_keywords": "",
                "canonical_query": "ig:1094720_US",
            },
        ),
        ("javascript:alert(1)", None),
        ("javascript:fetch('https://store.steampowered.com/app/19000')", None),
        ("java\tscript:alert('steamdb.info/app/19000')", None),
        ("data:text/html,<script>alert(1)</script>", None),
        ("vbscript:msgbox(1)", None),
        ("file:///C:/Windows/win.ini", None),
        ("https://evil-indiegala.com/store/game/foo/19000", None),
        ("https://indiegala.com.evil.com/store/game/foo/19000", None),
        ("https://indiegala.com@evil.com/store/game/foo/19000", None),
        ("https://example.com/app/19000", None),
        ("Silent Hill Homecoming", None),
        ("ig:19000' OR 1=1--", None),
        ("https://www.indiegala.com/store/game/foo/19000';DROP TABLE games;--", None),
        ("", None),
    )

    def test_backend_parse_game_link_query_comprehensive_and_security(self) -> None:
        """驗證 db.parse_game_link_query 涵蓋所有支援站點、快捷前綴、分享文與安全封鎖。"""
        import db  # noqa: PLC0415

        self.assertIsNone(db.parse_game_link_query(None))
        for raw, expected in self.LINK_PARITY_CASES:
            actual = db.parse_game_link_query(raw)
            if expected is None:
                self.assertIsNone(actual, f"不應識別為遊戲連結：{raw!r}，實際：{actual!r}")
            else:
                self.assertIsNotNone(actual, f"應識別為遊戲連結：{raw!r}")
                for key, exp_val in expected.items():
                    self.assertEqual(
                        actual[key],
                        exp_val,
                        f"parse_game_link_query({raw!r})[{key!r}] 預期 {exp_val!r}，實際 {actual[key]!r}",
                    )

    @unittest.skipUnless(REAL_DB_PATH.exists(), "本機尚未建立 data/indiegala.db，略過實庫與 API 連結查價測試")
    def test_real_db_and_server_api_link_queries_and_exact_pinning(self) -> None:
        """驗證實庫與 server.py /api/games?q=... 精準查價、確切 SKU 置頂、退回搜尋與 SQL 注入防護。"""
        import db  # noqa: PLC0415
        import server  # noqa: PLC0415
        import threading  # noqa: PLC0415

        port = _find_free_port()
        httpd = server.PriceCompareHTTPServer(("127.0.0.1", port), db_path=REAL_DB_PATH)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        def api_get(path_and_query: str) -> tuple[int, dict[str, Any]]:
            conn_http = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
            try:
                conn_http.request("GET", path_and_query)
                resp = conn_http.getresponse()
                body = resp.read().decode("utf-8")
                return resp.status, json.loads(body)
            finally:
                conn_http.close()

        try:
            # 1. Steam URL 查 Silent Hill Homecoming (19000 + 19000_US)
            st, data = api_get(
                "/api/games?"
                + urlencode({"q": "https://store.steampowered.com/app/19000/Silent_Hill_Homecoming/?l=tchinese"})
            )
            self.assertEqual(st, 200)
            ids = [i["id"] for i in data["items"]]
            self.assertEqual(set(ids), {"19000", "19000_US"})
            self.assertEqual(data["total"], 2)
            self.assertEqual(data["parsed_link"]["source"], "steam")

            # 2. IndieGala 精準 SKU 置頂與 exact_link_match 標記（正反兩側 SKU 皆測試！）
            st_us, data_us = api_get(
                "/api/games?"
                + urlencode({"q": "https://www.indiegala.com/store/game/silent-hill-homecoming/19000_US"})
            )
            self.assertEqual(st_us, 200)
            self.assertEqual(data_us["items"][0]["id"], "19000_US")
            self.assertTrue(data_us["items"][0].get("exact_link_match"))
            self.assertEqual({i["id"] for i in data_us["items"]}, {"19000", "19000_US"})

            st_std, data_std = api_get(
                "/api/games?"
                + urlencode({"q": "https://www.indiegala.com/store/game/silent-hill-homecoming/19000"})
            )
            self.assertEqual(st_std, 200)
            self.assertEqual(data_std["items"][0]["id"], "19000")
            self.assertTrue(data_std["items"][0].get("exact_link_match"))
            self.assertEqual({i["id"] for i in data_std["items"]}, {"19000", "19000_US"})

            # 3. SteamDB / ProtonDB / steam:// / 分享文字夾帶 URL 命中 1094720 Clive 'N' Wrench
            for query_str in (
                "https://steamdb.info/app/1094720/subs/",
                "protondb.com/app/1094720",
                "steam://store/1094720",
                "推薦好玩遊戲 https://store.steampowered.com/agecheck/app/1094720/Clive_N_Wrench/ 快買！",
                "https://gg.deals/game/clive-n-wrench/",
                "https://isthereanydeal.com/game/clive-n-wrench/info/",
            ):
                st_c, data_c = api_get("/api/games?" + urlencode({"q": query_str}))
                self.assertEqual(st_c, 200, f"查詢失敗：{query_str}")
                self.assertIn(
                    "1094720",
                    [i["id"] for i in data_c["items"]],
                    f"{query_str} 應命中 1094720 Clive 'N' Wrench",
                )

            # 4. 快捷 ?app= 與 ?link= 參數直達
            st_app, data_app = api_get("/api/games?app=19000")
            self.assertEqual(st_app, 200)
            self.assertEqual({i["id"] for i in data_app["items"]}, {"19000", "19000_US"})

            st_lnk, data_lnk = api_get(
                "/api/games?" + urlencode({"link": "https://steamdb.info/app/1094720/subs/"})
            )
            self.assertEqual(st_lnk, 200)
            self.assertEqual([i["id"] for i in data_lnk["items"]], ["1094720"])

            # 5. 不存在 AppID 附真實 slug 自動退回關鍵字搜尋
            st_fb, data_fb = api_get(
                "/api/games?"
                + urlencode({"q": "https://store.steampowered.com/app/88888888/Clive_N_Wrench/"})
            )
            self.assertEqual(st_fb, 200)
            self.assertIn("1094720", [i["id"] for i in data_fb["items"]])
            self.assertTrue(data_fb["parsed_link"]["fallback_used"])

            # 6. SQL 注入與危險協定安全防禦（不報 500、不洩漏全庫）
            for evil_q in (
                "ig:19000' OR 1=1--",
                "https://www.indiegala.com/store/game/x/19000' UNION SELECT * FROM games--",
                "javascript:alert(1)",
                "data:text/html,<script>alert(1)</script>",
            ):
                st_e, data_e = api_get("/api/games?" + urlencode({"q": evil_q}))
                self.assertEqual(st_e, 200)
                self.assertEqual(data_e["total"], 0, f"惡意輸入不應命中商品：{evil_q}")

            # 7. db.pick_lucky_game 與 db.iter_export_rows 同樣整合連結解析
            conn = db.get_connection(REAL_DB_PATH)
            try:
                lucky = db.pick_lucky_game(conn, q="https://steamdb.info/app/1094720/subs/")
                self.assertIsNotNone(lucky)
                self.assertEqual(lucky["picked"]["id"], "1094720")

                exported = list(db.iter_export_rows(conn, q="https://www.indiegala.com/store/game/silent-hill-homecoming/19000"))
                self.assertEqual(len(exported), 2)
                self.assertEqual(exported[0]["id"], "19000")
                self.assertTrue(exported[0].get("exact_link_match"))
            finally:
                conn.close()
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)

    def test_html_css_perf_mode_and_paste_link_compliance(self) -> None:
        """驗證貼連結查價與性能模式的 HTML 元件、純 SVG 圖示、CSS 降載規則與合規紅線。"""
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        html_clean = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
        css = (STATIC_DIR / "style.css").read_text(encoding="utf-8")
        css_clean = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)

        # HTML 必要純 SVG 圖示與元件
        for token in (
            'id="ig-icon-link"',
            'id="ig-icon-bolt"',
            'id="perf-mode-btn"',
            'id="search-input-wrap"',
            'id="search-leading-icon-use"',
            'data-i18n="topbar.perfMode"',
            'data-i18n-tip="topbar.perfModeTip"',
            'data-i18n="shortcuts.pasteLinkDesc"',
            'data-i18n="shortcuts.perfModeDesc"',
        ):
            self.assertIn(token, html_clean, f"index.html 缺少必要標記：{token}")

        perf_btn_m = re.search(r'<button\b[^>]*\bid=["\']perf-mode-btn["\'][^>]*>', html_clean)
        self.assertIsNotNone(perf_btn_m)
        self.assertIn('aria-pressed="false"', perf_btn_m.group(0))
        self.assertIn("data-tip=", perf_btn_m.group(0))

        # CSS 性能模式深度降載與貼連結視覺規則
        for css_token in (
            ':root[data-perf="low"]',
            "backdrop-filter: none !important",
            "-webkit-backdrop-filter: none !important",
            "content-visibility: auto",
            "contain-intrinsic-size: auto 66px",
            ".btn-perf-mode",
            ".btn-fx-toggle.is-perf-suppressed",
            ".badge-exact-link",
            ".active-chip-link",
            ".empty-rescue-card",
        ):
            self.assertIn(css_token, css_clean, f"style.css 缺少必要規則：{css_token}")

    def test_node_vm_paste_link_parity_rescue_global_paste_and_perf_mode(self) -> None:
        """透過 Node VM 驗證前後端連結解析 100% 一致、靜態模式查價/置頂/隱藏救援、全域貼上防誤觸與性能模式。"""
        import db  # noqa: PLC0415

        cases_for_js = [raw for raw, _ in self.LINK_PARITY_CASES]
        expected_from_py = []
        for raw, _ in self.LINK_PARITY_CASES:
            res = db.parse_game_link_query(raw)
            if res is None:
                expected_from_py.append(None)
            else:
                expected_from_py.append(
                    {
                        "source": res["source"],
                        "sourceLabel": res["source_label"],
                        "mode": res["mode"],
                        "gameId": res["game_id"],
                        "steamAppId": res["steam_appid"],
                        "fallbackKeywords": res["fallback_keywords"],
                        "canonicalQuery": res["canonical_query"],
                    }
                )

        node_script = r"""
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const staticDir = process.argv[2];
const testInputs = JSON.parse(process.argv[3]);

const storage = new Map();
globalThis.localStorage = {
  getItem: (k) => (storage.has(k) ? storage.get(k) : null),
  setItem: (k, v) => storage.set(k, String(v)),
  removeItem: (k) => storage.delete(k),
};

class MiniClassList {
  constructor() { this.set = new Set(); }
  add(...cs) { cs.forEach((c) => c && this.set.add(c)); }
  remove(...cs) { cs.forEach((c) => this.set.delete(c)); }
  toggle(c, force) {
    if (force === undefined) {
      if (this.set.has(c)) { this.set.delete(c); return false; }
      this.set.add(c); return true;
    }
    if (force) this.set.add(c); else this.set.delete(c);
    return Boolean(force);
  }
  contains(c) { return this.set.has(c); }
}

function makeFakeBtn(id) {
  const attrs = new Map();
  return {
    id,
    tagName: 'BUTTON',
    classList: new MiniClassList(),
    setAttribute(k, v) { attrs.set(k, String(v)); },
    getAttribute(k) { return attrs.has(k) ? attrs.get(k) : null; },
    addEventListener() {},
  };
}

const perfBtn = makeFakeBtn('perf-mode-btn');
const fxBtn = makeFakeBtn('fx-toggle-btn');
const docEl = { dataset: {}, lang: 'zh-Hant', classList: new MiniClassList() };
const bodyEl = { classList: new MiniClassList(), append() {} };

globalThis.window = {
  innerWidth: 1280,
  innerHeight: 800,
  localStorage: globalThis.localStorage,
  location: { hostname: 'superboy234.github.io', origin: 'https://superboy234.github.io', search: '' },
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  addEventListener() {},
  removeEventListener() {},
};
globalThis.requestAnimationFrame = (cb) => cb();
globalThis.document = {
  documentElement: docEl,
  body: bodyEl,
  activeElement: null,
  getElementById: (id) => (id === 'perf-mode-btn' ? perfBtn : id === 'fx-toggle-btn' ? fxBtn : null),
  querySelector: () => null,
  querySelectorAll: () => [],
  createElement: () => ({ classList: new MiniClassList(), style: {}, setAttribute() {}, append() {}, addEventListener() {} }),
  createElementNS: () => ({ classList: new MiniClassList(), style: {}, setAttribute() {}, append() {}, addEventListener() {} }),
  createDocumentFragment: () => ({ append() {} }),
  addEventListener() {},
  removeEventListener() {},
};

globalThis.__IG_TEST_MODE__ = true;
await import(pathToFileURL(path.join(staticDir, 'app.js')).href);
const eng = globalThis.__IG_STATIC_ENGINE__;

// 1. 驗證前後端 parsePastedGameLink 100% 規則一致
const parsedFromJs = testInputs.map((raw) => {
  const p = eng.parsePastedGameLink(raw);
  if (!p) return null;
  return {
    source: p.source,
    sourceLabel: p.sourceLabel,
    mode: p.mode,
    gameId: p.gameId,
    steamAppId: p.steamAppId,
    fallbackKeywords: p.fallbackKeywords,
    canonicalQuery: p.canonicalQuery,
  };
});

// 2. 建立模擬靜態資料包測試精準查價、置頂、退回與隱藏救援計數
const catalogPayload = {
  v: 1,
  meta: { total_games: 4, on_sale_games: 2, multi_currency_games: 4, total_prices: 8, twd_rate: 32.0 },
  currencies: [
    { currency: 'USD', name_zh: '美元', usd_rate: 1.0, symbol: '$', decimals: 2, country_codes: ['US'], tier: 'major', default_selected: true, is_anomaly_fx: false },
    { currency: 'UAH', name_zh: '烏克蘭', usd_rate: 40.0, symbol: '₴', decimals: 2, country_codes: ['UA'], tier: 'major', default_selected: true, is_anomaly_fx: false },
  ],
  categories: [],
  tag_names: {},
  cur_list: ['UAH', 'USD'],
  games: [
    // 19000_US 刻意排在 19000 前面（較低 ratio），驗證貼 ig:19000 時能把 19000 置頂！
    ['19000_US', 'Silent Hill Homecoming', '', 'KONAMI', 'Double Helix', 'silent-hill-homecoming/19000_US', '19000_US.jpg', 'Steam key', ['Windows'], 0, 'rss', 0, '', 39.99, 39.99, 0, null, null, 0, 10, 'US_SKU', 19000, 3500, 62, 5, '褒貶不一', [], 0, 400, 400, 10.0, 0.25, 29.99, 10.0, 0, '2026-12-01', 0, 0, 'baseline', 0],
    ['19000', 'Silent Hill Homecoming', '', 'KONAMI', 'Double Helix', 'silent-hill-homecoming/19000', '19000.jpg', 'Steam key', ['Windows'], 0, 'rss', 0, '', 39.99, 39.99, 0, 1190, 37.18, 1, 20, 'WORLDWIDE', 19000, 3500, 62, 5, '褒貶不一', [], 0, 600, 600, 15.0, 0.375, 24.99, 15.0, 0, '2026-12-01', 0, 0, 'baseline', 0],
    ['1094720', "Clive 'N' Wrench", "Clive 'N' Wrench", 'Numskull', 'Dinosaur Bytes', 'clive-n-wrench/1094720', '1094720.jpg', 'Steam key', ['Windows'], 0, 'rss', 1, '2026-12-31', 29.99, 6.09, 79.7, 91, 2.84, 1, 30, 'WORLDWIDE', 1094720, 320, 88, 8, '極度好評', [], 0, 379, 76.97, 1.92, 0.315, 4.17, 1.92, 0, '2026-12-01', 0, 0, 'baseline', 0],
    ['1062540_adult', 'PUZZLETIME: Lovely Girls', '', 'Adult Pub', 'Adult Dev', 'puzzletime-lovely-girls/1062540_adult', '1062540_adult.jpg', 'Steam key', ['Windows'], 0, 'rss', 1, '2026-12-31', 9.99, 4.99, 50, 150, 4.68, 1, 12, 'WORLDWIDE', 1062540, 120, 90, 8, '極度好評', [], 0, 120, 60, 1.5, 0.3, 3.49, 1.5, 0, '2026-12-01', 0, 0, 'baseline', 1],
  ],
};
const pricesMajorPayload = { cur_list: ['UAH', 'USD'], prices: {} };
eng.initStaticEngineFromPayloads(catalogPayload, pricesMajorPayload);

const qSteam19000 = await eng.staticQueryGames({ q: 'https://store.steampowered.com/app/19000/Silent_Hill_Homecoming/' });
const qIg19000 = await eng.staticQueryGames({ q: 'https://www.indiegala.com/store/game/silent-hill-homecoming/19000' });
const qIg19000Us = await eng.staticQueryGames({ q: 'ig:19000_US' });
const qAdultHidden = await eng.staticQueryGames({ q: 'https://steamdb.info/app/1062540/subs/', nsfw_mode: 'sfw' });
const rescueAdultCount = await eng.countStaticHiddenLinkMatches('https://steamdb.info/app/1062540/subs/');
const q19000Hidden = await eng.staticQueryGames({ q: 'steam:19000', on_sale: true });
const rescue19000Count = await eng.countStaticHiddenLinkMatches('steam:19000');
const qFallbackSlug = await eng.staticQueryGames({ q: 'https://store.steampowered.com/app/88888888/Clive_N_Wrench/' });

// 3. 驗證全域 Ctrl+V 貼上（在輸入框內絕不誤觸；在頁面空白處攔截並帶入連結）
let appliedLinks = [];
let preventedCount = 0;
let overlaysClosed = 0;
const makePasteEvent = (text, target) => ({
  target,
  clipboardData: { getData: (t) => (t === 'text/plain' ? text : '') },
  preventDefault() { preventedCount += 1; },
});
const pasteHooks = {
  getActiveElement: () => ({ tagName: 'BODY' }),
  closeOverlays: () => { overlaysClosed += 1; },
  applyLink: (raw, parsed) => appliedLinks.push({ raw, canonical: parsed.canonicalQuery }),
};
const pasteInInput = eng.handleGlobalLinkPaste(
  makePasteEvent('https://steamdb.info/app/19000/subs/', { tagName: 'INPUT' }),
  pasteHooks
);
const pasteInTextarea = eng.handleGlobalLinkPaste(
  makePasteEvent('https://steamdb.info/app/19000/subs/', { tagName: 'TEXTAREA' }),
  pasteHooks
);
const pastePlainText = eng.handleGlobalLinkPaste(
  makePasteEvent('just normal text', { tagName: 'BODY' }),
  pasteHooks
);
const pasteEvilJs = eng.handleGlobalLinkPaste(
  makePasteEvent('javascript:alert(1)', { tagName: 'BODY' }),
  pasteHooks
);
const pasteValidOnBody = eng.handleGlobalLinkPaste(
  makePasteEvent('https://steamdb.info/app/19000/subs/', { tagName: 'BODY' }),
  pasteHooks
);

// 4. 驗證網址列分享直達參數解析
const locChecks = {
  app: eng.extractInitialQueryFromLocation('?app=19000'),
  link: eng.extractInitialQueryFromLocation('?link=https%3A%2F%2Fsteamdb.info%2Fapp%2F1094720%2Fsubs%2F'),
  q: eng.extractInitialQueryFromLocation('?q=Silent+Hill'),
  badApp: eng.extractInitialQueryFromLocation('?app=abc'),
  negApp: eng.extractInitialQueryFromLocation('?app=-9'),
};

// 5. 驗證性能模式切換（不覆寫原本 fxEnabled、P 鍵切換、持久化 ig_perf_mode_v1）
eng.state.fxEnabled = true;
eng.applyPerfMode(true, { persist: true, showToast: false });
const perfOnSnap = {
  perfAttr: docEl.dataset.perf || null,
  fxAttr: docEl.dataset.fx || null,
  fxEnabledKept: eng.state.fxEnabled,
  storedPerf: globalThis.localStorage.getItem(eng.PERF_MODE_STORAGE_KEY),
  perfAria: perfBtn.getAttribute('aria-pressed'),
  fxSuppressedClass: fxBtn.classList.contains('is-perf-suppressed'),
};

eng.applyPerfMode(false, { persist: true, showToast: false });
const perfOffSnap = {
  perfAttr: docEl.dataset.perf || null,
  fxAttr: docEl.dataset.fx || null,
  fxEnabledKept: eng.state.fxEnabled,
  storedPerf: globalThis.localStorage.getItem(eng.PERF_MODE_STORAGE_KEY),
  perfAria: perfBtn.getAttribute('aria-pressed'),
  fxSuppressedClass: fxBtn.classList.contains('is-perf-suppressed'),
};

// 原本 fxEnabled=false 時開關性能模式，關閉後應維持 false
eng.state.fxEnabled = false;
eng.applyPerfMode(true, { persist: false, showToast: false });
eng.applyPerfMode(false, { persist: false, showToast: false });
const perfRestoreFalseFx = {
  fxEnabledKept: eng.state.fxEnabled,
  fxAttr: docEl.dataset.fx || null,
};

// P 鍵快捷鍵派發與輸入框防誤觸
let pToggleCount = 0;
const pHooks = {
  hasOpenDialog: () => false,
  isWatchLaterOpen: () => false,
  isShortcutsOpen: () => false,
  hasOpenGlassSelect: () => false,
  getActiveElement: () => ({ tagName: 'BODY' }),
  togglePerfMode: () => { pToggleCount += 1; },
};
const pKeyAction = eng.handleGlobalShortcutKeydown({ key: 'p', target: { tagName: 'BODY' }, preventDefault() {} }, pHooks);
const pKeyBlockedInInput = eng.handleGlobalShortcutKeydown({ key: 'p', target: { tagName: 'INPUT' }, preventDefault() {} }, pHooks);

// 6. 驗證 4 語系全部新增 key 非空且對稱
const requiredNewKeys = [
  'topbar.perfMode', 'topbar.perfModeTip', 'topbar.fxSuppressedTip',
  'controls.searchTip', 'shortcuts.pasteLinkDesc', 'shortcuts.perfModeDesc',
  'shortcuts.toastPerfOn', 'shortcuts.toastPerfOff', 'shortcuts.toastPerfExitForFx',
  'link.chipApp', 'link.chipIg', 'link.chipSlug',
  'link.toastApp', 'link.toastIg', 'link.toastSlug',
  'link.exactBadge', 'link.exactBadgeTip',
  'link.hiddenTitle', 'link.hiddenDesc', 'link.hiddenClearBtn', 'link.hiddenClearedToast', 'link.notFound',
];
const missingI18n = {};
for (const lang of eng.i18n.SUPPORTED_LANGS) {
  const dict = eng.i18n.MESSAGES[lang];
  missingI18n[lang] = requiredNewKeys.filter((k) => !dict[k] || !String(dict[k]).trim());
}

process.stdout.write(JSON.stringify({
  parsedFromJs,
  qSteam19000Ids: qSteam19000.items.map((x) => x.id),
  qIg19000First: qIg19000.items[0] ? { id: qIg19000.items[0].id, exact: Boolean(qIg19000.items[0].exact_link_match) } : null,
  qIg19000All: qIg19000.items.map((x) => x.id),
  qIg19000UsFirst: qIg19000Us.items[0] ? { id: qIg19000Us.items[0].id, exact: Boolean(qIg19000Us.items[0].exact_link_match) } : null,
  qAdultHiddenTotal: qAdultHidden.total,
  rescueAdultCount,
  q19000HiddenTotal: q19000Hidden.total,
  rescue19000Count,
  qFallbackSlugIds: qFallbackSlug.items.map((x) => x.id),
  qFallbackUsed: Boolean(qFallbackSlug.parsed_link?.fallback_used),
  pasteInInput,
  pasteInTextarea,
  pastePlainText,
  pasteEvilJs,
  pasteValidOnBody: pasteValidOnBody ? { source: pasteValidOnBody.source, steamAppId: pasteValidOnBody.steamAppId } : null,
  appliedLinks,
  preventedCount,
  overlaysClosed,
  locChecks,
  perfOnSnap,
  perfOffSnap,
  perfRestoreFalseFx,
  pKeyAction,
  pKeyBlockedInInput,
  pToggleCount,
  missingI18n,
}));
"""
        with tempfile.TemporaryDirectory(prefix="ig_paste_perf_") as tmp:
            runner = Path(tmp) / "verify_paste_perf.mjs"
            runner.write_text(node_script, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(runner), str(STATIC_DIR), json.dumps(cases_for_js)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, f"Node VM 貼連結/性能模式驗證失敗：\n{proc.stderr}")
            out = json.loads(proc.stdout)

            # 1. 前後端 39 組案例逐欄位 100% 一致
            self.assertEqual(len(out["parsedFromJs"]), len(expected_from_py))
            for idx, (raw, js_res, py_res) in enumerate(
                zip(cases_for_js, out["parsedFromJs"], expected_from_py, strict=True)
            ):
                self.assertEqual(
                    js_res,
                    py_res,
                    f"第 {idx} 筆前後端解析不一致：{raw!r}\nJS={js_res!r}\nPY={py_res!r}",
                )

            # 2. 靜態查詢精準匹配、確切 SKU 置頂、隱藏救援計數與 slug 退回
            self.assertEqual(set(out["qSteam19000Ids"]), {"19000", "19000_US"})
            self.assertEqual(out["qIg19000First"], {"id": "19000", "exact": True})
            self.assertEqual(set(out["qIg19000All"]), {"19000", "19000_US"})
            self.assertEqual(out["qIg19000UsFirst"], {"id": "19000_US", "exact": True})
            self.assertEqual(out["qAdultHiddenTotal"], 0)
            self.assertEqual(out["rescueAdultCount"], 1)
            self.assertEqual(out["q19000HiddenTotal"], 0)
            self.assertEqual(out["rescue19000Count"], 2)
            self.assertEqual(out["qFallbackSlugIds"], ["1094720"])
            self.assertTrue(out["qFallbackUsed"])

            # 3. 全域貼上防誤觸與正確攔截
            self.assertIsNone(out["pasteInInput"])
            self.assertIsNone(out["pasteInTextarea"])
            self.assertIsNone(out["pastePlainText"])
            self.assertIsNone(out["pasteEvilJs"])
            self.assertEqual(out["pasteValidOnBody"], {"source": "steamdb", "steamAppId": 19000})
            self.assertEqual(out["preventedCount"], 1)
            self.assertEqual(out["overlaysClosed"], 1)
            self.assertEqual(len(out["appliedLinks"]), 1)

            # 4. 網址列參數直達
            self.assertEqual(out["locChecks"]["app"], "steam:19000")
            self.assertEqual(out["locChecks"]["link"], "https://steamdb.info/app/1094720/subs/")
            self.assertEqual(out["locChecks"]["q"], "Silent Hill")
            self.assertEqual(out["locChecks"]["badApp"], "")
            self.assertEqual(out["locChecks"]["negApp"], "")

            # 5. 性能模式與原 fxEnabled 無損還原 + P 鍵快捷鍵
            self.assertEqual(
                out["perfOnSnap"],
                {
                    "perfAttr": "low",
                    "fxAttr": "off",
                    "fxEnabledKept": True,
                    "storedPerf": "1",
                    "perfAria": "true",
                    "fxSuppressedClass": True,
                },
            )
            self.assertEqual(
                out["perfOffSnap"],
                {
                    "perfAttr": None,
                    "fxAttr": "on",
                    "fxEnabledKept": True,
                    "storedPerf": "0",
                    "perfAria": "false",
                    "fxSuppressedClass": False,
                },
            )
            self.assertEqual(out["perfRestoreFalseFx"], {"fxEnabledKept": False, "fxAttr": "off"})
            self.assertEqual(out["pKeyAction"], "toggle-perf-mode")
            self.assertIsNone(out["pKeyBlockedInInput"])
            self.assertEqual(out["pToggleCount"], 1)

            # 6. 4 語系全部新增 key 無缺失
            for lang, missing in out["missingI18n"].items():
                self.assertEqual(missing, [], f"{lang} 缺少新增 i18n keys：{missing}")


class TestContribDbPipeline(unittest.TestCase):
    """驗證 contrib_db.py 雙格式導出、防投毒校驗、唯讀 inspect/dry-run、原子 merge 重算與 fetch_data 整合。"""

    def _build_synthetic_db(self, tmp_dir: Path) -> Path:
        return _build_temp_db_via_fetch_data(
            tmp_dir,
            SYNTHETIC_RSS_XML,
            SAMPLE_FX_DATA,
            steam_meta=SAMPLE_STEAM_META,
            steam_tags=SAMPLE_STEAM_TAGS,
            catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
        )

    @staticmethod
    def _make_custom_pack_payload(
        games: dict[str, dict[str, Any]],
        *,
        exported_at: str = "2026-12-02T12:00:00Z",
        note: str = "unit-test",
    ) -> dict[str, Any]:
        import contrib_db  # noqa: PLC0415

        return contrib_db._build_pack_payload(
            games,
            source="catalog_ajax",
            contributor_note=note,
            exported_at=exported_at,
        )

    def test_dual_format_export_hash_parity_region_json_and_scan_mock(self) -> None:
        """1. 驗證 .igpack.json.gz / .igpack.json / .db 三格式同 SHA-256、脫敏相對路徑、region_json 與 scan mock。"""
        from unittest import mock  # noqa: PLC0415
        import contrib_db  # noqa: PLC0415

        with tempfile.TemporaryDirectory(prefix="ig_contrib_exp_") as tmp:
            tmp_dir = Path(tmp)
            src_db = self._build_synthetic_db(tmp_dir)

            out_gz = tmp_dir / "pack.igpack.json.gz"
            out_json = tmp_dir / "pack.igpack.json"
            out_db = tmp_dir / "pack.db"

            r_gz = contrib_db.export_contribution(out_gz, from_db=src_db, currencies=["TWD"], catalog_only=True)
            r_json = contrib_db.export_contribution(out_json, from_db=src_db, currencies=["TWD"], catalog_only=True)
            r_db = contrib_db.export_contribution(out_db, from_db=src_db, currencies=["TWD"], catalog_only=True)

            # 三格式 SHA-256 必須完全一致且皆通過 validate
            self.assertEqual(r_gz["sha256"], r_json["sha256"])
            self.assertEqual(r_gz["sha256"], r_db["sha256"])
            self.assertEqual(r_gz["game_count"], 1)  # 1113000_m
            for fpath in (out_gz, out_json, out_db):
                vres = contrib_db.validate_contrib_file(fpath)
                self.assertTrue(vres.ok, f"導出檔未通過校驗 ({fpath}): {vres.errors}")
                self.assertIsNotNone(vres.payload)
                g_entry = vres.payload["games"]["1113000_m"]
                self.assertTrue(
                    str(g_entry["link"]).startswith("/store/game/"),
                    f"link 應脫敏為相對路徑，實際：{g_entry['link']!r}",
                )

            # from_region_json 與 mock scan_current_region
            snap_file = tmp_dir / "TW_TWD.json"
            snap_file.write_text(json.dumps(SAMPLE_CATALOG_SNAPSHOTS[0], ensure_ascii=False), encoding="utf-8")
            out_reg = tmp_dir / "from_region.igpack.json.gz"
            r_reg = contrib_db.export_contribution(
                out_reg,
                from_region_json=snap_file,
                catalog_only=True,
                reference_db=src_db,
            )
            self.assertEqual(r_reg["game_count"], 1)
            self.assertTrue(contrib_db.validate_contrib_file(out_reg).ok)

            import catalog_sync  # noqa: PLC0415

            def fake_sync(*, out_dir: Path, workers: int = 6, max_pages: int | None = None) -> Path:
                p = Path(out_dir) / "TW_TWD.json"
                p.write_text(json.dumps(SAMPLE_CATALOG_SNAPSHOTS[0], ensure_ascii=False), encoding="utf-8")
                return p

            out_scan = tmp_dir / "from_scan.db"
            with mock.patch.object(catalog_sync, "sync_catalog_region", side_effect=fake_sync):
                r_scan = contrib_db.export_contribution(
                    out_scan,
                    scan_current_region=True,
                    catalog_only=True,
                    reference_db=src_db,
                )
            self.assertEqual(r_scan["game_count"], 1)
            self.assertTrue(contrib_db.validate_contrib_file(out_scan).ok)

    def test_validate_security_poisoning_matrix_and_cli_allow_empty(self) -> None:
        """2. 驗證防投毒／防竄改／防 SQLite TRIGGER／防 PII 矩陣與 validate contrib --allow-empty。"""
        import copy  # noqa: PLC0415
        import sqlite3  # noqa: PLC0415
        import contrib_db  # noqa: PLC0415

        # 專案 repo 內 contrib/ 應安全通過 validate --allow-empty
        proc = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "contrib_db.py"), "validate", str(PROJECT_ROOT / "contrib"), "--allow-empty"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, f"validate contrib --allow-empty 應回傳 0：\n{proc.stderr}\n{proc.stdout}")

        base_games = {
            "1113000_m": {
                "id": "1113000_m",
                "title": "Persona 4 Golden",
                "slug": "persona-4-golden",
                "link": "/store/game/persona-4-golden/1113000_m",
                "image_url": "https://www.indiegalacdn.com/store-img_game/games/medium/1113000_m.jpg",
                "drm": "Steam key",
                "platforms": "W",
                "is_dlc": False,
                "is_nsfw": False,
                "data_source": "catalog",
                "prices": {
                    "UAH": {
                        "base": 500.0,
                        "final": 300.0,
                        "discount_pct": 40.0,
                        "on_sale": True,
                        "stock_available": True,
                        "region_blocked": False,
                    }
                },
            }
        }
        good_payload = self._make_custom_pack_payload(base_games)

        with tempfile.TemporaryDirectory(prefix="ig_contrib_sec_") as tmp:
            tmp_dir = Path(tmp)
            good_json = tmp_dir / "good.igpack.json"
            contrib_db.write_contrib_pack(good_payload, good_json, compress=False)
            self.assertTrue(contrib_db.validate_contrib_file(good_json).ok)

            def check_bad_json(name: str, mutate_fn) -> None:
                bad = copy.deepcopy(good_payload)
                mutate_fn(bad)
                p = tmp_dir / f"{name}.igpack.json"
                p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
                vres = contrib_db.validate_contrib_file(p)
                self.assertFalse(vres.ok, f"惡意樣本 {name} 應被 validate 拒絕")

            # 竄改 sha256
            check_bad_json("bad_sha", lambda d: d.__setitem__("sha256", "0" * 64))
            # 負價
            def mut_neg(d):
                d["games"]["1113000_m"]["prices"]["UAH"]["final"] = -5.0
                d["sha256"] = contrib_db.compute_games_sha256(d["games"])
            check_bad_json("neg_price", mut_neg)
            # 倒掛價 final > base
            def mut_inv(d):
                d["games"]["1113000_m"]["prices"]["UAH"]["final"] = 600.0
                d["sha256"] = contrib_db.compute_games_sha256(d["games"])
            check_bad_json("final_gt_base", mut_inv)
            # 非白名單幣別
            def mut_cur(d):
                pr = d["games"]["1113000_m"]["prices"].pop("UAH")
                d["games"]["1113000_m"]["prices"]["FAKE"] = pr
                d["sha256"] = contrib_db.compute_games_sha256(d["games"])
            check_bad_json("bad_currency", mut_cur)
            # javascript: URL
            def mut_js(d):
                d["games"]["1113000_m"]["link"] = "javascript:alert(1)"
                d["sha256"] = contrib_db.compute_games_sha256(d["games"])
            check_bad_json("js_link", mut_js)
            # 惡意外連圖床
            def mut_img(d):
                d["games"]["1113000_m"]["image_url"] = "https://evil.example.com/x.jpg"
                d["sha256"] = contrib_db.compute_games_sha256(d["games"])
            check_bad_json("evil_img", mut_img)
            # 含 Windows 本機路徑與信箱 PII
            check_bad_json("win_path_pii", lambda d: d.__setitem__("contributor_note", r"from C:\Users\alice\Desktop"))
            check_bad_json("email_pii", lambda d: d.__setitem__("contributor_note", "contact bob@gmail.com"))

            # SQLite 竄改標題未重算 SHA-256 與惡意 TRIGGER
            bad_db_tamper = tmp_dir / "tamper.db"
            contrib_db.write_contrib_sqlite(good_payload, bad_db_tamper)
            self.assertTrue(contrib_db.validate_contrib_file(bad_db_tamper).ok)
            c1 = sqlite3.connect(bad_db_tamper)
            c1.execute("UPDATE games SET title = 'Hacked Title' WHERE id = '1113000_m'")
            c1.commit()
            c1.close()
            self.assertFalse(contrib_db.validate_contrib_file(bad_db_tamper).ok)

            bad_db_trigger = tmp_dir / "trigger.db"
            contrib_db.write_contrib_sqlite(good_payload, bad_db_trigger)
            c2 = sqlite3.connect(bad_db_trigger)
            c2.execute(
                "CREATE TRIGGER evil_trig AFTER INSERT ON games BEGIN SELECT 1; END;"
            )
            c2.commit()
            c2.close()
            self.assertFalse(contrib_db.validate_contrib_file(bad_db_trigger).ok)

    def test_inspect_dry_run_merge_recompute_conflicts_idempotency_and_fetch_integration(self) -> None:
        """3-5. 驗證 inspect、dry-run 0 byte 變更、smart/keep-existing/prefer-contrib、重算、冪等、原子批拒與 fetch_data 整合。"""
        import hashlib  # noqa: PLC0415
        import contrib_db  # noqa: PLC0415
        import db  # noqa: PLC0415
        import fetch_data  # noqa: PLC0415

        with tempfile.TemporaryDirectory(prefix="ig_contrib_merge_") as tmp:
            tmp_dir = Path(tmp)
            target_db = self._build_synthetic_db(tmp_dir)

            # 構造測試貢獻包（同時存成 .db 與 .igpack.json.gz）：
            # - 1113000_m (catalog): 補 UAH 225 (≈$5.00，比原本 TWD 354 ≈ $10.74 更低!) + 干擾項 RUB 10 / IRR 100 / 無庫存 ARS 5
            # - 1094720 (rss): 企圖把既有 USD 覆蓋為 0.01 (smart 應保護!) + 補齊原缺 TRY 150
            # - 9999888_contrib (新一般遊戲) + 9999777_adult (新成人 DLC)
            pack_games = {
                "1113000_m": {
                    "id": "1113000_m",
                    "title": "Persona 4 Golden",
                    "slug": "persona-4-golden",
                    "link": "/store/game/persona-4-golden/1113000_m",
                    "image_url": "https://www.indiegalacdn.com/store-img_game/games/medium/1113000_m.jpg",
                    "drm": "Steam key",
                    "platforms": "W",
                    "is_dlc": False,
                    "is_nsfw": False,
                    "data_source": "catalog",
                    "prices": {
                        "UAH": {"base": 450.0, "final": 225.0, "discount_pct": 50.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                        "RUB": {"base": 100.0, "final": 10.0, "discount_pct": 90.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                        "IRR": {"base": 1000.0, "final": 100.0, "discount_pct": 90.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                        "ARS": {"base": 50.0, "final": 5.0, "discount_pct": 90.0, "on_sale": True, "stock_available": False, "region_blocked": True},
                    },
                },
                "1094720": {
                    "id": "1094720",
                    "title": "Clive 'N' Wrench",
                    "slug": "clive-n-wrench",
                    "link": "/store/game/clive-n-wrench/1094720",
                    "image_url": "https://www.indiegalacdn.com/store-img_game/games/medium/1094720.jpg",
                    "drm": "Steam key",
                    "platforms": "W",
                    "is_dlc": False,
                    "is_nsfw": False,
                    "data_source": "catalog",
                    "prices": {
                        "USD": {"base": 29.99, "final": 0.01, "discount_pct": 99.97, "on_sale": True, "stock_available": True, "region_blocked": False},
                        "TRY": {"base": 300.0, "final": 150.0, "discount_pct": 50.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                    },
                },
                "9999888_contrib": {
                    "id": "9999888_contrib",
                    "title": "Community Horizon Quest",
                    "slug": "community-horizon-quest",
                    "link": "/store/game/community-horizon-quest/9999888_contrib",
                    "image_url": "https://www.indiegalacdn.com/store-img_game/games/medium/9999888_contrib.jpg",
                    "drm": "Steam key",
                    "platforms": "W",
                    "is_dlc": False,
                    "is_nsfw": False,
                    "data_source": "contrib",
                    "prices": {
                        "USD": {"base": 20.0, "final": 10.0, "discount_pct": 50.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                        "UAH": {"base": 400.0, "final": 180.0, "discount_pct": 55.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                    },
                },
                "9999777_adult": {
                    "id": "9999777_adult",
                    "title": "Midnight Visual Pack",
                    "slug": "midnight-visual-pack",
                    "link": "/store/game/midnight-visual-pack/9999777_adult",
                    "image_url": "https://www.indiegalacdn.com/store-img_game/games/medium/9999777_adult.jpg",
                    "drm": "Steam key",
                    "platforms": "W",
                    "is_dlc": True,
                    "is_nsfw": True,
                    "data_source": "contrib",
                    "prices": {
                        "USD": {"base": 15.0, "final": 7.5, "discount_pct": 50.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                    },
                },
            }
            payload_t1 = self._make_custom_pack_payload(pack_games, exported_at="2026-12-02T10:00:00Z")
            pack_db = tmp_dir / "contrib_t1.db"
            pack_gz = tmp_dir / "contrib_t1.igpack.json.gz"
            contrib_db.write_contrib_sqlite(payload_t1, pack_db)
            contrib_db.write_contrib_pack(payload_t1, pack_gz, compress=True)

            # inspect 唯讀預覽
            insp = contrib_db.inspect_contribution(pack_db, db_path=target_db)
            self.assertTrue(insp["validated"])
            self.assertEqual(insp["game_count"], 4)
            self.assertEqual(insp["db_preview"]["new_games"], 2)

            # dry-run 前後 DB 檔案 SHA-256 必須 0 byte 變動
            before_sha = hashlib.sha256(target_db.read_bytes()).hexdigest()
            dry_res = contrib_db.merge_contributions([pack_db], db_path=target_db, conflict="smart", dry_run=True)
            after_dry_sha = hashlib.sha256(target_db.read_bytes()).hexdigest()
            self.assertEqual(before_sha, after_dry_sha, "--dry-run 不可改動主庫任何位元組")
            self.assertTrue(dry_res["dry_run"])
            self.assertEqual(dry_res["games_added"], 2)

            # 混合含非法檔案之目錄必須前置整批拒絕，目標庫 0 byte 變動
            mixed_dir = tmp_dir / "mixed_bad"
            mixed_dir.mkdir()
            (mixed_dir / "bad.igpack.json").write_text('{"invalid": true}', encoding="utf-8")
            contrib_db.write_contrib_pack(payload_t1, mixed_dir / "ok.igpack.json.gz", compress=True)
            with self.assertRaises(ValueError):
                contrib_db.merge_contributions([mixed_dir], db_path=target_db, conflict="smart")
            self.assertEqual(before_sha, hashlib.sha256(target_db.read_bytes()).hexdigest())

            # 正式 smart 拼入 .db
            m1 = contrib_db.merge_contributions([pack_db], db_path=target_db, conflict="smart")
            self.assertEqual(m1["games_added"], 2)
            self.assertGreaterEqual(m1["prices_skipped_rss"], 1)

            conn = db.get_connection(target_db)
            try:
                p4g = db.get_game_detail(conn, "1113000_m")
                self.assertEqual(p4g["best_major_currency"], "UAH")
                self.assertAlmostEqual(float(p4g["best_major_local"]), 225.0, places=2)
                self.assertGreaterEqual(int(p4g["currency_count"]), 4)

                # RSS 遊戲 1094720 原有 USD=6.09 應受保護，且缺漏 TRY=150 已補齊
                clive = db.get_game_detail(conn, "1094720")
                self.assertAlmostEqual(float(clive["usd_final"]), 6.09, places=2)
                clive_prices = {p["currency"]: p for p in clive["prices"]}
                self.assertIn("TRY", clive_prices)
                self.assertAlmostEqual(float(clive_prices["TRY"]["final_price"]), 150.0, places=2)

                # 新遊戲進 games_fts 秒搜命中；成人 DLC 自動標記 is_nsfw=True & is_dlc=True
                fts_hit = db.query_games(conn, q="Community Horizon Quest")
                self.assertEqual([i["id"] for i in fts_hit["items"]], ["9999888_contrib"])
                adult_item = db.get_game_detail(conn, "9999777_adult")
                self.assertTrue(adult_item["is_nsfw"])
                self.assertTrue(adult_item["is_dlc"])

                # meta 統計與實表計數一致
                meta_raw = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
                actual_games = int(conn.execute("SELECT COUNT(*) FROM games").fetchone()[0])
                self.assertEqual(int(meta_raw["total_games"]), actual_games)
                self.assertEqual(int(meta_raw["contrib_packs_merged"]), 1)
            finally:
                conn.close()

            # 冪等重跑同資料 .igpack.json.gz：0 寫入、contrib_packs_merged 維持 1
            m_idem = contrib_db.merge_contributions([pack_gz], db_path=target_db, conflict="smart")
            self.assertEqual(m_idem["games_added"], 0)
            self.assertEqual(m_idem["prices_added"], 0)
            self.assertEqual(m_idem["prices_updated"], 0)

            # 較舊時間戳略過；較新時間戳更新 1113000_m UAH 價
            older_games = {
                "1113000_m": {
                    **pack_games["1113000_m"],
                    "prices": {
                        "UAH": {"base": 450.0, "final": 350.0, "discount_pct": 22.2, "on_sale": True, "stock_available": True, "region_blocked": False},
                    },
                }
            }
            older_pack = tmp_dir / "older.igpack.json.gz"
            contrib_db.write_contrib_pack(
                self._make_custom_pack_payload(older_games, exported_at="2026-12-01T00:00:00Z"),
                older_pack,
                compress=True,
            )
            m_old = contrib_db.merge_contributions([older_pack], db_path=target_db, conflict="smart")
            self.assertEqual(m_old["prices_updated"], 0)
            self.assertGreaterEqual(m_old["prices_skipped_older"], 1)

            newer_games = {
                "1113000_m": {
                    **pack_games["1113000_m"],
                    "prices": {
                        "UAH": {"base": 450.0, "final": 180.0, "discount_pct": 60.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                    },
                }
            }
            newer_pack = tmp_dir / "newer.igpack.json.gz"
            contrib_db.write_contrib_pack(
                self._make_custom_pack_payload(newer_games, exported_at="2026-12-03T00:00:00Z"),
                newer_pack,
                compress=True,
            )
            # keep-existing 永不覆蓋既有價格
            m_keep = contrib_db.merge_contributions([newer_pack], db_path=target_db, conflict="keep-existing")
            self.assertEqual(m_keep["prices_updated"], 0)
            # smart（時間較新）成功更新
            m_new = contrib_db.merge_contributions([newer_pack], db_path=target_db, conflict="smart")
            self.assertEqual(m_new["prices_updated"], 1)

            # prefer-contrib 允許覆蓋 RSS 既有價格
            rss_override = {
                "1094720": {
                    **pack_games["1094720"],
                    "prices": {
                        "TRY": {"base": 300.0, "final": 120.0, "discount_pct": 60.0, "on_sale": True, "stock_available": True, "region_blocked": False},
                    },
                }
            }
            override_pack = tmp_dir / "override.igpack.json.gz"
            contrib_db.write_contrib_pack(
                self._make_custom_pack_payload(rss_override, exported_at="2026-12-03T01:00:00Z"),
                override_pack,
                compress=True,
            )
            m_pref = contrib_db.merge_contributions([override_pack], db_path=target_db, conflict="prefer-contrib")
            self.assertEqual(m_pref["prices_updated"], 1)

            # fetch_data.build_database(..., contrib_dir=...) 整合：空目錄零干擾、有包自動併入
            raw_rss_dir = tmp_dir / "rss_int"
            raw_rss_dir.mkdir()
            xml_file = raw_rss_dir / "page_01.xml"
            xml_file.write_text(SYNTHETIC_RSS_XML, encoding="utf-8")

            empty_contrib = tmp_dir / "empty_contrib"
            empty_contrib.mkdir()
            (empty_contrib / "README.md").write_text("# empty\n", encoding="utf-8")
            db_empty_c = tmp_dir / "db_empty_contrib.db"
            fetch_data.build_database(
                [xml_file],
                SAMPLE_FX_DATA,
                db_path=db_empty_c,
                steam_meta=SAMPLE_STEAM_META,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
                contrib_dir=empty_contrib,
            )
            c_empty = db.get_connection(db_empty_c)
            try:
                self.assertEqual(int(c_empty.execute("SELECT COUNT(*) FROM games").fetchone()[0]), 8)
            finally:
                c_empty.close()

            full_contrib = tmp_dir / "full_contrib"
            full_contrib.mkdir()
            contrib_db.write_contrib_pack(payload_t1, full_contrib / "t1.igpack.json.gz", compress=True)
            db_with_c = tmp_dir / "db_with_contrib.db"
            fetch_data.build_database(
                [xml_file],
                SAMPLE_FX_DATA,
                db_path=db_with_c,
                steam_meta=SAMPLE_STEAM_META,
                steam_tags=SAMPLE_STEAM_TAGS,
                catalog_snapshots=SAMPLE_CATALOG_SNAPSHOTS,
                contrib_dir=full_contrib,
            )
            c_with = db.get_connection(db_with_c)
            try:
                self.assertEqual(int(c_with.execute("SELECT COUNT(*) FROM games").fetchone()[0]), 10)
                p4g_auto = db.get_game_detail(c_with, "1113000_m")
                self.assertEqual(p4g_auto["best_major_currency"], "UAH")
            finally:
                c_with.close()


class TestMobileResponsiveLayout(unittest.TestCase):
    """驗證原生 App 級手機與平板排版適配（安全區、44px 觸控、頂欄折疊、卡片堆疊、Bottom Sheet、磁吸軌道與 4 語動態欄標）。"""

    def setUp(self) -> None:
        self.html_path = STATIC_DIR / "index.html"
        self.css_path = STATIC_DIR / "style.css"
        self.js_path = STATIC_DIR / "app.js"
        self.i18n_path = STATIC_DIR / "i18n.js"
        self.html = self.html_path.read_text(encoding="utf-8")
        self.html_no_comments = re.sub(r"<!--.*?-->", "", self.html, flags=re.DOTALL)
        self.css = self.css_path.read_text(encoding="utf-8")
        self.css_no_comments = re.sub(r"/\*.*?\*/", "", self.css, flags=re.DOTALL)
        self.js = self.js_path.read_text(encoding="utf-8")
        self.i18n_js = self.i18n_path.read_text(encoding="utf-8")

    def test_html_mobile_viewport_topbar_more_and_table_region(self) -> None:
        """驗證 viewport-fit=cover、#mobile-topbar-more-btn、#topbar-actions、.table-scroll 無障礙屬性與合規紅線。"""
        # 1. viewport-fit=cover 支援劉海屏／動態島安全區
        vp_match = re.search(r'<meta\b[^>]*name=["\']viewport["\'][^>]*>', self.html_no_comments)
        self.assertIsNotNone(vp_match, "缺少 viewport meta 標籤")
        self.assertIn("viewport-fit=cover", vp_match.group(0))

        # 2. 手機頂欄折疊鈕與純 SVG 圖示（零原生 title，採 data-tip + aria-controls + aria-expanded）
        self.assertIn('id="ig-icon-more-tools"', self.html_no_comments)
        self.assertIn('href="#ig-icon-more-tools"', self.html_no_comments)
        self.assertIn('id="site-topbar"', self.html_no_comments)
        self.assertIn('id="topbar-actions"', self.html_no_comments)
        self.assertIn('id="mobile-meta-timestamps"', self.html_no_comments)

        more_btn = re.search(r'<button\b[^>]*id=["\']mobile-topbar-more-btn["\'][^>]*>', self.html_no_comments)
        self.assertIsNotNone(more_btn, "缺少 #mobile-topbar-more-btn")
        btn_tag = more_btn.group(0)
        self.assertIn('aria-expanded="false"', btn_tag)
        self.assertIn('aria-controls="topbar-actions"', btn_tag)
        self.assertIn('data-i18n-aria="topbar.moreToolsAria"', btn_tag)
        self.assertIn('data-i18n-tip="topbar.moreToolsTip"', btn_tag)
        self.assertIn('data-tip=', btn_tag)
        self.assertNotRegex(btn_tag, r'\btitle\s*=', "#mobile-topbar-more-btn 不可使用原生 title")

        # 3. .table-scroll 具備 role="region" 與 tabindex="0"
        ts_match = re.search(r'<div\b[^>]*class=["\'][^"\']*\btable-scroll\b[^"\']*["\'][^>]*>', self.html_no_comments)
        self.assertIsNotNone(ts_match, "缺少 .table-scroll 容器")
        self.assertIn('role="region"', ts_match.group(0))
        self.assertIn('tabindex="0"', ts_match.group(0))

        # 4. 零外部 CDN、零 SVG <filter>、零原生 title（靜態 HTML 元素上）、零 emoji
        self.assertNotRegex(self.html_no_comments, r'<(?:script|link)\b[^>]*(?:src|href)=["\']https?://')
        self.assertNotRegex(self.html_no_comments, r"<(?:filter|feGaussianBlur)\b")
        self.assertNotRegex(self.html_no_comments, r'\s+title\s*=\s*["\']')
        emoji_re = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        self.assertEqual(emoji_re.findall(self.html_no_comments), [])

    def test_css_mobile_safe_area_touch_cards_bottom_sheet_and_snap(self) -> None:
        """驗證安全區、44px 觸控目標、16px 防縮放、卡片堆疊（@container + @media）、92dvh Bottom Sheet 與磁吸軌道。"""
        required_tokens = (
            "env(safe-area-inset-top)",
            "env(safe-area-inset-bottom)",
            "env(safe-area-inset-left)",
            "env(safe-area-inset-right)",
            "scroll-padding-top:",
            "text-wrap: balance",
            "text-wrap: pretty",
            "overflow-wrap: anywhere",
            "@media (hover: none), (pointer: coarse)",
            "@media (pointer: coarse)",
            "min-block-size: 44px",
            "min-inline-size: 44px",
            "font-size: max(16px, 1rem)",
            "container-type: inline-size",
            "@container price-table-wrap (inline-size < 740px)",
            "@media (max-width: 760px)",
            "attr(data-col-label)",
            "scroll-snap-type: x mandatory",
            "scroll-snap-align: start",
            "min(82vw, 310px)",
            "@media (max-width: 680px)",
            "max-height: 92dvh",
            "margin: auto 0 0 0",
            "border-radius: 20px 20px 0 0",
            "max-width: calc(100vw - 16px)",
            "max-height: min(68dvh, 420px)",
            ".pager-mobile-indicator",
            ".mobile-topbar-more-btn",
        )
        for token in required_tokens:
            self.assertIn(token, self.css_no_comments, f"style.css 缺少行動響應式必要規則：{token}")

        # 效能紅線與跨瀏覽器規範：任何含 backdrop-filter 的選擇器絕不可針對 tr；WebKit/Firefox slider 絕不合併
        for block in self.css_no_comments.split("}"):
            if "{" not in block:
                continue
            sel, body = block.split("{", 1)
            if "backdrop-filter" in body:
                self.assertNotRegex(sel, r"\btr\b", f"禁止對 tr 套用 backdrop-filter：{sel.strip()}")
            self.assertFalse(
                "webkit-slider" in sel and "moz-range" in sel,
                f"WebKit 與 Firefox slider 偽元素不可合併：{sel.strip()}",
            )

    def test_js_i18n_dynamic_col_labels_mobile_topbar_and_touch_chart_vm(self) -> None:
        """透過 Node VM 實測 4 語 100% 鍵對稱、動態 data-col-label 同步、頂欄展開收合、走勢圖觸控監聽與合規檢核。"""
        for token in (
            "data-col-label",
            "getTableColumnLabels",
            "syncTableCellColLabels",
            "mobile-topbar-more-btn",
            "setMobileTopbarOpen",
            "isTouchOnlyDevice",
            "touchstart",
            "touchmove",
            "pointermove",
            "pager-mobile-indicator",
        ):
            self.assertIn(token, self.js, f"app.js 缺少行動端關鍵實作：{token}")

        # 嚴格合規檢查 + node --check
        self.assertNotRegex(self.js, r"\b(?:window\.)?(?:confirm|alert|prompt)\s*\(")
        self.assertNotRegex(self.js, r"(?:\.title\s*=|setAttribute\(\s*['\"]title['\"])")
        for script_path in (self.i18n_path, self.js_path):
            chk = subprocess.run(["node", "--check", str(script_path)], capture_output=True, text=True, timeout=10)
            self.assertEqual(chk.returncode, 0, f"node --check {script_path.name} 失敗：\n{chk.stderr}")

        node_script = r"""
import { pathToFileURL } from 'node:url';

function makeFakeElement(tag, className = '') {
  const attrs = new Map();
  const classes = new Set(className ? className.split(/\s+/).filter(Boolean) : []);
  return {
    tagName: tag.toUpperCase(),
    className,
    attrs,
    dataset: {},
    style: {},
    classList: {
      add: (...cs) => cs.forEach((c) => classes.add(c)),
      remove: (...cs) => cs.forEach((c) => classes.delete(c)),
      toggle: (c, force) => {
        const has = classes.has(c);
        const next = force === undefined ? !has : Boolean(force);
        if (next) classes.add(c);
        else classes.delete(c);
        return next;
      },
      contains: (c) => classes.has(c),
    },
    setAttribute: (k, v) => attrs.set(k, String(v)),
    getAttribute: (k) => (attrs.has(k) ? attrs.get(k) : null),
    removeAttribute: (k) => attrs.delete(k),
  };
}

let coarseMatches = true;
let noHoverMatches = true;
globalThis.__IG_TEST_MODE__ = true;
globalThis.window = {
  location: { origin: 'https://example.com', hostname: 'example.com' },
  localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
  matchMedia: (q) => ({
    matches: q.includes('pointer: coarse') ? coarseMatches : q.includes('hover: none') ? noHoverMatches : false,
    addEventListener: () => {},
  }),
};
globalThis.document = {
  getElementById: () => null,
  querySelectorAll: () => [],
  documentElement: { dataset: {}, lang: 'zh-Hant', classList: { toggle: () => {} } },
  body: { classList: { toggle: () => {} } },
};

const appUrl = pathToFileURL(process.argv[2]).href;
await import(appUrl);
const eng = globalThis.__IG_STATIC_ENGINE__;

// 1. 驗證 4 語系 100% 鍵對稱且無任何空值
const langs = eng.i18n.SUPPORTED_LANGS;
const baseKeys = Object.keys(eng.i18n.MESSAGES['zh-Hant']).sort();
const symmetryIssues = [];
const emptyIssues = [];
for (const lang of langs) {
  const dict = eng.i18n.MESSAGES[lang];
  const keys = Object.keys(dict).sort();
  if (JSON.stringify(keys) !== JSON.stringify(baseKeys)) {
    symmetryIssues.push({
      lang,
      missing: baseKeys.filter((k) => !(k in dict)),
      extra: keys.filter((k) => !(k in eng.i18n.MESSAGES['zh-Hant'])),
    });
  }
  for (const [k, v] of Object.entries(dict)) {
    if (typeof v !== 'string' || v.trim() === '') {
      emptyIssues.push(`${lang}:${k}`);
    }
  }
}

// 2. 驗證新增頂欄「更多工具」4 語文案皆存在
const moreToolsI18n = {};
for (const lang of langs) {
  moreToolsI18n[lang] = {
    label: eng.i18n.t('topbar.moreTools', null, lang),
    aria: eng.i18n.t('topbar.moreToolsAria', null, lang),
    tip: eng.i18n.t('topbar.moreToolsTip', null, lang),
  };
}

// 3. 驗證動態 data-col-label 隨 4 語、本地地區（TW/JP/US）、幣別（USD/LOCAL）與模式（multi/single）即時同步
const fakeCells = {
  '.col-game': [makeFakeElement('td', 'col-game')],
  '.col-review': [makeFakeElement('td', 'col-review')],
  '.col-usd': [makeFakeElement('td', 'col-usd')],
  '.col-target': [makeFakeElement('td', 'col-target')],
  '.col-base': [makeFakeElement('td', 'col-base')],
  '.col-ratio': [makeFakeElement('td', 'col-ratio')],
  '.col-save': [makeFakeElement('td', 'col-save')],
  '.col-twd': [makeFakeElement('td', 'col-twd')],
  '.col-actions': [makeFakeElement('td', 'col-actions')],
};
const fakeTbody = {
  querySelectorAll: (sel) => {
    for (const [cls, list] of Object.entries(fakeCells)) {
      if (sel.endsWith(cls)) return list;
    }
    return [];
  },
};

const snapshots = {};
eng.state.currencyMap.set('TWD', { currency: 'TWD', usd_rate: 32.5, symbol: 'NT$', decimals: 0 });
eng.state.currencyMap.set('JPY', { currency: 'JPY', usd_rate: 150.0, symbol: '¥', decimals: 0 });
eng.i18n.setLang('zh-Hant', { persist: false });
eng.state.lang = 'zh-Hant';
eng.state.userRegion = { country: 'TW', currency: 'TWD', source: 'manual', manual: true };
eng.state.displayCurrency = 'USD';
eng.state.mode = 'multi';
eng.syncTableCellColLabels(fakeTbody);
snapshots.zhHantTwUsd = {
  home: fakeCells['.col-twd'][0].getAttribute('data-col-label'),
  homeDataLabel: fakeCells['.col-twd'][0].getAttribute('data-label'),
  base: fakeCells['.col-base'][0].getAttribute('data-col-label'),
  target: fakeCells['.col-target'][0].getAttribute('data-col-label'),
};

eng.i18n.setLang('ja', { persist: false });
eng.state.lang = 'ja';
eng.state.userRegion = { country: 'JP', currency: 'JPY', source: 'manual', manual: true };
eng.state.displayCurrency = 'LOCAL';
eng.state.mode = 'single';
eng.state.singleCurrency = 'UAH';
eng.syncTableCellColLabels(fakeTbody);
snapshots.jaJpLocalSingle = {
  home: fakeCells['.col-twd'][0].getAttribute('data-col-label'),
  base: fakeCells['.col-base'][0].getAttribute('data-col-label'),
  target: fakeCells['.col-target'][0].getAttribute('data-col-label'),
  review: fakeCells['.col-review'][0].getAttribute('data-col-label'),
};

eng.i18n.setLang('en', { persist: false });
eng.state.lang = 'en';
eng.state.userRegion = { country: 'US', currency: 'USD', source: 'manual', manual: true };
eng.state.displayCurrency = 'USD';
eng.state.mode = 'multi';
eng.syncTableCellColLabels(fakeTbody);
snapshots.enUsUsdMulti = {
  home: fakeCells['.col-twd'][0].getAttribute('data-col-label'),
  base: fakeCells['.col-base'][0].getAttribute('data-col-label'),
  usd: fakeCells['.col-usd'][0].getAttribute('data-col-label'),
};

// 4. 驗證 #mobile-topbar-more-btn 展開／收合狀態同步
const topbarEl = makeFakeElement('header', 'topbar');
const actionsEl = makeFakeElement('div', 'topbar-actions');
const btnEl = makeFakeElement('button', 'mobile-topbar-more-btn');
btnEl.setAttribute('aria-expanded', 'false');

eng.setMobileTopbarOpen(true, { topbarEl, actionsEl, btnEl });
const openState = {
  stateOpen: eng.state.mobileTopbarOpen,
  aria: btnEl.getAttribute('aria-expanded'),
  topbarHasClass: topbarEl.classList.contains('is-mobile-menu-open'),
  actionsHasClass: actionsEl.classList.contains('is-mobile-open'),
};
eng.setMobileTopbarOpen(false, { topbarEl, actionsEl, btnEl });
const closedState = {
  stateOpen: eng.state.mobileTopbarOpen,
  aria: btnEl.getAttribute('aria-expanded'),
  topbarHasClass: topbarEl.classList.contains('is-mobile-menu-open'),
  actionsHasClass: actionsEl.classList.contains('is-mobile-open'),
};

console.log(JSON.stringify({
  symmetryIssues,
  emptyIssues,
  moreToolsI18n,
  snapshots,
  openState,
  closedState,
  touchDetected: eng.isTouchOnlyDevice(),
}));
"""
        with tempfile.TemporaryDirectory(prefix="ig_mobile_vm_") as td:
            mjs_path = Path(td) / "verify_mobile.mjs"
            mjs_path.write_text(node_script, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(mjs_path), str(self.js_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
        self.assertEqual(proc.returncode, 0, f"Node VM 行動端測試失敗：\n{proc.stderr}\n{proc.stdout}")
        out = json.loads(proc.stdout.strip())

        self.assertEqual(out["symmetryIssues"], [], f"4 語系鍵不對稱：{out['symmetryIssues']}")
        self.assertEqual(out["emptyIssues"], [], f"4 語系出現空值：{out['emptyIssues']}")
        for lang in ("zh-Hant", "zh-Hans", "en", "ja"):
            self.assertTrue(out["moreToolsI18n"][lang]["label"])
            self.assertTrue(out["moreToolsI18n"][lang]["aria"])
            self.assertTrue(out["moreToolsI18n"][lang]["tip"])

        self.assertEqual(out["snapshots"]["zhHantTwUsd"]["home"], "台區實價")
        self.assertEqual(out["snapshots"]["zhHantTwUsd"]["homeDataLabel"], "台區實價")
        self.assertEqual(out["snapshots"]["zhHantTwUsd"]["base"], "折合 USD")
        self.assertEqual(out["snapshots"]["zhHantTwUsd"]["target"], "最低價區（當地價）")

        self.assertIn("JPY", out["snapshots"]["jaJpLocalSingle"]["base"])
        self.assertIn("UAH", out["snapshots"]["jaJpLocalSingle"]["target"])
        self.assertIn("Steam", out["snapshots"]["jaJpLocalSingle"]["review"])
        self.assertNotEqual(out["snapshots"]["jaJpLocalSingle"]["home"], out["snapshots"]["zhHantTwUsd"]["home"])

        self.assertEqual(out["snapshots"]["enUsUsdMulti"]["usd"], "US Price")
        self.assertEqual(out["snapshots"]["enUsUsdMulti"]["base"], "In USD")

        self.assertEqual(
            out["openState"],
            {"stateOpen": True, "aria": "true", "topbarHasClass": True, "actionsHasClass": True},
        )
        self.assertEqual(
            out["closedState"],
            {"stateOpen": False, "aria": "false", "topbarHasClass": False, "actionsHasClass": False},
        )
        self.assertTrue(out["touchDetected"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
