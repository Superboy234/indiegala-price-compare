# IndieGala 全球跨區比價工具

> **線上版（GitHub Pages，免安裝即開即用）**：[**https://superboy234.github.io/indiegala-price-compare/**](https://superboy234.github.io/indiegala-price-compare/)  
> 由 GitHub Actions 每日台北時間中午 12:00（UTC 04:00）自動抓取最新全站匯率與價格並打包為靜態 Gzip 資料包，瀏覽器端原生解壓即時比價。

同時支援本機執行的 IndieGala 全站跨區比價、商店全目錄補齊、Steam 評價整合與篩選系統，採用 **Python 3.12 標準庫 + SQLite (WAL / FTS5) + 原生 HTML/CSS/ES Module + Apple 26 (Liquid Glass) 液態玻璃介面與純 SVG 美術系統** 建置，**零外部套件與 CDN 依賴**。

支援全站 109 種幣別即時匯率換算、自動排除無庫存與禁售國假低價（預設排除 `RUB` 俄羅斯盧布與異常匯率幣別，仍可手動勾選），並支援透過商店全目錄補齊官方 RSS 漏掉的 SEGA / ATLUS（Persona 全系列）、Capcom、Bandai 等數千款商品，搭配 Valve 官方免 Key API 自動補齊 Steam 繁體中文譯名、發行商、開發商、好評率、評論數與遊戲類型標籤。

---

## 核心功能亮點

- **全球 109 幣別精準比價**：整合即時匯率並交叉比對 `regionStockAvailable` 與 `notAvailableRegions`，自動過濾無庫存、禁售區與過期假折扣；預設排除 `RUB` 與異常匯率幣別，亦可自由勾選自訂 VPN 地區清單。
- **商店全目錄補齊與 VPN 多區疊加**：針對官方多幣別 RSS 未收錄的約 4,100 款商品（含 SEGA / ATLUS《女神異聞錄 Persona》全系列、Capcom、Bandai 與多數成人分類作品），透過 `--catalog-region` 掃描全站商店目錄並支援切換 VPN 多次疊加多區價格快照，補齊後的商品同享 Steam 評價、繁中譯名與 SteamDB 連結，並於介面標註「商店補錄」徽章。
- **Steam 評價、類型分類與本體 / DLC 篩選**：批次同步 Steam 官方商店元資料，提供繁體中文譯名、Steam 好評率、評論數與評價等級，結合 RSS `<isDLC>` 與 Steam `app_type` 雙源精準區分遊戲本體與 DLC（提供「全部 / 僅本體 / 僅 DLC」快速切換與 `DLC` 徽章）；內建「**高評價推薦**」（好評率 ≥ 85% 且評論數 ≥ 100）一鍵切換、`value_score`（高評價×低價綜合推薦分）排序，以及附專屬 SVG 圖示的熱門類型分類膠囊多選篩選。
- **修復發行商數字 ID 搜尋**：自動以 Steam 官方發行商取代 IndieGala RSS 中的純數字發行商 ID，並將英文原名、繁中譯名、發行商、開發商與中文標籤全部納入 FTS5 全文檢索，直接搜尋 `Shiravune`、`Persona`、`拔作島` 或繁中譯名即可秒速命中。
- **直達 SteamDB Packages 鎖區頁**：於清單列與詳情彈窗提供一鍵直達 `https://steamdb.info/app/<appid>/subs/`（非 Steam 或無效 AppID 自動回退至 SteamDB Packages 安全搜尋頁），快速核對 Steam CD Key 啟用區域與鎖區限制。
- **4 組雙頭區間拉桿與兩層收折佈局**：主工具列保持極簡整齊並以可單項移除的條件膠囊（Active Filter Chips）呈現生效條件；可收折的「進階篩選」面板以 2×2 工整卡片網格收納 **4 組原生雙頭 `<input type="range">` 區間拉桿**——佔美區比例（`0%–150%`）、美區實價（`$0–$100+`）、Steam 好評率（`0%–100%`）與 Steam 評論數（15 檔非線性分段刻度），附快捷按鈕、開合狀態記憶與完整鍵盤無障礙支援。
- **幸運挑選（Lucky Pick）**：依照目前套用的所有篩選條件從篩選池隨機抽取推薦遊戲，附輪盤定格動畫與結果卡片，快速發掘低價好片。
- **Apple 26 Liquid Glass 液態玻璃視覺與純 SVG 美術**：以通透毛玻璃表面（`backdrop-filter` 搭配鏡面高光內外描邊與不支援環境降級實底）、圓潤膠囊幾何、彈性質感微互動與全局 Liquid Glass 氣泡 Tooltip 打造深淺雙主題介面；全站統一採用內嵌 SVG Sprite（零 emoji 取代主圖示、零外部圖檔/CDN），搭配等距幾何底紋與立體純 SVG 動態幾何背景（純 CSS GPU 合成動畫、切換背景分頁自動暫停）、指尖熱點精準對齊的經典純 SVG 箭頭游標、動態軌跡與點擊星芒粒子回饋，支援一鍵切換開關、原生 `<dialog>` 游標防隱形保護並尊重 `prefers-reduced-motion` 與觸控裝置設定。

---

## 環境需求

- **Python 3.12+**（無需 `pip install` 任何第三方套件）
- 作業系統：Windows（亦相容 macOS / Linux，Windows 提供 `start.bat` 一鍵啟動）

---

## 目錄結構

```text
indiegala-price-compare/
├── currency_map.py      # 109 種幣別中文名、對應國碼、主力區/異常匯率/預設勾選設定（RUB 預設關閉）
├── db.py                # SQLite 資料庫結構（WAL、複合索引、FTS5 全文檢索、類型關聯表）與查詢介面
├── catalog_sync.py      # 全站商店目錄（/games/ajax/all）地區快照掃描與 VPN 多區疊加工具
├── steam_enrich.py      # Valve 官方免 Key API 批次增量抓取與快取 Steam 繁中元資料與標籤清單
├── fetch_data.py        # 匯率 API + IndieGala RSS + 商店全目錄 + Steam 元資料整合建庫腳本
├── build_static_site.py # GitHub Pages 靜態站點打包器（輸出緊湊 Gzip JSON 資料包至 dist/）
├── server.py            # 本機多執行緒 HTTP 伺服器（REST API + /api/lucky + 靜態前端 + CSV 匯出）
├── start.bat            # Windows 一鍵啟動腳本（缺庫自動引導建庫）
├── .github/workflows/
│   └── deploy-pages.yml # GitHub Actions 每日自動抓取、建置與部署 GitHub Pages 工作流程
├── LICENSE              # MIT License
├── README.md            # 使用說明書
├── static/
│   ├── index.html       # 比價儀表板前端頁面（SVG Sprite、幾何背景、雙頭拉桿、分類膠囊、原生 dialog）
│   ├── style.css        # 介面樣式（Apple 26 Liquid Glass、亮暗主題、雙頭滑桿分離規則、互動特效）
│   └── app.js           # 前端互動邏輯（多區/單區比價、類型與高評價篩選、幸運輪盤、SVG 特效引擎）
├── dist/                # 執行 build_static_site.py 後產生的靜態部署目錄（不納入版控）
├── data/                # 執行 fetch_data.py 後自動產生（不納入版控）
│   ├── indiegala.db     # 本機 SQLite 資料庫
│   ├── fx_rates.json    # 最新 USD 匯率快取（來源：open.er-api.com）
│   ├── steam_tags.json  # Steam 官方繁中類型標籤對照表快取
│   ├── steam_meta.json  # Steam 商品繁中譯名、發行商/開發商、評價與標籤增量快取
│   ├── catalog_regions/ # 商店全目錄各地區價格快照（如 TW_TWD.json、US_USD.json、UA_UAH.json）
│   └── raw_rss/         # 各頁原始 RSS XML 快取（page_01.xml ...）
└── tests/
    └── test_pipeline.py # 單元、整合與端到端驗收測試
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
3. 呼叫 `steam_enrich.py` 增量抓取 Valve 官方免費 API（`GetTagList` 與 `IStoreBrowseService/GetItems`），補齊繁中譯名、發行商、開發商、評論統計與類型標籤，快取至 `data/steam_tags.json` 與 `data/steam_meta.json`。
4. 清理過期折扣、修復數字發行商 ID、正規化禁售與庫存國碼，建置 `data/indiegala.db` 並預計算主力區最低價與 FTS5 索引。

常用進階參數：

| 參數 | 說明 |
| :--- | :--- |
| `--use-cache` | 若 `data/raw_rss/` 與 `data/fx_rates.json` 已有檔案則直接使用，不重抓 |
| `--rebuild-only` | 僅以既有本機快取（含商店目錄快照與 `data/steam_meta.json`）重建 `data/indiegala.db`，不發起任何網路請求 |
| `--skip-steam` | 跳過 Steam API 網路補抓，直接沿用既有 Steam 快取建庫 |
| `--steam-only` | 複用既有 RSS、商店目錄與匯率快取，僅增量補抓 Steam 元資料並重建 `data/indiegala.db` |
| `--refresh-steam` | 忽略既有 `data/steam_meta.json`，強制重新抓取全部 Steam 元資料 |
| `--catalog-region` | 針對目前出口 IP / VPN 掃描全站商店目錄存至 `data/catalog_regions/<COUNTRY>_<CURRENCY>.json`，增量補齊 Steam 並重建資料庫 |
| `--skip-catalog` | 跳過商店全目錄補齊（不掃描也不併入 `data/catalog_regions/*.json`） |
| `--catalog-workers N` | 掃描全站商店目錄的併發執行緒數（預設 6） |
| `--pages N` | 僅抓取／處理前 `N` 頁（測試用） |
| `--workers N` | 下載 RSS 的併發執行緒數（預設禮貌值 2） |
| `--steam-workers N` | 抓取 Steam API 的併發執行緒數（預設 4） |
| `--db PATH` | 指定輸出 SQLite 資料庫路徑（預設 `data/indiegala.db`） |

亦支援單獨執行 `python steam_enrich.py` 增量更新 Steam 標籤與商品元資料快取，或執行 `python catalog_sync.py` 獨立保存目前出口地區的商店目錄快照。

### 3. 商店全目錄補齊與 VPN 多區價格疊加（補齊 Persona / SEGA 等非 RSS 商品）

IndieGala 官方多幣別 RSS（約 9,387 款）並未收錄 SEGA / ATLUS（如《女神異聞錄 Persona》全系列）、Capcom、Bandai 與多數成人分類作品，合計約 4,100 款漏網商品。透過商店全目錄補齊模式，可從 `/games/ajax/all` 完整補錄全部約 13,500 款商品，並藉由切換 VPN 疊加多區價格：

1. **首次掃描本機地區（例如台灣 IP）**：
   ```powershell
   python fetch_data.py --catalog-region
   ```
   工具會自動偵測目前出口國別與幣別（例如 `TW/TWD`），掃描全站目錄存成 `data/catalog_regions/TW_TWD.json`，接著自動增量抓取新發現 AppID 的 Steam 繁中譯名、發行商、開發商、好評率與類型標籤，並重建 `data/indiegala.db`。
2. **切換 VPN 疊加更多區域價格（選用）**：
   將 VPN 切換至美國（`US/USD`）、烏克蘭（`UA/UAH`）、土耳其（`TR/TRY`）或其他目標地區後，再次執行相同命令：
   ```powershell
   python fetch_data.py --catalog-region
   ```
   每次掃描都會在 `data/catalog_regions/` 累積對應國別快照（如 `US_USD.json`、`UA_UAH.json`），建庫時會自動合併該目錄內所有地區快照進行跨區比價。若已掃入 `US/USD` 快照，補錄商品將以美區實價為基準計算佔美區比例與省下金額；若尚未掃描美區，則先以已掃地區折合 USD 作為參考基準，確保搜尋、高評價、價格拉桿與排序皆可正常運作。
3. **與 RSS 資料共存原則**：
   - 已存在於官方 RSS 的商品保留完整 109 幣別與精確禁售國／庫存清單（`data_source="rss"`）。
   - 透過全目錄補錄的新增商品標記為 `data_source="catalog"`，前端會於標題旁顯示「**商店補錄**」徽章，並在詳情視窗說明目前僅包含已透過 `--catalog-region` 掃描之地區價格。

### 4. 啟動本機伺服器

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

既有 Steam 商品元資料會以增量方式重用快取，僅補抓新上架或尚未快取的 Steam AppID。建庫完成後直接重新整理瀏覽器頁面即可看到最新價格（伺服器每個請求皆開立短生命週期 SQLite 連線，無需重啟 `server.py`）。

---

## 線上版與靜態站點建置（GitHub Pages）

### 線上訪問

- 正式網址：[**https://superboy234.github.io/indiegala-price-compare/**](https://superboy234.github.io/indiegala-price-compare/)
- **每日自動更新**：`.github/workflows/deploy-pages.yml` 每日於 **UTC 04:00（台北時間中午 12:00）** 自動執行，透過 `actions/cache@v4` 跨次快取 `data/steam_meta.json` 與 `data/steam_tags.json` 僅對新 AppID 增量補抓；亦支援於 GitHub Actions 介面以 `workflow_dispatch` 手動觸發（可勾選 `refresh_steam` 強制全量刷新 Steam 元資料）。
- **雲端限流防禦**：自動建置時優先抓取最新匯率、全站 109 幣別 RSS 與商店全目錄；若雲端 IP 掃描商店目錄遇限流失敗，將自動以 `--skip-catalog --use-cache` 沿用剛下載之最新 RSS 建庫，確保每日 109 幣別價格更新不中斷。

### 本機打包靜態站點

在已建置 `data/indiegala.db` 後，可於本機執行純標準庫打包器產生完整靜態站點：

```powershell
python build_static_site.py --db data/indiegala.db --out dist
```

輸出目錄 `dist/` 包含 `index.html`、`style.css`、`app.js`、`.nojekyll` 以及 `dist/data/` 內的緊湊資料包（Gzip `compresslevel=9`，供前端原生 `DecompressionStream('gzip')` 載入）：

| 檔案 | 說明 |
| :--- | :--- |
| `dist/data/manifest.json` | 靜態模式標記、建置版本時間戳與各資料包路徑（未壓縮，約 220 B） |
| `dist/data/catalog.json.gz` | 全站中繼統計、109 幣別設定、分類與全部商品緊湊陣列（約 1.0 MB，首屏必載） |
| `dist/data/prices_major.json.gz` | 37 種主力幣別（含 `RUB`）有庫存價格索引（約 0.9 MB，供多區自訂與單區檢視秒查） |
| `dist/data/prices_all.json.gz` | 全站 109 幣別全部價格與庫存旗標（約 3.7 MB，展開全部幣別或詳情彈窗按需載入） |
| `dist/data/details_extra.json.gz` | Steam 繁中簡介、禁售國代碼、庫存國數量、DLC 母遊戲 ID 與 Steam 發行商（約 1.2 MB，詳情彈窗按需載入） |

---

## REST API 端點

所有 API 均回傳 UTF-8 編碼並附帶 `Cache-Control: no-store`；無效的型別、負數、越界或非白名單排序參數均回傳 `400 Bad Request`。

### `GET /api/meta`
回傳資料庫統計資訊（商品總數、本體遊戲數 `base_games_count`、DLC 數 `dlc_games_count`、獨立區價商品數、特價中數量、已補齊 Steam 元資料數 `steam_enriched_games`、高評價遊戲數 `high_rated_games`、商店目錄補錄數 `catalog_only_games`、已掃描商店地區清單 `catalog_regions`、更新時間、TWD 匯率）、全部 109 種幣別設定清單，以及熱門類型分類清單 `categories`（`[{tag_id, name, count, icon}]`）。

### `GET /api/games`
查詢與排序跨區比價清單。每筆結果皆包含跨區價格資料、資料來源標記 `data_source`（`'rss'` \| `'catalog'`）、內容類型標記 `is_dlc`（布林）與 `parent_game_id`（字串），以及 `steam_appid`、`title_zh`、`developer`、`steam_review_count`、`steam_positive_pct`、`steam_review_score`、`steam_review_label`、`tags`、`steamdb_packages_url` 與 `steam_store_url`。

支援查詢參數：

| 參數 | 型別 / 預設值 | 說明 |
| :--- | :--- | :--- |
| `mode` | `multi` \| `single`（預設 `multi`） | `multi` 找多區最低價；`single` 檢視單一指定幣別 |
| `currency` | 字串（預設 `UAH`） | `mode=single` 時的目標幣別（自動轉大寫） |
| `currencies` | 逗號分隔字串（可選） | `mode=multi` 時的自訂幣別清單（例如 `UAH,TRY,ARS`）；留空則使用預計算主力區（不含 RUB） |
| `q` | 字串（可選） | 全文搜尋（英文原名、繁中譯名、發行商、開發商、商品 ID / SKU、類型標籤） |
| `content_type` | `all` \| `game` \| `dlc`（預設 `all`） | 篩選內容類型：`all`（全部）、`game`（僅遊戲本體）、`dlc`（僅 DLC／擴充內容）；其餘值回 `400` |
| `min_ratio` / `max_ratio` | float ≥ 0（可選） | 目標價佔美區價格比例下限 / 上限（例如 `min_ratio=0.25&max_ratio=0.35`；若 `min_ratio > max_ratio` 會自動交換正規化） |
| `min_usd` / `max_usd` | float ≥ 0（可選） | 美區實價下限 / 上限（USD；若 `min_usd > max_usd` 會自動交換正規化） |
| `on_sale` | `1` / `true` | 僅顯示特價中商品（已排除過期假折扣） |
| `steam_only` | `1` / `true` | 僅顯示 Steam Key 商品 |
| `tw_only` | `1` / `true` | 僅顯示台灣（TW）可售商品 |
| `exclude_locked_sku` | `1` / `true` | 排除明顯鎖區 SKU（如 `US_SKU`、`EU_SKU`、`LATAM_SKU` 等） |
| `exclude_three_currency` | `1` / `true` | 排除僅有 USD/EUR/GBP 三幣別的無區價商品 |
| `min_positive_pct` / `max_positive_pct` | int 0..100（可選） | Steam 好評率下限 / 上限（百分比整數；若下限 > 上限會自動交換正規化，非整數或超出 0..100 回 `400`） |
| `min_reviews` / `max_reviews` | int ≥ 0（可選） | Steam 評論數下限 / 上限（若下限 > 上限會自動交換正規化，非整數或負數回 `400`） |
| `high_rated` | `1` / `true` | 高評價推薦（要求 Steam 好評率 ≥ 85% 且評論數 ≥ 100；若同時指定更高門檻取較嚴格者） |
| `tags` | 逗號分隔正整數（可選） | 依 Steam `tag_id` 篩選遊戲類型（例如 `tags=3799,122`，多選採交集） |
| `sort` | 預設 `ratio` | 排序欄位：`ratio`、`target_usd`、`save_usd`、`usd_final`、`usd_discount_pct`、`twd_final`、`title`、`review_pct`、`review_count`、`value_score` |
| `order` | `asc` \| `desc`（預設 `asc`） | 遞增或遞減排序 |
| `page` | int ≥ 1（預設 `1`） | 頁碼 |
| `page_size` | int 1..200（預設 `50`） | 每頁筆數 |

### `GET /api/games/<game_id>`
回傳單一遊戲完整資料、內容類型標記（`is_dlc`、`parent_game_id`）、資料來源標記（`data_source`）、Steam 繁中簡介（`short_desc_zh`）、完整類型標籤、SteamDB Packages 與 Steam 商店連結、禁售國清單（`not_available_regions`）、有庫存國清單（`region_stock_available`）以及全部幣別價格矩陣（依有庫存優先、折合 USD 由低到高排列）。找不到時回傳 `404`。

### `GET /api/lucky`
依照與 `/api/games` 相同的篩選參數（`mode`、`currency`、`currencies`、`q`、`content_type`、`min_ratio`、`max_ratio`、`min_usd`、`max_usd`、`on_sale`、`steam_only`、`tw_only`、`exclude_locked_sku`、`exclude_three_currency`、`min_positive_pct`、`max_positive_pct`、`min_reviews`、`max_reviews`、`high_rated`、`tags`）從符合條件的遊戲池中隨機抽選一款幸運遊戲：
- 有命中時回傳 `200 OK` JSON：`{"pool_size": N, "picked": {...}, "reel": [...]}`（`reel` 最多包含 12 筆候選供前端輪盤滾動動畫使用）。
- 篩選池為空時同樣回傳 `200 OK` JSON：`{"pool_size": 0, "picked": null, "reel": []}`，便於前端顯示友善空池提示。

### `GET /api/export.csv`
套用與 `/api/games` 相同的篩選與排序條件匯出完整匹配結果（上限 20,000 筆），回傳含 UTF-8 BOM 的 `indiegala_prices.csv`，可直接以 Excel 開啟不亂碼。匯出欄位包含既有比價欄位及繁中譯名、開發商、內容類型（`DLC` / `本體`）、Steam 好評率、Steam 評論數、Steam 評價、類型標籤、資料來源（`data_source`）與 SteamDB Packages 連結。

---

## 跨區購買、結帳與 GalaCredit 注意事項

1. **庫存、禁售區與 SteamDB Packages 核對**：本工具已交叉比對 RSS 的 `regionStockAvailable` 與 `notAvailableRegions`，自動過濾無庫存與禁售國的無效低價；但仍強烈建議於詳情視窗檢視 `鎖區提示`（如 `US_SKU`、`EU_SKU`、`LATAM_SKU`、`EMEA_SKU`、`JP_SKU`）、禁售國代碼，並點擊 **SteamDB Packages** 按鈕查看對應 CD Key 訂閱套件（`subs`）的啟用與遊玩區域限制。
2. **RUB 與異常匯率幣別**：依預設規則，俄羅斯盧布（`RUB`）與高風險／匯率失真／廢止幣別（如 `IRR`、`LBP`、`SDG`、`ZMK` 等）不會納入多區預設推薦，避免因無法支付或匯率失真造成誤判；如有需要仍可在前端勾選面板或單區模式中手動啟用。
3. **純 3 幣別商品**：IndieGala 約三分之一商品僅設 USD/EUR/GBP（其餘約三分之二具備多幣別區域定價），可勾選「排除純 3 幣別商品」快速聚焦真正具備區域價差的遊戲。
4. **結帳風控與付款方式**：IndieGala 依結帳時 IP 判定幣別與區域庫存；跨區購買常受發卡銀行國別、PayPal 區域驗證、3D 驗證或網站防代理風控限制，實際能否結帳以官網當下規則為準。
5. **GalaCredit 使用須知**：GalaCredit 餘額折抵通常以帳號基準幣別或特定規則結算，部分限時特賣、特惠低價或非美元幣別結帳時可能無法套用 GalaCredit 或需達最低門檻；下單前務必在最終結帳頁核對實付幣別、折扣、海外刷卡手續費與金鑰啟用區域。
6. **匯率與時效性**：本工具換算金額採用 `open.er-api.com` 參考中間匯率，與發卡組織／銀行實際請款匯率略有差異；特價、Steam 評價與庫存均具時效性，請以 IndieGala 與 Steam 官網實際商品頁為準。
