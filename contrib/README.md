# 社群區域價格貢獻與額外 DB 指南 / Community Regional Price Contributions

> **零隱私風險・自動脫敏・SHA-256 防竄改・一鍵併入本機或 GitHub Pages**  
> **Privacy-first · Auto-sanitized · SHA-256 verified · One-click local & GitHub Pages merge**

---

## 繁體中文

### 為什麼需要社群貢獻？

IndieGala 官方多幣別 RSS 僅收錄約 **9,387** 款遊戲，未收錄約 **4,091** 款批發目錄商品（包含 SEGA / ATLUS《女神異聞錄 Persona》全系列、Capcom、Bandai 與多數成人分類作品）。這些商品只能透過 `/games/ajax/all` 依當下出口 IP / VPN 所在國家逐區掃描取得單區實價。

透過根目錄的 [`contrib_db.py`](../contrib_db.py)，任何地區的玩家都可以將掃描結果導出為**全自動脫敏、附完整性校驗**的輕量貢獻包或獨立 SQLite 額外資料庫，安全拼入本機主庫，或提交 Pull Request 讓 GitHub Pages 每日自動收錄。

### 支援的兩種交換格式

| 格式 | 副檔名 | 適用場景 |
| :--- | :--- | :--- |
| **輕量貢獻包（推薦 PR）** | `.igpack.json.gz` / `.igpack.json` | Gzip 壓縮體積極小，適合提交至 `contrib/` 發起 GitHub PR |
| **獨立脫敏 SQLite 額外 DB** | `.db` / `.sqlite` | 僅含 `contrib_manifest`、`games`、`prices` 並經 `VACUUM` 精簡，適合本機備份、線下交換與直接 `merge`（注意倉庫 `.gitignore` 預設忽略 `*.db`） |

### 1. 導出脫敏貢獻包或額外 DB（`export`）

**方式 A：掛 VPN 一步掃描目前地區並導出輕量貢獻包（推薦）**

```powershell
# 僅匯出官方 RSS 以外的批發目錄商品（體積最小，推薦用於 PR）
python contrib_db.py export --scan-current-region --catalog-only --workers 6 --out contrib/UA_UAH.igpack.json.gz

# 若需同時保存成獨立脫敏 SQLite 額外 DB（本機交換／備份用）
python contrib_db.py export --scan-current-region --catalog-only --format sqlite --out UA_UAH_extra.db
```

**方式 B：從既有 `data/catalog_regions/<CC>_<CUR>.json` 快照轉換**

```powershell
python contrib_db.py export --from-region-json data/catalog_regions/TW_TWD.json --catalog-only --out contrib/TW_TWD.igpack.json.gz
python contrib_db.py export --from-region-json data/catalog_regions/TW_TWD.json --catalog-only --format sqlite --out TW_TWD_extra.db
```

**方式 C：從本機主庫 `data/indiegala.db` 導出指定幣別**

```powershell
python contrib_db.py export --from-db data/indiegala.db --currencies UAH,TWD --catalog-only --out contrib/UAH_TWD.igpack.json.gz
python contrib_db.py export --from-db data/indiegala.db --currencies UAH,TWD --catalog-only --format sqlite --out extra_UAH_TWD.db
```

可選 `--note "UA catalog snapshot"` 附加簡短說明（嚴禁包含個人信箱、路徑或私網 IP）。導出完成前會自動執行 `validate` 自檢，不合規即中止不落盤。

### 2. 校驗與預覽（`validate` / `inspect`）

```powershell
# 驗證單檔或整個 contrib/ 目錄
python contrib_db.py validate contrib --allow-empty
python contrib_db.py validate contrib/UA_UAH.igpack.json.gz extra_TW_TWD.db

# 唯讀檢視摘要，並對照本機主庫預覽將新增幾款遊戲、補齊幾筆價格
python contrib_db.py inspect contrib/UA_UAH.igpack.json.gz --db data/indiegala.db
```

### 3. 安全拼入本機主庫（`merge`）

支援混合傳入 `.igpack.json.gz`、`.igpack.json`、`.db`、`.sqlite` 與目錄：

```powershell
# 先試算不落盤（嚴格唯讀）
python contrib_db.py merge contrib extra_UA_UAH.db --db data/indiegala.db --dry-run

# 正式交易原子拼入（預設 --conflict smart，重跑完全冪等）
python contrib_db.py merge contrib extra_UA_UAH.db --db data/indiegala.db
```

衝突策略 `--conflict`：
- `smart`（預設，最安全）：保護主庫既有官方 RSS 價格不被覆蓋（僅補齊缺失幣別或新遊戲）；對非 RSS 批發商品依 `exported_at` 較新者優先，同時間重跑完全冪等。
- `keep-existing`：僅補缺漏，永不覆蓋主庫任何現有價格。
- `prefer-contrib`：優先採用貢獻檔價格覆蓋主庫同 `(game_id, currency)` 價格。

