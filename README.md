<p align="right"><strong>繁體中文</strong> | <a href="README.en.md">English</a></p>

# IndieGala 全球跨區比價工具（IndieGala Regional Price Comparator）

[![Live Demo](https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-0ea5e9?style=flat-square&logo=githubpages&logoColor=white)](https://superboy234.github.io/indiegala-price-compare/)
[![Release](https://img.shields.io/github/v/release/Superboy234/indiegala-price-compare?style=flat-square&label=Release)](https://github.com/Superboy234/indiegala-price-compare/releases/latest)
[![Deploy GitHub Pages](https://github.com/Superboy234/indiegala-price-compare/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/Superboy234/indiegala-price-compare/actions/workflows/deploy-pages.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B%20Stdlib%20Only-3776ab?style=flat-square&logo=python&logoColor=white)](#環境需求)
[![Currencies: 109](https://img.shields.io/badge/Currencies-109%20Regions-10b981?style=flat-square)](#核心功能亮點)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b?style=flat-square)](LICENSE)

> **線上版（GitHub Pages，免安裝即開即用）**：[**https://superboy234.github.io/indiegala-price-compare/**](https://superboy234.github.io/indiegala-price-compare/)  
> 由 GitHub Actions（`.github/workflows/deploy-pages.yml`）每日台北時間中午 12:00（UTC 04:00）自動抓取最新全站匯率與價格並打包為靜態 Gzip 資料包，瀏覽器端以原生 `DecompressionStream('gzip')` 即時解壓比價。

同時支援本機執行與靜態部署的 **IndieGala 全站跨區比價、低價區匯率換算、商店全目錄補齊、Steam 評價整合與 SteamDB 鎖區直連系統**，專為尋找 PC 遊戲特價與 Steam Key 低價區的玩家打造。全專案採用 **Python 3.12 標準庫 + SQLite (WAL / FTS5) + 原生 HTML/CSS/ES Module + Apple 26 (Liquid Glass) 液態玻璃介面與純 SVG 美術系統** 建置，**零外部套件與 CDN 依賴**。

支援全站 **109 種幣別**即時匯率換算、自動排除無庫存與禁售國假低價（預設排除 `RUB` 俄羅斯盧布與異常匯率幣別，仍可手動勾選），並支援透過商店全目錄補齊官方 RSS 未收錄的 SEGA / ATLUS（《女神異聞錄 Persona》全系列）、Capcom、Bandai 等數千款商品，搭配 Valve 官方免 Key API 自動補齊 Steam 繁體中文譯名、發行商、開發商、好評率、評論數與遊戲類型標籤。

> **English Summary**: Open-source **IndieGala Store regional pricing comparator & PC game deal tracker** covering **109 currencies**, real-time USD/TWD currency conversion, automatic filtering of out-of-stock/region-banned false lows, **Steam reviews & genre tags**, base-game vs. DLC filtering, and one-click **SteamDB Packages** region-lock checks. Built with zero third-party dependencies (Python 3.12 stdlib, SQLite WAL/FTS5, Vanilla JS) and auto-updated daily on GitHub Pages. Read the full English documentation in [**README.en.md**](README.en.md).

---

## 目錄導覽

- [核心功能亮點](#核心功能亮點)
- [系統架構與資料流](#系統架構與資料流)
- [環境需求](#環境需求)
- [目錄結構](#目錄結構)
- [快速開始](#快速開始)
- [日常更新資料](#日常更新資料)
- [線上版與靜態站點建置（GitHub Pages）](#線上版與靜態站點建置github-pages)
- [REST API 端點](#rest-api-端點)
- [測試與驗證](#測試與驗證)
- [常見問題（FAQ）](#常見問題faq)
- [跨區購買、結帳與 GalaCredit 注意事項](#跨區購買結帳與-galacredit-注意事項)
- [授權條款](#授權條款)

---

## 核心功能亮點

- **直接貼上連結即時查價（全域 `Ctrl+V`）**：支援直接貼上 Steam（`store.steampowered.com/app/...`、`steamcommunity.com/app/...`、`steam://...`）、IndieGala（`indiegala.com/store/game/...`）、SteamDB、ProtonDB、SteamCharts、SteamGridDB、PCGamingWiki、GG.deals 與 IsThereAnyDeal 網址（含分享訊息內嵌 URL 與 `steam:<appid>` / `ig:<game_id>` 快捷前綴）；在頁面非輸入框區域直接按 `Ctrl+V` 即可一鍵解析查價，精準列出同款所有版本並高亮置頂確切 SKU，本機 API 與 GitHub Pages 靜態版雙模 100% 一致（嚴格協定／網域白名單防 XSS）。
- **一鍵零毛玻璃極速性能模式（快捷鍵 `P`）**：於頂欄提供純 SVG 閃電切換鈕與快捷鍵 `P`，一鍵進入 `data-perf="low"` 深度省電降載模式——全面停用昂貴毛玻璃高斯模糊（`backdrop-filter: none` 改配清晰高對比實色與 1px 細邊框）、簡化多層陰影、停用背景幾何動畫、小雪白貓 rAF、水晶鼠標軌跡與點擊煙火粒子，並對表格列啟用 `content-visibility: auto`；設定獨立持久化於 `localStorage`（`ig_perf_mode_v1`），關閉時無損還原使用者原有特效偏好，讓筆電省電、核顯、老機器與遠端桌面（RDP）滿幀絲滑。
- **社群區域價格貢獻與額外 DB 導出／拼入（`contrib_db.py`）**：針對官方 RSS 漏掉的 ~4,091 款批發目錄商品（如 Persona / SEGA / Capcom / Bandai 等），任何地區玩家皆可透過 [`contrib_db.py`](contrib_db.py) 導出全自動脫敏、附 SHA-256 完整性校驗的**輕量貢獻包（`.igpack.json.gz` / `.igpack.json`，適合 GitHub PR）**或**獨立精簡 SQLite 額外 DB（`.db` / `.sqlite`）**；支援 `export` / `validate` / `inspect` / `merge` 四大命令、`smart` 衝突策略（保護官方 RSS 價格並依 `exported_at` 優先較新資料）、交易原子重算衍生欄位與 FTS5，並與 `fetch_data.py`（`--contrib-dir` / `--no-contrib`）及 GitHub Actions CI 守門無縫整合（詳見 [`contrib/README.md`](contrib/README.md)）。
- **4 語系零依賴多語言前端（i18n）**：內建零依賴 ES Module [`static/i18n.js`](static/i18n.js)，完整支援 **繁體中文（`zh-Hant`）／简体中文（`zh-Hans`）／English（`en`）／日本語（`ja`）** 四大語系；首次進入自動依瀏覽器 `navigator.languages` 判定語系，可於頂欄純 SVG 地球圖示下拉選單即時熱切換免重新整理並持久化至 `localStorage`（`ig_lang_v1`）。全面覆蓋全站介面、37 主力區國家／幣別名、50+ 熱門 Steam 分類標籤、Steam 評價等級、SVG 走勢圖讀數、Toast 與 CSV 標頭；切換至 English / 日本語時自動以遊戲英文原名為主標題。
- **使用者本地地區（User Region）零隱私風險自動偵測與動態實價**：採 3 層純瀏覽器 0ms 偵測機制——(1) `localStorage`（`ig_user_region_v1`）手動選擇 → (2) 瀏覽器真實時區 `Intl.DateTimeFormat().resolvedOptions().timeZone`（內建 100+ IANA 時區對照，**絕不發送外部 IP 地理定位 API**）→ (3) 瀏覽器語系 locale 退回（保底 `US/USD`）。頂欄可隨時切換「自動偵測」或全部 37 主力區，右上角基準顯示幣別自動升級為 **`USD ↔ {使用者本地幣別}`**（支援全部 108 組即時匯率換算）；主表「當地實價」欄、「當地可售」快捷開關、Active Chips 與詳情彈窗 KPI／禁售警示同步隨地區動態聯動（靜態模式 O(1) 直查 `prices_major.json.gz` 與禁售名單；本機模式透過 `home_currency`/`home_country`/`home_only` 精準查詢且 100% 向後相容 `tw_only`）。
- **全球 109 幣別精準跨區比價與匯率換算**：整合 `open.er-api.com` 即時美元匯率並交叉比對 `regionStockAvailable` 與 `notAvailableRegions`，自動過濾無庫存、禁售區與過期假折扣；內建 37 種主力 VPN 幣別分類，於 109 種幣別中預設排除 `RUB` 與 10 種異常／廢止匯率幣別，亦可自由勾選自訂 VPN 地區清單或切換 `USD ↔ 本地幣別` 基準顯示。
- **商店全目錄補齊與 VPN 多區疊加**：針對官方多幣別 RSS 未收錄的數千款商品（含 SEGA / ATLUS《女神異聞錄 Persona》全系列、Capcom、Bandai 與多數成人分類作品），透過 `--catalog-region` 掃描全站商店目錄並支援切換 VPN 多次疊加多區價格快照，補齊後的商品同享 Steam 評價、繁中譯名與 SteamDB 連結，並於介面標註「商店補錄」徽章。
- **歷史價格走勢與新史低／今日降價追蹤**：由獨立模組 `price_history.py` 以**事件驅動壓縮**維護 `data/price_history.json` 與 `game_price_history` 表（僅在主力最低價、史低幣別或美區實價實際變動時追加點位，未變動日由前端水平延伸至最新追蹤日），同日多次重跑完全冪等不覆蓋前日收盤價或丟失降價標記；自動判定 `new_low`（破新史低）、`dropped`（今日降價 ≥ $0.01 且 ≥ 1%）、`at_low`（特價且平史低）、`normal` 與 `baseline` 狀態，支援 `price_trend` 篩選、`price_drop_pct` 降幅排序與詳情彈窗純 SVG 互動雙線階梯走勢圖；GitHub Actions 每日建置前自動從既有 GitHub Pages 延續 `price_history.json.gz`，累積永久跨日歷史曲線。
- **SFW / NSFW 成人內容篩選開關**：提供「全部 / SFW（隱藏成人）/ NSFW（成人內容）」三段篩選、`18+` 標記與 CSV 分級欄位，採用三層精準訊號判定 `is_nsfw`——(1) IndieGala 商品 ID / SKU / 連結 / 圖片含 `_adult`、(2) Steam 官方內容分級描述子 `content_descriptorids` 含 `3`（Adult Only Sexual Content）或 `4`（Frequent Nudity or Sexual Content）、(3) Steam 強成人標籤 `9130`（Hentai）／`24904`（NSFW）／`5611`（Mature）或同時命中 `6650`（裸露）＋`12095`（色情內容）——精準涵蓋成人向作品而不誤殺一般主流 3A 大作。
- **Steam 評價、類型分類與本體 / DLC 篩選**：批次同步 Valve 官方免 Key 商店元資料，提供繁體中文譯名、Steam 好評率、評論數與評價等級，結合 RSS `<isDLC>` 與 Steam `app_type` 雙源精準區分遊戲本體與 DLC（提供「全部 / 僅本體 / 僅 DLC」快速切換與 `DLC` 徽章）；內建「**高評價推薦**」（好評率 ≥ 85% 且評論數 ≥ 100）一鍵切換、`value_score`（高評價 × 低價綜合推薦分）排序，以及附專屬 SVG 圖示的熱門類型分類膠囊多選篩選。
- **修復發行商數字 ID 與 FTS5 全文檢索**：自動以 Steam 官方發行商取代 IndieGala RSS 中的純數字發行商 ID，並將英文原名、繁中譯名、發行商、開發商、商品 ID 與中文標籤全部納入 SQLite FTS5 全文檢索，直接搜尋 `Shiravune`、`Persona`、`拔作島` 或繁中譯名即可秒速命中。
- **直達 SteamDB Packages 鎖區頁**：於清單列與詳情彈窗提供一鍵直達 `https://steamdb.info/app/<appid>/subs/`（非 Steam 或無效 AppID 自動回退至 SteamDB Packages 安全搜尋頁），快速核對 Steam CD Key 啟用區域與鎖區限制。
- **4 組雙頭區間拉桿與兩層收折佈局**：主工具列保持極簡整齊並以可單項移除的條件膠囊（Active Filter Chips）呈現生效條件；可收折的「進階篩選」面板以 2×2 工整卡片網格收納 **4 組原生雙頭 `<input type="range">` 區間拉桿**——佔美區比例（`0%–150%`）、美區實價（`$0–$100+`）、Steam 好評率（`0%–100%`）與 Steam 評論數（15 檔非線性分段刻度），附快捷按鈕、開合狀態記憶與完整鍵盤無障礙支援。
- **稍後觀看（Watch Later）待購清單與收藏基準價追蹤**：本機 API 與 GitHub Pages 靜態版雙模 100% 一致，使用 `localStorage`（`ig_watch_later_v1`，上限 500 款，支援同瀏覽器多分頁即時同步）保存待購遊戲與加入當下基準價；於主表操作列、高評價神價推薦卡片區、詳情彈窗與幸運挑選結果四處提供純 SVG 一鍵書籤切換（附微彈跳動效、Liquid Glass Toast 與小雪白貓互動），自動比對最新價格並標示「較收藏時再降 -XX%」與降價脈動翡翠提醒；原生液態玻璃彈窗內提供預估最低總價 vs 美區總原價（隨 USD/TWD 即時換算）、單行個人備註（120 字自動儲存）、JSON 備份與嚴格消毒合併匯入、清單 CSV 匯出、二段無阻塞清空，以及「**僅在主表顯示清單**」與全部篩選／排序／幸運挑選／CSV 匯出深度聯動。
- **幸運挑選（Lucky Pick）與 CSV 匯出**：依照目前套用的所有篩選條件從篩選池隨機抽取推薦遊戲，附輪盤定格動畫與結果卡片，快速發掘低價好片；同時支援匯出帶 UTF-8 BOM 的 `indiegala_prices.csv`（Excel 直接開啟不亂碼）。
- **Apple 26 Liquid Glass 液態玻璃視覺與純 SVG 美術**：以通透毛玻璃表面（`backdrop-filter` 搭配鏡面高光內外描邊與不支援環境降級實底）、圓潤膠囊幾何、彈性質感微互動與全局 Liquid Glass 氣泡 Tooltip 打造深淺雙主題介面；全站統一採用內嵌 SVG Sprite（零 emoji 取代主圖示、零外部圖檔／CDN），搭配等距幾何底紋與立體純 SVG 動態幾何背景（純 CSS GPU 合成動畫、切換背景分頁自動暫停）、指尖熱點精準對齊的水晶純 SVG 游標、極光軌跡、背景貓咪跟隨夥伴、中鍵自動捲動錨點與點擊星芒粒子回饋，支援一鍵切換開關、原生 `<dialog>` 游標防隱形保護並尊重 `prefers-reduced-motion` 與觸控裝置設定。

---

## 系統架構與資料流

```mermaid
flowchart LR
    FX["open.er-api.com<br/>USD 即時匯率"] --> Fetch["fetch_data.py<br/>清洗、驗證與建庫"]
    RSS["IndieGala RSS<br/>109 幣別 / 庫存與禁售國"] --> Fetch
    Cat["catalog_sync.py<br/>全站商店目錄 (/games/ajax/all)"] --> Fetch
    Contrib["contrib_db.py<br/>社群貢獻包 / 額外 DB (contrib/)"] --> Fetch
    Steam["steam_enrich.py<br/>Valve 免 Key API (繁中/評價/標籤)"] --> Fetch
    Fetch --> DB[("SQLite WAL + FTS5<br/>data/indiegala.db")]
    DB --> Local["server.py<br/>本機 HTTP 伺服器與 REST API"]
    DB --> Build["build_static_site.py<br/>Gzip JSON 資料包 + SEO 資產"]
    Build --> Pages["GitHub Pages (dist/)<br/>瀏覽器原生 DecompressionStream 即時比價"]
```

---

## 環境需求

- **Python 3.12+**（無需 `pip install` 任何第三方套件）
- 作業系統：Windows（亦相容 macOS / Linux，Windows 提供 `start.bat` 一鍵啟動）
- 測試前端語法檢查選用：**Node.js**（執行 `tests/test_pipeline.py` 內的 `node --check static/app.js`）

---

## 目錄結構

```text
indiegala-price-compare/
├── currency_map.py      # 109 種幣別中文名、對應國碼、主力區/異常匯率/預設勾選設定（RUB 預設關閉）
├── price_history.py     # 事件驅動壓縮歷史價格與史低追蹤引擎（冪等更新、雲端延續與 .json.gz 匯出）
├── db.py                # SQLite 資料庫結構（WAL、複合索引、FTS5、歷史走勢、SFW/NSFW 判定）與查詢介面
├── catalog_sync.py      # 全站商店目錄（/games/ajax/all）地區快照掃描與 VPN 多區疊加工具
├── contrib_db.py        # 社群額外 SQLite DB 與輕量貢獻包（.igpack.json.gz/.db）脫敏導出、校驗、預覽與拼入工具
├── contrib/
│   └── README.md        # 中英雙語社群區域價格貢獻與 PR 提交流程指南（PR 放置 .igpack.json.gz 之目錄）
├── steam_enrich.py      # Valve 官方免 Key API 批次增量抓取與快取 Steam 繁中元資料、內容分級與標籤清單
├── fetch_data.py        # 匯率 API + IndieGala RSS + 商店全目錄 + Steam 元資料 + 歷史價格整合建庫腳本
├── build_static_site.py # GitHub Pages 靜態站點打包器（輸出緊湊 Gzip 資料包、canonical、robots.txt 與 sitemap.xml 至 dist/）
├── server.py            # 本機多執行緒 HTTP 伺服器（REST API + /api/lucky + 靜態前端 + CSV 匯出）
├── start.bat            # Windows 一鍵啟動腳本（缺庫自動引導建庫）
├── .github/workflows/
│   └── deploy-pages.yml # GitHub Actions 每日自動延續歷史、抓取、建置與部署 GitHub Pages 工作流程
├── LICENSE              # MIT License
├── README.md            # 繁體中文說明文件
├── README.en.md         # English Documentation
├── static/
│   ├── index.html       # 比價儀表板前端頁面（SVG Sprite、多語言與本地地區選單、幾何背景、雙頭拉桿、原生 dialog、SEO Meta）
│   ├── style.css        # 介面樣式（Apple 26 Liquid Glass、亮暗主題、雙頭滑桿分離規則、互動特效）
│   ├── i18n.js          # 零依賴 4 語系翻譯字典（繁/簡/英/日）、37 區/50+ 標籤對照與 3 層時區本地地區偵測引擎
│   ├── app.js           # 前端互動邏輯（本機 API / 靜態 Gzip 雙引擎、動態本地實價、多區/單區比價、幸運輪盤、SVG 特效引擎）
│   ├── favicon.svg      # 品牌純 SVG 網站圖示
│   └── og-image.png     # Open Graph / Twitter Card 社群分享預覽卡片（1200×630）
├── dist/                # 執行 build_static_site.py 後產生的靜態部署目錄（不納入版控）
├── data/                # 執行 fetch_data.py 後自動產生（不納入版控）
│   ├── indiegala.db     # 本機 SQLite 資料庫
│   ├── price_history.json # 事件驅動壓縮歷史價格與史低累積紀錄檔
│   ├── fx_rates.json    # 最新 USD 匯率快取（來源：open.er-api.com）
│   ├── steam_tags.json  # Steam 官方繁中類型標籤對照表快取
│   ├── steam_meta.json  # Steam 商品繁中譯名、發行商/開發商、評價與標籤增量快取
│   ├── catalog_regions/ # 商店全目錄各地區價格快照（如 TW_TWD.json、US_USD.json、UA_UAH.json）
│   └── raw_rss/         # 各頁原始 RSS XML 快取（page_01.xml ...）
└── tests/
    └── test_pipeline.py # 單元、整合、前端合規、靜態站點建置與端到端驗收測試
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
3. 若 `data/catalog_regions/` 尚無快照且未指定 `--skip-catalog`，自動以目前出口地區掃描商店全目錄並合併非 RSS 商品。
4. 呼叫 `steam_enrich.py` 增量抓取 Valve 官方免費 API（`GetTagList` 與 `IStoreBrowseService/GetItems`），補齊繁中譯名、發行商、開發商、評論統計與類型標籤，快取至 `data/steam_tags.json` 與 `data/steam_meta.json`。
5. 清理過期折扣、修復數字發行商 ID、正規化禁售與庫存國碼，建置 `data/indiegala.db` 並預計算主力區最低價與 FTS5 索引。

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
| `--pages N` | 僅抓取／處理前 `N` 頁（除錯用） |
| `--workers N` | 下載 RSS 的併發執行緒數（預設禮貌值 2） |
| `--steam-workers N` | 抓取 Steam API 的併發執行緒數（預設 4） |
| `--db PATH` | 指定輸出 SQLite 資料庫路徑（預設 `data/indiegala.db`） |
| `--history-path PATH` | 指定歷史價格 JSON 路徑（預設與 `--db` 同目錄之 `price_history.json`） |
| `--seed-history-url URL` | 若本機尚無 `price_history.json`，先從指定 URL（例如 GitHub Pages `price_history.json.gz`）下載解壓延續；404 或失敗時安全建立 Day 1 基準 |
| `--snapshot-date YYYY-MM-DD` | 指定本次寫入歷史價格之 UTC 快照日期（預設取當下 UTC 日期） |
| `--contrib-dir PATH` | 指定社群貢獻包／額外 DB 目錄（預設 `contrib/`；若含合法 `.igpack.json.gz`/`.igpack.json`/`.db` 將於建庫後自動以 `smart` 策略併入） |
| `--no-contrib` | 關閉建庫完成後自動併入 `--contrib-dir` 中的社群貢獻包／額外 DB |

亦支援單獨執行 `python steam_enrich.py` 增量更新 Steam 標籤與商品元資料快取，或執行 `python catalog_sync.py` 獨立保存目前出口地區的商店目錄快照。

### 3. 商店全目錄補齊與 VPN 多區價格疊加（補齊 Persona / SEGA 等非 RSS 商品）

IndieGala 官方多幣別 RSS 並未收錄 SEGA / ATLUS（如《女神異聞錄 Persona》全系列）、Capcom、Bandai 與多數成人分類作品等數千款商品。透過商店全目錄補齊模式，可從 `/games/ajax/all` 補錄全站商品，並藉由切換 VPN 疊加多區價格：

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

### 4. 社群區域價格貢獻與額外 DB 導出／拼入（`contrib_db.py`）

透過 [`contrib_db.py`](contrib_db.py) 可將 VPN 掃描或本機批發目錄資料自動脫敏導出為 **`.igpack.json.gz` 輕量貢獻包**（推薦用於 GitHub PR）或 **獨立精簡 SQLite 額外 DB（`.db`）**，並進行完整性校驗、預覽與冪等拼入主庫：

```powershell
# 掛 VPN 一步掃描目前地區並導出脫敏貢獻包（僅含批發目錄商品，體積極小）
python contrib_db.py export --scan-current-region --catalog-only --out contrib/UA_UAH.igpack.json.gz

# 從本機快照或主庫導出獨立脫敏 SQLite 額外 DB
python contrib_db.py export --from-region-json data/catalog_regions/TW_TWD.json --catalog-only --format sqlite --out TW_TWD_extra.db

# 校驗、對照主庫預覽與交易原子拼入（支援混傳 .igpack.json.gz / .igpack.json / .db / 目錄）
python contrib_db.py validate contrib --allow-empty
python contrib_db.py inspect contrib/UA_UAH.igpack.json.gz --db data/indiegala.db
python contrib_db.py merge contrib TW_TWD_extra.db --db data/indiegala.db --conflict smart
```

完整脫敏規格、衝突策略與 PR 收錄流程請見 [**`contrib/README.md`**](contrib/README.md)。

### 5. 啟動本機伺服器

**方式 A：雙擊 `start.bat`（Windows 推薦）**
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

既有 Steam 商品元資料會以增量方式重用快取，僅補抓新上架或尚未快取的 Steam AppID。建庫完成後直接重新整理瀏覽器頁面即可看到最新價格（伺服器每個請求皆開立短生命週期 SQLite 連線，並依 DB / WAL 指紋自動失效 `/api/meta` 快取，無需重啟 `server.py`）。

---

## 線上版與靜態站點建置（GitHub Pages）

### 線上訪問與每日自動更新

- 正式網址：[**https://superboy234.github.io/indiegala-price-compare/**](https://superboy234.github.io/indiegala-price-compare/)
- **每日自動更新與永久歷史延續**：`.github/workflows/deploy-pages.yml` 每日於 **UTC 04:00（台北時間中午 12:00）** 自動執行，建庫前會先透過 `price_history.py --seed-url` 安全下載既有 GitHub Pages 上的 `data/price_history.json.gz` 解壓還原為 `data/price_history.json`（首次尚無此檔時自動建立 Day 1 基準不中斷），並透過 `actions/cache@v4` 跨次快取 `data/steam_meta.json` 與 `data/steam_tags.json` 僅對新 AppID 增量補抓；亦支援於 GitHub Actions 介面以 `workflow_dispatch` 手動觸發（可勾選 `refresh_steam` 強制全量刷新 Steam 元資料）。
- **雲端限流防禦與社群貢獻 CI 守門**：建庫前先執行 `python contrib_db.py validate contrib --allow-empty` 嚴格攔截任何異常或含個資的 PR 貢獻包；隨後自動抓取最新匯率、全站 109 幣別 RSS 與商店全目錄並併入 `contrib/` 內通過校驗的區域貢獻包；若雲端 IP 掃描商店目錄遇限流失敗，將自動以 `--skip-catalog --use-cache` 沿用剛下載之最新 RSS 建庫，確保每日 109 幣別價格更新不中斷。

### 本機打包靜態站點

在已建置 `data/indiegala.db` 後，可於本機執行純標準庫打包器產生完整靜態站點（支援 `--site-url` 自訂部署網址以自動生成 `canonical`、`robots.txt` 與 `sitemap.xml`）：

```powershell
python build_static_site.py --db data/indiegala.db --out dist
```

支援參數：`--db`（預設 `data/indiegala.db`）、`--out`（預設 `dist`）、`--static`（預設 `static`）、`--site-url`（預設 `https://superboy234.github.io/indiegala-price-compare/`）。

輸出目錄 `dist/` 包含前端資產（`index.html`、`style.css`、`i18n.js`、`app.js`、`favicon.svg`、`og-image.png`）、搜尋引擎檔案（`.nojekyll`、`robots.txt`、`sitemap.xml`）以及 `dist/data/` 內的緊湊資料包（Gzip `compresslevel=9`，供前端原生 `DecompressionStream('gzip')` 載入）：

| 檔案 | 說明 |
| :--- | :--- |
| `dist/index.html` | 含自動注入 `<link rel="canonical">`、Open Graph、Twitter Card 與 JSON-LD (`WebApplication`) 的靜態入口頁 |
| `dist/robots.txt` | 搜尋引擎爬蟲索引規則與 Sitemap 位址宣告 |
| `dist/sitemap.xml` | 含每次建置當日 UTC 日期（`<lastmod>`）的標準 XML Sitemap |
| `dist/data/manifest.json` | 靜態模式標記、建置版本時間戳、統計摘要 `meta`（含 SFW/NSFW 與歷史追蹤天數／新史低／降價數）與各資料包路徑（未壓縮） |
| `dist/data/catalog.json.gz` | 全站中繼統計、109 幣別設定、分類與全部商品 40 欄緊湊陣列（含史低摘要、降價動態與 `is_nsfw` 標記，首屏必載） |
| `dist/data/prices_major.json.gz` | 37 種主力幣別（含 `RUB`）有庫存價格索引（供多區自訂與單區檢視秒查） |
| `dist/data/prices_all.json.gz` | 全站 109 幣別全部價格與庫存旗標（展開全部幣別或詳情彈窗按需載入） |
| `dist/data/details_extra.json.gz` | Steam 繁中簡介、禁售國代碼、庫存國數量、DLC 母遊戲 ID 與 Steam 發行商（詳情彈窗按需載入） |
| `dist/data/price_history.json.gz` | 全站事件驅動壓縮之跨日歷史價格走勢包（供詳情走勢圖按需懶載入與 GitHub Actions 每日雲端延續） |

---

## REST API 端點

所有 API 均回傳 UTF-8 編碼並附帶 `Cache-Control: no-store`；無效的型別、負數、越界或非白名單排序參數均回傳 `400 Bad Request`。

### `GET /api/meta`
回傳資料庫統計資訊（商品總數、本體遊戲數 `base_games_count`、DLC 數 `dlc_games_count`、SFW 數 `sfw_games_count`、NSFW 數 `nsfw_games_count`、獨立區價商品數、特價中數量、已補齊 Steam 元資料數 `steam_enriched_games`、高評價遊戲數 `high_rated_games`、商店目錄補錄數 `catalog_only_games`、已掃描商店地區清單 `catalog_regions`、歷史價格統計 `history_tracked_days` / `history_since` / `history_latest` / `new_low_games` / `dropped_games` / `at_low_games`、更新時間、TWD 匯率）、全部 109 種幣別設定清單，以及熱門類型分類清單 `categories`（`[{tag_id, name, count, icon}]`）。

### `GET /api/games`
查詢與排序跨區比價清單。每筆結果皆包含跨區價格資料、資料來源標記 `data_source`（`'rss'` \| `'catalog'`）、內容類型標記 `is_dlc`（布林）與 `parent_game_id`（字串）、成人分級標記 `is_nsfw`（布林）、歷史價格摘要（`hist_low_usd`、`hist_low_cur`、`hist_low_date`、`prev_best_usd`、`price_drop_usd`、`price_drop_pct`、`hist_status`），以及 `steam_appid`、`title_zh`、`developer`、`steam_review_count`、`steam_positive_pct`、`steam_review_score`、`steam_review_label`、`tags`、`steamdb_packages_url` 與 `steam_store_url`。

支援查詢參數：

| 參數 | 型別 / 預設值 | 說明 |
| :--- | :--- | :--- |
| `mode` | `multi` \| `single`（預設 `multi`） | `multi` 找多區最低價；`single` 檢視單一指定幣別 |
| `currency` | 字串（預設 `UAH`） | `mode=single` 時的目標幣別（自動轉大寫） |
| `currencies` | 逗號分隔字串（可選） | `mode=multi` 時的自訂幣別清單（例如 `UAH,TRY,ARS`）；留空則使用預計算主力區（不含 RUB） |
| `q` | 字串（可選） | 全文搜尋（英文原名、繁中譯名、發行商、開發商、商品 ID / SKU、類型標籤） |
| `content_type` | `all` \| `game` \| `dlc`（預設 `all`） | 篩選內容類型：`all`（全部）、`game`（僅遊戲本體）、`dlc`（僅 DLC／擴充內容）；其餘值回 `400` |
| `nsfw_mode` | `all` \| `sfw` \| `nsfw`（預設 `all`） | 篩選分級：`all`（全部）、`sfw`（隱藏成人內容）、`nsfw`（僅顯示成人內容）；其餘值回 `400` |
| `price_trend` | `all` \| `any_drop` \| `new_low` \| `dropped` \| `at_low`（預設 `all`） | 篩選歷史價格動態：`any_drop`（破新史低或今日降價）、`new_low`（破新史低）、`dropped`（今日降價）、`at_low`（破新史低或平史低）；其餘值回 `400` |
| `min_ratio` / `max_ratio` | float ≥ 0（可選） | 目標價佔美區價格比例下限 / 上限（例如 `min_ratio=0.25&max_ratio=0.35`；若 `min_ratio > max_ratio` 會自動交換正規化） |
| `min_usd` / `max_usd` | float ≥ 0（可選） | 美區實價下限 / 上限（USD；若 `min_usd > max_usd` 會自動交換正規化） |
| `on_sale` | `1` / `true` | 僅顯示特價中商品（已排除過期假折扣） |
| `steam_only` | `1` / `true` | 僅顯示 Steam Key 商品 |
| `home_currency` | 3 碼幣別（預設 `TWD`） | 指定使用者本地幣別（如 `TWD`、`JPY`、`EUR`、`GBP`、`USD`），每筆結果回傳 `home_final`/`home_usd`/`home_available`/`home_banned`；非法幣別回 `400` |
| `home_country` | 2 碼國碼（預設依幣別推導） | 指定使用者本地國碼（如 `TW`、`JP`、`DE`、`GB`、`US`），搭配 `not_available_regions` 精準判定當地禁售；非法國碼回 `400` |
| `home_only` | `1` / `true` | 僅顯示所選本地地區有庫存且未被禁售的商品 |
| `tw_only` | `1` / `true` | 僅顯示台灣（TW）可售商品（100% 向後相容保留） |
| `exclude_locked_sku` | `1` / `true` | 排除明顯鎖區 SKU（如 `US_SKU`、`EU_SKU`、`LATAM_SKU` 等） |
| `exclude_three_currency` | `1` / `true` | 排除僅有 USD/EUR/GBP 三幣別的無區價商品 |
| `min_positive_pct` / `max_positive_pct` | int 0..100（可選） | Steam 好評率下限 / 上限（百分比整數；若下限 > 上限會自動交換正規化，非整數或超出 0..100 回 `400`） |
| `min_reviews` / `max_reviews` | int ≥ 0（可選） | Steam 評論數下限 / 上限（若下限 > 上限會自動交換正規化，非整數或負數回 `400`） |
| `high_rated` | `1` / `true` | 高評價推薦（要求 Steam 好評率 ≥ 85% 且評論數 ≥ 100；若同時指定更高門檻取較嚴格者） |
| `tags` | 逗號分隔正整數（可選） | 依 Steam `tag_id` 篩選遊戲類型（例如 `tags=3799,122`，多選採交集） |
| `ids` | 逗號分隔商品 ID（可選，上限 500） | 限定僅查詢指定商品 ID 清單（供「稍後觀看」主表聯動與即時報價刷新使用）；明確傳 `ids=` 空值安全回傳 0 筆，超過 500 個 ID 回 `400 Bad Request` |
| `watch_later_empty` | `1` / `true` | 標記空稍後觀看清單篩選，安全回傳 0 筆結果 |
| `sort` | 預設 `ratio` | 排序欄位：`ratio`、`target_usd`、`save_usd`、`usd_final`、`usd_discount_pct`、`home_final`、`twd_final`、`title`、`review_pct`、`review_count`、`value_score`、`price_drop_pct` |
| `order` | `asc` \| `desc`（預設 `asc`） | 遞增或遞減排序 |
| `page` | int ≥ 1（預設 `1`） | 頁碼 |
| `page_size` | int 1..500（預設 `50`） | 每頁筆數（上限 500，支援稍後觀看清單一次拉取最新報價） |

### `GET /api/games/<game_id>`
回傳單一遊戲完整資料、內容類型標記（`is_dlc`、`parent_game_id`）、成人分級（`is_nsfw`）、資料來源標記（`data_source`）、歷史價格摘要與完整走勢物件 `price_history`（含 `tracked_days`、`latest_day`、`lo_usd`、`lo_cur`、`lo_date`、`us_lo`、`prev_usd` 與 `points: [{date, best_usd, best_cur, usd_final}]`）、Steam 繁中簡介（`short_desc_zh`）、完整類型標籤、SteamDB Packages 與 Steam 商店連結、禁售國清單（`not_available_regions`）、有庫存國清單（`region_stock_available`）以及全部幣別價格矩陣（依有庫存優先、折合 USD 由低到高排列）。找不到時回傳 `404`。

### `GET /api/lucky`
依照與 `/api/games` 相同的篩選參數（含 `ids`、`watch_later_empty`、`content_type`、`nsfw_mode`、`price_trend`、`min_ratio`、`max_ratio`、`min_usd`、`max_usd`、`on_sale`、`steam_only`、`tw_only`、`exclude_locked_sku`、`exclude_three_currency`、`min_positive_pct`、`max_positive_pct`、`min_reviews`、`max_reviews`、`high_rated`、`tags`）從符合條件的遊戲池中隨機抽選一款幸運遊戲：
- 有命中時回傳 `200 OK` JSON：`{"pool_size": N, "picked": {...}, "reel": [...]}`（`reel` 最多包含 12 筆候選供前端輪盤滾動動畫使用）。
- 篩選池為空時同樣回傳 `200 OK` JSON：`{"pool_size": 0, "picked": null, "reel": []}`，便於前端顯示友善空池提示。

### `GET /api/export.csv`
套用與 `/api/games` 相同的篩選與排序條件匯出完整匹配結果（上限 20,000 筆），回傳含 UTF-8 BOM 的 `indiegala_prices.csv`，可直接以 Excel 開啟不亂碼。匯出欄位包含既有比價欄位及繁中譯名、開發商、內容類型（`DLC` / `本體`）、分級（`SFW` / `NSFW`）、歷史最低(USD)、史低幣別、史低日期、價格動態、今日降幅(%)、Steam 好評率、Steam 評論數、Steam 評價、類型標籤、資料來源（`data_source`）與 SteamDB Packages 連結。

---

## 測試與驗證

專案使用 Python 3.12 標準庫 `unittest`（位於 [`tests/test_pipeline.py`](tests/test_pipeline.py)）：

- **離線單元、前端規範與靜態打包測試（無需既有 `data/indiegala.db`）**：
  ```powershell
  python -m unittest tests.test_pipeline.TestCurrencyMap tests.test_pipeline.TestCatalogSyncUnit tests.test_pipeline.TestSyntheticXmlPipeline tests.test_pipeline.TestFrontendModernWebCompliance tests.test_pipeline.TestStaticSiteBuilderAndSearchPerf.test_build_static_site_synthetic_schema_and_files tests.test_pipeline.TestStaticSiteBuilderAndSearchPerf.test_build_static_site_seo_assets_and_metadata -v
  ```
- **完整測試套件（需先執行 `python fetch_data.py` 建立真實 `data/indiegala.db`）**：
  ```powershell
  python -m unittest discover -s tests -v
  ```

---

## 常見問題（FAQ）

<details>
<summary><strong>Q1. 線上版（GitHub Pages）和本機執行 <code>server.py</code> 有什麼差別？</strong></summary>

兩者共用完全相同的前端介面、篩選條件、幸運挑選與 CSV 匯出功能：
- **GitHub Pages 線上版**：無須安裝 Python，每日中午 12:00（UTC 04:00）自動更新全站 109 幣別資料並打包成 Gzip 資料包，在瀏覽器內直接解壓比價。
- **本機伺服器版**：可隨時手動執行 `python fetch_data.py` 取得當下最新價格，且支援切換多個 VPN 出口以 `--catalog-region` 疊加不同地區的商店全目錄價格，並提供完整本地 REST API 供二次串接。
</details>

<details>
<summary><strong>Q2. 如何確認 IndieGala 買到的 Steam Key 有沒有鎖區？</strong></summary>

請點開任一遊戲的詳情彈窗：
1. 查看「鎖區提示」徽章（如 `WORLDWIDE`、`RESTRICTED`、`US_SKU`、`EU_SKU`、`LATAM_SKU`、`JP_SKU`、`RU_SKU` 等）與禁售國代碼清單。
2. 點擊 **SteamDB Packages（看鎖區）** 按鈕直達 `https://steamdb.info/app/<appid>/subs/`，核對對應 CD Key 訂閱套件（`SubID`）的 `PurchaseRestrictedCountries`、`AllowCrossRegionTradingAndGifting` 與 `onlyallowrunincountries` 規則。
</details>

<details>
<summary><strong>Q3. 為什麼預設排除俄羅斯盧布（RUB）與部分小眾幣別？</strong></summary>

依 `currency_map.py` 規則，`RUB` 因跨境支付受限而預設關閉（`default_selected=False`）；另外於 109 種幣別中將 10 種匯率失真或已廢止幣別（`AFN`、`IQD`、`IRR`、`LBP`、`LYD`、`MMK`、`SDG`、`UZS`、`YER`、`ZMK`）標記為 `is_anomaly_fx=True`，避免產生不實的超低價干擾多區推薦。若需要檢視，仍可在「進階篩選 → 自訂 VPN 國家」面板點選「加入 RUB」或「全選 109 幣別」，或直接切換至單區檢視模式。
</details>

<details>
<summary><strong>Q4. 為什麼 SEGA / ATLUS（例如 Persona 系列）或部分商品會標註「商店補錄」？</strong></summary>

IndieGala 官方多幣別 RSS 並未涵蓋部分大型發行商（如 SEGA / ATLUS、Capcom、Bandai）與多數成人分類遊戲。本工具透過 `catalog_sync.py` 補抓全站商店目錄（`/games/ajax/all`）將這批商品併入資料庫並標記 `data_source="catalog"`，因此同樣可享繁中譯名、Steam 評價、類型標籤與 SteamDB 連結。
</details>

<details>
<summary><strong>Q5. 可以 Fork 這個倉庫部署自己的每日自動更新版本嗎？</strong></summary>

可以。Fork 本倉庫後，於 GitHub 倉庫的 **Settings → Pages** 將 **Source** 設為 **GitHub Actions**，並在 **Actions** 分頁啟用 `Deploy GitHub Pages` 工作流程即可每日自動建置部署。若部署至自訂網域或不同帳號路徑，可在工作流程呼叫 `build_static_site.py` 時加上 `--site-url https://<your-domain>/` 以同步生成對應的 `canonical`、`robots.txt` 與 `sitemap.xml`。
</details>

---

## 跨區購買、結帳與 GalaCredit 注意事項

1. **庫存、禁售區與 SteamDB Packages 核對**：本工具已交叉比對 RSS 的 `regionStockAvailable` 與 `notAvailableRegions`，自動過濾無庫存與禁售國的無效低價；但仍強烈建議於詳情視窗檢視 `鎖區提示`（如 `US_SKU`、`EU_SKU`、`LATAM_SKU`、`EMEA_SKU`、`JP_SKU`）、禁售國代碼，並點擊 **SteamDB Packages** 按鈕查看對應 CD Key 訂閱套件（`subs`）的啟用與遊玩區域限制。
2. **RUB 與異常匯率幣別**：依預設規則，俄羅斯盧布（`RUB`）與高風險／匯率失真／廢止幣別（如 `IRR`、`LBP`、`SDG`、`ZMK` 等）不會納入多區預設推薦，避免因無法支付或匯率失真造成誤判；如有需要仍可在前端勾選面板或單區模式中手動啟用。
3. **純 3 幣別商品**：IndieGala 部分商品僅設 USD/EUR/GBP，可勾選「排除純 3 幣別商品」快速聚焦真正具備多幣別區域價差的遊戲。
4. **結帳風控與付款方式**：IndieGala 依結帳時 IP 判定幣別與區域庫存；跨區購買常受發卡銀行國別、PayPal 區域驗證、3D 驗證或網站防代理風控限制，實際能否結帳以官網當下規則為準。
5. **GalaCredit 使用須知**：GalaCredit 餘額折抵通常以帳號基準幣別或特定規則結算，部分限時特賣、特惠低價或非美元幣別結帳時可能無法套用 GalaCredit 或需達最低門檻；下單前務必在最終結帳頁核對實付幣別、折扣、海外刷卡手續費與金鑰啟用區域。
6. **匯率與時效性**：本工具換算金額採用 `open.er-api.com` 參考中間匯率，與發卡組織／銀行實際請款匯率略有差異；特價、Steam 評價與庫存均具時效性，請以 IndieGala 與 Steam 官網實際商品頁為準。

---

## 授權條款

本專案採用 [MIT License](LICENSE) 釋出。
