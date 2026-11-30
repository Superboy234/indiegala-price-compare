# IndieGala 全球跨區比價工具

本機執行的 IndieGala 全站跨區比價與篩選系統，採用 **Python 3.12 標準庫 + SQLite (WAL / FTS5) + 原生 HTML/CSS/ES Module** 建置，**零外部套件與 CDN 依賴**。支援全站 109 種幣別即時匯率換算、自動排除無庫存與禁售國假低價，預設排除 RUB（俄羅斯盧布，仍可手動勾選）與異常匯率幣別。

---

## 環境需求

- **Python 3.12+**（無需 `pip install` 任何第三方套件）
- 作業系統：Windows（亦相容 macOS / Linux，Windows 提供 `start.bat` 一鍵啟動）

---

## 目錄結構

```text
indiegala-price-compare/
├── currency_map.py      # 109 種幣別中文名、對應國碼、主力區/異常匯率/預設勾選設定（RUB 預設關閉）
├── db.py                # SQLite 資料庫結構（WAL、複合索引、FTS5 全文檢索）與查詢介面
├── fetch_data.py        # 匯率 API + IndieGala 全站 RSS 抓取與本機建庫腳本
├── server.py            # 本機多執行緒 HTTP 伺服器（REST API + 靜態前端 + CSV 匯出）
├── start.bat            # Windows 一鍵啟動腳本（缺庫自動引導建庫）
├── LICENSE              # MIT License
├── README.md            # 使用說明書
├── static/
│   ├── index.html       # 比價儀表板前端頁面（原生 dialog / sortable table / 亮暗主題）
│   ├── style.css        # 介面樣式（支援系統主題與手動切換）
│   └── app.js           # 前端互動邏輯（多區/單區切換、自訂 VPN 幣別勾選、CSV 匯出）
├── data/                # 執行 fetch_data.py 後自動產生（不納入版控）
│   ├── indiegala.db     # 本機 SQLite 資料庫
│   ├── fx_rates.json    # 最新 USD 匯率快取（來源：open.er-api.com）
│   └── raw_rss/         # 各頁原始 RSS XML 快取（page_01.xml ...）
└── tests/
    └── test_pipeline.py # 單元與端到端驗收測試
```

---

## 快速開始

### 1. 下載專案

```powershell
git clone https://github.com/Superboy234/indiegala-price-compare.git
cd indiegala-price-compare
```

### 2. 首次抓取資料與建庫

於專案根目錄執行：

```powershell
python fetch_data.py
```

腳本會依序：
1. 自 `https://open.er-api.com/v6/latest/USD` 抓取即時匯率並存為 `data/fx_rates.json`。
2. 自 `https://www.indiegala.com/store_games_rss` 逐頁抓取全站商品 XML（存入 `data/raw_rss/` 並支援重試與快取）。
3. 清理過期折扣、正規化禁售與庫存國碼，建置 `data/indiegala.db` 並預計算主力區最低價。

常用進階參數：

| 參數 | 說明 |
| :--- | :--- |
| `--use-cache` | 若 `data/raw_rss/` 與 `data/fx_rates.json` 已有檔案則直接使用，不重抓 |
| `--rebuild-only` | 僅以既有快取重建 `data/indiegala.db`，不發起任何網路請求 |
| `--pages N` | 僅抓取前 `N` 頁（測試用） |
| `--workers N` | 併發下載執行緒數（預設禮貌值 2） |

### 3. 啟動本機伺服器

**方式 A：雙擊 `start.bat`（推薦）**
- 自動切換至專案目錄；若尚未建立 `data\indiegala.db`，會提示並詢問是否立刻執行 `python fetch_data.py`。
- 啟動後自動於預設瀏覽器開啟 `http://127.0.0.1:8765/`。

**方式 B：命令列啟動**

```powershell
python server.py
```

支援參數：

| 參數 | 預設值 | 說明 |
| :--- | :--- | :--- |
| `--host` | `127.0.0.1` | 監聽位址 |
| `--port` | `8765` | 監聽埠號（設為 `0` 由系統自動分配） |
| `--db` | `data/indiegala.db` | 指定 SQLite 資料庫路徑 |
| `--no-open` | 關閉 | 啟動後不自動開啟瀏覽器（適合背景執行或測試） |

---

## 日常更新資料

IndieGala 特價與匯率會定期變動，需要最新價格時重新執行：

```powershell
python fetch_data.py
```

建庫完成後直接重新整理瀏覽器頁面即可看到最新價格（伺服器每個請求皆開立短生命週期 SQLite 連線，無需重啟 `server.py`）。

---

## REST API 端點

所有 API 均回傳 UTF-8 編碼並附帶 `Cache-Control: no-store`。