建庫時 `python fetch_data.py` 會自動偵測 `contrib/` 內的合法檔案並以 `smart` 策略併入主庫（可使用 `--contrib-dir <dir>` 指定其他目錄或 `--no-contrib` 關閉）。

### 4. 提交 PR 讓 GitHub Pages 自動收錄

1. 將產出的 `<CC>_<CUR>.igpack.json.gz` 放入本目錄 `contrib/`（請勿提交 `.db` 或其他暫存檔）。
2. 本機執行 `python contrib_db.py validate contrib` 確認全數 `[PASS]`。
3. 發起 Pull Request：GitHub Actions 會在建庫前執行 `python contrib_db.py validate contrib --allow-empty` 安全守門，合併後每日排程即自動併入並發布至線上版。

### 安全與脫敏保證

- **零隱私外洩**：僅包含公開商店商品與價格事實；強制將 `link` 轉為相對路徑 `/store/...`，絕不寫入本機路徑、主機名、IP、帳號信箱或私密 metadata，並由正則規則二次掃描阻擋。
- **防竄改與防投毒**：針對標準化 `games` 內容校驗 `sha256`；限制 109 種官方幣別白名單、合理有限非負價格與折扣範圍、IndieGala 官方 URL 白名單；讀取外部 SQLite 強制 `mode=ro`、`PRAGMA query_only=ON`、`PRAGMA trusted_schema=OFF` 並禁止 `trigger` / `view` / 非預期資料表。
- **交易原子重算**：拼入過程受單一 SQLite 交易保護，自動重算 `final_usd`、`ratio_to_usd`、`save_usd`、`best_major_*`（嚴格排除 `RUB`、異常匯率與無庫存）、`currency_count`、`is_nsfw`、`games_fts` 與 `meta` 統計。

---

## English

### Why Community Contribution Packs?

IndieGala's official multi-currency RSS covers ~9,387 listings and omits ~4,091 wholesale catalog titles (such as SEGA / ATLUS *Persona* titles, Capcom, Bandai, and adult catalog games). Those listings can only be priced per region by scanning `/games/ajax/all` from a matching exit IP / VPN.

[`contrib_db.py`](../contrib_db.py) lets contributors in any region export clean, auto-sanitized, integrity-checked packs or standalone extra SQLite databases to merge locally or submit via Pull Request for automatic GitHub Pages inclusion.

### Supported Exchange Formats

- **Lightweight Pack (`.igpack.json.gz` / `.igpack.json`, recommended for GitHub PRs)**: Gzip-compressed canonical JSON with schema version `1` and SHA-256 verification.
- **Standalone Sanitized SQLite Extra DB (`.db` / `.sqlite`)**: Minimal `VACUUM`-compacted SQLite database containing only `contrib_manifest`, `games`, and `prices` (note that `*.db` is gitignored by default, making `.db` ideal for local backup and offline sharing).

### Quick Commands

```bash
# 1. Scan your current VPN region and export a sanitized catalog-only pack (PR-ready)
python contrib_db.py export --scan-current-region --catalog-only --workers 6 --out contrib/UA_UAH.igpack.json.gz

# Or convert an existing local snapshot / DB into a pack or standalone SQLite extra DB
python contrib_db.py export --from-region-json data/catalog_regions/TW_TWD.json --catalog-only --out contrib/TW_TWD.igpack.json.gz
python contrib_db.py export --from-db data/indiegala.db --currencies UAH,TWD --catalog-only --format sqlite --out extra_UAH_TWD.db

# 2. Validate integrity, URL/currency allowlists, price sanity & zero PII leaks
python contrib_db.py validate contrib --allow-empty

# 3. Inspect summary & preview diff against your local DB (strictly read-only)
python contrib_db.py inspect contrib/UA_UAH.igpack.json.gz --db data/indiegala.db

# 4. Dry-run and atomically merge packs / extra DBs into your local DB (idempotent)
python contrib_db.py merge contrib extra_UAH_TWD.db --db data/indiegala.db --dry-run
python contrib_db.py merge contrib extra_UAH_TWD.db --db data/indiegala.db --conflict smart
```

### Submitting a PR

1. Place your validated `<CC>_<CUR>.igpack.json.gz` in `contrib/`.
2. Run `python contrib_db.py validate contrib` locally and verify all checks pass.
3. Open a PR — `.github/workflows/deploy-pages.yml` automatically gates all files in `contrib/` with `python contrib_db.py validate contrib --allow-empty`, and `fetch_data.py` merges validated packs via the `smart` conflict policy (preserving official RSS prices and preferring newer `exported_at` snapshots for non-RSS listings).