### `GET /api/meta`
回傳資料庫統計資訊（商品總數、獨立區價商品數、特價中數量、更新時間、TWD 匯率）與全部 109 種幣別設定清單。

### `GET /api/games`
查詢與排序跨區比價清單。支援查詢參數：

| 參數 | 型別 / 預設值 | 說明 |
| :--- | :--- | :--- |
| `mode` | `multi` \| `single`（預設 `multi`） | `multi` 找多區最低價；`single` 檢視單一指定幣別 |
| `currency` | 字串（預設 `UAH`） | `mode=single` 時的目標幣別（自動轉大寫） |
| `currencies` | 逗號分隔字串（可選） | `mode=multi` 時的自訂幣別清單（例如 `UAH,TRY,ARS`）；留空則使用預計算主力區（不含 RUB） |
| `q` | 字串（可選） | 關鍵字全文搜尋（遊戲名、發行商、商品 ID / SKU） |
| `max_ratio` | float（可選） | 目標價佔美區價格比例上限（例如 `0.35` 代表 ≤ 35%） |
| `min_usd` / `max_usd` | float（可選） | 美區實價下限 / 上限（USD） |
| `on_sale` | `1` / `true` | 僅顯示特價中商品（已排除過期假折扣） |
| `steam_only` | `1` / `true` | 僅顯示 Steam Key 商品 |
| `tw_only` | `1` / `true` | 僅顯示台灣（TW）可售商品 |
| `exclude_locked_sku` | `1` / `true` | 排除明顯鎖區 SKU（如 `US_SKU`、`EU_SKU`、`LATAM_SKU` 等） |
| `exclude_three_currency` | `1` / `true` | 排除僅有 USD/EUR/GBP 三幣別的無區價商品 |
| `sort` | 預設 `ratio` | 排序欄位：`ratio`、`target_usd`、`save_usd`、`usd_final`、`usd_discount_pct`、`twd_final`、`title` |
| `order` | `asc` \| `desc`（預設 `asc`） | 遞增或遞減排序 |
| `page` | int ≥ 1（預設 `1`） | 頁碼 |
| `page_size` | int 1..200（預設 `50`） | 每頁筆數 |

### `GET /api/games/<game_id>`
回傳單一遊戲完整資料、禁售國清單（`not_available_regions`）、有庫存國清單（`region_stock_available`）以及全部幣別價格矩陣（依有庫存優先、折合 USD 由低到高排列）。找不到時回傳 `404`。

### `GET /api/export.csv`
套用與 `/api/games` 相同的篩選條件匯出完整匹配結果（上限 20,000 筆），回傳含 UTF-8 BOM 的 `indiegala_prices.csv`，可直接以 Excel 開啟不亂碼。

---

## 跨區購買、結帳與 GalaCredit 注意事項

1. **庫存與禁售區判斷**：本工具已交叉比對 RSS 的 `regionStockAvailable` 與 `notAvailableRegions`，自動過濾無庫存與禁售國的無效低價；但仍請於詳情視窗檢視 `鎖區提示`（如 `US_SKU`、`EU_SKU`、`LATAM_SKU`、`EMEA_SKU`、`JP_SKU`）與禁售國代碼，確認該 Steam Key 可在您的帳號地區啟用。
2. **RUB 與異常匯率幣別**：依預設規則，俄羅斯盧布（`RUB`）與高風險／匯率失真／廢止幣別（如 `IRR`、`LBP`、`SDG`、`ZMK` 等）不會納入多區預設推薦，避免因無法支付或匯率失真造成誤判；如有需要仍可在前端勾選面板或單區模式中手動啟用。
3. **純 3 幣別商品**：IndieGala 約三分之一商品僅設 USD/EUR/GBP（其餘約三分之二具備多幣別區域定價），可勾選「排除純 3 幣別商品」快速聚焦真正具備區域價差的遊戲。
4. **結帳風控與付款方式**：IndieGala 依結帳時 IP 判定幣別與區域庫存；跨區購買常受發卡銀行國別、PayPal 區域驗證、3D 驗證或網站防代理風控限制，實際能否結帳以官網當下規則為準。
5. **GalaCredit 使用須知**：GalaCredit 餘額折抵通常以帳號基準幣別或特定規則結算，部分限時特賣、特惠低價或非美元幣別結帳時可能無法套用 GalaCredit 或需達最低門檻；下單前務必在最終結帳頁核對實付幣別、折扣、海外刷卡手續費與金鑰啟用區域。
6. **匯率與時效性**：本工具換算金額採用 `open.er-api.com` 參考中間匯率，與發卡組織／銀行實際請款匯率略有差異；特價與庫存具時效性，請以 IndieGala 官網實際商品頁為準。
