/**
 * IndieGala 跨區比價儀表板 v2.1 — 前端主模組（純原生 ES Module，零外部依賴）
 * 嚴格遵守：
 * - 無 innerHTML 拼接動態資料，全部以 createElement / createElementNS + textContent 建構 DOM
 * - 全站純 SVG 美術系統（Sprite <symbol>/<use>），零 emoji、零外部 CDN
 * - 全局 Apple 26 Liquid Glass 氣泡 Tooltip（popover="manual" top-layer + fixed 降級，零原生 title 黑框）
 * - 4 組原生雙頭 <input type="range">（比例 / USD / 好評率 / 15 檔非線性評論數，防交叉、鍵盤與 aria-valuetext）
 * - 內容類型（全部 / 僅本體 / 僅 DLC）+ 預設收折進階抽屜 + Active Filter Chips
 * - 經典指尖熱點 (2,2) 零延遲純 SVG 箭頭/小手游標 + 節點池星塵拖尾 + 點擊粒子 + <dialog open> 保護
 * - 支援 Invoker Commands API (command="--sort") 與 <dialog closedby="any"> 及雙重 fallback
 */

const SVG_NS = 'http://www.w3.org/2000/svg';

const STORAGE_KEYS = Object.freeze({
  theme: 'ig_price_theme',
  displayCurrency: 'ig_price_display_currency',
  mode: 'ig_price_mode',
  singleCurrency: 'ig_price_single_currency',
  selectedCurrencies: 'ig_price_selected_currencies',
  pageSize: 'ig_price_page_size',
  fxEnabled: 'ig_price_fx_enabled',
  advancedOpen: 'ig_price_advanced_open',
});

const RATIO_SLIDER_MAX = 150; // 150 代表上限不限
const USD_SLIDER_MAX = 100; // 100 代表上限不限
const POSITIVE_SLIDER_MAX = 100;
const REVIEW_STOPS = Object.freeze([
  0, 10, 25, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, null,
]);
const REVIEW_SLIDER_MAX = REVIEW_STOPS.length - 1; // 14 (null = 不限)
const CATEGORY_COLLAPSE_LIMIT = 12;

const SORT_LABELS = Object.freeze({
  title: '遊戲資訊',
  review_pct: 'Steam 評價',
  review_count: 'Steam 評論數',
  value_score: '神價綜合推薦',
  usd_final: '美區實價',
  usd_discount_pct: '美區折扣',
  target_usd: '折合基準價',
  ratio: '佔美區 %',
  save_usd: '省下金額',
  twd_final: '台區實價',
});

const DEFAULT_DESC_SORTS = new Set([
  'save_usd',
  'usd_discount_pct',
  'review_pct',
  'review_count',
  'value_score',
]);

const VALID_CATEGORY_ICONS = new Set([
  'action',
  'adventure',
  'rpg',
  'strategy',
  'simulation',
  'casual',
  'indie',
  'visual_novel',
  'adult',
  'puzzle',
  'horror',
  'shooter',
  'roguelike',
  'multiplayer',
  'coop',
  'story',
  'open_world',
  'anime',
  'racing',
  'sports',
  'platformer',
  'turn_based',
  'survival',
  'tag',
]);

const supportsInvokerCommands =
  typeof HTMLButtonElement !== 'undefined' &&
  'commandForElement' in HTMLButtonElement.prototype;

const supportsClosedBy =
  typeof HTMLDialogElement !== 'undefined' &&
  'closedBy' in HTMLDialogElement.prototype;

const supportsPopover =
  typeof HTMLElement !== 'undefined' &&
  'popover' in HTMLElement.prototype;

const reducedMotionQuery =
  typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(prefers-reduced-motion: reduce)')
    : null;

const coarsePointerQuery =
  typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(pointer: coarse)')
    : null;

const intFormatter = new Intl.NumberFormat('zh-TW');
const usdFormatter = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const twdIntFormatter = new Intl.NumberFormat('zh-TW', {
  maximumFractionDigits: 0,
});
const twdFlexFormatter = new Intl.NumberFormat('zh-TW', {
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

const numberFormattersCache = new Map();

function getDecimalFormatter(decimals) {
  const safeDecimals =
    Number.isInteger(decimals) && decimals >= 0 && decimals <= 6 ? decimals : 2;
  if (!numberFormattersCache.has(safeDecimals)) {
    numberFormattersCache.set(
      safeDecimals,
      new Intl.NumberFormat('en-US', {
        minimumFractionDigits: safeDecimals,
        maximumFractionDigits: safeDecimals,
      })
    );
  }
  return numberFormattersCache.get(safeDecimals);
}

/* ==========================================================================
   安全 DOM / SVG 建構與格式化工具（零 innerHTML / 零原生 title 黑框）
   ========================================================================== */

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  if (props) {
    for (const [key, value] of Object.entries(props)) {
      if (value === undefined || value === null || value === false) continue;
      if (key === 'className') {
        node.className = value;
      } else if (key === 'text') {
        node.textContent = String(value);
      } else if (key === 'dataset' && typeof value === 'object') {
        for (const [dKey, dVal] of Object.entries(value)) {
          if (dVal !== undefined && dVal !== null) {
            node.dataset[dKey] = String(dVal);
          }
        }
      } else if (key.startsWith('on') && typeof value === 'function') {
        node.addEventListener(key.slice(2).toLowerCase(), value);
      } else if (value === true) {
        node.setAttribute(key, '');
      } else {
        node.setAttribute(key, String(value));
      }
    }
  }
  for (const child of children) {
    if (child === undefined || child === null || child === false) continue;
    if (Array.isArray(child)) {
      for (const nested of child) {
        if (nested !== undefined && nested !== null && nested !== false) {
          node.append(nested instanceof Node ? nested : document.createTextNode(String(nested)));
        }
      }
    } else {
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
  }
  return node;
}

function svgEl(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  if (attrs) {
    for (const [key, value] of Object.entries(attrs)) {
      if (value === undefined || value === null || value === false) continue;
      node.setAttribute(key, String(value));
    }
  }
  for (const child of children) {
    if (child instanceof Node) {
      node.append(child);
    }
  }
  return node;
}

function svgIcon(symbolId, { width = 15, height = 15, className = 'svg-icon' } = {}) {
  const useNode = svgEl('use', { href: `#${symbolId}` });
  return svgEl(
    'svg',
    {
      width,
      height,
      class: className,
      'aria-hidden': 'true',
      focusable: 'false',
    },
    useNode
  );
}

function getCategorySymbolId(iconKey) {
  const clean = String(iconKey || '').trim().toLowerCase();
  return VALID_CATEGORY_ICONS.has(clean) ? `ig-cat-${clean}` : 'ig-cat-tag';
}

function safeHttpUrl(raw) {
  if (!raw || typeof raw !== 'string') return null;
  try {
    const parsed = new URL(raw, window.location.origin);
    if (parsed.protocol === 'https:' || parsed.protocol === 'http:') {
      return parsed.href;
    }
  } catch {
    return null;
  }
  return null;
}

function resolveSteamDbUrl(item) {
  const direct = safeHttpUrl(item?.steamdb_packages_url);
  if (direct) return direct;
  const appid = toFiniteNumber(item?.steam_appid);
  if (appid && appid > 0) {
    return `https://steamdb.info/app/${Math.trunc(appid)}/subs/`;
  }
  const title = String(item?.title || item?.id || '').trim();
  return `https://steamdb.info/search/?a=sub&q=${encodeURIComponent(title)}`;
}

function toFiniteNumber(val) {
  if (val === null || val === undefined || val === '') return null;
  const num = Number(val);
  return Number.isFinite(num) ? num : null;
}

function formatInt(val) {
  const num = toFiniteNumber(val);
  return num === null ? '—' : intFormatter.format(Math.round(num));
}

function formatCompactCount(val) {
  const num = toFiniteNumber(val);
  if (num === null || num < 0) return '0';
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(1).replace(/\.0$/, '')}M`;
  if (num >= 10_000) return `${Math.round(num / 1000)}k`;
  if (num >= 1_000) return `${(num / 1000).toFixed(1).replace(/\.0$/, '')}k`;
  return String(Math.round(num));
}

function formatReviewStop(idx) {
  const safeIdx = Math.max(0, Math.min(REVIEW_SLIDER_MAX, Math.round(idx)));
  const val = REVIEW_STOPS[safeIdx];
  if (val === null) return '不限';
  if (val >= 1000) return `${val / 1000}k`;
  return String(val);
}

function formatUsd(val) {
  const num = toFiniteNumber(val);
  if (num === null) return '—';
  const sign = num < 0 ? '-' : '';
  return `${sign}$${usdFormatter.format(Math.abs(num))}`;
}

function formatTwdConverted(usdVal, twdRate) {
  const num = toFiniteNumber(usdVal);
  const rate = toFiniteNumber(twdRate);
  if (num === null || rate === null || rate <= 0) return null;
  const converted = num * rate;
  const sign = converted < 0 ? '-' : '';
  return `${sign}NT$${twdIntFormatter.format(Math.round(Math.abs(converted)))}`;
}

function formatTwdExact(twdVal) {
  const num = toFiniteNumber(twdVal);
  if (num === null) return '—';
  return `NT$${twdFlexFormatter.format(num)}`;
}

function formatLocalAmount(val, symbol, decimals, currencyCode) {
  const num = toFiniteNumber(val);
  if (num === null) return '—';
  const formatted = getDecimalFormatter(decimals).format(num);
  if (symbol && String(symbol).trim() !== '') {
    const cleanSym = String(symbol).trim();
    const needsSpace = /^[A-Za-z.]+$/.test(cleanSym);
    return needsSpace ? `${cleanSym} ${formatted}` : `${cleanSym}${formatted}`;
  }
  return currencyCode ? `${currencyCode} ${formatted}` : formatted;
}

function getRatioBadgeClass(ratio) {
  const num = toFiniteNumber(ratio);
  if (num === null) return 'badge-ratio badge-ratio-neutral';
  if (num < 0.35) return 'badge-ratio badge-ratio-emerald';
  if (num < 0.6) return 'badge-ratio badge-ratio-cyan';
  if (num < 0.85) return 'badge-ratio badge-ratio-amber';
  if (num <= 1.0) return 'badge-ratio badge-ratio-neutral';
  return 'badge-ratio badge-ratio-red';
}

function getReviewBadgeClass(positivePct) {
  const num = toFiniteNumber(positivePct);
  if (num === null) return 'badge-review badge-review-red';
  if (num >= 90) return 'badge-review badge-review-emerald';
  if (num >= 80) return 'badge-review badge-review-cyan';
  if (num >= 70) return 'badge-review badge-review-amber';
  return 'badge-review badge-review-red';
}

function formatRatioPercent(ratio) {
  const num = toFiniteNumber(ratio);
  if (num === null) return '—';
  return `${(num * 100).toFixed(1)}%`;
}

function hasDistinctZhTitle(item) {
  const zh = String(item?.title_zh || '').trim();
  const orig = String(item?.title || '').trim();
  if (!zh) return false;
  return zh.toLowerCase() !== orig.toLowerCase();
}

function formatDisplayTitle(item) {
  if (hasDistinctZhTitle(item)) return String(item.title_zh).trim();
  return String(item?.title || `(ID: ${item?.id || '?'})`).trim();
}

function formatTimestamp(raw) {
  if (!raw) return '—';
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) {
    return String(raw);
  }
  return parsed.toLocaleString('zh-TW', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

function formatCountdown(raw) {
  if (!raw) return null;
  const target = new Date(raw);
  if (Number.isNaN(target.getTime())) return null;
  const diffMs = target.getTime() - Date.now();
  if (diffMs <= 0) return '已到期';
  const totalMinutes = Math.floor(diffMs / 60000);
  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor((totalMinutes % 1440) / 60);
  const minutes = totalMinutes % 60;
  if (days > 0) return `剩 ${days} 天 ${hours} 小時`;
  if (hours > 0) return `剩 ${hours} 小時 ${minutes} 分`;
  return `剩 ${Math.max(1, minutes)} 分鐘`;
}

function parsePlatforms(raw) {
  if (!raw) return [];
  if (Array.isArray(raw)) return raw.filter(Boolean).map(String);
  if (typeof raw === 'string') {
    const trimmed = raw.trim();
    if (!trimmed) return [];
    if (trimmed.startsWith('[')) {
      try {
        const parsed = JSON.parse(trimmed);
        if (Array.isArray(parsed)) return parsed.filter(Boolean).map(String);
      } catch {
        // 退回分隔符號切分
      }
    }
    return trimmed
      .split(/[,/|]+/)
      .map((s) => s.trim())
      .filter(Boolean);
  }
  return [];
}

function formatDrmLabel(drm) {
  if (!drm) return null;
  const clean = String(drm).trim();
  if (!clean) return null;
  const lower = clean.toLowerCase();
  if (lower.includes('steam')) return 'Steam';
  if (lower.includes('drm-free') || lower.includes('drm free') || lower === 'free') return 'DRM-Free';
  if (lower.includes('epic')) return 'Epic';
  if (lower.includes('gog')) return 'GOG';
  if (lower.includes('uplay') || lower.includes('ubisoft')) return 'Ubisoft';
  if (lower.includes('ea') || lower.includes('origin')) return 'EA App';
  return clean;
}

const SKU_LOCK_LABELS = Object.freeze({
  US_SKU: 'US 鎖區 SKU',
  EU_SKU: 'EU 鎖區 SKU',
  LATAM_SKU: 'LATAM 鎖區 SKU',
  EMEA_SKU: 'EMEA 鎖區 SKU',
  JP_SKU: 'JP 鎖區 SKU',
  RU_SKU: 'RU/CIS 鎖區 SKU',
  CN_SKU: 'CN 鎖區 SKU',
  ROW_SKU: 'ROW 鎖區 SKU',
});

function parseRegionLockHint(rawHint) {
  const code = String(rawHint || '').trim().toUpperCase();
  if (!code || code === 'WORLDWIDE' || code === 'NONE') {
    return { level: 'none', badgeText: '', detailText: '' };
  }
  if (code === 'RESTRICTED') {
    return {
      level: 'restricted',
      badgeText: '部分限區',
      detailText: '此商品有部分國家／地區禁售（RESTRICTED），請展開下方禁售清單或前往 SteamDB Packages 確認可啟用地區。',
    };
  }
  const readable =
    SKU_LOCK_LABELS[code] ||
    (code.endsWith('_SKU') ? `${code.replace(/_SKU$/, '')} 鎖區 SKU` : `鎖區提示（${code}）`);
  return {
    level: 'sku',
    badgeText: readable,
    detailText: `疑似特定區域鎖定版本（${readable}，代碼：${code}），購買與啟用前請務必前往 SteamDB Packages 確認 CD Key 鎖區規則。`,
  };
}

function isDlcItem(item) {
  if (!item) return false;
  if (typeof item.is_dlc === 'boolean') return item.is_dlc;
  if (typeof item.is_dlc === 'number') return item.is_dlc === 1;
  const str = String(item.is_dlc || '').trim().toLowerCase();
  return Boolean(str && str !== '0' && str !== 'false' && str !== 'none');
}

function buildDlcBadgeNode(item) {
  const parentId = String(item?.parent_game_id || '').trim();
  const tip = parentId
    ? `DLC 擴充內容（對應母遊戲 ID：#${parentId}）`
    : 'DLC 擴充內容／季票／原聲帶（需搭配遊戲本體）';
  return el('span', {
    className: 'badge badge-dlc',
    'data-tooltip': tip,
    text: 'DLC',
  });
}

function debounce(fn, delayMs) {
  let timer = null;
  return (...args) => {
    if (timer !== null) clearTimeout(timer);
    timer = setTimeout(() => {
      timer = null;
      fn(...args);
    }, delayMs);
  };
}

function readStorage(key, fallback = null) {
  try {
    const val = window.localStorage.getItem(key);
    return val === null ? fallback : val;
  } catch {
    return fallback;
  }
}

function writeStorage(key, value) {
  try {
    if (value === null || value === undefined) {
      window.localStorage.removeItem(key);
    } else {
      window.localStorage.setItem(key, String(value));
    }
  } catch {
    // 忽略隱私模式或儲存配額限制
  }
}

function resolveInitialFxEnabled() {
  const saved = readStorage(STORAGE_KEYS.fxEnabled, null);
  if (saved === '1') return true;
  if (saved === '0') return false;
  const prefersReduced = Boolean(reducedMotionQuery?.matches);
  const isCoarse = Boolean(coarsePointerQuery?.matches);
  return !prefersReduced && !isCoarse;
}

/* ==========================================================================
   應用程式狀態與 DOM 參照
   ========================================================================== */

const state = {
  theme: readStorage(STORAGE_KEYS.theme, 'auto'),
  displayCurrency: readStorage(STORAGE_KEYS.displayCurrency, 'USD') === 'TWD' ? 'TWD' : 'USD',
  mode: readStorage(STORAGE_KEYS.mode, 'multi') === 'single' ? 'single' : 'multi',
  singleCurrency: (readStorage(STORAGE_KEYS.singleCurrency, 'UAH') || 'UAH').toUpperCase(),
  fxEnabled: resolveInitialFxEnabled(),
  advancedOpen: readStorage(STORAGE_KEYS.advancedOpen, '0') === '1',
  advTab: 'categories',

  meta: null,
  currencies: [],
  currencyMap: new Map(),
  defaultSelectedSet: new Set(),
  selectedCurrencies: new Set(),
  vpnFilterText: '',

  categories: [],
  categoryMap: new Map(),
  categoriesExpanded: false,

  filters: {
    q: '',
    contentType: 'all', // 'all' | 'game' | 'dlc'
    minRatioPct: 0,
    maxRatioPct: RATIO_SLIDER_MAX,
    minUsd: 0,
    maxUsd: USD_SLIDER_MAX,
    minPositivePct: 0,
    maxPositivePct: POSITIVE_SLIDER_MAX,
    minReviewsIdx: 0,
    maxReviewsIdx: REVIEW_SLIDER_MAX,
    highRated: false,
    tags: new Set(),
    onSale: false,
    steamOnly: false,
    twOnly: false,
    excludeLockedSku: false,
    excludeThreeCurrency: false,
  },

  sort: 'ratio',
  order: 'asc',
  page: 1,
  pageSize: (() => {
    const saved = Number(readStorage(STORAGE_KEYS.pageSize, '50'));
    return [50, 100, 200].includes(saved) ? saved : 50;
  })(),

  lastResponse: null,
  gamesAbortController: null,
  detailAbortController: null,
  luckyAbortController: null,
  luckyAnimTimer: null,
  currentLuckyItem: null,

  currentDetail: null,
  matrixFilter: 'major-stock',
  matrixSearch: '',
};

const dom = {
  // 全局氣泡 Tooltip
  glassTooltip: document.getElementById('glass-tooltip'),
  glassTooltipBody: document.getElementById('glass-tooltip-body'),

  // 頂部列
  metaTimestamps: document.getElementById('meta-timestamps'),
  fxRateValue: document.getElementById('fx-rate-value'),
  footerBuildInfo: document.getElementById('footer-build-info'),
  topbarLuckyBtn: document.getElementById('topbar-lucky-btn'),
  fxToggleBtn: document.getElementById('fx-toggle-btn'),

  // 統計卡
  statTotalGames: document.getElementById('stat-total-games'),
  statTotalPrices: document.getElementById('stat-total-prices'),
  statMultiGames: document.getElementById('stat-multi-games'),
  statMultiRatio: document.getElementById('stat-multi-ratio'),
  statOnSale: document.getElementById('stat-on-sale'),
  statHighRatedCard: document.getElementById('stat-high-rated-card'),
  statHighRated: document.getElementById('stat-high-rated'),
  statSteamEnriched: document.getElementById('stat-steam-enriched'),
  statMatched: document.getElementById('stat-matched'),
  statModeHint: document.getElementById('stat-mode-hint'),

  displayCurrencyButtons: Array.from(document.querySelectorAll('[data-display-currency]')),
  themeButtons: Array.from(document.querySelectorAll('[data-theme-choice]')),

  // 主工具列（第一層）
  filterQ: document.getElementById('filter-q'),
  clearQBtn: document.getElementById('clear-q-btn'),
  tabMulti: document.getElementById('tab-multi'),
  tabSingle: document.getElementById('tab-single'),
  singleCurrencyWrap: document.getElementById('single-currency-wrap'),
  singleCurrencySelect: document.getElementById('single-currency-select'),
  contentTypeButtons: Array.from(document.querySelectorAll('[data-content-type]')),

  filterHighRatedBtn: document.getElementById('filter-high-rated-btn'),
  filterOnSale: document.getElementById('filter-on-sale'),
  filterSteamOnly: document.getElementById('filter-steam-only'),
  filterTwOnly: document.getElementById('filter-tw-only'),
  sortValueScoreBtn: document.getElementById('sort-value-score-btn'),

  toggleAdvancedBtn: document.getElementById('toggle-advanced-btn'),
  advancedCountBadge: document.getElementById('advanced-count-badge'),
  filterLuckyBtn: document.getElementById('filter-lucky-btn'),
  exportCsvBtn: document.getElementById('export-csv-btn'),

  activeFiltersBar: document.getElementById('active-filters-bar'),
  activeFiltersList: document.getElementById('active-filters-list'),
  resetFiltersBtn: document.getElementById('reset-filters-btn'),

  // 第二層進階抽屜（4 組雙頭拉桿 + 進階開關 + 分頁）
  advancedDrawer: document.getElementById('advanced-drawer'),

  ratioDualRange: document.getElementById('ratio-dual-range'),
  ratioMinRange: document.getElementById('ratio-min-range'),
  ratioMaxRange: document.getElementById('ratio-max-range'),
  ratioRangeReadout: document.getElementById('ratio-range-readout'),
  ratioPresetChips: Array.from(document.querySelectorAll('[data-ratio-preset]')),

  usdDualRange: document.getElementById('usd-dual-range'),
  usdMinRange: document.getElementById('usd-min-range'),
  usdMaxRange: document.getElementById('usd-max-range'),
  usdRangeReadout: document.getElementById('usd-range-readout'),
  usdPresetChips: Array.from(document.querySelectorAll('[data-usd-preset]')),

  positiveDualRange: document.getElementById('positive-dual-range'),
  positiveMinRange: document.getElementById('positive-min-range'),
  positiveMaxRange: document.getElementById('positive-max-range'),
  positiveRangeReadout: document.getElementById('positive-range-readout'),
  positivePresetChips: Array.from(document.querySelectorAll('[data-positive-preset]')),

  reviewsDualRange: document.getElementById('reviews-dual-range'),
  reviewsMinRange: document.getElementById('reviews-min-range'),
  reviewsMaxRange: document.getElementById('reviews-max-range'),
  reviewsRangeReadout: document.getElementById('reviews-range-readout'),
  reviewsPresetChips: Array.from(document.querySelectorAll('[data-reviews-preset]')),

  filterExcludeLocked: document.getElementById('filter-exclude-locked'),
  filterExcludeThree: document.getElementById('filter-exclude-three'),

  advTabCategories: document.getElementById('adv-tab-categories'),
  advTabVpn: document.getElementById('adv-tab-vpn'),
  advTabVpnLabel: document.getElementById('adv-tab-vpn-label'),
  advPanelCategories: document.getElementById('adv-panel-categories'),
  advPanelVpn: document.getElementById('adv-panel-vpn'),

  categoryBarSection: document.getElementById('category-bar-section'),
  categorySelectedBadge: document.getElementById('category-selected-badge'),
  clearCategoriesBtn: document.getElementById('clear-categories-btn'),
  toggleMoreCategoriesBtn: document.getElementById('toggle-more-categories-btn'),
  toggleMoreCategoriesLabel: document.getElementById('toggle-more-categories-label'),
  categoryPills: document.getElementById('category-pills'),

  panelMulti: document.getElementById('panel-multi'),
  panelSingle: document.getElementById('panel-single'),
  currencySelectionSummary: document.getElementById('currency-selection-summary'),
  vpnEmptyWarning: document.getElementById('vpn-empty-warning'),
  vpnCurrencyFilter: document.getElementById('vpn-currency-filter'),
  vpnMajorCount: document.getElementById('vpn-major-count'),
  vpnOtherCount: document.getElementById('vpn-other-count'),
  vpnMajorGrid: document.getElementById('vpn-major-grid'),
  vpnOtherGrid: document.getElementById('vpn-other-grid'),

  presetDefaultMajor: document.getElementById('preset-default-major'),
  presetAddRub: document.getElementById('preset-add-rub'),
  presetAllValid: document.getElementById('preset-all-valid'),
  presetClear: document.getElementById('preset-clear'),
  singleQuickChips: Array.from(document.querySelectorAll('[data-single-currency]')),

  // 表格與分頁
  resultRangeText: document.getElementById('result-range-text'),
  resultRangeTextBottom: document.getElementById('result-range-text-bottom'),
  tableLoadingPill: document.getElementById('table-loading-pill'),
  valueSortPill: document.getElementById('value-sort-pill'),
  quickSortSelect: document.getElementById('quick-sort-select'),
  pageSizeSelect: document.getElementById('page-size-select'),
  pagerTop: document.getElementById('pager-top'),
  pagerBottom: document.getElementById('pager-bottom'),

  errorBanner: document.getElementById('error-banner'),
  errorBannerText: document.getElementById('error-banner-text'),
  retryFetchBtn: document.getElementById('retry-fetch-btn'),

  sortStatus: document.getElementById('sort-status'),
  priceTable: document.getElementById('price-table'),
  priceTbody: document.getElementById('price-tbody'),
  targetColLabel: document.getElementById('target-col-label'),
  baseColLabel: document.getElementById('base-col-label'),

  // 詳情彈窗
  detailDialog: document.getElementById('detail-dialog'),
  detailThumbWrap: document.getElementById('detail-thumb-wrap'),
  detailTitle: document.getElementById('detail-title'),
  detailSubtitle: document.getElementById('detail-subtitle'),
  detailBadges: document.getElementById('detail-badges'),
  detailSteamdbLink: document.getElementById('detail-steamdb-link'),
  detailSteamStoreLink: document.getElementById('detail-steam-store-link'),
  detailCloseBtn: document.getElementById('detail-close-btn'),
  detailCloseFooterBtn: document.getElementById('detail-close-footer-btn'),
  detailLoading: document.getElementById('detail-loading'),
  detailContent: document.getElementById('detail-content'),
  detailAlerts: document.getElementById('detail-alerts'),
  detailSteamBox: document.getElementById('detail-steam-box'),
  detailSteamReview: document.getElementById('detail-steam-review'),
  detailSteamTags: document.getElementById('detail-steam-tags'),
  detailSteamDesc: document.getElementById('detail-steam-desc'),
  detailUsdPrice: document.getElementById('detail-usd-price'),
  detailUsdSub: document.getElementById('detail-usd-sub'),
  detailTwPrice: document.getElementById('detail-tw-price'),
  detailTwSub: document.getElementById('detail-tw-sub'),
  detailSaleStatus: document.getElementById('detail-sale-status'),
  detailSaleEnd: document.getElementById('detail-sale-end'),
  detailCurrencyCoverage: document.getElementById('detail-currency-coverage'),
  detailBestSummary: document.getElementById('detail-best-summary'),
  matrixCount: document.getElementById('matrix-count'),
  matrixBaseCol: document.getElementById('matrix-base-col'),
  matrixFilterButtons: Array.from(document.querySelectorAll('[data-matrix-filter]')),
  matrixSearch: document.getElementById('matrix-search'),
  matrixTbody: document.getElementById('matrix-tbody'),
  bannedRegionsDetails: document.getElementById('banned-regions-details'),
  bannedRegionsCount: document.getElementById('banned-regions-count'),
  bannedRegionsList: document.getElementById('banned-regions-list'),
  stockRegionsDetails: document.getElementById('stock-regions-details'),
  stockRegionsCount: document.getElementById('stock-regions-count'),
  stockRegionsList: document.getElementById('stock-regions-list'),
  detailCopyIdBtn: document.getElementById('detail-copy-id-btn'),
  detailCopyFeedback: document.getElementById('detail-copy-feedback'),
  detailStoreLink: document.getElementById('detail-store-link'),

  // 幸運挑選彈窗
  luckyDialog: document.getElementById('lucky-dialog'),
  luckyConfettiSvg: document.getElementById('lucky-confetti-svg'),
  luckyPoolInfo: document.getElementById('lucky-pool-info'),
  luckyCloseBtn: document.getElementById('lucky-close-btn'),
  luckyReelStage: document.getElementById('lucky-reel-stage'),
  luckyReelTitle: document.getElementById('lucky-reel-title'),
  luckyReelMeta: document.getElementById('lucky-reel-meta'),
  luckyEmptyState: document.getElementById('lucky-empty-state'),
  luckyEmptyMsg: document.getElementById('lucky-empty-msg'),
  luckyResultCard: document.getElementById('lucky-result-card'),
  luckyThumbWrap: document.getElementById('lucky-thumb-wrap'),
  luckyGameTitle: document.getElementById('lucky-game-title'),
  luckyGameOrig: document.getElementById('lucky-game-orig'),
  luckyGamePub: document.getElementById('lucky-game-pub'),
  luckyBadges: document.getElementById('lucky-badges'),
  luckyDesc: document.getElementById('lucky-desc'),
  luckyTargetCurrency: document.getElementById('lucky-target-currency'),
  luckyTargetLocal: document.getElementById('lucky-target-local'),
  luckyTargetBase: document.getElementById('lucky-target-base'),
  luckyRatioWrap: document.getElementById('lucky-ratio-wrap'),
  luckyUsdRef: document.getElementById('lucky-usd-ref'),
  luckySaveAmount: document.getElementById('lucky-save-amount'),
  luckyReviewSummary: document.getElementById('lucky-review-summary'),
  luckyRerollBtn: document.getElementById('lucky-reroll-btn'),
  luckyOpenDetailBtn: document.getElementById('lucky-open-detail-btn'),
  luckySteamdbLink: document.getElementById('lucky-steamdb-link'),
  luckyStoreLink: document.getElementById('lucky-store-link'),

  // 視覺特效覆蓋層
  fxOverlay: document.getElementById('fx-overlay'),
  fxTrailSvg: document.getElementById('fx-trail-svg'),
  fxTrailSegments: document.getElementById('fx-trail-segments'),
  fxTrailSparkles: document.getElementById('fx-trail-sparkles'),
  fxBurstSvg: document.getElementById('fx-burst-svg'),
  fxBurstPool: document.getElementById('fx-burst-pool'),
  fxCatSvg: document.getElementById('fx-cat-svg'),
  fxCursorSvg: document.getElementById('fx-cursor-svg'),
};

/* ==========================================================================
   全局 Apple 26 Liquid Glass 氣泡 Tooltip 引擎（取代所有原生黑框 title）
   ========================================================================== */

const glassTooltip = (() => {
  const EDGE_MARGIN = 12;
  const OFFSET_Y = 10;

  let activeAnchor = null;
  let showTimer = null;
  let isShown = false;

  function clearTimer() {
    if (showTimer !== null) {
      clearTimeout(showTimer);
      showTimer = null;
    }
  }

  function detachDescribedBy() {
    if (activeAnchor && activeAnchor.getAttribute('aria-describedby') === 'glass-tooltip') {
      activeAnchor.removeAttribute('aria-describedby');
    }
  }

  function hide() {
    clearTimer();
    detachDescribedBy();
    activeAnchor = null;
    if (!isShown || !dom.glassTooltip) return;
    isShown = false;
    dom.glassTooltip.classList.remove('is-visible', 'is-fallback-open');
    if (supportsPopover) {
      try {
        if (dom.glassTooltip.matches(':popover-open')) {
          dom.glassTooltip.hidePopover();
        }
      } catch {
        // 忽略已關閉狀態
      }
    }
  }

  function positionForAnchor(anchor) {
    const tip = dom.glassTooltip;
    if (!tip || !anchor || !anchor.isConnected) return;

    const anchorRect = anchor.getBoundingClientRect();
    const tipWidth = tip.offsetWidth;
    const tipHeight = tip.offsetHeight;
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    // 決定上下放置（空間不足自動翻轉）
    const spaceAbove = anchorRect.top - EDGE_MARGIN;
    const spaceBelow = vh - anchorRect.bottom - EDGE_MARGIN;
    let placement = 'top';
    if (spaceAbove < tipHeight + OFFSET_Y && spaceBelow >= spaceAbove) {
      placement = 'bottom';
    }

    const rawTop =
      placement === 'top'
        ? anchorRect.top - tipHeight - OFFSET_Y
        : anchorRect.bottom + OFFSET_Y;
    const clampedTop = Math.max(EDGE_MARGIN, Math.min(vh - tipHeight - EDGE_MARGIN, rawTop));

    const anchorCenterX = anchorRect.left + anchorRect.width / 2;
    const rawLeft = anchorCenterX - tipWidth / 2;
    const clampedLeft = Math.max(EDGE_MARGIN, Math.min(vw - tipWidth - EDGE_MARGIN, rawLeft));

    const arrowX = Math.max(14, Math.min(tipWidth - 14, anchorCenterX - clampedLeft));

    tip.dataset.placement = placement;
    tip.style.left = `${Math.round(clampedLeft)}px`;
    tip.style.top = `${Math.round(clampedTop)}px`;
    tip.style.setProperty('--arrow-x', `${Math.round(arrowX)}px`);
  }

  function showNow(anchor) {
    const tip = dom.glassTooltip;
    const body = dom.glassTooltipBody;
    if (!tip || !body || !anchor || !anchor.isConnected) return;

    const text = String(anchor.getAttribute('data-tooltip') || '').trim();
    if (!text) {
      hide();
      return;
    }

    detachDescribedBy();
    activeAnchor = anchor;
    body.textContent = text;

    if (supportsPopover) {
      try {
        if (!tip.matches(':popover-open')) {
          tip.showPopover();
        }
      } catch {
        tip.classList.add('is-fallback-open');
      }
    } else {
      tip.classList.add('is-fallback-open');
    }

    isShown = true;
    positionForAnchor(anchor);
    anchor.setAttribute('aria-describedby', 'glass-tooltip');

    // 下一個影格觸發平滑淡入微升
    requestAnimationFrame(() => {
      if (isShown && activeAnchor === anchor) {
        tip.classList.add('is-visible');
      }
    });
  }

  function scheduleShow(anchor, delayMs) {
    if (!anchor) return;
    const text = String(anchor.getAttribute('data-tooltip') || '').trim();
    if (!text) return;
    if (isShown && activeAnchor === anchor) {
      positionForAnchor(anchor);
      return;
    }
    clearTimer();
    activeAnchor = anchor;
    const effectiveDelay = Boolean(reducedMotionQuery?.matches) ? 0 : delayMs;
    if (effectiveDelay <= 0) {
      showNow(anchor);
    } else {
      showTimer = setTimeout(() => {
        showTimer = null;
        if (activeAnchor === anchor && anchor.isConnected) {
          showNow(anchor);
        }
      }, effectiveDelay);
    }
  }

  function bind() {
    document.addEventListener('pointerover', (event) => {
      if (event.pointerType === 'touch') return;
      const target = event.target instanceof Element ? event.target.closest('[data-tooltip]') : null;
      if (!target) return;
      if (target === activeAnchor && (isShown || showTimer !== null)) return;
      scheduleShow(target, 140);
    });

    document.addEventListener('pointerout', (event) => {
      if (!activeAnchor) return;
      const related = event.relatedTarget instanceof Element ? event.relatedTarget : null;
      if (related && activeAnchor.contains(related)) return;
      const nextTooltipAnchor = related?.closest('[data-tooltip]') || null;
      if (nextTooltipAnchor && nextTooltipAnchor !== activeAnchor) {
        scheduleShow(nextTooltipAnchor, 90);
        return;
      }
      hide();
    });

    document.addEventListener('focusin', (event) => {
      const target = event.target instanceof Element ? event.target.closest('[data-tooltip]') : null;
      if (!target) return;
      scheduleShow(target, 80);
    });

    document.addEventListener('focusout', () => hide());
    document.addEventListener('pointerdown', () => hide(), { passive: true });
    window.addEventListener('scroll', () => hide(), { capture: true, passive: true });
    window.addEventListener('resize', () => hide(), { passive: true });
    window.addEventListener('blur', () => hide());

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') hide();
    });
  }

  return { bind, hide };
})();

/* ==========================================================================
   原生 <dialog open> Top-Layer 游標保護（確保游標在任何彈窗下 100% 可見）
   ========================================================================== */

function hasAnyOpenDialog() {
  return Boolean(
    dom.detailDialog?.open ||
      dom.luckyDialog?.open ||
      document.querySelector('dialog[open]')
  );
}

function syncDialogCursorGuard() {
  const open = hasAnyOpenDialog();
  document.body.classList.toggle('has-open-dialog', open);
  if (open) {
    dom.fxCursorSvg?.classList.remove('is-visible', 'is-pressing');
    dom.fxCatSvg?.classList.remove('is-hopping', 'is-emote-heart', 'is-emote-star');
  }
}

/* ==========================================================================
   純 SVG 互動特效引擎：
   - 1:1 像素座標系（零縮放偏移）
   - 雙切面水晶幾何摺紙鼠標（指尖 (2,2) 零延遲貼合 + Hover 微光菱形）
   - 小雪風純 SVG 白貓跟隨夥伴（平滑阻尼追逐、步頻自適應、停穩後自動移交純 CSS 待機並停機 rAF）
   - 指尖精準錨定 16 段時間衰減流光絲帶（漸粗漸亮，任意方向精準漸隱）+ 8 顆四角星塵
   - 3 層次複合純 SVG 點擊煙火（中心閃星 + 雙環錯時波紋 + 16 顆多型態物理微粒，4 槽位物件池零 GC）
   ========================================================================== */

const fxEngine = (() => {
  const MAX_TRAIL_POINTS = 17; // 17 點構成 16 條獨立線段
  const TRAIL_SEGMENTS = MAX_TRAIL_POINTS - 1;
  const TRAIL_TTL_MS = 220;
  const TRAIL_SPARKLE_POOL = 8;

  const BURST_POOL_SIZE = 4;
  const BURST_STREAKS = 4;
  const BURST_STARS = 4;
  const BURST_DIAMONDS = 4;
  const BURST_DOTS = 4;

  // 小雪風白貓夥伴物理與停機常數
  const CAT_FOLLOW_OFFSET_X = 66;
  const CAT_FOLLOW_OFFSET_Y = 52; // 中心距指尖約 84px（貓體邊緣淨空約 60px），完全不遮擋點擊目標
  const CAT_SAFE_DIST = Math.hypot(CAT_FOLLOW_OFFSET_X, CAT_FOLLOW_OFFSET_Y); // 約 84.02px
  const CAT_SAFE_MIN_CLEARANCE = 64; // 視口四邊界自動翻折時亦確保與指尖保持 >= 64px
  const CAT_RUN_START_DIST = 98; // 局部小範圍微調點擊時靜坐觀看，移遠超過 98px 才跟隨
  const CAT_AVOID_MIN_DIST = 60; // 滑鼠逼近至 60px 內時主動往反方向或斜後方避讓到 84px 安全點
  const CAT_STEER_BUFFER_DIST = 78; // 追逐途中提前平滑繞開游標禁區的感應半徑
  const CAT_SETTLE_DIST = 2.2;
  const CAT_SETTLE_SPEED = 14;
  const CAT_IDLE_RAF_GRACE_MS = 300;
  const CAT_MAX_SPEED = 185; // 悠閒軟萌小跑步極速 (px/s)
  const CAT_APPROACH_GAIN = 3.0; // 平滑緩停比例增益（臨界阻尼近零過衝）
  const CAT_AVOID_GAIN = 4.2; // 主動避讓時輕快讓位的起步增益
  const CAT_VELOCITY_SMOOTH = 8.8; // 幀率無關阻尼平滑係數
  const CAT_EDGE_MARGIN = 32;

  const SEMANTIC_PALETTES = {
    brand: ['#38bdf8', '#60a5fa', '#a78bfa', '#ffffff'],
    lucky: ['#fde047', '#f59e0b', '#fb7185', '#ffffff'],
    emerald: ['#6ee7b7', '#10b981', '#22d3ee', '#ffffff'],
    steamdb: ['#38bdf8', '#0ea5e9', '#818cf8', '#ffffff'],
  };

  let initialized = false;
  let active = false;
  let rafId = null;
  let pointerVisible = false;
  let pointerX = -100;
  let pointerY = -100;
  let lastSparkleX = -100;
  let lastSparkleY = -100;

  // 小貓夥伴狀態
  let catNodes = null;
  let catInitialized = false;
  let catVisible = false;
  let catX = -100;
  let catY = -100;
  let catVx = 0;
  let catVy = 0;
  let catFacing = 1; // 1 = 朝右，-1 = 朝左
  let catMode = 'idle'; // 'running' | 'idle'
  let catRunPhase = 0;
  let catLastTickTs = 0;
  let catLastActivityTs = 0;
  let catAvoidTarget = null; // 滑鼠逼近時鎖定的反方向／斜後方安全避讓點 { x, y }
  let catHopTimer = null;
  let catEmoteTimer = null;
  let catWasHoveringLucky = false;
  let catLastLuckyEmoteTs = 0;

  const trailPoints = []; // { x, y, bornTs }
  const trailSegmentEls = [];
  const trailSparkles = [];
  let nextSparkleIdx = 0;

  const burstSlots = [];
  let nextBurstSlot = 0;

  function cacheCatNodesOnce() {
    if (catNodes || !dom.fxCatSvg) return;
    catNodes = {
      shadow: dom.fxCatSvg.querySelector('.cat-shadow'),
      flipRoot: dom.fxCatSvg.querySelector('.cat-flip-root'),
      bounceGroup: dom.fxCatSvg.querySelector('.cat-bounce-group'),
      tail: dom.fxCatSvg.querySelector('.cat-tail'),
      legsFront: dom.fxCatSvg.querySelector('.cat-legs-front'),
      legsBack: dom.fxCatSvg.querySelector('.cat-legs-back'),
      pawBl: dom.fxCatSvg.querySelector('.cat-paw-bl'),
      pawBr: dom.fxCatSvg.querySelector('.cat-paw-br'),
      pawFl: dom.fxCatSvg.querySelector('.cat-paw-fl'),
      pawFr: dom.fxCatSvg.querySelector('.cat-paw-fr'),
    };
  }

  function computeCatTarget(px, py) {
    const vw = Math.max(100, window.innerWidth);
    const vh = Math.max(100, window.innerHeight);
    const minX = CAT_EDGE_MARGIN;
    const maxX = Math.max(minX, vw - CAT_EDGE_MARGIN);
    const minY = CAT_EDGE_MARGIN;
    const maxY = Math.max(minY, vh - CAT_EDGE_MARGIN);

    // 優先順序：右下方 -> 左下方 -> 右上方 -> 左上方（中心距指尖約 84px）
    const quadrantOffsets = [
      [CAT_FOLLOW_OFFSET_X, CAT_FOLLOW_OFFSET_Y],
      [-CAT_FOLLOW_OFFSET_X, CAT_FOLLOW_OFFSET_Y],
      [CAT_FOLLOW_OFFSET_X, -CAT_FOLLOW_OFFSET_Y],
      [-CAT_FOLLOW_OFFSET_X, -CAT_FOLLOW_OFFSET_Y],
    ];

    for (const [ox, oy] of quadrantOffsets) {
      const tx = px + ox;
      const ty = py + oy;
      if (tx >= minX && tx <= maxX && ty >= minY && ty <= maxY) {
        return { x: tx, y: ty };
      }
    }

    // 極窄或極矮視口備援：邊界夾緊後優先保留與指尖距離 >= 64px 的停靠點
    const fallbackOffsets = [
      ...quadrantOffsets,
      [CAT_SAFE_DIST, 0],
      [-CAT_SAFE_DIST, 0],
      [0, CAT_SAFE_DIST],
      [0, -CAT_SAFE_DIST],
    ];
    let best = null;
    let bestDist = -1;
    for (const [ox, oy] of fallbackOffsets) {
      const tx = Math.max(minX, Math.min(maxX, px + ox));
      const ty = Math.max(minY, Math.min(maxY, py + oy));
      const dist = Math.hypot(tx - px, ty - py);
      if (dist >= CAT_SAFE_MIN_CLEARANCE) {
        return { x: tx, y: ty };
      }
      if (dist > bestDist) {
        bestDist = dist;
        best = { x: tx, y: ty };
      }
    }
    return (
      best || {
        x: Math.max(minX, Math.min(maxX, px + CAT_FOLLOW_OFFSET_X)),
        y: Math.max(minY, Math.min(maxY, py + CAT_FOLLOW_OFFSET_Y)),
      }
    );
  }

  function computeCatAvoidTarget(px, py, cx, cy) {
    const vw = Math.max(100, window.innerWidth);
    const vh = Math.max(100, window.innerHeight);
    const minX = CAT_EDGE_MARGIN;
    const maxX = Math.max(minX, vw - CAT_EDGE_MARGIN);
    const minY = CAT_EDGE_MARGIN;
    const maxY = Math.max(minY, vh - CAT_EDGE_MARGIN);
    const fallback = computeCatTarget(px, py);

    let awayX = cx - px;
    let awayY = cy - py;
    let awayLen = Math.hypot(awayX, awayY);
    if (awayLen < 1) {
      awayX = fallback.x - px;
      awayY = fallback.y - py;
      awayLen = Math.hypot(awayX, awayY) || 1;
    }

    const baseAngle = Math.atan2(awayY, awayX);
    // 優先沿正反方向與左右斜後方退至約 84px 安全點，不橫穿游標
    const angleOffsets = [0, 0.55, -0.55, 1.15, -1.15, 1.8, -1.8, 2.45, -2.45];
    for (const delta of angleOffsets) {
      const ang = baseAngle + delta;
      const tx = px + Math.cos(ang) * CAT_SAFE_DIST;
      const ty = py + Math.sin(ang) * CAT_SAFE_DIST;
      if (tx >= minX && tx <= maxX && ty >= minY && ty <= maxY) {
        return { x: tx, y: ty };
      }
    }
    return fallback;
  }

  function clearCatRunInlineStyles() {
    if (!catNodes) return;
    if (catNodes.bounceGroup) catNodes.bounceGroup.style.transform = '';
    if (catNodes.shadow) catNodes.shadow.style.transform = '';
    if (catNodes.tail) catNodes.tail.style.transform = '';
    if (catNodes.legsFront) catNodes.legsFront.style.transform = '';
    if (catNodes.legsBack) catNodes.legsBack.style.transform = '';
    if (catNodes.pawBl) catNodes.pawBl.style.transform = '';
    if (catNodes.pawBr) catNodes.pawBr.style.transform = '';
    if (catNodes.pawFl) catNodes.pawFl.style.transform = '';
    if (catNodes.pawFr) catNodes.pawFr.style.transform = '';
  }

  function setCatMode(nextMode) {
    if (!dom.fxCatSvg) return;
    if (nextMode === 'running') {
      if (catMode !== 'running') {
        catMode = 'running';
        dom.fxCatSvg.classList.remove('is-idle');
        dom.fxCatSvg.classList.add('is-running');
      }
    } else if (catMode !== 'idle' || !dom.fxCatSvg.classList.contains('is-idle')) {
      catMode = 'idle';
      catVx = 0;
      catVy = 0;
      clearCatRunInlineStyles();
      dom.fxCatSvg.classList.remove('is-running');
      dom.fxCatSvg.classList.add('is-idle');
    }
  }

  function clearCatTimers() {
    if (catHopTimer !== null) {
      clearTimeout(catHopTimer);
      catHopTimer = null;
    }
    if (catEmoteTimer !== null) {
      clearTimeout(catEmoteTimer);
      catEmoteTimer = null;
    }
  }

  function hideCatCompanion({ resetPosition = false } = {}) {
    clearCatTimers();
    catVisible = false;
    catWasHoveringLucky = false;
    if (resetPosition) {
      catInitialized = false;
    }
    catVx = 0;
    catVy = 0;
    catMode = 'idle';
    catAvoidTarget = null;
    clearCatRunInlineStyles();
    dom.fxCatSvg?.classList.remove(
      'is-visible',
      'is-running',
      'is-idle',
      'is-hopping',
      'is-emote-heart',
      'is-emote-star'
    );
  }

  function triggerCatReaction(emoteType = 'heart', { hop = true } = {}) {
    if (!active || !catVisible || document.hidden || hasAnyOpenDialog() || !dom.fxCatSvg) return;
    const svg = dom.fxCatSvg;
    clearCatTimers();

    svg.classList.remove('is-hopping', 'is-emote-heart', 'is-emote-star');
    // 觸發一次版面回流以重啟純 CSS 跳躍與氣泡飄出動畫（不強佔 rAF 循環）
    void svg.getBoundingClientRect();

    if (hop) {
      svg.classList.add('is-hopping');
      catHopTimer = setTimeout(() => {
        dom.fxCatSvg?.classList.remove('is-hopping');
        catHopTimer = null;
      }, 460);
    }

    const emoteClass = emoteType === 'star' ? 'is-emote-star' : 'is-emote-heart';
    svg.classList.add(emoteClass);
    catEmoteTimer = setTimeout(() => {
      dom.fxCatSvg?.classList.remove('is-emote-heart', 'is-emote-star');
      catEmoteTimer = null;
    }, 560);
  }

  function canRunMotionFx() {
    return (
      state.fxEnabled &&
      !Boolean(reducedMotionQuery?.matches) &&
      !Boolean(coarsePointerQuery?.matches)
    );
  }

  function syncViewportBox() {
    const w = Math.max(1, window.innerWidth);
    const h = Math.max(1, window.innerHeight);
    const vb = `0 0 ${w} ${h}`;
    for (const svg of [dom.fxTrailSvg, dom.fxBurstSvg]) {
      if (!svg) continue;
      svg.setAttribute('width', String(w));
      svg.setAttribute('height', String(h));
      svg.setAttribute('viewBox', vb);
    }
  }

  function buildPoolsOnce() {
    if (initialized) return;
    initialized = true;
    cacheCatNodesOnce();
    syncViewportBox();

    const miniStarPath = 'M0 -4 L1.1 -1.1 L4 0 L1.1 1.1 L0 4 L-1.1 1.1 L-4 0 L-1.1 -1.1 Z';
    const sharpStarPath = 'M0 -6.5 L1.55 -1.55 L6.5 0 L1.55 1.55 L0 6.5 L-1.55 1.55 L-6.5 0 L-1.55 -1.55 Z';
    const flashStarPath = 'M0 -13 L2.6 -2.6 L13 0 L2.6 2.6 L0 13 L-2.6 2.6 L-13 0 L-2.6 -2.6 Z';
    const hollowDiamondPath = 'M0 -4.8 L4.8 0 L0 4.8 L-4.8 0 Z';

    // 1. 預建 16 條獨立流光絲帶線段池（各段各自計算線寬 0.5px→3.4px 與 opacity 0→0.78）
    const segFrag = document.createDocumentFragment();
    for (let i = 0; i < TRAIL_SEGMENTS; i += 1) {
      const seg = svgEl('line', {
        x1: 0,
        y1: 0,
        x2: 0,
        y2: 0,
        stroke: 'currentColor',
        'stroke-width': '1',
        'stroke-linecap': 'round',
        opacity: '0',
      });
      trailSegmentEls.push(seg);
      segFrag.append(seg);
    }
    dom.fxTrailSegments?.replaceChildren(segFrag);

    // 2. 預建 8 顆沿軌跡飄散的微型四角星塵池
    const spkFrag = document.createDocumentFragment();
    for (let i = 0; i < TRAIL_SPARKLE_POOL; i += 1) {
      const node = svgEl('path', {
        d: miniStarPath,
        fill: 'currentColor',
        opacity: '0',
      });
      spkFrag.append(node);
      trailSparkles.push({
        el: node,
        active: false,
        bornTs: 0,
        ttl: 340,
        x: 0,
        y: 0,
        vx: 0,
        vy: 0,
        rot: 0,
        rotSpeed: 120,
        scale: 0.7,
      });
    }
    dom.fxTrailSparkles?.replaceChildren(spkFrag);

    // 3. 預建 4 槽位 3 層次複合點擊煙火池（每槽 1 中心閃星 + 2 錯時波紋 + 16 顆多型態物理微粒）
    const burstFrag = document.createDocumentFragment();
    for (let s = 0; s < BURST_POOL_SIZE; s += 1) {
      const group = svgEl('g', { opacity: '0' });

      // Layer 1: 中心銳利閃光四角星
      const flashStar = svgEl('path', {
        d: flashStarPath,
        fill: '#ffffff',
        stroke: '#38bdf8',
        'stroke-width': '1',
        opacity: '0',
      });
      group.append(flashStar);

      // Layer 2: 內環實線波紋 + 外環延遲旋轉細虛線波紋
      const innerRing = svgEl('circle', {
        cx: 0,
        cy: 0,
        r: 4,
        fill: 'none',
        stroke: '#38bdf8',
        'stroke-width': '2',
        opacity: '0',
      });
      const outerRing = svgEl('circle', {
        cx: 0,
        cy: 0,
        r: 8,
        fill: 'none',
        stroke: '#60a5fa',
        'stroke-width': '1.35',
        'stroke-dasharray': '5 5',
        opacity: '0',
      });
      group.append(innerRing, outerRing);

      // Layer 3: 16 顆多型態物理微粒（4 光絲 + 4 銳利星芒 + 4 空心菱形 + 4 高光小圓點）
      const streaks = [];
      for (let i = 0; i < BURST_STREAKS; i += 1) {
        const line = svgEl('line', {
          x1: 0,
          y1: 0,
          x2: 0,
          y2: 0,
          stroke: '#38bdf8',
          'stroke-width': '2',
          'stroke-linecap': 'round',
          opacity: '0',
        });
        group.append(line);
        streaks.push({ el: line, angle: 0, dist: 60, len: 18, phase: 0 });
      }

      const stars = [];
      for (let i = 0; i < BURST_STARS; i += 1) {
        const node = svgEl('path', {
          d: sharpStarPath,
          fill: '#60a5fa',
          opacity: '0',
        });
        group.append(node);
        stars.push({
          el: node,
          angle: 0,
          dist: 70,
          gravity: 16,
          rotStart: 0,
          rotDelta: 150,
          scale: 1,
          phase: 0,
        });
      }

      const diamonds = [];
      for (let i = 0; i < BURST_DIAMONDS; i += 1) {
        const node = svgEl('path', {
          d: hollowDiamondPath,
          fill: 'none',
          stroke: '#a78bfa',
          'stroke-width': '1.4',
          'stroke-linejoin': 'round',
          opacity: '0',
        });
        group.append(node);
        diamonds.push({
          el: node,
          angle: 0,
          dist: 52,
          gravity: 12,
          rotStart: 0,
          rotDelta: 140,
          scale: 0.9,
          phase: 0,
        });
      }

      const dots = [];
      for (let i = 0; i < BURST_DOTS; i += 1) {
        const node = svgEl('circle', {
          cx: 0,
          cy: 0,
          r: 2.2,
          fill: '#ffffff',
          opacity: '0',
        });
        group.append(node);
        dots.push({
          el: node,
          angle: 0,
          dist: 34,
          gravity: 18,
          baseR: 2.2,
          phase: 0,
        });
      }

      burstFrag.append(group);
      burstSlots.push({
        group,
        flashStar,
        innerRing,
        outerRing,
        streaks,
        stars,
        diamonds,
        dots,
        active: false,
        startTs: 0,
        duration: 640,
        cx: 0,
        cy: 0,
      });
    }
    dom.fxBurstPool?.replaceChildren(burstFrag);
  }

  function detectClickSemantic(targetEl) {
    if (!(targetEl instanceof Element)) return 'brand';
    if (
      targetEl.closest(
        '#topbar-lucky-btn, #filter-lucky-btn, #lucky-reroll-btn, .btn-lucky, .quick-pill-amber'
      )
    ) {
      return 'lucky';
    }
    if (targetEl.closest('.btn-steamdb, #detail-steamdb-link, #lucky-steamdb-link')) {
      return 'steamdb';
    }
    if (
      targetEl.closest(
        '#filter-high-rated-btn, #stat-high-rated-card, .quick-pill-emerald, .badge-ratio-emerald, .badge-review-emerald, .badge-sale'
      )
    ) {
      return 'emerald';
    }
    return 'brand';
  }

  function spawnTrailSparkle(x, y, now) {
    const spk = trailSparkles[nextSparkleIdx];
    nextSparkleIdx = (nextSparkleIdx + 1) % TRAIL_SPARKLE_POOL;
    const angle = Math.random() * Math.PI * 2;
    const speed = 10 + Math.random() * 18;
    spk.active = true;
    spk.bornTs = now;
    spk.ttl = 260 + Math.random() * 140;
    spk.x = x + (Math.random() - 0.5) * 6;
    spk.y = y + (Math.random() - 0.5) * 6;
    spk.vx = Math.cos(angle) * speed;
    spk.vy = Math.sin(angle) * speed + 6;
    spk.rot = Math.random() * 120;
    spk.rotSpeed = (Math.random() > 0.5 ? 1 : -1) * (100 + Math.random() * 120);
    spk.scale = 0.55 + Math.random() * 0.55;
  }

  function spawnClickBurst(x, y, semantic = 'brand') {
    if (!active || document.hidden || hasAnyOpenDialog()) return;
    const palette = SEMANTIC_PALETTES[semantic] || SEMANTIC_PALETTES.brand;
    const slot = burstSlots[nextBurstSlot];
    nextBurstSlot = (nextBurstSlot + 1) % BURST_POOL_SIZE;

    slot.active = true;
    slot.startTs = performance.now();
    slot.duration = 640;
    slot.cx = x;
    slot.cy = y;

    slot.group.setAttribute('opacity', '1');
    slot.flashStar.setAttribute('fill', palette[3]);
    slot.flashStar.setAttribute('stroke', palette[0]);

    slot.innerRing.setAttribute('cx', x.toFixed(1));
    slot.innerRing.setAttribute('cy', y.toFixed(1));
    slot.innerRing.setAttribute('stroke', palette[0]);

    slot.outerRing.setAttribute('cx', x.toFixed(1));
    slot.outerRing.setAttribute('cy', y.toFixed(1));
    slot.outerRing.setAttribute('stroke', palette[1]);

    const baseAngle = Math.random() * Math.PI * 0.5;

    // 4 條徑向煙火光絲（遠射）
    for (let i = 0; i < slot.streaks.length; i += 1) {
      const st = slot.streaks[i];
      st.angle = baseAngle + (Math.PI * 2 * i) / BURST_STREAKS + (Math.random() - 0.5) * 0.28;
      st.dist = 52 + Math.random() * 38; // 52–90px 外圈遠射
      st.len = 14 + Math.random() * 12;
      st.phase = Math.random() * Math.PI * 2;
      st.el.setAttribute('stroke', palette[i % palette.length]);
    }

    // 4 顆銳利四角星芒（外圈遠射 48–92px）
    for (let i = 0; i < slot.stars.length; i += 1) {
      const star = slot.stars[i];
      star.angle = baseAngle + Math.PI / 4 + (Math.PI * 2 * i) / BURST_STARS + (Math.random() - 0.5) * 0.3;
      star.dist = 48 + Math.random() * 44;
      star.gravity = 12 + Math.random() * 14;
      star.rotStart = Math.random() * 180;
      star.rotDelta = (Math.random() > 0.5 ? 1 : -1) * (120 + Math.random() * 160);
      star.scale = 0.72 + Math.random() * 0.55;
      star.phase = Math.random() * Math.PI * 2;
      star.el.setAttribute('fill', palette[(i + 1) % palette.length]);
    }

    // 4 顆空心細菱形框（中圈 36–64px）
    for (let i = 0; i < slot.diamonds.length; i += 1) {
      const dm = slot.diamonds[i];
      dm.angle = baseAngle + Math.PI / 8 + (Math.PI * 2 * i) / BURST_DIAMONDS + (Math.random() - 0.5) * 0.34;
      dm.dist = 36 + Math.random() * 28;
      dm.gravity = 10 + Math.random() * 10;
      dm.rotStart = Math.random() * 180;
      dm.rotDelta = (Math.random() > 0.5 ? 1 : -1) * (100 + Math.random() * 140);
      dm.scale = 0.68 + Math.random() * 0.45;
      dm.phase = Math.random() * Math.PI * 2;
      dm.el.setAttribute('stroke', palette[(i + 2) % palette.length]);
    }

    // 4 顆高光小圓點（近圈碎星 24–42px）
    for (let i = 0; i < slot.dots.length; i += 1) {
      const dt = slot.dots[i];
      dt.angle = baseAngle + (Math.PI * 3) / 8 + (Math.PI * 2 * i) / BURST_DOTS + (Math.random() - 0.5) * 0.4;
      dt.dist = 24 + Math.random() * 18;
      dt.gravity = 14 + Math.random() * 12;
      dt.baseR = 1.7 + Math.random() * 1.4;
      dt.phase = Math.random() * Math.PI * 2;
      dt.el.setAttribute('fill', palette[i % palette.length]);
    }

    ensureLoop();
  }

  function updateHoverState(targetEl) {
    if (!dom.fxCursorSvg) return;
    const isTextInput =
      targetEl instanceof Element &&
      Boolean(
        targetEl.closest('input[type="search"], input[type="text"], input[type="number"], textarea')
      );
    dom.fxCursorSvg.classList.toggle('is-text-input', isTextInput);

    const interactive =
      !isTextInput && targetEl instanceof Element
        ? targetEl.closest(
            'a, button, input[type="range"], input[type="checkbox"], select, summary, label, [role="tab"], [role="button"]'
          )
        : null;
    dom.fxCursorSvg.classList.toggle('is-hovering', Boolean(interactive));
    const semantic = interactive ? detectClickSemantic(interactive) : 'brand';
    dom.fxCursorSvg.classList.toggle('is-hovering-lucky', semantic === 'lucky');
    dom.fxCursorSvg.classList.toggle('is-hovering-steamdb', semantic === 'steamdb');
    dom.fxCursorSvg.classList.toggle('is-hovering-emerald', semantic === 'emerald');

    const isLuckyHover = semantic === 'lucky';
    if (isLuckyHover && !catWasHoveringLucky) {
      const now = performance.now();
      if (now - catLastLuckyEmoteTs > 650) {
        catLastLuckyEmoteTs = now;
        triggerCatReaction('star', { hop: true });
      }
    }
    catWasHoveringLucky = isLuckyHover;
  }

  function clearTrail() {
    trailPoints.length = 0;
    for (const seg of trailSegmentEls) {
      seg.setAttribute('opacity', '0');
    }
    for (const spk of trailSparkles) {
      spk.active = false;
      spk.el.setAttribute('opacity', '0');
    }
  }

  function clearBursts() {
    for (const slot of burstSlots) {
      slot.active = false;
      slot.group.setAttribute('opacity', '0');
    }
  }

  function ensureLoop() {
    if (rafId !== null || !active || document.hidden) return;
    catLastTickTs = performance.now();
    rafId = requestAnimationFrame(tick);
  }

  function updateCatCompanion(now, dt, dialogOpen) {
    if (!dom.fxCatSvg || !catNodes || !pointerVisible || dialogOpen) {
      return false;
    }

    const vw = Math.max(100, window.innerWidth);
    const vh = Math.max(100, window.innerHeight);
    const minX = CAT_EDGE_MARGIN;
    const maxX = Math.max(minX, vw - CAT_EDGE_MARGIN);
    const minY = CAT_EDGE_MARGIN;
    const maxY = Math.max(minY, vh - CAT_EDGE_MARGIN);

    const followTarget = computeCatTarget(pointerX, pointerY);
    if (!catInitialized) {
      catInitialized = true;
      catAvoidTarget = null;
      const initDx = followTarget.x - pointerX;
      const initDy = followTarget.y - pointerY;
      const initLen = Math.hypot(initDx, initDy) || 1;
      catX = Math.max(minX, Math.min(maxX, followTarget.x + (initDx / initLen) * 18));
      catY = Math.max(minY, Math.min(maxY, followTarget.y + (initDy / initLen) * 18));
      catVx = 0;
      catVy = 0;
      catFacing = pointerX >= catX ? 1 : -1;
      catLastActivityTs = now;
      if (catNodes.flipRoot) {
        catNodes.flipRoot.style.transform = `scaleX(${catFacing})`;
      }
      dom.fxCatSvg.style.transform = `translate3d(${catX.toFixed(1)}px, ${catY.toFixed(1)}px, 0)`;
      setCatMode('running');
    }

    if (!catVisible) {
      catVisible = true;
      dom.fxCatSvg.classList.add('is-visible');
    }

    const distToPointer = Math.hypot(pointerX - catX, pointerY - catY);

    // 滑鼠移遠 (> 98px) 回到正常跟隨；逼近 (< 60px) 主動鎖定反方向／斜後方 84px 安全避讓點
    if (distToPointer > CAT_RUN_START_DIST) {
      catAvoidTarget = null;
    } else if (catAvoidTarget) {
      const avoidDistToPtr = Math.hypot(pointerX - catAvoidTarget.x, pointerY - catAvoidTarget.y);
      const outOfBounds =
        catAvoidTarget.x < minX ||
        catAvoidTarget.x > maxX ||
        catAvoidTarget.y < minY ||
        catAvoidTarget.y > maxY;
      if (outOfBounds || avoidDistToPtr > CAT_RUN_START_DIST) {
        catAvoidTarget = null;
      }
    }

    if (distToPointer < CAT_AVOID_MIN_DIST && (catMode === 'idle' || catAvoidTarget !== null)) {
      const avoidStillSafe =
        catAvoidTarget &&
        Math.hypot(pointerX - catAvoidTarget.x, pointerY - catAvoidTarget.y) >=
          CAT_SAFE_MIN_CLEARANCE;
      if (!avoidStillSafe) {
        catAvoidTarget = computeCatAvoidTarget(pointerX, pointerY, catX, catY);
      }
    }

    const target = catAvoidTarget || followTarget;
    const isAvoiding = Boolean(catAvoidTarget);
    const dx = target.x - catX;
    const dy = target.y - catY;
    const distToTarget = Math.hypot(dx, dy);
    const currentSpeed = Math.hypot(catVx, catVy);

    // 局部微調（60–98px 舒適帶）時安靜停靠觀看；移遠 (> 98px) 或滑鼠逼近 (< 60px) 才優雅小跑移動
    if (catMode === 'idle') {
      if (
        distToPointer > CAT_RUN_START_DIST ||
        (distToPointer < CAT_AVOID_MIN_DIST && distToTarget > 6)
      ) {
        setCatMode('running');
        catLastActivityTs = now;
      } else {
        // 已停穩且超過 0.3s 無移動/點擊：停止要求 rAF，讓純 CSS 負責眨眼與慢擺尾（零 CPU）
        return now - catLastActivityTs < CAT_IDLE_RAF_GRACE_MS;
      }
    }

    if (
      distToPointer <= CAT_RUN_START_DIST &&
      distToTarget <= CAT_SETTLE_DIST &&
      currentSpeed < CAT_SETTLE_SPEED
    ) {
      catX = target.x;
      catY = target.y;
      catAvoidTarget = null;
      if (Math.abs(pointerX - catX) > 8) {
        catFacing = pointerX >= catX ? 1 : -1;
      }
      if (catNodes.flipRoot) {
        catNodes.flipRoot.style.transform = `scaleX(${catFacing})`;
      }
      dom.fxCatSvg.style.transform = `translate3d(${catX.toFixed(1)}px, ${catY.toFixed(1)}px, 0)`;
      setCatMode('idle');
      catLastActivityTs = now;
      return true;
    }

    // 悠閒軟萌小跑步阻尼物理（幀率無關、起步輕快、靠近目標臨界阻尼緩停）
    const approachGain = isAvoiding ? CAT_AVOID_GAIN : CAT_APPROACH_GAIN;
    let desiredVx = dx * approachGain;
    let desiredVy = dy * approachGain;
    let desiredSpeed = Math.hypot(desiredVx, desiredVy);
    if (desiredSpeed > CAT_MAX_SPEED) {
      const capScale = CAT_MAX_SPEED / desiredSpeed;
      desiredVx *= capScale;
      desiredVy *= capScale;
    }

    // 追逐途中若靠近游標安全圈，以切線弧線平滑繞開，絕不直接橫穿滑鼠指尖
    const targetDistToPointer = Math.hypot(target.x - pointerX, target.y - pointerY);
    const steerRadius = Math.min(CAT_STEER_BUFFER_DIST, Math.max(0, targetDistToPointer - 6));
    const avoidRadius = Math.min(CAT_AVOID_MIN_DIST, Math.max(0, targetDistToPointer - 6));
    if (steerRadius > 8 && distToPointer < steerRadius) {
      const rx = catX - pointerX;
      const ry = catY - pointerY;
      const rLen = Math.hypot(rx, ry);
      const ux =
        rLen > 0.5 ? rx / rLen : (target.x - pointerX) / (targetDistToPointer || 1);
      const uy =
        rLen > 0.5 ? ry / rLen : (target.y - pointerY) / (targetDistToPointer || 1);
      const blendDenom = Math.max(12, steerRadius - avoidRadius * 0.8);
      const blend = Math.min(1, Math.max(0, (steerRadius - distToPointer) / blendDenom));
      const inward = -(desiredVx * ux + desiredVy * uy);
      if (inward > 0) {
        let tx = -uy;
        let ty = ux;
        if (tx * dx + ty * dy < 0) {
          tx = uy;
          ty = -ux;
        }
        desiredVx += ux * (inward * blend) + tx * (inward * 0.95 * blend);
        desiredVy += uy * (inward * blend) + ty * (inward * 0.95 * blend);
      }
      if (avoidRadius > 4 && distToPointer < avoidRadius) {
        const push = ((avoidRadius - distToPointer) / avoidRadius) * CAT_MAX_SPEED * 0.9;
        desiredVx += ux * push;
        desiredVy += uy * push;
      }
      desiredSpeed = Math.hypot(desiredVx, desiredVy);
      if (desiredSpeed > CAT_MAX_SPEED) {
        const capScale = CAT_MAX_SPEED / desiredSpeed;
        desiredVx *= capScale;
        desiredVy *= capScale;
      }
    }

    const smooth = 1 - Math.exp(-CAT_VELOCITY_SMOOTH * dt);
    catVx += (desiredVx - catVx) * smooth;
    catVy += (desiredVy - catVy) * smooth;
    catX += catVx * dt;
    catY += catVy * dt;

    // 柔和保護不超出視口四邊安全邊界
    if (catX < minX) {
      catX = minX;
      if (catVx < 0) catVx = 0;
    } else if (catX > maxX) {
      catX = maxX;
      if (catVx > 0) catVx = 0;
    }
    if (catY < minY) {
      catY = minY;
      if (catVy < 0) catVy = 0;
    } else if (catY > maxY) {
      catY = maxY;
      if (catVy > 0) catVy = 0;
    }

    const nextSpeed = Math.hypot(catVx, catVy);
    if (Math.abs(catVx) > 10) {
      catFacing = catVx >= 0 ? 1 : -1;
    }

    // 步頻與上下彈跳對齊 185 px/s 悠閒小跑步：輕快「噠噠噠」踏步，緩停時幅度平滑歸零收步
    const speedNorm = Math.min(1, nextSpeed / CAT_MAX_SPEED);
    const gaitAmp = Math.min(1, nextSpeed / 140);
    const strideFreq = 6.2 + speedNorm * 7.8;
    catRunPhase += strideFreq * dt;

    const hopWave = Math.abs(Math.sin(catRunPhase));
    const bounceY = -hopWave * (3.6 * gaitAmp);
    const tiltDeg = 5.5 * speedNorm;
    const shadowScale = 1 - hopWave * (0.14 * gaitAmp);

    const legSwing = Math.sin(catRunPhase) * (24 * gaitAmp);
    const pawCross = Math.cos(catRunPhase) * (12 * gaitAmp);
    const tailSwing = Math.sin(catRunPhase * 1.08) * (15 * gaitAmp) - 5 * gaitAmp;

    dom.fxCatSvg.style.transform = `translate3d(${catX.toFixed(1)}px, ${catY.toFixed(1)}px, 0)`;
    if (catNodes.flipRoot) {
      catNodes.flipRoot.style.transform = `scaleX(${catFacing})`;
    }
    if (catNodes.bounceGroup) {
      catNodes.bounceGroup.style.transform = `translate3d(0, ${bounceY.toFixed(2)}px, 0) rotate(${tiltDeg.toFixed(1)}deg)`;
    }
    if (catNodes.shadow) {
      catNodes.shadow.style.transform = `scale(${shadowScale.toFixed(2)})`;
    }
    if (catNodes.legsFront) {
      catNodes.legsFront.style.transform = `rotate(${legSwing.toFixed(1)}deg)`;
    }
    if (catNodes.legsBack) {
      catNodes.legsBack.style.transform = `rotate(${(-legSwing).toFixed(1)}deg)`;
    }
    if (catNodes.pawFr) {
      catNodes.pawFr.style.transform = `rotate(${pawCross.toFixed(1)}deg)`;
    }
    if (catNodes.pawFl) {
      catNodes.pawFl.style.transform = `rotate(${(-pawCross).toFixed(1)}deg)`;
    }
    if (catNodes.pawBr) {
      catNodes.pawBr.style.transform = `rotate(${(-pawCross).toFixed(1)}deg)`;
    }
    if (catNodes.pawBl) {
      catNodes.pawBl.style.transform = `rotate(${pawCross.toFixed(1)}deg)`;
    }
    if (catNodes.tail) {
      catNodes.tail.style.transform = `rotate(${tailSwing.toFixed(1)}deg)`;
    }

    catLastActivityTs = now;
    return true;
  }

  function tick(now) {
    rafId = null;
    if (!active || document.hidden) return;

    const dt =
      catLastTickTs > 0 ? Math.min(0.05, Math.max(0.001, (now - catLastTickTs) / 1000)) : 1 / 60;
    catLastTickTs = now;

    let keepRunning = false;
    const dialogOpen = hasAnyOpenDialog();

    // 0. 小雪風白貓夥伴追逐物理（停穩超過 0.3s 自動停機 rAF，移交純 CSS 待機動畫）
    if (updateCatCompanion(now, dt, dialogOpen)) {
      keepRunning = true;
    }

    // 1. 游標 1:1 零延遲指尖貼合 + 時間衰減流光絲帶（逐段獨立線寬與透明度）
    if (pointerVisible && !dialogOpen) {
      dom.fxCursorSvg.style.transform = `translate3d(${pointerX.toFixed(1)}px, ${pointerY.toFixed(1)}px, 0)`;

      // 依壽命 220ms 自然清除過期點
      while (trailPoints.length > 0 && now - trailPoints[0].bornTs > TRAIL_TTL_MS) {
        trailPoints.shift();
      }

      const ptCount = trailPoints.length;
      if (ptCount >= 2) {
        keepRunning = true;
        const segCount = ptCount - 1;
        for (let i = 0; i < TRAIL_SEGMENTS; i += 1) {
          const seg = trailSegmentEls[i];
          if (i < segCount) {
            const p0 = trailPoints[i];
            const p1 = trailPoints[i + 1];
            const orderFrac = (i + 1) / segCount; // 尾部接近 0 -> 指尖為 1
            const lifeFrac = Math.max(0, 1 - (now - p1.bornTs) / TRAIL_TTL_MS);
            const weight = orderFrac * lifeFrac;

            seg.setAttribute('x1', p0.x.toFixed(1));
            seg.setAttribute('y1', p0.y.toFixed(1));
            seg.setAttribute('x2', p1.x.toFixed(1));
            seg.setAttribute('y2', p1.y.toFixed(1));
            seg.setAttribute('stroke-width', (0.5 + weight * 2.9).toFixed(2));
            seg.setAttribute('opacity', (weight * 0.78).toFixed(2));
          } else {
            seg.setAttribute('opacity', '0');
          }
        }
      } else {
        for (const seg of trailSegmentEls) {
          seg.setAttribute('opacity', '0');
        }
        if (ptCount === 1) keepRunning = true;
      }

      // 沿軌跡輕微飄散的微型四角星塵
      for (const spk of trailSparkles) {
        if (!spk.active) continue;
        const t = (now - spk.bornTs) / spk.ttl;
        if (t >= 1) {
          spk.active = false;
          spk.el.setAttribute('opacity', '0');
          continue;
        }
        keepRunning = true;
        const ease = 1 - (1 - t) * (1 - t);
        const sx = spk.x + spk.vx * ease;
        const sy = spk.y + spk.vy * ease;
        const rot = spk.rot + spk.rotSpeed * t;
        const sc = spk.scale * (1 - t * 0.6);
        spk.el.setAttribute(
          'transform',
          `translate(${sx.toFixed(1)} ${sy.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${sc.toFixed(2)})`
        );
        spk.el.setAttribute('opacity', ((1 - t) * 0.75).toFixed(2));
      }
    } else if (trailPoints.length > 0) {
      clearTrail();
    }

    // 2. 3 層次複合純 SVG 點擊煙火（中心閃星 + 雙環錯時波紋 + 16 顆多型態物理微粒）
    for (const slot of burstSlots) {
      if (!slot.active) continue;
      const elapsed = now - slot.startTs;
      const t = elapsed / slot.duration;
      if (t >= 1) {
        slot.active = false;
        slot.group.setAttribute('opacity', '0');
        continue;
      }
      keepRunning = true;

      const cx = slot.cx;
      const cy = slot.cy;

      // Layer 1: 中心閃光四角星（0.16s 急爆縮滅）
      const flashT = elapsed / 160;
      if (flashT < 1) {
        const flashScale = flashT < 0.35 ? 0.35 + (flashT / 0.35) * 1.15 : 1.5 * (1 - (flashT - 0.35) / 0.65);
        const flashRot = flashT * 45;
        slot.flashStar.setAttribute(
          'transform',
          `translate(${cx.toFixed(1)} ${cy.toFixed(1)}) rotate(${flashRot.toFixed(1)}) scale(${Math.max(0.05, flashScale).toFixed(2)})`
        );
        slot.flashStar.setAttribute('opacity', (1 - flashT).toFixed(2));
      } else {
        slot.flashStar.setAttribute('opacity', '0');
      }

      // Layer 2a: 內環實線快速擴散（4px -> 38px，0..360ms）
      const innerT = elapsed / 360;
      if (innerT < 1) {
        const ie = 1 - Math.pow(1 - innerT, 3);
        slot.innerRing.setAttribute('r', (4 + ie * 34).toFixed(1));
        slot.innerRing.setAttribute('stroke-width', (2.1 * (1 - innerT * 0.65)).toFixed(2));
        slot.innerRing.setAttribute('opacity', ((1 - innerT) * 0.82).toFixed(2));
      } else {
        slot.innerRing.setAttribute('opacity', '0');
      }

      // Layer 2b: 外環細虛線延遲 65ms 旋轉擴散（8px -> 58px，65..580ms）
      const outerElapsed = elapsed - 65;
      const outerT = outerElapsed / 515;
      if (outerT > 0 && outerT < 1) {
        const oe = 1 - Math.pow(1 - outerT, 3);
        const oRot = oe * 75;
        slot.outerRing.setAttribute('r', (8 + oe * 50).toFixed(1));
        slot.outerRing.setAttribute('transform', `rotate(${oRot.toFixed(1)} ${cx.toFixed(1)} ${cy.toFixed(1)})`);
        slot.outerRing.setAttribute('opacity', ((1 - outerT) * 0.65).toFixed(2));
      } else {
        slot.outerRing.setAttribute('opacity', '0');
      }

      // Layer 3: 16 顆多型態物理微粒（急爆緩停 1-(1-t)^4 + 重力弧線 + 末段 twinkle）
      const easeBurst = 1 - Math.pow(1 - t, 4);
      const fadeBase = Math.max(0, 1 - Math.pow(t, 1.45));

      // 3a: 4 條徑向細長煙火光絲（先拉長後縮滅）
      const streakT = Math.min(1, elapsed / 460);
      if (streakT < 1) {
        const headEase = 1 - Math.pow(1 - streakT, 4);
        const tailEase = 1 - Math.pow(1 - Math.max(0, streakT - 0.16) / 0.84, 3);
        const sAlpha = Math.max(0, 1 - streakT);
        for (const st of slot.streaks) {
          const cos = Math.cos(st.angle);
          const sin = Math.sin(st.angle);
          const headDist = st.dist * headEase;
          const tailDist = Math.max(0, st.dist * tailEase - st.len * (1 - streakT));
          st.el.setAttribute('x1', (cx + cos * tailDist).toFixed(1));
          st.el.setAttribute('y1', (cy + sin * tailDist).toFixed(1));
          st.el.setAttribute('x2', (cx + cos * headDist).toFixed(1));
          st.el.setAttribute('y2', (cy + sin * headDist).toFixed(1));
          st.el.setAttribute('stroke-width', (2.1 * (1 - streakT * 0.55)).toFixed(2));
          st.el.setAttribute('opacity', (sAlpha * 0.92).toFixed(2));
        }
      } else {
        for (const st of slot.streaks) st.el.setAttribute('opacity', '0');
      }

      // 3b: 4 顆銳利四角星芒
      for (const star of slot.stars) {
        const px = cx + Math.cos(star.angle) * star.dist * easeBurst;
        const py = cy + Math.sin(star.angle) * star.dist * easeBurst + t * t * star.gravity;
        const rot = star.rotStart + star.rotDelta * easeBurst;
        const sc = star.scale * (1 - t * 0.48);
        const twinkle = t > 0.5 ? 0.68 + 0.32 * Math.sin(t * 28 + star.phase) : 1;
        star.el.setAttribute(
          'transform',
          `translate(${px.toFixed(1)} ${py.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${sc.toFixed(2)})`
        );
        star.el.setAttribute('opacity', (fadeBase * twinkle * 0.96).toFixed(2));
      }

      // 3c: 4 顆空心細菱形框
      for (const dm of slot.diamonds) {
        const px = cx + Math.cos(dm.angle) * dm.dist * easeBurst;
        const py = cy + Math.sin(dm.angle) * dm.dist * easeBurst + t * t * dm.gravity;
        const rot = dm.rotStart + dm.rotDelta * easeBurst;
        const sc = dm.scale * (1 - t * 0.42);
        const twinkle = t > 0.55 ? 0.72 + 0.28 * Math.sin(t * 24 + dm.phase) : 1;
        dm.el.setAttribute(
          'transform',
          `translate(${px.toFixed(1)} ${py.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${sc.toFixed(2)})`
        );
        dm.el.setAttribute('opacity', (fadeBase * twinkle * 0.88).toFixed(2));
      }

      // 3d: 4 顆高光小圓點（近圈碎星）
      for (const dt of slot.dots) {
        const px = cx + Math.cos(dt.angle) * dt.dist * easeBurst;
        const py = cy + Math.sin(dt.angle) * dt.dist * easeBurst + t * t * dt.gravity;
        const twinkle = t > 0.45 ? 0.65 + 0.35 * Math.sin(t * 32 + dt.phase) : 1;
        dt.el.setAttribute('cx', px.toFixed(1));
        dt.el.setAttribute('cy', py.toFixed(1));
        dt.el.setAttribute('r', Math.max(0.5, dt.baseR * (1 - t * 0.55)).toFixed(2));
        dt.el.setAttribute('opacity', (fadeBase * twinkle * 0.94).toFixed(2));
      }
    }

    if (keepRunning) {
      rafId = requestAnimationFrame(tick);
    }
  }

  function handlePointerMove(event) {
    if (!active || event.pointerType !== 'mouse') return;
    if (hasAnyOpenDialog()) {
      syncDialogCursorGuard();
      return;
    }

    const now = performance.now();
    pointerX = event.clientX;
    pointerY = event.clientY;

    if (!pointerVisible) {
      pointerVisible = true;
      lastSparkleX = pointerX;
      lastSparkleY = pointerY;
      dom.fxCursorSvg?.classList.add('is-visible');
    }
    catLastActivityTs = now;

    // 游標本身 1:1 零延遲立即貼合指尖真實座標
    dom.fxCursorSvg.style.transform = `translate3d(${pointerX.toFixed(1)}px, ${pointerY.toFixed(1)}px, 0)`;

    // 軌跡 100% 精準錨定指尖真實座標 (pointerX, pointerY)
    const lastPt = trailPoints[trailPoints.length - 1];
    if (!lastPt || Math.hypot(pointerX - lastPt.x, pointerY - lastPt.y) >= 3) {
      trailPoints.push({ x: pointerX, y: pointerY, bornTs: now });
      if (trailPoints.length > MAX_TRAIL_POINTS) {
        trailPoints.shift();
      }
    }

    // 沿軌跡每移動約 30px 隨機輕微飄散 1 顆微型四角星塵
    if (Math.hypot(pointerX - lastSparkleX, pointerY - lastSparkleY) >= 30) {
      lastSparkleX = pointerX;
      lastSparkleY = pointerY;
      spawnTrailSparkle(pointerX, pointerY, now);
    }

    updateHoverState(event.target);
    ensureLoop();
  }

  function handlePointerDown(event) {
    if (!active || event.button !== 0) return;
    if (event.pointerType === 'mouse' && !hasAnyOpenDialog()) {
      dom.fxCursorSvg?.classList.add('is-pressing');
      const semantic = detectClickSemantic(event.target);
      spawnClickBurst(event.clientX, event.clientY, semantic);
      catLastActivityTs = performance.now();
      triggerCatReaction(semantic === 'lucky' ? 'star' : 'heart', { hop: true });
    }
  }

  function handlePointerUp() {
    dom.fxCursorSvg?.classList.remove('is-pressing');
  }

  function handleMouseLeave() {
    pointerVisible = false;
    dom.fxCursorSvg?.classList.remove('is-visible', 'is-pressing', 'is-text-input');
    hideCatCompanion({ resetPosition: false });
    clearTrail();
  }

  function applyState() {
    buildPoolsOnce();
    const shouldRun = canRunMotionFx();
    active = shouldRun;

    document.documentElement.dataset.fx = state.fxEnabled ? 'on' : 'off';
    document.body.classList.toggle('fx-enabled', shouldRun);
    document.body.classList.toggle('fx-cursor-active', shouldRun);

    if (dom.fxToggleBtn) {
      dom.fxToggleBtn.classList.toggle('is-active', state.fxEnabled);
      dom.fxToggleBtn.setAttribute('aria-pressed', String(state.fxEnabled));
    }

    if (!shouldRun) {
      pointerVisible = false;
      dom.fxCursorSvg?.classList.remove(
        'is-visible',
        'is-hovering',
        'is-hovering-lucky',
        'is-hovering-steamdb',
        'is-hovering-emerald',
        'is-pressing',
        'is-text-input'
      );
      hideCatCompanion({ resetPosition: true });
      clearTrail();
      clearBursts();
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
    }
    syncDialogCursorGuard();
  }

  function bind() {
    buildPoolsOnce();
    window.addEventListener('resize', syncViewportBox, { passive: true });
    document.addEventListener('pointermove', handlePointerMove, { passive: true });
    document.addEventListener('pointerdown', handlePointerDown, { passive: true });
    document.addEventListener('pointerup', handlePointerUp, { passive: true });
    document.addEventListener('mouseleave', handleMouseLeave);
    window.addEventListener('blur', handleMouseLeave);

    document.addEventListener('visibilitychange', () => {
      document.documentElement.classList.toggle('is-tab-hidden', document.hidden);
      if (document.hidden && rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
    });

    if (reducedMotionQuery?.addEventListener) {
      reducedMotionQuery.addEventListener('change', applyState);
    }
    if (coarsePointerQuery?.addEventListener) {
      coarsePointerQuery.addEventListener('change', applyState);
    }

    applyState();
  }

  return { bind, applyState, canRunMotionFx };
})();

/* ==========================================================================
   幸運挑選慶祝 SVG 星芒粒子（於 <dialog> 內部頂層渲染，不受 top-layer 遮擋）
   ========================================================================== */

let luckyConfettiRaf = null;

function clearLuckyCelebration() {
  if (luckyConfettiRaf !== null) {
    cancelAnimationFrame(luckyConfettiRaf);
    luckyConfettiRaf = null;
  }
  dom.luckyConfettiSvg?.replaceChildren();
}

function triggerLuckyCelebration() {
  clearLuckyCelebration();
  if (!state.fxEnabled || Boolean(reducedMotionQuery?.matches)) return;
  const svg = dom.luckyConfettiSvg;
  if (!svg) return;

  const colors = ['#f59e0b', '#fbbf24', '#10b981', '#38bdf8', '#818cf8', '#f472b6'];
  const starD = 'M0 -8 L2.2 -2.2 L8 0 L2.2 2.2 L0 8 L-2.2 2.2 L-8 0 L-2.2 -2.2 Z';
  const diamondD = 'M0 -6.5 L5 0 L0 6.5 L-5 0 Z';

  const cx = 300;
  const cy = 190;
  const particles = [];
  const frag = document.createDocumentFragment();

  const halo = svgEl('circle', {
    cx,
    cy,
    r: 12,
    fill: 'none',
    stroke: '#fbbf24',
    'stroke-width': 3,
    opacity: 0.9,
  });
  frag.append(halo);

  for (let i = 0; i < 18; i += 1) {
    const angle = (Math.PI * 2 * i) / 18 + (Math.random() - 0.5) * 0.25;
    const speed = 110 + Math.random() * 140;
    const node = svgEl('path', {
      d: i % 2 === 0 ? starD : diamondD,
      fill: colors[i % colors.length],
      opacity: 0,
    });
    frag.append(node);
    particles.push({
      el: node,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 45,
      rotStart: Math.random() * 180,
      rotSpeed: (Math.random() > 0.5 ? 1 : -1) * (140 + Math.random() * 180),
      scale: 0.7 + Math.random() * 0.65,
    });
  }

  svg.replaceChildren(frag);
  const startTs = performance.now();
  const duration = 880;

  function step(now) {
    const t = (now - startTs) / duration;
    if (t >= 1) {
      clearLuckyCelebration();
      return;
    }
    const ease = 1 - (1 - t) * (1 - t);
    const alpha = Math.max(0, 1 - Math.pow(t, 1.5));

    halo.setAttribute('r', (16 + ease * 190).toFixed(1));
    halo.setAttribute('opacity', (alpha * 0.65).toFixed(2));
    halo.setAttribute('stroke-width', (3.2 * (1 - t * 0.7)).toFixed(2));

    for (const p of particles) {
      const px = cx + p.vx * ease;
      const py = cy + p.vy * ease + t * t * 95;
      const rot = p.rotStart + p.rotSpeed * t;
      const sc = p.scale * (1 - t * 0.45);
      p.el.setAttribute(
        'transform',
        `translate(${px.toFixed(1)} ${py.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${sc.toFixed(2)})`
      );
      p.el.setAttribute('opacity', alpha.toFixed(2));
    }
    luckyConfettiRaf = requestAnimationFrame(step);
  }

  luckyConfettiRaf = requestAnimationFrame(step);
}

/* ==========================================================================
   主題切換、基準幣別切換、進階抽屜開合與分頁
   ========================================================================== */

function applyTheme(choice) {
  const valid = ['auto', 'light', 'dark'].includes(choice) ? choice : 'auto';
  state.theme = valid;
  writeStorage(STORAGE_KEYS.theme, valid);

  if (valid === 'auto') {
    delete document.documentElement.dataset.theme;
  } else {
    document.documentElement.dataset.theme = valid;
  }

  for (const btn of dom.themeButtons) {
    const active = btn.dataset.themeChoice === valid;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-pressed', String(active));
  }
}

function applyDisplayCurrency(currency) {
  const valid = currency === 'TWD' ? 'TWD' : 'USD';
  state.displayCurrency = valid;
  writeStorage(STORAGE_KEYS.displayCurrency, valid);

  for (const btn of dom.displayCurrencyButtons) {
    const active = btn.dataset.displayCurrency === valid;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-pressed', String(active));
  }

  const hasTwdRate = toFiniteNumber(state.meta?.twd_rate) > 0;
  dom.baseColLabel.textContent = valid === 'TWD' && hasTwdRate ? '折合 TWD' : '折合 USD';
  dom.matrixBaseCol.textContent = valid === 'TWD' && hasTwdRate ? '折合 TWD / USD' : '折合 USD';

  if (state.lastResponse) {
    renderTableRows(state.lastResponse.items || []);
  }
  if (state.currentDetail && dom.detailDialog.open) {
    renderDetailMatrix();
  }
  if (state.currentLuckyItem && dom.luckyDialog.open) {
    renderLuckyResultCard(state.currentLuckyItem);
  }
}

function applyAdvancedDrawerState(isOpen) {
  state.advancedOpen = Boolean(isOpen);
  writeStorage(STORAGE_KEYS.advancedOpen, state.advancedOpen ? '1' : '0');
  dom.advancedDrawer.hidden = !state.advancedOpen;
  dom.toggleAdvancedBtn.setAttribute('aria-expanded', String(state.advancedOpen));
}

function applyAdvancedTab(tabName) {
  const valid = tabName === 'vpn' ? 'vpn' : 'categories';
  state.advTab = valid;
  const isCat = valid === 'categories';
  dom.advTabCategories.classList.toggle('is-active', isCat);
  dom.advTabCategories.setAttribute('aria-selected', String(isCat));
  dom.advTabVpn.classList.toggle('is-active', !isCat);
  dom.advTabVpn.setAttribute('aria-selected', String(!isCat));
  dom.advPanelCategories.hidden = !isCat;
  dom.advPanelVpn.hidden = isCat;
}

function applyContentType(nextType, shouldFetch = true) {
  const valid = ['all', 'game', 'dlc'].includes(nextType) ? nextType : 'all';
  state.filters.contentType = valid;
  for (const btn of dom.contentTypeButtons) {
    const active = btn.dataset.contentType === valid;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-pressed', String(active));
  }
  syncActiveFiltersUi();
  updateModeHintUi();
  if (shouldFetch) {
    state.page = 1;
    fetchGames();
  }
}

/* ==========================================================================
   4 組原生雙頭區間拉桿同步邏輯（比例 / USD / 好評率 / 15 檔非線性評論數）
   ========================================================================== */

function syncRatioSliderUi(activeThumb = null) {
  const minVal = Math.max(0, Math.min(RATIO_SLIDER_MAX, Math.round(state.filters.minRatioPct)));
  const maxVal = Math.max(minVal, Math.min(RATIO_SLIDER_MAX, Math.round(state.filters.maxRatioPct)));
  state.filters.minRatioPct = minVal;
  state.filters.maxRatioPct = maxVal;

  dom.ratioMinRange.value = String(minVal);
  dom.ratioMaxRange.value = String(maxVal);

  const minLabel = `${minVal}%`;
  const maxLabel = maxVal >= RATIO_SLIDER_MAX ? '不限' : `${maxVal}%`;
  dom.ratioMinRange.setAttribute('aria-valuetext', minLabel);
  dom.ratioMaxRange.setAttribute('aria-valuetext', maxLabel);
  dom.ratioRangeReadout.textContent = `${minLabel} — ${maxLabel}`;

  const startPct = (minVal / RATIO_SLIDER_MAX) * 100;
  const endPct = (maxVal / RATIO_SLIDER_MAX) * 100;
  dom.ratioDualRange.style.setProperty('--range-start', `${startPct.toFixed(2)}%`);
  dom.ratioDualRange.style.setProperty('--range-end', `${endPct.toFixed(2)}%`);

  const preferMinTop = activeThumb === 'min' || minVal > RATIO_SLIDER_MAX - 12;
  dom.ratioMinRange.classList.toggle('is-top-thumb', preferMinTop);
  dom.ratioMaxRange.classList.toggle('is-top-thumb', !preferMinTop);

  const presetKey = `${minVal},${maxVal}`;
  for (const chip of dom.ratioPresetChips) {
    chip.classList.toggle('is-active', chip.dataset.ratioPreset === presetKey);
  }
  syncActiveFiltersUi();
}

function syncUsdSliderUi(activeThumb = null) {
  const minVal = Math.max(0, Math.min(USD_SLIDER_MAX, Math.round(state.filters.minUsd)));
  const maxVal = Math.max(minVal, Math.min(USD_SLIDER_MAX, Math.round(state.filters.maxUsd)));
  state.filters.minUsd = minVal;
  state.filters.maxUsd = maxVal;

  dom.usdMinRange.value = String(minVal);
  dom.usdMaxRange.value = String(maxVal);

  const minLabel = `$${minVal}`;
  const maxLabel = maxVal >= USD_SLIDER_MAX ? '不限' : `$${maxVal}`;
  dom.usdMinRange.setAttribute('aria-valuetext', minLabel);
  dom.usdMaxRange.setAttribute('aria-valuetext', maxLabel);
  dom.usdRangeReadout.textContent = `${minLabel} — ${maxLabel}`;

  const startPct = (minVal / USD_SLIDER_MAX) * 100;
  const endPct = (maxVal / USD_SLIDER_MAX) * 100;
  dom.usdDualRange.style.setProperty('--range-start', `${startPct.toFixed(2)}%`);
  dom.usdDualRange.style.setProperty('--range-end', `${endPct.toFixed(2)}%`);

  const preferMinTop = activeThumb === 'min' || minVal > USD_SLIDER_MAX - 10;
  dom.usdMinRange.classList.toggle('is-top-thumb', preferMinTop);
  dom.usdMaxRange.classList.toggle('is-top-thumb', !preferMinTop);

  const presetKey = `${minVal},${maxVal}`;
  for (const chip of dom.usdPresetChips) {
    chip.classList.toggle('is-active', chip.dataset.usdPreset === presetKey);
  }
  syncActiveFiltersUi();
}

function syncPositiveSliderUi(activeThumb = null) {
  const minVal = Math.max(0, Math.min(POSITIVE_SLIDER_MAX, Math.round(state.filters.minPositivePct)));
  const maxVal = Math.max(minVal, Math.min(POSITIVE_SLIDER_MAX, Math.round(state.filters.maxPositivePct)));
  state.filters.minPositivePct = minVal;
  state.filters.maxPositivePct = maxVal;

  dom.positiveMinRange.value = String(minVal);
  dom.positiveMaxRange.value = String(maxVal);

  const minLabel = `${minVal}%`;
  const maxLabel = `${maxVal}%`;
  dom.positiveMinRange.setAttribute('aria-valuetext', minLabel);
  dom.positiveMaxRange.setAttribute('aria-valuetext', maxLabel);
  dom.positiveRangeReadout.textContent =
    minVal === 0 && maxVal === POSITIVE_SLIDER_MAX ? '全部（0% — 100%）' : `${minLabel} — ${maxLabel}`;

  const startPct = (minVal / POSITIVE_SLIDER_MAX) * 100;
  const endPct = (maxVal / POSITIVE_SLIDER_MAX) * 100;
  dom.positiveDualRange.style.setProperty('--range-start', `${startPct.toFixed(2)}%`);
  dom.positiveDualRange.style.setProperty('--range-end', `${endPct.toFixed(2)}%`);

  const preferMinTop = activeThumb === 'min' || minVal > POSITIVE_SLIDER_MAX - 10;
  dom.positiveMinRange.classList.toggle('is-top-thumb', preferMinTop);
  dom.positiveMaxRange.classList.toggle('is-top-thumb', !preferMinTop);

  const presetKey = `${minVal},${maxVal}`;
  for (const chip of dom.positivePresetChips) {
    chip.classList.toggle('is-active', chip.dataset.positivePreset === presetKey);
  }
  syncActiveFiltersUi();
}

function syncReviewsSliderUi(activeThumb = null) {
  const minIdx = Math.max(0, Math.min(REVIEW_SLIDER_MAX, Math.round(state.filters.minReviewsIdx)));
  const maxIdx = Math.max(minIdx, Math.min(REVIEW_SLIDER_MAX, Math.round(state.filters.maxReviewsIdx)));
  state.filters.minReviewsIdx = minIdx;
  state.filters.maxReviewsIdx = maxIdx;

  dom.reviewsMinRange.value = String(minIdx);
  dom.reviewsMaxRange.value = String(maxIdx);

  const minLabel = formatReviewStop(minIdx);
  const maxLabel = formatReviewStop(maxIdx);
  dom.reviewsMinRange.setAttribute(
    'aria-valuetext',
    REVIEW_STOPS[minIdx] === null ? '不限' : `${minLabel} 則評論`
  );
  dom.reviewsMaxRange.setAttribute(
    'aria-valuetext',
    REVIEW_STOPS[maxIdx] === null ? '不限' : `${maxLabel} 則評論`
  );
  dom.reviewsRangeReadout.textContent = `${minLabel} — ${maxLabel}`;

  const startPct = (minIdx / REVIEW_SLIDER_MAX) * 100;
  const endPct = (maxIdx / REVIEW_SLIDER_MAX) * 100;
  dom.reviewsDualRange.style.setProperty('--range-start', `${startPct.toFixed(2)}%`);
  dom.reviewsDualRange.style.setProperty('--range-end', `${endPct.toFixed(2)}%`);

  const preferMinTop = activeThumb === 'min' || minIdx >= REVIEW_SLIDER_MAX - 1;
  dom.reviewsMinRange.classList.toggle('is-top-thumb', preferMinTop);
  dom.reviewsMaxRange.classList.toggle('is-top-thumb', !preferMinTop);

  const presetKey = `${minIdx},${maxIdx}`;
  for (const chip of dom.reviewsPresetChips) {
    chip.classList.toggle('is-active', chip.dataset.reviewsPreset === presetKey);
  }
  syncActiveFiltersUi();
}

/* ==========================================================================
   進階篩選計數徽章 + 已啟用條件膠囊列（Active Filter Chips）
   ========================================================================== */

function computeAdvancedFilterCount() {
  let count = 0;
  if (state.filters.minRatioPct > 0 || state.filters.maxRatioPct < RATIO_SLIDER_MAX) count += 1;
  if (state.filters.minUsd > 0 || state.filters.maxUsd < USD_SLIDER_MAX) count += 1;
  if (state.filters.minPositivePct > 0 || state.filters.maxPositivePct < POSITIVE_SLIDER_MAX) {
    count += 1;
  }
  if (state.filters.minReviewsIdx > 0 || state.filters.maxReviewsIdx < REVIEW_SLIDER_MAX) {
    count += 1;
  }
  if (state.filters.excludeLockedSku) count += 1;
  if (state.filters.excludeThreeCurrency) count += 1;
  count += state.filters.tags.size;
  if (
    state.mode === 'multi' &&
    state.defaultSelectedSet.size > 0 &&
    !isUsingDefaultSelection()
  ) {
    count += 1;
  }
  return count;
}

function syncActiveFiltersUi() {
  // 1. 更新進階篩選按鈕計數徽章
  const advCount = computeAdvancedFilterCount();
  dom.advancedCountBadge.hidden = advCount <= 0;
  dom.advancedCountBadge.textContent = String(advCount);
  dom.toggleAdvancedBtn.classList.toggle('has-active-filters', advCount > 0);

  // 2. 建立所有作用中的條件膠囊
  const chips = [];
  const addChip = (label, onRemove) => {
    chips.push(
      el(
        'button',
        {
          type: 'button',
          className: 'active-chip',
          'data-tooltip': `點擊移除「${label}」篩選條件`,
          onClick: () => {
            glassTooltip.hide();
            onRemove();
            state.page = 1;
            fetchGames();
          },
        },
        el('span', { text: label }),
        el(
          'span',
          { className: 'active-chip-close', 'aria-hidden': 'true' },
          svgIcon('ig-icon-close', { width: 10, height: 10 })
        )
      )
    );
  };

  if (state.filters.contentType === 'game') {
    addChip('僅本體', () => applyContentType('all', false));
  } else if (state.filters.contentType === 'dlc') {
    addChip('僅 DLC', () => applyContentType('all', false));
  }

  if (state.filters.highRated) {
    addChip('高評價推薦', () => {
      state.filters.highRated = false;
      syncHighRatedUi();
    });
  }

  if (state.filters.onSale) {
    addChip('特價中', () => {
      state.filters.onSale = false;
      dom.filterOnSale.checked = false;
      syncActiveFiltersUi();
    });
  }

  if (state.filters.steamOnly) {
    addChip('僅 Steam Key', () => {
      state.filters.steamOnly = false;
      dom.filterSteamOnly.checked = false;
      syncActiveFiltersUi();
    });
  }

  if (state.filters.twOnly) {
    addChip('台灣可售', () => {
      state.filters.twOnly = false;
      dom.filterTwOnly.checked = false;
      syncActiveFiltersUi();
    });
  }

  if (state.filters.minRatioPct > 0 || state.filters.maxRatioPct < RATIO_SLIDER_MAX) {
    const maxTxt = state.filters.maxRatioPct >= RATIO_SLIDER_MAX ? '不限' : `${state.filters.maxRatioPct}%`;
    addChip(`比例 ${state.filters.minRatioPct}%–${maxTxt}`, () => {
      state.filters.minRatioPct = 0;
      state.filters.maxRatioPct = RATIO_SLIDER_MAX;
      syncRatioSliderUi();
    });
  }

  if (state.filters.minUsd > 0 || state.filters.maxUsd < USD_SLIDER_MAX) {
    const maxTxt = state.filters.maxUsd >= USD_SLIDER_MAX ? '不限' : `$${state.filters.maxUsd}`;
    addChip(`美區 $${state.filters.minUsd}–${maxTxt}`, () => {
      state.filters.minUsd = 0;
      state.filters.maxUsd = USD_SLIDER_MAX;
      syncUsdSliderUi();
    });
  }

  if (state.filters.minPositivePct > 0 || state.filters.maxPositivePct < POSITIVE_SLIDER_MAX) {
    addChip(`好評 ${state.filters.minPositivePct}%–${state.filters.maxPositivePct}%`, () => {
      state.filters.minPositivePct = 0;
      state.filters.maxPositivePct = POSITIVE_SLIDER_MAX;
      syncPositiveSliderUi();
    });
  }

  if (state.filters.minReviewsIdx > 0 || state.filters.maxReviewsIdx < REVIEW_SLIDER_MAX) {
    addChip(
      `評論 ${formatReviewStop(state.filters.minReviewsIdx)}–${formatReviewStop(state.filters.maxReviewsIdx)}`,
      () => {
        state.filters.minReviewsIdx = 0;
        state.filters.maxReviewsIdx = REVIEW_SLIDER_MAX;
        syncReviewsSliderUi();
      }
    );
  }

  if (state.filters.excludeLockedSku) {
    addChip('排除鎖區 SKU', () => {
      state.filters.excludeLockedSku = false;
      dom.filterExcludeLocked.checked = false;
      syncActiveFiltersUi();
    });
  }

  if (state.filters.excludeThreeCurrency) {
    addChip('排除純 3 幣別', () => {
      state.filters.excludeThreeCurrency = false;
      dom.filterExcludeThree.checked = false;
      syncActiveFiltersUi();
    });
  }

  for (const tagId of state.filters.tags) {
    const cat = state.categoryMap.get(tagId);
    const label = cat ? cat.name : `類型 #${tagId}`;
    addChip(label, () => {
      state.filters.tags.delete(tagId);
      renderCategoryPills();
      syncActiveFiltersUi();
      updateModeHintUi();
    });
  }

  if (
    state.mode === 'multi' &&
    state.defaultSelectedSet.size > 0 &&
    !isUsingDefaultSelection()
  ) {
    const curCount = state.selectedCurrencies.size;
    addChip(`自訂 VPN（${curCount} 幣別）`, () => {
      state.selectedCurrencies = new Set(state.defaultSelectedSet);
      persistSelectedCurrencies();
      renderVpnCurrencyGrids();
    });
  }

  if (chips.length > 0) {
    dom.activeFiltersList.replaceChildren(...chips);
    dom.activeFiltersBar.hidden = false;
  } else {
    dom.activeFiltersList.replaceChildren();
    dom.activeFiltersBar.hidden = true;
  }
}

/* ==========================================================================
   類型分類（SVG 圖示膠囊列）
   ========================================================================== */

function toggleCategoryTag(tagId, { shouldFetch = true } = {}) {
  const numId = Number(tagId);
  if (!Number.isInteger(numId) || numId <= 0) return;

  if (state.filters.tags.has(numId)) {
    state.filters.tags.delete(numId);
  } else {
    state.filters.tags.add(numId);
  }

  renderCategoryPills();
  syncActiveFiltersUi();
  updateModeHintUi();

  if (shouldFetch) {
    state.page = 1;
    fetchGames();
  }
}

function renderCategoryPills() {
  const categories = state.categories;
  const selectedCount = state.filters.tags.size;
  dom.categorySelectedBadge.hidden = selectedCount === 0;
  dom.categorySelectedBadge.textContent = String(selectedCount);
  dom.clearCategoriesBtn.hidden = selectedCount === 0;

  if (!Array.isArray(categories) || categories.length === 0) {
    dom.categoryPills.replaceChildren(
      el('span', { className: 'region-code-empty', text: '尚無 Steam 類型分類資料' })
    );
    dom.toggleMoreCategoriesBtn.hidden = true;
    return;
  }

  const hasMore = categories.length > CATEGORY_COLLAPSE_LIMIT;
  dom.toggleMoreCategoriesBtn.hidden = !hasMore;
  dom.toggleMoreCategoriesBtn.setAttribute('aria-expanded', String(state.categoriesExpanded));
  dom.toggleMoreCategoriesLabel.textContent = state.categoriesExpanded
    ? '收合分類'
    : `展開更多分類（共 ${categories.length} 類）`;

  const visibleList = state.categoriesExpanded
    ? categories
    : categories.filter(
        (cat, idx) => idx < CATEGORY_COLLAPSE_LIMIT || state.filters.tags.has(Number(cat.tag_id))
      );

  const frag = document.createDocumentFragment();
  for (const cat of visibleList) {
    const tagId = Number(cat.tag_id);
    const active = state.filters.tags.has(tagId);
    const symbolId = getCategorySymbolId(cat.icon);

    const btn = el(
      'button',
      {
        type: 'button',
        className: `cat-pill${active ? ' is-active' : ''}`,
        'aria-pressed': String(active),
        dataset: { tagId: String(tagId) },
        'data-tooltip': `${cat.name}（收錄 ${formatInt(cat.count)} 款遊戲，可多選交集篩選）`,
        onClick: () => toggleCategoryTag(tagId),
      },
      svgIcon(symbolId, { width: 14, height: 14 }),
      el('span', { text: cat.name }),
      el('span', { className: 'cat-pill-count num', text: formatInt(cat.count) })
    );
    frag.append(btn);
  }

  dom.categoryPills.replaceChildren(frag);
}

/* ==========================================================================
   高評價推薦與排序 UI 同步
   ========================================================================== */

function syncHighRatedUi() {
  const active = state.filters.highRated;
  dom.filterHighRatedBtn.classList.toggle('is-active', active);
  dom.filterHighRatedBtn.setAttribute('aria-pressed', String(active));
  dom.statHighRatedCard.classList.toggle('is-active', active);
  syncActiveFiltersUi();
}

function syncSortIndicatorsUi() {
  const isValueSort = state.sort === 'value_score';
  dom.sortValueScoreBtn.classList.toggle('is-active', isValueSort);
  dom.sortValueScoreBtn.setAttribute('aria-pressed', String(isValueSort));
  dom.valueSortPill.hidden = !isValueSort;

  const combo = `${state.sort}:${state.order}`;
  const matchingOption = Array.from(dom.quickSortSelect.options).find(
    (opt) => opt.value === combo
  );
  if (matchingOption) {
    dom.quickSortSelect.value = combo;
  } else {
    const fallbackOpt = Array.from(dom.quickSortSelect.options).find((opt) =>
      opt.value.startsWith(`${state.sort}:`)
    );
    if (fallbackOpt) dom.quickSortSelect.value = fallbackOpt.value;
  }
}

/* ==========================================================================
   多區幣別選取狀態管理（含預設快速路徑與 localStorage）
   ========================================================================== */

function isUsingDefaultSelection() {
  if (state.selectedCurrencies.size !== state.defaultSelectedSet.size) return false;
  for (const code of state.defaultSelectedSet) {
    if (!state.selectedCurrencies.has(code)) return false;
  }
  return true;
}

function persistSelectedCurrencies() {
  if (isUsingDefaultSelection()) {
    writeStorage(STORAGE_KEYS.selectedCurrencies, null);
  } else {
    const sorted = Array.from(state.selectedCurrencies).sort();
    writeStorage(STORAGE_KEYS.selectedCurrencies, JSON.stringify(sorted));
  }
}

function loadSavedCurrenciesFromStorage() {
  const raw = readStorage(STORAGE_KEYS.selectedCurrencies, null);
  if (raw === null) {
    state.selectedCurrencies = new Set(state.defaultSelectedSet);
    return;
  }
  try {
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      const validSet = new Set();
      for (const code of parsed) {
        const upper = String(code).toUpperCase();
        if (state.currencyMap.has(upper)) {
          validSet.add(upper);
        }
      }
      state.selectedCurrencies = validSet;
      return;
    }
  } catch {
    // 損毀資料則回退預設
  }
  state.selectedCurrencies = new Set(state.defaultSelectedSet);
}

function updateSelectionSummaryUi() {
  const count = state.selectedCurrencies.size;
  const hasRub = state.selectedCurrencies.has('RUB');
  const isDefault = isUsingDefaultSelection();

  if (count === 0) {
    dom.currencySelectionSummary.textContent = '未選擇任何幣別';
  } else if (isDefault) {
    dom.currencySelectionSummary.textContent = `預設主力區（${count} 區，不含 RUB）`;
  } else {
    dom.currencySelectionSummary.textContent = `自訂已選 ${count} 種幣別（${hasRub ? '含 RUB' : '不含 RUB'}）`;
  }

  dom.vpnEmptyWarning.hidden = count > 0;
  dom.presetAddRub.classList.toggle('is-active', hasRub);
  if (hasRub) {
    dom.presetAddRub.replaceChildren(
      svgIcon('ig-icon-check', { width: 13, height: 13 }),
      el('span', { text: '已加入 RUB' })
    );
  } else {
    dom.presetAddRub.replaceChildren(el('span', { text: '加入 RUB' }));
  }

  const isEmptyMulti = state.mode === 'multi' && count === 0;
  dom.exportCsvBtn.disabled = isEmptyMulti;

  let majorSelected = 0;
  let majorTotal = 0;
  let otherSelected = 0;
  let otherTotal = 0;

  for (const item of state.currencies) {
    const checked = state.selectedCurrencies.has(item.currency);
    if (item.tier === 'major') {
      majorTotal += 1;
      if (checked) majorSelected += 1;
    } else {
      otherTotal += 1;
      if (checked) otherSelected += 1;
    }
  }

  dom.vpnMajorCount.textContent = `${majorSelected} / ${majorTotal}`;
  dom.vpnOtherCount.textContent = `${otherSelected} / ${otherTotal}`;
  syncActiveFiltersUi();
  updateModeHintUi();
}

function renderVpnCurrencyGrids() {
  const needle = state.vpnFilterText.trim().toLowerCase();
  const majorNodes = [];
  const otherNodes = [];

  for (const cur of state.currencies) {
    if (needle) {
      const codeMatch = cur.currency.toLowerCase().includes(needle);
      const nameMatch = (cur.name_zh || '').toLowerCase().includes(needle);
      const countriesMatch = Array.isArray(cur.country_codes)
        ? cur.country_codes.some((cc) => String(cc).toLowerCase().includes(needle))
        : false;
      if (!codeMatch && !nameMatch && !countriesMatch) continue;
    }

    const checked = state.selectedCurrencies.has(cur.currency);
    const checkbox = el('input', {
      type: 'checkbox',
      checked,
      value: cur.currency,
    });

    checkbox.addEventListener('change', () => {
      if (checkbox.checked) {
        state.selectedCurrencies.add(cur.currency);
      } else {
        state.selectedCurrencies.delete(cur.currency);
      }
      labelNode.classList.toggle('is-checked', checkbox.checked);
      persistSelectedCurrencies();
      updateSelectionSummaryUi();
      state.page = 1;
      fetchGames();
    });

    const tags = [];
    if (cur.is_anomaly_fx) {
      tags.push(el('span', { className: 'currency-tag currency-tag-warn', text: '異常匯率' }));
    } else if (cur.currency === 'RUB') {
      tags.push(el('span', { className: 'currency-tag currency-tag-rub', text: '預設排除' }));
    }

    const tooltipParts = [`${cur.currency} ${cur.name_zh || ''}`.trim()];
    if (Array.isArray(cur.country_codes) && cur.country_codes.length > 0) {
      tooltipParts.push(`國碼：${cur.country_codes.join(', ')}`);
    }
    if (toFiniteNumber(cur.usd_rate) !== null) {
      tooltipParts.push(`1 USD = ${cur.usd_rate} ${cur.currency}`);
    } else {
      tooltipParts.push('匯率缺漏');
    }

    const labelNode = el(
      'label',
      {
        className: `currency-check${checked ? ' is-checked' : ''}`,
        'data-tooltip': tooltipParts.join('｜'),
      },
      checkbox,
      el('span', { className: 'currency-check-code', text: cur.currency }),
      el('span', { className: 'currency-check-name', text: cur.name_zh || cur.currency }),
      ...tags
    );

    if (cur.tier === 'major') {
      majorNodes.push(labelNode);
    } else {
      otherNodes.push(labelNode);
    }
  }

  dom.vpnMajorGrid.replaceChildren(
    ...(majorNodes.length
      ? majorNodes
      : [el('span', { className: 'region-code-empty', text: '沒有符合篩選的主力幣別' })])
  );
  dom.vpnOtherGrid.replaceChildren(
    ...(otherNodes.length
      ? otherNodes
      : [el('span', { className: 'region-code-empty', text: '沒有符合篩選的其他幣別' })])
  );

  updateSelectionSummaryUi();
}

function renderSingleCurrencyOptions() {
  const majorGroup = el('optgroup', { label: '主力 VPN 區' });
  const otherGroup = el('optgroup', { label: '其他地區幣別' });

  for (const cur of state.currencies) {
    const suffix = cur.is_anomaly_fx
      ? ' [異常匯率]'
      : cur.currency === 'RUB'
        ? ' [預設排除]'
        : '';
    const option = el('option', {
      value: cur.currency,
      text: `${cur.currency} — ${cur.name_zh || cur.currency}${suffix}`,
    });
    if (cur.tier === 'major') {
      majorGroup.append(option);
    } else {
      otherGroup.append(option);
    }
  }

  dom.singleCurrencySelect.replaceChildren(majorGroup, otherGroup);

  if (!state.currencyMap.has(state.singleCurrency)) {
    state.singleCurrency = state.currencyMap.has('UAH')
      ? 'UAH'
      : state.currencies[0]?.currency || 'UAH';
  }
  dom.singleCurrencySelect.value = state.singleCurrency;
  syncSingleQuickChips();
}

function syncSingleQuickChips() {
  for (const chip of dom.singleQuickChips) {
    const active = chip.dataset.singleCurrency === state.singleCurrency;
    chip.classList.toggle('is-active', active);
  }
}

function updateModeHintUi() {
  const extraParts = [];
  if (state.filters.contentType === 'game') extraParts.push('僅本體');
  if (state.filters.contentType === 'dlc') extraParts.push('僅 DLC');
  if (state.filters.highRated) extraParts.push('高評價');
  if (state.filters.tags.size > 0) extraParts.push(`${state.filters.tags.size} 類型`);
  const extraSuffix = extraParts.length > 0 ? ` · ${extraParts.join(' / ')}` : '';

  if (state.mode === 'multi') {
    dom.targetColLabel.textContent = '最低價區（當地價）';
    const baseText = isUsingDefaultSelection()
      ? '多區：預設主力（不含 RUB）'
      : `多區：已選 ${state.selectedCurrencies.size} 幣別`;
    dom.statModeHint.textContent = `${baseText}${extraSuffix}`;
  } else {
    const info = state.currencyMap.get(state.singleCurrency);
    const label = info ? `${info.currency} ${info.name_zh || ''}`.trim() : state.singleCurrency;
    dom.targetColLabel.textContent = `${state.singleCurrency} 區（當地價）`;
    dom.statModeHint.textContent = `單區：${label}${extraSuffix}`;
  }
}

function applyMode(mode, shouldFetch = true) {
  const valid = mode === 'single' ? 'single' : 'multi';
  state.mode = valid;
  writeStorage(STORAGE_KEYS.mode, valid);

  const isMulti = valid === 'multi';
  dom.tabMulti.classList.toggle('is-active', isMulti);
  dom.tabMulti.setAttribute('aria-selected', String(isMulti));
  dom.tabSingle.classList.toggle('is-active', !isMulti);
  dom.tabSingle.setAttribute('aria-selected', String(!isMulti));

  dom.singleCurrencyWrap.hidden = isMulti;
  dom.panelMulti.hidden = !isMulti;
  dom.panelSingle.hidden = isMulti;
  dom.advTabVpnLabel.textContent = isMulti ? '自訂 VPN 國家' : '熱門單區快捷';

  dom.exportCsvBtn.disabled = isMulti && state.selectedCurrencies.size === 0;
  syncActiveFiltersUi();
  updateModeHintUi();

  if (shouldFetch) {
    state.page = 1;
    fetchGames();
  }
}

/* ==========================================================================
   查詢參數組裝與 API 請求（v2.1 全新參數對接）
   ========================================================================== */

function buildFilterQueryParams({ includePagination = true, includeSort = true } = {}) {
  const params = new URLSearchParams();
  params.set('mode', state.mode);

  if (state.mode === 'single') {
    params.set('currency', state.singleCurrency);
  } else if (!isUsingDefaultSelection() && state.selectedCurrencies.size > 0) {
    params.set('currencies', Array.from(state.selectedCurrencies).sort().join(','));
  }

  if (state.filters.q.trim() !== '') {
    params.set('q', state.filters.q.trim());
  }

  if (state.filters.contentType !== 'all') {
    params.set('content_type', state.filters.contentType);
  }

  // 1. 佔美區比例雙頭區間
  if (state.filters.minRatioPct > 0) {
    params.set('min_ratio', (state.filters.minRatioPct / 100).toFixed(2));
  }
  if (state.filters.maxRatioPct < RATIO_SLIDER_MAX) {
    params.set('max_ratio', (state.filters.maxRatioPct / 100).toFixed(2));
  }

  // 2. 美區實價雙頭區間
  if (state.filters.minUsd > 0) {
    params.set('min_usd', String(state.filters.minUsd));
  }
  if (state.filters.maxUsd < USD_SLIDER_MAX) {
    params.set('max_usd', String(state.filters.maxUsd));
  }

  // 3. Steam 好評率雙頭區間
  if (state.filters.minPositivePct > 0) {
    params.set('min_positive_pct', String(state.filters.minPositivePct));
  }
  if (state.filters.maxPositivePct < POSITIVE_SLIDER_MAX) {
    params.set('max_positive_pct', String(state.filters.maxPositivePct));
  }

  // 4. Steam 評論數非線性雙頭區間
  const minRevVal = REVIEW_STOPS[state.filters.minReviewsIdx];
  const maxRevVal = REVIEW_STOPS[state.filters.maxReviewsIdx];
  if (minRevVal !== null && minRevVal > 0) {
    params.set('min_reviews', String(minRevVal));
  }
  if (maxRevVal !== null) {
    params.set('max_reviews', String(maxRevVal));
  }

  // 高評價推薦
  if (state.filters.highRated) {
    params.set('high_rated', '1');
  }

  // 類型分類多選 tag_id
  if (state.filters.tags.size > 0) {
    const sortedTags = Array.from(state.filters.tags).sort((a, b) => a - b);
    params.set('tags', sortedTags.join(','));
  }

  params.set('on_sale', state.filters.onSale ? '1' : '0');
  params.set('steam_only', state.filters.steamOnly ? '1' : '0');
  params.set('tw_only', state.filters.twOnly ? '1' : '0');
  params.set('exclude_locked_sku', state.filters.excludeLockedSku ? '1' : '0');
  params.set('exclude_three_currency', state.filters.excludeThreeCurrency ? '1' : '0');

  if (includeSort) {
    params.set('sort', state.sort);
    params.set('order', state.order);
  }

  if (includePagination) {
    params.set('page', String(state.page));
    params.set('page_size', String(state.pageSize));
  }

  return params;
}

function showErrorBanner(message) {
  dom.errorBannerText.textContent = message;
  dom.errorBanner.hidden = false;
}

function hideErrorBanner() {
  dom.errorBanner.hidden = true;
}

async function readApiErrorMessage(response, fallbackPrefix) {
  let detailMsg = `HTTP ${response.status}`;
  try {
    const errBody = await response.json();
    const apiMsg = errBody?.message || errBody?.error;
    if (apiMsg) detailMsg = String(apiMsg);
  } catch {
    // 維持 HTTP 狀態碼文字
  }
  return `${fallbackPrefix}：${detailMsg}`;
}

async function fetchMeta() {
  const response = await fetch('/api/meta', {
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) {
    throw new Error(await readApiErrorMessage(response, '無法讀取系統中繼資料'));
  }
  const data = await response.json();
  state.meta = data.meta || {};
  state.currencies = (Array.isArray(data.currencies) ? data.currencies : []).map((c) => ({
    ...c,
    currency: String(c.currency || '').toUpperCase(),
    default_selected: Boolean(c.default_selected),
    is_anomaly_fx: Boolean(c.is_anomaly_fx),
    country_codes: Array.isArray(c.country_codes) ? c.country_codes : [],
  }));
  state.categories = Array.isArray(data.categories) ? data.categories : [];
  state.categoryMap.clear();
  for (const cat of state.categories) {
    state.categoryMap.set(Number(cat.tag_id), cat);
  }

  state.currencyMap.clear();
  state.defaultSelectedSet.clear();

  for (const cur of state.currencies) {
    state.currencyMap.set(cur.currency, cur);
    if (cur.default_selected) {
      state.defaultSelectedSet.add(cur.currency);
    }
  }

  loadSavedCurrenciesFromStorage();
  renderMetaSummary();
  renderCategoryPills();
  renderVpnCurrencyGrids();
  renderSingleCurrencyOptions();
  applyDisplayCurrency(state.displayCurrency);
  applyMode(state.mode, false);
}

function renderMetaSummary() {
  const m = state.meta || {};
  const totalGames = toFiniteNumber(m.total_games);
  const multiGames = toFiniteNumber(m.multi_currency_games);
  const onSaleGames = toFiniteNumber(m.on_sale_games);
  const totalPrices = toFiniteNumber(m.total_prices);
  const steamEnriched = toFiniteNumber(m.steam_enriched_games);
  const highRatedGames = toFiniteNumber(m.high_rated_games);
  const catalogOnlyGames = toFiniteNumber(m.catalog_only_games);
  const baseGamesCount = toFiniteNumber(m.base_games_count);
  const dlcGamesCount = toFiniteNumber(m.dlc_games_count);
  const catalogRegions = Array.isArray(m.catalog_regions)
    ? m.catalog_regions.filter(Boolean).map(String)
    : [];
  const twdRate = toFiniteNumber(m.twd_rate);

  dom.statTotalGames.textContent = formatInt(totalGames);
  const totalSubParts = [];
  if (baseGamesCount !== null && dlcGamesCount !== null) {
    totalSubParts.push(`本體 ${formatInt(baseGamesCount)} · DLC ${formatInt(dlcGamesCount)}`);
  } else {
    totalSubParts.push(`價格紀錄 ${formatInt(totalPrices)} 筆`);
  }
  if (catalogOnlyGames && catalogOnlyGames > 0) {
    totalSubParts.push(`補錄 ${formatInt(catalogOnlyGames)}`);
  }
  dom.statTotalPrices.textContent = totalSubParts.join(' · ');

  dom.statMultiGames.textContent = formatInt(multiGames);
  if (totalGames && totalGames > 0 && multiGames !== null) {
    dom.statMultiRatio.textContent = `佔全站 ${((multiGames / totalGames) * 100).toFixed(1)}%`;
  } else {
    dom.statMultiRatio.textContent = '佔全站 —%';
  }
  dom.statOnSale.textContent = formatInt(onSaleGames);
  dom.statHighRated.textContent = highRatedGames !== null ? formatInt(highRatedGames) : '—';
  dom.statSteamEnriched.textContent =
    steamEnriched !== null ? `Steam 補齊 ${formatInt(steamEnriched)} 款` : '好評 ≥85% · 評論 ≥100';

  dom.fxRateValue.textContent =
    twdRate && twdRate > 0 ? `1 USD ≈ ${twdRate.toFixed(2)} TWD` : '1 USD ≈ — TWD';

  const parts = [];
  if (m.fetched_at) parts.push(`抓庫：${formatTimestamp(m.fetched_at)}`);
  if (m.fx_updated_at) parts.push(`匯率：${formatTimestamp(m.fx_updated_at)}`);
  if (m.steam_updated_at) parts.push(`Steam：${formatTimestamp(m.steam_updated_at)}`);
  if (catalogRegions.length > 0) parts.push(`商店補錄區：${catalogRegions.join(', ')}`);
  dom.metaTimestamps.textContent = parts.length ? parts.join(' ｜ ') : '本地資料庫已連線';

  if (m.rss_build_date) {
    dom.footerBuildInfo.textContent = `RSS 建立時間：${formatTimestamp(m.rss_build_date)}`;
  }
}

async function fetchGames({ scrollToTable = false } = {}) {
  if (state.mode === 'multi' && state.selectedCurrencies.size === 0) {
    if (state.gamesAbortController) {
      state.gamesAbortController.abort();
      state.gamesAbortController = null;
    }
    hideErrorBanner();
    state.lastResponse = { total: 0, page: 1, page_size: state.pageSize, total_pages: 0, items: [] };
    dom.statMatched.textContent = '0';
    renderEmptyTableState('尚未勾選任何目標幣別，請打開「進階篩選 → 自訂 VPN 國家」至少勾選 1 個幣別。');
    renderPagination(0, 1, state.pageSize, 0);
    return;
  }

  if (state.gamesAbortController) {
    state.gamesAbortController.abort();
  }
  const controller = new AbortController();
  state.gamesAbortController = controller;

  dom.tableLoadingPill.hidden = false;
  dom.priceTable.classList.add('is-loading');
  hideErrorBanner();

  const params = buildFilterQueryParams({ includePagination: true, includeSort: true });
  const url = `/api/games?${params.toString()}`;

  try {
    const response = await fetch(url, {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(await readApiErrorMessage(response, '查詢比價資料失敗'));
    }

    const data = await response.json();
    if (controller.signal.aborted) return;

    state.lastResponse = data;
    state.page = data.page || 1;
    dom.statMatched.textContent = formatInt(data.total);

    renderTableRows(Array.isArray(data.items) ? data.items : []);
    renderPagination(
      Number(data.total) || 0,
      Number(data.page) || 1,
      Number(data.page_size) || state.pageSize,
      Number(data.total_pages) || 0
    );

    if (scrollToTable) {
      dom.priceTable.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  } catch (err) {
    if (err.name === 'AbortError') return;
    showErrorBanner(err.message || '讀取比價清單時發生網路錯誤。');
    renderEmptyTableState('無法取得比價資料，請確認本機伺服器已啟動並點選「重試」。');
  } finally {
    if (state.gamesAbortController === controller) {
      dom.tableLoadingPill.hidden = true;
      dom.priceTable.classList.remove('is-loading');
    }
  }
}

/* ==========================================================================
   主比價表格渲染（10 欄、繁中譯名 + Steam 評價 + DLC/商店補錄徽章 + SteamDB 按鈕）
   ========================================================================== */

function renderEmptyTableState(message) {
  const box = el(
    'div',
    { className: 'empty-state-box' },
    svgIcon('ig-icon-empty-box', { width: 108, height: 81, className: 'empty-illustration' }),
    el('span', { text: message })
  );
  const row = el('tr', { className: 'state-row' }, el('td', { colspan: '10' }, box));
  dom.priceTbody.replaceChildren(row);
}

function populateThumbnail(wrap, imageUrl) {
  const safeImg = safeHttpUrl(imageUrl);
  const fallbackNode = () => svgIcon('ig-icon-thumb-fallback', { width: 22, height: 22 });

  if (safeImg) {
    const img = el('img', {
      className: 'game-thumb',
      src: safeImg,
      alt: '',
      loading: 'lazy',
      decoding: 'async',
      referrerpolicy: 'no-referrer',
    });
    img.addEventListener('error', () => {
      wrap.replaceChildren(fallbackNode());
    });
    wrap.replaceChildren(img);
  } else {
    wrap.replaceChildren(fallbackNode());
  }
}

function buildThumbnailNode(imageUrl, wrapClass) {
  const wrap = el('div', { className: wrapClass });
  populateThumbnail(wrap, imageUrl);
  return wrap;
}

function buildSteamReviewBadgeNode(item, { compact = true } = {}) {
  const pct = toFiniteNumber(item?.steam_positive_pct);
  const count = toFiniteNumber(item?.steam_review_count) || 0;
  const label = String(item?.steam_review_label || '').trim();

  if (pct === null || count <= 0) {
    return el('span', { className: 'price-sub', 'data-tooltip': '尚無 Steam 評價資料', text: '—' });
  }

  const tooltip = [
    label || 'Steam 玩家評價',
    `${Math.round(pct)}% 好評`,
    `${formatInt(count)} 則評論`,
  ].join(' · ');

  const badgeText = compact
    ? `${Math.round(pct)}% · ${formatCompactCount(count)}`
    : `${Math.round(pct)}% 好評（${formatInt(count)} 則評論）`;

  const badge = el(
    'span',
    {
      className: getReviewBadgeClass(pct),
      'data-tooltip': tooltip,
    },
    svgIcon('ig-icon-star', { width: 11, height: 11 }),
    el('span', { text: badgeText })
  );

  if (!compact) {
    return el(
      'div',
      { className: 'detail-steam-review' },
      badge,
      label ? el('span', { className: 'badge badge-neutral', text: label }) : null
    );
  }

  return el(
    'div',
    { className: 'review-stack' },
    badge,
    label ? el('span', { className: 'review-label-sub', 'data-tooltip': tooltip, text: label }) : null
  );
}

function buildBasePriceStack(usdVal) {
  const twdRate = toFiniteNumber(state.meta?.twd_rate);
  const usdNum = toFiniteNumber(usdVal);
  if (usdNum === null) {
    return el('span', { className: 'price-sub', text: '—' });
  }

  if (state.displayCurrency === 'TWD' && twdRate && twdRate > 0) {
    return el(
      'div',
      { className: 'price-stack num' },
      el('span', { className: 'price-main', text: formatTwdConverted(usdNum, twdRate) }),
      el('span', { className: 'price-sub', text: formatUsd(usdNum) })
    );
  }

  return el(
    'div',
    { className: 'price-stack num' },
    el('span', { className: 'price-main', text: formatUsd(usdNum) })
  );
}

function buildSavePriceStack(saveUsd) {
  const num = toFiniteNumber(saveUsd);
  const twdRate = toFiniteNumber(state.meta?.twd_rate);
  if (num === null) {
    return el('span', { className: 'price-sub', text: '—' });
  }

  const isPositive = num > 0.005;
  const isNegative = num < -0.005;
  const cls = isPositive ? 'save-positive' : isNegative ? 'save-negative' : 'price-sub';

  if (state.displayCurrency === 'TWD' && twdRate && twdRate > 0) {
    const twdAbs = formatTwdConverted(Math.abs(num), twdRate);
    const primaryText = isPositive ? `省 ${twdAbs}` : isNegative ? `+${twdAbs}` : 'NT$0';
    const subUsd = isPositive
      ? `(${formatUsd(num)})`
      : isNegative
        ? `(+${formatUsd(Math.abs(num))})`
        : '($0.00)';
    return el(
      'div',
      { className: 'price-stack num' },
      el('span', { className: cls, text: primaryText }),
      el('span', { className: 'price-sub', text: subUsd })
    );
  }

  const text = isPositive
    ? `省 ${formatUsd(num)}`
    : isNegative
      ? `+${formatUsd(Math.abs(num))}`
      : '$0.00';
  return el('span', { className: `${cls} num`, text });
}

function renderTableRows(items) {
  glassTooltip.hide();
  if (!items || items.length === 0) {
    renderEmptyTableState('找不到符合目前篩選條件的遊戲，建議放寬雙頭拉桿區間或移除部分已套用條件。');
    return;
  }

  const fragment = document.createDocumentFragment();

  for (const item of items) {
    const onSale = Boolean(item.on_sale);
    const twAvailable = Boolean(item.tw_available);
    const discountPct = toFiniteNumber(item.usd_discount_pct) || 0;
    const usdBase = toFiniteNumber(item.usd_base);
    const usdFinal = toFiniteNumber(item.usd_final);
    const targetBase = toFiniteNumber(item.target_base);
    const targetLocal = toFiniteNumber(item.target_local);
    const currencyCount = toFiniteNumber(item.currency_count);
    const drmLabel = formatDrmLabel(item.drm);
    const showZh = hasDistinctZhTitle(item);
    const primaryTitle = formatDisplayTitle(item);

    // 1. 遊戲資訊欄
    const badges = [];
    if (isDlcItem(item)) {
      badges.push(buildDlcBadgeNode(item));
    }
    if (drmLabel) {
      badges.push(el('span', { className: 'badge badge-drm', text: drmLabel }));
    }
    if (onSale) {
      const saleText = discountPct > 0 ? `特價 -${Math.round(discountPct)}%` : '特價中';
      badges.push(el('span', { className: 'badge badge-sale', text: saleText }));
    }
    const lockInfo = parseRegionLockHint(item.region_lock_hint);
    if (lockInfo.level === 'sku') {
      badges.push(
        el('span', {
          className: 'badge badge-lock',
          'data-tooltip': lockInfo.detailText,
          text: lockInfo.badgeText,
        })
      );
    } else if (lockInfo.level === 'restricted') {
      badges.push(
        el('span', {
          className: 'badge badge-neutral',
          'data-tooltip': lockInfo.detailText,
          text: lockInfo.badgeText,
        })
      );
    }
    if (item.data_source === 'catalog') {
      badges.push(
        el('span', {
          className: 'badge badge-catalog',
          'data-tooltip': '此商品未收錄於官方多幣別 RSS，僅含已透過 --catalog-region 掃描之區域價格',
          text: '商店補錄',
        })
      );
    } else if (currencyCount !== null && currencyCount <= 3) {
      badges.push(
        el('span', {
          className: 'badge badge-neutral',
          'data-tooltip': '此商品僅收錄 3 種以下幣別，無獨立區域定價',
          text: '3 幣別',
        })
      );
    }

    const titleBtn = el('button', {
      type: 'button',
      className: 'game-title-btn',
      text: primaryTitle,
      'data-tooltip': showZh ? `${primaryTitle}（${item.title}）— 點擊檢視完整跨區價格` : `${primaryTitle} — 點擊檢視完整跨區價格`,
      onClick: () => openGameDetail(item.id),
    });

    const sublineItems = [];
    if (item.publisher) {
      sublineItems.push(
        el('span', { className: 'game-publisher', 'data-tooltip': `發行商：${item.publisher}`, text: item.publisher })
      );
    }
    sublineItems.push(el('span', { className: 'num', text: `#${item.id}` }));

    const itemTags = Array.isArray(item.tags) ? item.tags.slice(0, 3) : [];
    const tagRow =
      itemTags.length > 0
        ? el(
            'div',
            { className: 'game-tags-inline' },
            ...itemTags.map((tg) => {
              const tid = Number(tg.id);
              const isSelected = state.filters.tags.has(tid);
              return el('button', {
                type: 'button',
                className: `tag-mini-btn${isSelected ? ' is-selected' : ''}`,
                'data-tooltip': `點擊篩選「${tg.name}」類型`,
                text: tg.name,
                onClick: () => toggleCategoryTag(tid),
              });
            })
          )
        : null;

    const gameCell = el(
      'td',
      { className: 'col-game' },
      el(
        'div',
        { className: 'game-cell' },
        buildThumbnailNode(item.image_url, 'game-thumb-wrap'),
        el(
          'div',
          { className: 'game-meta' },
          titleBtn,
          showZh ? el('span', { className: 'game-title-orig', text: item.title }) : null,
          el('div', { className: 'game-subline' }, ...sublineItems, ...badges),
          tagRow
        )
      )
    );

    // 2. Steam 評價欄
    const reviewCell = el('td', { className: 'col-num col-review' }, buildSteamReviewBadgeNode(item));

    // 3. 美區實價
    const usdChildren = [el('span', { className: 'price-main', text: formatUsd(usdFinal) })];
    if (usdBase !== null && usdFinal !== null && usdBase > usdFinal + 0.005) {
      usdChildren.push(el('span', { className: 'price-strike', text: formatUsd(usdBase) }));
    }
    const usdCell = el(
      'td',
      { className: 'col-num' },
      el('div', { className: 'price-stack num' }, ...usdChildren)
    );

    // 4. 美區折扣
    const discountCell = el(
      'td',
      { className: 'col-num num' },
      discountPct > 0
        ? el('span', { className: 'badge badge-sale num', text: `-${Math.round(discountPct)}%` })
        : el('span', { className: 'price-sub', text: '—' })
    );

    // 5. 目標／最低價區
    const targetCode = item.target_currency || '—';
    const targetInfo = state.currencyMap.get(targetCode);
    const targetTip = targetInfo ? `${targetCode} ${targetInfo.name_zh || ''}`.trim() : targetCode;
    const localPriceChildren = [
      el('span', {
        className: 'price-main num',
        text: formatLocalAmount(targetLocal, item.target_symbol, item.target_decimals, targetCode),
      }),
    ];
    if (targetBase !== null && targetLocal !== null && targetBase > targetLocal + 0.005) {
      localPriceChildren.push(
        el('span', {
          className: 'price-strike num',
          text: formatLocalAmount(targetBase, item.target_symbol, item.target_decimals, targetCode),
        })
      );
    }

    const targetCell = el(
      'td',
      { className: 'col-target' },
      el(
        'div',
        { className: 'target-cell' },
        el('span', { className: 'badge badge-currency', 'data-tooltip': targetTip, text: targetCode }),
        el('div', { className: 'price-stack price-stack-left' }, ...localPriceChildren)
      )
    );

    // 6. 折合基準價
    const baseCell = el('td', { className: 'col-num' }, buildBasePriceStack(item.target_usd));

    // 7. 佔美區 %
    const ratioCell = el(
      'td',
      { className: 'col-num' },
      el('span', {
        className: getRatioBadgeClass(item.ratio),
        text: formatRatioPercent(item.ratio),
      })
    );

    // 8. 省下金額
    const saveCell = el('td', { className: 'col-num' }, buildSavePriceStack(item.save_usd));

    // 9. 台區實價
    const twdFinal = toFiniteNumber(item.twd_final);
    const twdUsd = toFiniteNumber(item.twd_usd);
    let twdContent;
    if (!twAvailable) {
      twdContent = el(
        'div',
        { className: 'price-stack num' },
        el('span', { className: 'tw-banned', text: '台灣禁售' }),
        twdFinal !== null ? el('span', { className: 'price-sub', text: formatTwdExact(twdFinal) }) : null
      );
    } else if (twdFinal !== null) {
      twdContent = el(
        'div',
        { className: 'price-stack num' },
        el('span', { className: 'price-main', text: formatTwdExact(twdFinal) }),
        twdUsd !== null ? el('span', { className: 'price-sub', text: `≈ ${formatUsd(twdUsd)}` }) : null
      );
    } else {
      twdContent = el('span', { className: 'price-sub', text: '—' });
    }
    const twdCell = el('td', { className: 'col-num' }, twdContent);

    // 10. 操作區（詳情 + SteamDB Packages 鎖區鑰匙按鈕 + IndieGala 商店）
    const actionNodes = [
      el('button', {
        type: 'button',
        className: 'btn btn-secondary btn-xs',
        text: '詳情',
        'data-tooltip': '展開全幣別跨區價格矩陣與禁售國明細',
        onClick: () => openGameDetail(item.id),
      }),
      el(
        'a',
        {
          className: 'btn btn-steamdb btn-xs',
          href: resolveSteamDbUrl(item),
          target: '_blank',
          rel: 'noopener noreferrer',
          'data-tooltip': '前往 SteamDB Packages 查看 CD Key 鎖區規則',
        },
        svgIcon('ig-icon-package-key', { width: 13, height: 13 }),
        el('span', { text: 'SteamDB' })
      ),
    ];

    const storeHref = safeHttpUrl(item.link);
    if (storeHref) {
      actionNodes.push(
        el(
          'a',
          {
            className: 'btn btn-ghost btn-xs',
            href: storeHref,
            target: '_blank',
            rel: 'noopener noreferrer',
            'data-tooltip': `前往 IndieGala 檢視 ${primaryTitle}`,
          },
          el('span', { text: '商店' }),
          svgIcon('ig-icon-external', { width: 12, height: 12 })
        )
      );
    }

    const actionCell = el(
      'td',
      { className: 'col-actions' },
      el('div', { className: 'row-actions' }, ...actionNodes)
    );

    fragment.append(
      el(
        'tr',
        {},
        gameCell,
        reviewCell,
        usdCell,
        discountCell,
        targetCell,
        baseCell,
        ratioCell,
        saveCell,
        twdCell,
        actionCell
      )
    );
  }

  dom.priceTbody.replaceChildren(fragment);
}

/* ==========================================================================
   上下分頁列
   ========================================================================== */

function buildPageNumbers(currentPage, totalPages) {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, i) => i + 1);
  }
  const pages = new Set([1, totalPages, currentPage, currentPage - 1, currentPage + 1]);
  if (currentPage <= 3) {
    pages.add(2);
    pages.add(3);
    pages.add(4);
  }
  if (currentPage >= totalPages - 2) {
    pages.add(totalPages - 1);
    pages.add(totalPages - 2);
    pages.add(totalPages - 3);
  }
  const sorted = Array.from(pages)
    .filter((p) => p >= 1 && p <= totalPages)
    .sort((a, b) => a - b);

  const result = [];
  for (let i = 0; i < sorted.length; i += 1) {
    if (i > 0 && sorted[i] - sorted[i - 1] > 1) {
      result.push('ellipsis');
    }
    result.push(sorted[i]);
  }
  return result;
}

function buildPagerNav(page, totalPages, scrollOnClick) {
  const nodes = [];
  const disabledAll = totalPages <= 1;

  nodes.push(
    el('button', {
      type: 'button',
      className: 'pager-btn',
      text: '上一頁',
      disabled: disabledAll || page <= 1,
      onClick: () => {
        if (state.page > 1) {
          state.page -= 1;
          fetchGames({ scrollToTable: scrollOnClick });
        }
      },
    })
  );

  if (totalPages > 0) {
    for (const token of buildPageNumbers(page, totalPages)) {
      if (token === 'ellipsis') {
        nodes.push(el('span', { className: 'pager-ellipsis', text: '…', 'aria-hidden': 'true' }));
      } else {
        const isCurrent = token === page;
        nodes.push(
          el('button', {
            type: 'button',
            className: `pager-btn${isCurrent ? ' is-current' : ''}`,
            text: String(token),
            'aria-current': isCurrent ? 'page' : undefined,
            onClick: () => {
              if (token !== state.page) {
                state.page = token;
                fetchGames({ scrollToTable: scrollOnClick });
              }
            },
          })
        );
      }
    }
  }

  nodes.push(
    el('button', {
      type: 'button',
      className: 'pager-btn',
      text: '下一頁',
      disabled: disabledAll || page >= totalPages,
      onClick: () => {
        if (state.page < totalPages) {
          state.page += 1;
          fetchGames({ scrollToTable: scrollOnClick });
        }
      },
    })
  );

  return nodes;
}

function renderPagination(total, page, pageSize, totalPages) {
  let summaryText;
  if (total <= 0) {
    summaryText = '共 0 筆結果';
  } else {
    const start = (page - 1) * pageSize + 1;
    const end = Math.min(total, page * pageSize);
    summaryText = `第 ${formatInt(start)}–${formatInt(end)} 筆，共 ${formatInt(total)} 筆（第 ${formatInt(page)} / ${formatInt(Math.max(1, totalPages))} 頁）`;
  }

  dom.resultRangeText.textContent = summaryText;
  dom.resultRangeTextBottom.textContent = summaryText;
  dom.pagerTop.replaceChildren(...buildPagerNav(page, totalPages, false));
  dom.pagerBottom.replaceChildren(...buildPagerNav(page, totalPages, true));
}

/* ==========================================================================
   Sortable Table（command="--sort" + click fallback + aria-sort + role="status"）
   ========================================================================== */

function updateTableAriaSort() {
  const headers = dom.priceTable.querySelectorAll('thead th[data-sort]');
  for (const th of headers) {
    if (th.dataset.sort === state.sort) {
      th.setAttribute('aria-sort', state.order === 'asc' ? 'ascending' : 'descending');
    } else {
      th.removeAttribute('aria-sort');
    }
  }
  syncSortIndicatorsUi();
}

function setSortAndFetch(sortKey, forcedOrder = null) {
  if (!sortKey || !Object.prototype.hasOwnProperty.call(SORT_LABELS, sortKey)) return;

  if (forcedOrder === 'asc' || forcedOrder === 'desc') {
    state.sort = sortKey;
    state.order = forcedOrder;
  } else if (state.sort === sortKey) {
    state.order = state.order === 'asc' ? 'desc' : 'asc';
  } else {
    state.sort = sortKey;
    state.order = DEFAULT_DESC_SORTS.has(sortKey) ? 'desc' : 'asc';
  }

  updateTableAriaSort();

  const label = SORT_LABELS[state.sort] || state.sort;
  const dirText = state.order === 'asc' ? '由低到高（遞增）' : '由高到低（遞減）';
  dom.sortStatus.textContent = `已依「${label}」${dirText}排序`;

  state.page = 1;
  fetchGames();
}

function bindSortableTable() {
  dom.priceTable.addEventListener('command', (event) => {
    if (event.command === '--sort' && event.source instanceof HTMLElement) {
      setSortAndFetch(event.source.dataset.sortKey);
    }
  });

  if (!supportsInvokerCommands) {
    dom.priceTable.addEventListener('click', (event) => {
      const target = event.target instanceof Element ? event.target : null;
      const btn = target?.closest('button[command="--sort"][commandfor="price-table"]');
      if (btn instanceof HTMLElement) {
        setSortAndFetch(btn.dataset.sortKey);
      }
    });
  }

  updateTableAriaSort();
}

/* ==========================================================================
   原生彈窗通用綁定（closedby="any" fallback + command="close" fallback + Top-Layer 游標保護）
   ========================================================================== */

function bindLightDismissDialog(dialogEl, closeButtons = []) {
  if (!dialogEl) return;

  if (!supportsInvokerCommands) {
    const closeHandler = () => {
      if (dialogEl.open) dialogEl.close();
    };
    for (const btn of closeButtons) {
      btn?.addEventListener('click', closeHandler);
    }
  }

  if (!supportsClosedBy) {
    let pointerDownOnBackdrop = false;
    dialogEl.addEventListener('pointerdown', (event) => {
      pointerDownOnBackdrop = event.target === dialogEl;
    });
    dialogEl.addEventListener('click', (event) => {
      if (pointerDownOnBackdrop && event.target === dialogEl) {
        dialogEl.close();
      }
      pointerDownOnBackdrop = false;
    });
  }

  dialogEl.addEventListener('close', () => {
    glassTooltip.hide();
    syncDialogCursorGuard();
  });
  dialogEl.addEventListener('cancel', () => {
    glassTooltip.hide();
    syncDialogCursorGuard();
  });

  if (typeof MutationObserver !== 'undefined') {
    const observer = new MutationObserver(syncDialogCursorGuard);
    observer.observe(dialogEl, { attributes: true, attributeFilter: ['open'] });
  }
}

/* ==========================================================================
   遊戲詳情彈窗（Steam 評價、簡介、全部標籤、DLC/商店補錄標記與 SteamDB Packages）
   ========================================================================== */

function bindDetailDialog() {
  bindLightDismissDialog(dom.detailDialog, [dom.detailCloseBtn, dom.detailCloseFooterBtn]);

  dom.detailDialog.addEventListener('close', () => {
    if (state.detailAbortController) {
      state.detailAbortController.abort();
      state.detailAbortController = null;
    }
    dom.detailCopyFeedback.textContent = '';
  });

  for (const btn of dom.matrixFilterButtons) {
    btn.addEventListener('click', () => {
      const nextFilter = btn.dataset.matrixFilter || 'major-stock';
      state.matrixFilter = nextFilter;
      for (const b of dom.matrixFilterButtons) {
        const active = b === btn;
        b.classList.toggle('is-active', active);
        b.setAttribute('aria-pressed', String(active));
      }
      renderDetailMatrix();
    });
  }

  dom.matrixSearch.addEventListener('input', () => {
    state.matrixSearch = dom.matrixSearch.value;
    renderDetailMatrix();
  });

  dom.detailCopyIdBtn.addEventListener('click', async () => {
    const id = state.currentDetail?.id;
    if (!id) return;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(String(id));
        dom.detailCopyFeedback.textContent = `已複製 ID：${id}`;
      } else {
        dom.detailCopyFeedback.textContent = `遊戲 ID：${id}`;
      }
    } catch {
      dom.detailCopyFeedback.textContent = `遊戲 ID：${id}`;
    }
  });
}

async function openGameDetail(gameId) {
  if (!gameId) return;
  glassTooltip.hide();

  if (state.detailAbortController) {
    state.detailAbortController.abort();
  }
  const controller = new AbortController();
  state.detailAbortController = controller;

  state.currentDetail = null;
  state.matrixSearch = '';
  dom.matrixSearch.value = '';
  dom.detailCopyFeedback.textContent = '';

  dom.detailTitle.textContent = '載入遊戲詳情…';
  dom.detailSubtitle.textContent = `ID #${gameId}`;
  dom.detailBadges.replaceChildren();
  dom.detailThumbWrap.replaceChildren();
  dom.detailSteamdbLink.hidden = true;
  dom.detailSteamStoreLink.hidden = true;
  dom.detailSteamBox.hidden = true;
  dom.detailLoading.textContent = '正在讀取跨區完整報價…';
  dom.detailLoading.hidden = false;
  dom.detailContent.hidden = true;
  dom.detailStoreLink.hidden = true;

  if (!dom.detailDialog.open) {
    dom.detailDialog.showModal();
  }
  syncDialogCursorGuard();

  try {
    const response = await fetch(`/api/games/${encodeURIComponent(String(gameId))}`, {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(await readApiErrorMessage(response, '無法取得遊戲詳情'));
    }
    const detail = await response.json();
    if (controller.signal.aborted) return;

    state.currentDetail = detail;
    renderGameDetail(detail);
  } catch (err) {
    if (err.name === 'AbortError') return;
    dom.detailTitle.textContent = '讀取失敗';
    dom.detailLoading.textContent = err.message || '載入遊戲跨區詳情時發生錯誤。';
    dom.detailLoading.hidden = false;
    dom.detailContent.hidden = true;
  }
}

function renderGameDetail(detail) {
  dom.detailLoading.hidden = true;
  dom.detailContent.hidden = false;

  const showZh = hasDistinctZhTitle(detail);
  dom.detailTitle.textContent = formatDisplayTitle(detail);

  const subtitleParts = [];
  if (showZh && detail.title) subtitleParts.push(detail.title);
  if (detail.publisher) subtitleParts.push(`發行商：${detail.publisher}`);
  if (detail.developer && detail.developer !== detail.publisher) {
    subtitleParts.push(`開發商：${detail.developer}`);
  }
  subtitleParts.push(`ID：${detail.id}`);
  if (detail.sku) subtitleParts.push(`SKU：${detail.sku}`);
  dom.detailSubtitle.textContent = subtitleParts.join(' ｜ ');

  populateThumbnail(dom.detailThumbWrap, detail.image_url);

  // 頂部快速外部連結
  dom.detailSteamdbLink.href = resolveSteamDbUrl(detail);
  dom.detailSteamdbLink.hidden = false;

  const steamStoreHref = safeHttpUrl(detail.steam_store_url);
  if (steamStoreHref) {
    dom.detailSteamStoreLink.href = steamStoreHref;
    dom.detailSteamStoreLink.hidden = false;
  } else {
    dom.detailSteamStoreLink.hidden = true;
  }

  // 頭部徽章
  const badgeNodes = [];
  if (isDlcItem(detail)) {
    badgeNodes.push(buildDlcBadgeNode(detail));
  }
  const drmLabel = formatDrmLabel(detail.drm);
  if (drmLabel) badgeNodes.push(el('span', { className: 'badge badge-drm', text: drmLabel }));
  for (const platform of parsePlatforms(detail.platforms)) {
    badgeNodes.push(el('span', { className: 'badge badge-neutral', text: platform }));
  }
  if (detail.on_sale) {
    const pct = toFiniteNumber(detail.usd_discount_pct) || 0;
    badgeNodes.push(
      el('span', {
        className: 'badge badge-sale',
        text: pct > 0 ? `特價 -${Math.round(pct)}%` : '特價中',
      })
    );
  }
  if (detail.data_source === 'catalog') {
    badgeNodes.push(
      el('span', {
        className: 'badge badge-catalog',
        'data-tooltip': '此商品未收錄於官方多幣別 RSS，僅含已透過 --catalog-region 掃描之區域價格',
        text: '商店補錄',
      })
    );
  }
  dom.detailBadges.replaceChildren(...badgeNodes);

  // IndieGala 商店連結
  const storeHref = safeHttpUrl(detail.link);
  if (storeHref) {
    dom.detailStoreLink.href = storeHref;
    dom.detailStoreLink.hidden = false;
  } else {
    dom.detailStoreLink.hidden = true;
  }

  // Steam 評價、繁中簡介與全部類型標籤
  const hasReview =
    toFiniteNumber(detail.steam_positive_pct) !== null &&
    (toFiniteNumber(detail.steam_review_count) || 0) > 0;
  const detailTags = Array.isArray(detail.tags) ? detail.tags : [];
  const descText = String(detail.short_desc_zh || '').trim();

  if (hasReview || detailTags.length > 0 || descText) {
    dom.detailSteamBox.hidden = false;
    dom.detailSteamReview.replaceChildren(
      hasReview
        ? buildSteamReviewBadgeNode(detail, { compact: false })
        : el('span', { className: 'price-sub', text: '尚無 Steam 評價統計' })
    );

    dom.detailSteamTags.replaceChildren(
      ...detailTags.map((tg) =>
        el('button', {
          type: 'button',
          className: `tag-mini-btn${state.filters.tags.has(Number(tg.id)) ? ' is-selected' : ''}`,
          'data-tooltip': `點擊篩選「${tg.name}」類型`,
          text: tg.name,
          onClick: () => {
            if (dom.detailDialog.open) dom.detailDialog.close();
            if (!state.filters.tags.has(Number(tg.id))) {
              toggleCategoryTag(tg.id, { shouldFetch: true });
            }
          },
        })
      )
    );

    if (descText) {
      dom.detailSteamDesc.textContent = descText;
      dom.detailSteamDesc.hidden = false;
    } else {
      dom.detailSteamDesc.hidden = true;
    }
  } else {
    dom.detailSteamBox.hidden = true;
  }

  // 提示警示區
  const alertNodes = [];
  const currencyCount = toFiniteNumber(detail.currency_count) ?? (detail.prices?.length || 0);
  if (detail.data_source === 'catalog') {
    alertNodes.push(
      el(
        'div',
        { className: 'alert-box alert-box-info' },
        svgIcon('ig-icon-info', { width: 15, height: 15 }),
        el('span', {
          text: '此商品為商店全目錄補錄（未收錄於官方多幣別 RSS），目前僅包含已透過 --catalog-region 掃描之區域價格；切換 VPN 並執行 python fetch_data.py --catalog-region 可疊加更多地區報價。',
        })
      )
    );
  } else if (currencyCount <= 3) {
    alertNodes.push(
      el(
        'div',
        { className: 'alert-box alert-box-info' },
        svgIcon('ig-icon-info', { width: 15, height: 15 }),
        el('span', {
          text: `此商品無獨立區域定價：僅收錄 ${currencyCount} 種基準幣別，跨區 VPN 通常無顯著價差。`,
        })
      )
    );
  }
  const lockInfo = parseRegionLockHint(detail.region_lock_hint);
  if (lockInfo.level === 'sku') {
    alertNodes.push(
      el(
        'div',
        { className: 'alert-box alert-box-danger' },
        svgIcon('ig-icon-alert', { width: 15, height: 15 }),
        el('span', { text: lockInfo.detailText })
      )
    );
  } else if (lockInfo.level === 'restricted') {
    alertNodes.push(
      el(
        'div',
        { className: 'alert-box alert-box-warn' },
        svgIcon('ig-icon-alert', { width: 15, height: 15 }),
        el('span', { text: lockInfo.detailText })
      )
    );
  }
  if (!detail.tw_available) {
    alertNodes.push(
      el(
        'div',
        { className: 'alert-box alert-box-danger' },
        svgIcon('ig-icon-alert', { width: 15, height: 15 }),
        el('span', { text: '台灣地區（TW）目前列於無庫存或禁售名單，請留意 Key 啟用限制。' })
      )
    );
  }
  dom.detailAlerts.replaceChildren(...alertNodes);

  // KPI 摘要四格
  const usdBase = toFiniteNumber(detail.usd_base);
  const usdFinal = toFiniteNumber(detail.usd_final);
  dom.detailUsdPrice.textContent = formatUsd(usdFinal);
  if (usdBase !== null && usdFinal !== null && usdBase > usdFinal + 0.005) {
    const pct = toFiniteNumber(detail.usd_discount_pct) || 0;
    dom.detailUsdSub.textContent = `原價 ${formatUsd(usdBase)}（-${Math.round(pct)}%）`;
  } else {
    dom.detailUsdSub.textContent = '目前為美區原價';
  }

  const twdFinal = toFiniteNumber(detail.twd_final);
  const twdUsd = toFiniteNumber(detail.twd_usd);
  if (detail.tw_available) {
    dom.detailTwPrice.textContent = twdFinal !== null ? formatTwdExact(twdFinal) : '可購買';
    dom.detailTwSub.textContent =
      twdUsd !== null ? `台灣可售 · 約 ${formatUsd(twdUsd)}` : '台灣可售';
  } else {
    dom.detailTwPrice.textContent = '台灣禁售';
    dom.detailTwSub.textContent =
      twdFinal !== null ? `標價 ${formatTwdExact(twdFinal)}（無庫存／禁售）` : '台灣區不可購買';
  }

  if (detail.on_sale) {
    const countdown = formatCountdown(detail.discount_end);
    dom.detailSaleStatus.textContent = countdown ? `特價中（${countdown}）` : '特價中';
    dom.detailSaleEnd.textContent = detail.discount_end
      ? `到期：${formatTimestamp(detail.discount_end)}`
      : '未提供到期日';
  } else {
    dom.detailSaleStatus.textContent = '非特價期間';
    dom.detailSaleEnd.textContent = '—';
  }

  const prices = Array.isArray(detail.prices) ? detail.prices : [];
  const inStockPrices = prices.filter(
    (p) => Boolean(p.stock_available) && toFiniteNumber(p.final_usd) !== null
  );
  const majorInStock = inStockPrices
    .filter((p) => Boolean(p.default_selected) && !p.is_anomaly_fx)
    .sort((a, b) => Number(a.final_usd) - Number(b.final_usd));

  dom.detailCurrencyCoverage.textContent = `${prices.length} 幣別 / ${inStockPrices.length} 有庫存`;
  if (majorInStock.length > 0) {
    const best = majorInStock[0];
    dom.detailBestSummary.textContent = `預設主力最低：${best.currency} ${formatUsd(best.final_usd)}（${formatRatioPercent(best.ratio_to_usd)}）`;
  } else {
    dom.detailBestSummary.textContent = '無可用預設主力低價';
  }

  // 禁售與有庫存國代碼折疊區
  const banned = Array.isArray(detail.not_available_regions) ? detail.not_available_regions : [];
  const stockRegions = Array.isArray(detail.region_stock_available)
    ? detail.region_stock_available
    : [];

  dom.bannedRegionsDetails.open = false;
  dom.stockRegionsDetails.open = false;
  dom.bannedRegionsCount.textContent = String(banned.length);
  dom.stockRegionsCount.textContent = String(stockRegions.length);

  dom.bannedRegionsList.replaceChildren(
    ...(banned.length > 0
      ? banned.map((code) => el('span', { className: 'region-code-chip', text: String(code) }))
      : [el('span', { className: 'region-code-empty', text: '無明確禁售國代碼' })])
  );

  dom.stockRegionsList.replaceChildren(
    ...(stockRegions.length > 0
      ? stockRegions.map((code) => el('span', { className: 'region-code-chip', text: String(code) }))
      : [el('span', { className: 'region-code-empty', text: '無明確庫存國代碼' })])
  );

  renderDetailMatrix();
}

function renderDetailMatrix() {
  const detail = state.currentDetail;
  if (!detail) return;

  const rawPrices = Array.isArray(detail.prices) ? detail.prices : [];
  const needle = state.matrixSearch.trim().toLowerCase();

  const filtered = rawPrices.filter((p) => {
    const inStock = Boolean(p.stock_available);
    if (state.matrixFilter === 'major-stock' && (!inStock || p.tier !== 'major')) {
      return false;
    }
    if (state.matrixFilter === 'all-stock' && !inStock) {
      return false;
    }
    if (needle) {
      const codeMatch = String(p.currency || '').toLowerCase().includes(needle);
      const nameMatch = String(p.name_zh || '').toLowerCase().includes(needle);
      const ccMatch = Array.isArray(p.country_codes)
        ? p.country_codes.some((cc) => String(cc).toLowerCase().includes(needle))
        : false;
      if (!codeMatch && !nameMatch && !ccMatch) return false;
    }
    return true;
  });

  filtered.sort((a, b) => {
    const aUsd = toFiniteNumber(a.final_usd);
    const bUsd = toFiniteNumber(b.final_usd);
    if (aUsd === null && bUsd === null) {
      return String(a.currency || '').localeCompare(String(b.currency || ''));
    }
    if (aUsd === null) return 1;
    if (bUsd === null) return -1;
    if (aUsd !== bUsd) return aUsd - bUsd;
    return Number(Boolean(b.stock_available)) - Number(Boolean(a.stock_available));
  });

  dom.matrixCount.textContent = `${filtered.length} / ${rawPrices.length} 幣別`;

  if (filtered.length === 0) {
    dom.matrixTbody.replaceChildren(
      el(
        'tr',
        { className: 'state-row' },
        el('td', {
          colspan: '6',
          text: '目前篩選條件下無符合的區域報價，可切換「全部有庫存幣別」或「含無庫存禁售區」。',
        })
      )
    );
    return;
  }

  const fragment = document.createDocumentFragment();
  const twdRate = toFiniteNumber(state.meta?.twd_rate);

  for (const p of filtered) {
    const inStock = Boolean(p.stock_available);
    const isAnomaly = Boolean(p.is_anomaly_fx);
    const code = String(p.currency || '').toUpperCase();
    const rowClasses = [];
    if (!inStock) rowClasses.push('matrix-row-out');
    if (code === 'USD' || code === 'TWD') rowClasses.push('matrix-row-highlight');

    const curTags = [
      el('span', { className: 'badge badge-currency', text: code }),
      el('span', { className: 'matrix-currency-name', text: p.name_zh || code }),
    ];
    if (code === 'USD') curTags.push(el('span', { className: 'badge badge-neutral', text: '基準' }));
    if (code === 'TWD') curTags.push(el('span', { className: 'badge badge-neutral', text: '台灣' }));
    if (code === 'RUB') curTags.push(el('span', { className: 'currency-tag currency-tag-rub', text: '預設排除' }));
    if (isAnomaly) curTags.push(el('span', { className: 'currency-tag currency-tag-warn', text: '異常匯率' }));

    const basePrice = toFiniteNumber(p.base_price);
    const finalPrice = toFiniteNumber(p.final_price);
    const localNodes = [
      el('span', {
        className: 'price-main num',
        text: formatLocalAmount(finalPrice, p.symbol, p.decimals, code),
      }),
    ];
    if (basePrice !== null && finalPrice !== null && basePrice > finalPrice + 0.005) {
      localNodes.push(
        el('span', {
          className: 'price-strike num',
          text: formatLocalAmount(basePrice, p.symbol, p.decimals, code),
        })
      );
    }

    const finalUsd = toFiniteNumber(p.final_usd);
    let baseNode;
    if (finalUsd === null) {
      baseNode = el('span', { className: 'price-sub', text: '匯率缺漏' });
    } else if (state.displayCurrency === 'TWD' && twdRate && twdRate > 0) {
      baseNode = el(
        'div',
        { className: 'price-stack num' },
        el('span', { className: 'price-main', text: formatTwdConverted(finalUsd, twdRate) }),
        el('span', { className: 'price-sub', text: formatUsd(finalUsd) })
      );
    } else {
      baseNode = el('span', { className: 'price-main num', text: formatUsd(finalUsd) });
    }

    const row = el(
      'tr',
      { className: rowClasses.join(' ') },
      el('td', {}, el('div', { className: 'matrix-currency-cell' }, ...curTags)),
      el('td', { className: 'col-num' }, el('div', { className: 'price-stack' }, ...localNodes)),
      el('td', { className: 'col-num' }, baseNode),
      el(
        'td',
        { className: 'col-num' },
        el('span', {
          className: getRatioBadgeClass(p.ratio_to_usd),
          text: formatRatioPercent(p.ratio_to_usd),
        })
      ),
      el('td', { className: 'col-num' }, buildSavePriceStack(p.save_usd)),
      el(
        'td',
        {},
        inStock
          ? el('span', { className: 'stock-ok', text: '有庫存可購' })
          : el('span', { className: 'stock-out', text: '無庫存／禁售' })
      )
    );

    fragment.append(row);
  }

  dom.matrixTbody.replaceChildren(fragment);
}

/* ==========================================================================
   幸運挑選（Lucky Pick + 0.9 秒減速輪盤動畫 + 內部純 SVG 慶祝粒子噴發）
   ========================================================================== */

function stopLuckyAnimation() {
  if (state.luckyAnimTimer !== null) {
    clearTimeout(state.luckyAnimTimer);
    state.luckyAnimTimer = null;
  }
  clearLuckyCelebration();
}

function bindLuckyDialog() {
  bindLightDismissDialog(dom.luckyDialog, [dom.luckyCloseBtn]);

  dom.luckyDialog.addEventListener('close', () => {
    stopLuckyAnimation();
    if (state.luckyAbortController) {
      state.luckyAbortController.abort();
      state.luckyAbortController = null;
    }
  });

  dom.luckyRerollBtn.addEventListener('click', () => triggerLuckyPick());

  dom.luckyOpenDetailBtn.addEventListener('click', () => {
    const id = state.currentLuckyItem?.id;
    if (!id) return;
    if (dom.luckyDialog.open) dom.luckyDialog.close();
    openGameDetail(id);
  });
}

function renderLuckyResultCard(picked) {
  state.currentLuckyItem = picked;
  const showZh = hasDistinctZhTitle(picked);
  const displayTitle = formatDisplayTitle(picked);

  populateThumbnail(dom.luckyThumbWrap, picked.image_url);
  dom.luckyGameTitle.textContent = displayTitle;

  if (showZh && picked.title) {
    dom.luckyGameOrig.textContent = picked.title;
    dom.luckyGameOrig.hidden = false;
  } else {
    dom.luckyGameOrig.hidden = true;
  }

  const pubParts = [];
  if (picked.publisher) pubParts.push(`發行商：${picked.publisher}`);
  if (picked.developer && picked.developer !== picked.publisher) {
    pubParts.push(`開發商：${picked.developer}`);
  }
  dom.luckyGamePub.textContent = pubParts.join(' ｜ ') || `ID #${picked.id}`;

  const badges = [];
  if (isDlcItem(picked)) {
    badges.push(buildDlcBadgeNode(picked));
  }
  const drmLabel = formatDrmLabel(picked.drm);
  if (drmLabel) badges.push(el('span', { className: 'badge badge-drm', text: drmLabel }));
  if (picked.on_sale) {
    const pct = toFiniteNumber(picked.usd_discount_pct) || 0;
    badges.push(
      el('span', {
        className: 'badge badge-sale',
        text: pct > 0 ? `特價 -${Math.round(pct)}%` : '特價中',
      })
    );
  }
  if (picked.data_source === 'catalog') {
    badges.push(
      el('span', {
        className: 'badge badge-catalog',
        'data-tooltip': '此商品未收錄於官方多幣別 RSS，僅含已透過 --catalog-region 掃描之區域價格',
        text: '商店補錄',
      })
    );
  }
  if (Array.isArray(picked.tags)) {
    for (const tg of picked.tags.slice(0, 4)) {
      badges.push(el('span', { className: 'badge badge-neutral', text: tg.name }));
    }
  }
  dom.luckyBadges.replaceChildren(...badges);

  const desc = String(picked.short_desc_zh || '').trim();
  if (desc) {
    dom.luckyDesc.textContent = desc;
    dom.luckyDesc.hidden = false;
  } else {
    dom.luckyDesc.hidden = true;
  }

  const targetCode = picked.target_currency || '—';
  dom.luckyTargetCurrency.textContent = targetCode;
  dom.luckyTargetLocal.textContent = formatLocalAmount(
    picked.target_local,
    picked.target_symbol,
    picked.target_decimals,
    targetCode
  );

  const twdRate = toFiniteNumber(state.meta?.twd_rate);
  const targetUsd = toFiniteNumber(picked.target_usd);
  if (state.displayCurrency === 'TWD' && twdRate && targetUsd !== null) {
    dom.luckyTargetBase.textContent = `約 ${formatTwdConverted(targetUsd, twdRate)} (${formatUsd(targetUsd)})`;
  } else {
    dom.luckyTargetBase.textContent = `折合 ${formatUsd(targetUsd)}`;
  }

  dom.luckyRatioWrap.replaceChildren(
    el('span', {
      className: getRatioBadgeClass(picked.ratio),
      text: formatRatioPercent(picked.ratio),
    })
  );
  dom.luckyUsdRef.textContent = `美區實價 ${formatUsd(picked.usd_final)}`;

  const saveUsd = toFiniteNumber(picked.save_usd);
  if (saveUsd !== null && saveUsd > 0.005) {
    if (state.displayCurrency === 'TWD' && twdRate) {
      dom.luckySaveAmount.textContent = `省 ${formatTwdConverted(saveUsd, twdRate)}`;
    } else {
      dom.luckySaveAmount.textContent = `省 ${formatUsd(saveUsd)}`;
    }
  } else {
    dom.luckySaveAmount.textContent = '無顯著價差';
  }

  const pct = toFiniteNumber(picked.steam_positive_pct);
  const revCount = toFiniteNumber(picked.steam_review_count) || 0;
  if (pct !== null && revCount > 0) {
    const label = picked.steam_review_label ? ` ${picked.steam_review_label}` : '';
    dom.luckyReviewSummary.textContent = `Steam ${Math.round(pct)}%（${formatCompactCount(revCount)} 評）${label}`;
  } else {
    dom.luckyReviewSummary.textContent = '尚無 Steam 評價資料';
  }

  dom.luckyOpenDetailBtn.hidden = false;
  dom.luckySteamdbLink.href = resolveSteamDbUrl(picked);
  dom.luckySteamdbLink.hidden = false;

  const storeHref = safeHttpUrl(picked.link);
  if (storeHref) {
    dom.luckyStoreLink.href = storeHref;
    dom.luckyStoreLink.hidden = false;
  } else {
    dom.luckyStoreLink.hidden = true;
  }
}

async function triggerLuckyPick() {
  glassTooltip.hide();
  stopLuckyAnimation();

  if (state.luckyAbortController) {
    state.luckyAbortController.abort();
  }

  dom.luckyResultCard.hidden = true;
  dom.luckyEmptyState.hidden = true;
  dom.luckyOpenDetailBtn.hidden = true;
  dom.luckySteamdbLink.hidden = true;
  dom.luckyStoreLink.hidden = true;
  state.currentLuckyItem = null;

  if (!dom.luckyDialog.open) {
    dom.luckyDialog.showModal();
  }
  syncDialogCursorGuard();

  if (state.mode === 'multi' && state.selectedCurrencies.size === 0) {
    dom.luckyReelStage.hidden = true;
    dom.luckyPoolInfo.textContent = '尚未選擇任何目標幣別';
    dom.luckyEmptyMsg.textContent =
      '目前多區模式尚未勾選任何目標幣別，請先關閉視窗並於「進階篩選 → 自訂 VPN 國家」勾選至少 1 個幣別。';
    dom.luckyEmptyState.hidden = false;
    return;
  }

  dom.luckyPoolInfo.textContent = '正在從目前篩選池中抽取幸運神價…';
  dom.luckyReelStage.hidden = false;
  dom.luckyReelTitle.textContent = '連線抽選中…';
  dom.luckyReelMeta.textContent = '請稍候';
  dom.luckyRerollBtn.disabled = true;

  const controller = new AbortController();
  state.luckyAbortController = controller;

  const params = buildFilterQueryParams({ includePagination: false, includeSort: false });

  try {
    const response = await fetch(`/api/lucky?${params.toString()}`, {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(await readApiErrorMessage(response, '幸運挑選請求失敗'));
    }

    const data = await response.json();
    if (controller.signal.aborted) return;

    const poolSize = Number(data?.pool_size) || 0;
    const picked = data?.picked || null;
    const reel = Array.isArray(data?.reel) ? data.reel : [];

    if (poolSize <= 0 || !picked) {
      dom.luckyReelStage.hidden = true;
      dom.luckyPoolInfo.textContent = '目前篩選池：0 款符合條件';
      dom.luckyEmptyMsg.textContent =
        '目前篩選條件下沒有符合的遊戲可以抽選，建議放寬雙頭拉桿區間、切換內容類型或取消部分篩選再試一次！';
      dom.luckyEmptyState.hidden = false;
      dom.luckyRerollBtn.disabled = false;
      return;
    }

    dom.luckyPoolInfo.textContent = `從 ${formatInt(poolSize)} 款符合條件的遊戲中隨機抽出！`;

    const showFinalResult = () => {
      dom.luckyReelStage.hidden = true;
      renderLuckyResultCard(picked);
      dom.luckyResultCard.hidden = false;
      dom.luckyRerollBtn.disabled = false;
      triggerLuckyCelebration();
    };

    if (Boolean(reducedMotionQuery?.matches) || reel.length <= 1) {
      showFinalResult();
      return;
    }

    const intervals = [45, 55, 65, 80, 100, 125, 160, 210];
    const sequence = [];
    for (let i = 0; i < intervals.length; i += 1) {
      const candidate = reel[(i + 1) % reel.length] || picked;
      sequence.push(candidate);
    }

    let stepIndex = 0;
    const runStep = () => {
      if (!dom.luckyDialog.open || controller.signal.aborted) return;
      if (stepIndex >= sequence.length) {
        showFinalResult();
        return;
      }

      const cand = sequence[stepIndex];
      const candTitle =
        cand.title_zh && String(cand.title_zh).trim() ? cand.title_zh : cand.title || `#${cand.id}`;
      const candRatio = formatRatioPercent(cand.ratio);
      const candCur = cand.target_currency || '';

      dom.luckyReelTitle.textContent = candTitle;
      dom.luckyReelTitle.classList.toggle('is-tick', stepIndex % 2 === 0);
      dom.luckyReelMeta.textContent = `${candCur} · 佔美區 ${candRatio}`;

      const delay = intervals[stepIndex];
      stepIndex += 1;
      state.luckyAnimTimer = setTimeout(runStep, delay);
    };

    runStep();
  } catch (err) {
    if (err.name === 'AbortError') return;
    dom.luckyReelStage.hidden = true;
    dom.luckyPoolInfo.textContent = '抽選失敗';
    dom.luckyEmptyMsg.textContent = err.message || '連線後端幸運挑選端點時發生錯誤。';
    dom.luckyEmptyState.hidden = false;
    dom.luckyRerollBtn.disabled = false;
  }
}

/* ==========================================================================
   篩選互動、重設與 CSV 匯出
   ========================================================================== */

function resetAllFilters() {
  glassTooltip.hide();
  state.filters.q = '';
  state.filters.contentType = 'all';
  state.filters.minRatioPct = 0;
  state.filters.maxRatioPct = RATIO_SLIDER_MAX;
  state.filters.minUsd = 0;
  state.filters.maxUsd = USD_SLIDER_MAX;
  state.filters.minPositivePct = 0;
  state.filters.maxPositivePct = POSITIVE_SLIDER_MAX;
  state.filters.minReviewsIdx = 0;
  state.filters.maxReviewsIdx = REVIEW_SLIDER_MAX;
  state.filters.highRated = false;
  state.filters.tags.clear();
  state.filters.onSale = false;
  state.filters.steamOnly = false;
  state.filters.twOnly = false;
  state.filters.excludeLockedSku = false;
  state.filters.excludeThreeCurrency = false;

  if (state.defaultSelectedSet.size > 0 && !isUsingDefaultSelection()) {
    state.selectedCurrencies = new Set(state.defaultSelectedSet);
    persistSelectedCurrencies();
    renderVpnCurrencyGrids();
  }

  dom.filterQ.value = '';
  dom.clearQBtn.hidden = true;
  dom.filterOnSale.checked = false;
  dom.filterSteamOnly.checked = false;
  dom.filterTwOnly.checked = false;
  dom.filterExcludeLocked.checked = false;
  dom.filterExcludeThree.checked = false;

  applyContentType('all', false);
  syncRatioSliderUi();
  syncUsdSliderUi();
  syncPositiveSliderUi();
  syncReviewsSliderUi();
  syncHighRatedUi();
  renderCategoryPills();
  syncActiveFiltersUi();
  updateModeHintUi();

  state.page = 1;
  fetchGames();
}

function triggerCsvExport() {
  if (state.mode === 'multi' && state.selectedCurrencies.size === 0) return;
  const params = buildFilterQueryParams({ includePagination: false, includeSort: true });
  const exportUrl = `/api/export.csv?${params.toString()}`;
  const link = el('a', {
    href: exportUrl,
    download: 'indiegala_prices.csv',
  });
  document.body.append(link);
  link.click();
  link.remove();
}

function bindControls() {
  // 主題、基準幣別、視覺特效開關
  for (const btn of dom.themeButtons) {
    btn.addEventListener('click', () => applyTheme(btn.dataset.themeChoice));
  }
  for (const btn of dom.displayCurrencyButtons) {
    btn.addEventListener('click', () => applyDisplayCurrency(btn.dataset.displayCurrency));
  }

  dom.fxToggleBtn.addEventListener('click', () => {
    state.fxEnabled = !state.fxEnabled;
    writeStorage(STORAGE_KEYS.fxEnabled, state.fxEnabled ? '1' : '0');
    fxEngine.applyState();
  });

  // 幸運挑選入口（頂部與主工具列）
  dom.topbarLuckyBtn.addEventListener('click', () => triggerLuckyPick());
  dom.filterLuckyBtn.addEventListener('click', () => triggerLuckyPick());

  // 模式切換
  dom.tabMulti.addEventListener('click', () => applyMode('multi', true));
  dom.tabSingle.addEventListener('click', () => applyMode('single', true));

  // 內容類型分段器（全部 / 僅本體 / 僅 DLC）
  for (const btn of dom.contentTypeButtons) {
    btn.addEventListener('click', () => applyContentType(btn.dataset.contentType, true));
  }

  // 進階篩選面板折疊 & 分頁切換
  applyAdvancedDrawerState(state.advancedOpen);
  applyAdvancedTab(state.advTab);

  dom.toggleAdvancedBtn.addEventListener('click', () => {
    applyAdvancedDrawerState(!state.advancedOpen);
  });

  dom.advTabCategories.addEventListener('click', () => applyAdvancedTab('categories'));
  dom.advTabVpn.addEventListener('click', () => applyAdvancedTab('vpn'));

  // VPN 快捷預設按鈕
  dom.presetDefaultMajor.addEventListener('click', () => {
    state.selectedCurrencies = new Set(state.defaultSelectedSet);
    persistSelectedCurrencies();
    renderVpnCurrencyGrids();
    state.page = 1;
    fetchGames();
  });

  dom.presetAddRub.addEventListener('click', () => {
    if (state.currencyMap.has('RUB')) {
      state.selectedCurrencies.add('RUB');
      persistSelectedCurrencies();
      renderVpnCurrencyGrids();
      state.page = 1;
      fetchGames();
    }
  });

  dom.presetAllValid.addEventListener('click', () => {
    const allValid = new Set();
    for (const cur of state.currencies) {
      if (!cur.is_anomaly_fx && toFiniteNumber(cur.usd_rate) !== null) {
        allValid.add(cur.currency);
      }
    }
    state.selectedCurrencies = allValid;
    persistSelectedCurrencies();
    renderVpnCurrencyGrids();
    state.page = 1;
    fetchGames();
  });

  dom.presetClear.addEventListener('click', () => {
    state.selectedCurrencies = new Set();
    persistSelectedCurrencies();
    renderVpnCurrencyGrids();
    state.page = 1;
    fetchGames();
  });

  dom.vpnCurrencyFilter.addEventListener('input', () => {
    state.vpnFilterText = dom.vpnCurrencyFilter.value;
    renderVpnCurrencyGrids();
  });

  // 單區模式選單與快捷晶片
  dom.singleCurrencySelect.addEventListener('change', () => {
    state.singleCurrency = dom.singleCurrencySelect.value.toUpperCase();
    writeStorage(STORAGE_KEYS.singleCurrency, state.singleCurrency);
    syncSingleQuickChips();
    updateModeHintUi();
    state.page = 1;
    fetchGames();
  });

  for (const chip of dom.singleQuickChips) {
    chip.addEventListener('click', () => {
      const code = chip.dataset.singleCurrency;
      if (!code || !state.currencyMap.has(code)) return;
      state.singleCurrency = code;
      dom.singleCurrencySelect.value = code;
      writeStorage(STORAGE_KEYS.singleCurrency, code);
      syncSingleQuickChips();
      updateModeHintUi();
      state.page = 1;
      fetchGames();
    });
  }

  // 關鍵字搜尋（280ms debounce）
  const debouncedSearch = debounce(() => {
    state.filters.q = dom.filterQ.value;
    state.page = 1;
    fetchGames();
  }, 280);

  dom.filterQ.addEventListener('input', () => {
    dom.clearQBtn.hidden = dom.filterQ.value === '';
    debouncedSearch();
  });

  dom.clearQBtn.addEventListener('click', () => {
    dom.filterQ.value = '';
    dom.clearQBtn.hidden = true;
    state.filters.q = '';
    state.page = 1;
    fetchGames();
    dom.filterQ.focus();
  });

  // 高評價推薦按鈕 & 統計卡快篩
  const toggleHighRated = () => {
    state.filters.highRated = !state.filters.highRated;
    syncHighRatedUi();
    updateModeHintUi();
    state.page = 1;
    fetchGames();
  };

  dom.filterHighRatedBtn.addEventListener('click', toggleHighRated);
  dom.statHighRatedCard.addEventListener('click', toggleHighRated);

  // 神價綜合推薦排序一鍵切換
  dom.sortValueScoreBtn.addEventListener('click', () => {
    if (state.sort === 'value_score') {
      setSortAndFetch('ratio', 'asc');
    } else {
      setSortAndFetch('value_score', 'desc');
    }
  });

  // 4 組原生雙頭拉桿共用 180ms 節流查詢
  const debouncedSliderFetch = debounce(() => {
    state.page = 1;
    fetchGames();
  }, 180);

  // 1) 佔美區比例雙頭拉桿
  dom.ratioMinRange.addEventListener('input', () => {
    const raw = Number(dom.ratioMinRange.value);
    state.filters.minRatioPct = Math.min(raw, state.filters.maxRatioPct);
    syncRatioSliderUi('min');
    debouncedSliderFetch();
  });
  dom.ratioMaxRange.addEventListener('input', () => {
    const raw = Number(dom.ratioMaxRange.value);
    state.filters.maxRatioPct = Math.max(raw, state.filters.minRatioPct);
    syncRatioSliderUi('max');
    debouncedSliderFetch();
  });
  for (const chip of dom.ratioPresetChips) {
    chip.addEventListener('click', () => {
      const [minStr, maxStr] = String(chip.dataset.ratioPreset || '0,150').split(',');
      state.filters.minRatioPct = Number(minStr) || 0;
      state.filters.maxRatioPct = Number(maxStr) || RATIO_SLIDER_MAX;
      syncRatioSliderUi();
      state.page = 1;
      fetchGames();
    });
  }

  // 2) 美區實價 (USD) 雙頭拉桿
  dom.usdMinRange.addEventListener('input', () => {
    const raw = Number(dom.usdMinRange.value);
    state.filters.minUsd = Math.min(raw, state.filters.maxUsd);
    syncUsdSliderUi('min');
    debouncedSliderFetch();
  });
  dom.usdMaxRange.addEventListener('input', () => {
    const raw = Number(dom.usdMaxRange.value);
    state.filters.maxUsd = Math.max(raw, state.filters.minUsd);
    syncUsdSliderUi('max');
    debouncedSliderFetch();
  });
  for (const chip of dom.usdPresetChips) {
    chip.addEventListener('click', () => {
      const [minStr, maxStr] = String(chip.dataset.usdPreset || '0,100').split(',');
      state.filters.minUsd = Number(minStr) || 0;
      state.filters.maxUsd = Number(maxStr) || USD_SLIDER_MAX;
      syncUsdSliderUi();
      state.page = 1;
      fetchGames();
    });
  }

  // 3) Steam 好評率 (%) 雙頭拉桿
  dom.positiveMinRange.addEventListener('input', () => {
    const raw = Number(dom.positiveMinRange.value);
    state.filters.minPositivePct = Math.min(raw, state.filters.maxPositivePct);
    syncPositiveSliderUi('min');
    debouncedSliderFetch();
  });
  dom.positiveMaxRange.addEventListener('input', () => {
    const raw = Number(dom.positiveMaxRange.value);
    state.filters.maxPositivePct = Math.max(raw, state.filters.minPositivePct);
    syncPositiveSliderUi('max');
    debouncedSliderFetch();
  });
  for (const chip of dom.positivePresetChips) {
    chip.addEventListener('click', () => {
      const [minStr, maxStr] = String(chip.dataset.positivePreset || '0,100').split(',');
      state.filters.minPositivePct = Number(minStr) || 0;
      state.filters.maxPositivePct = Number(maxStr) || POSITIVE_SLIDER_MAX;
      syncPositiveSliderUi();
      state.page = 1;
      fetchGames();
    });
  }

  // 4) Steam 評論數（15 檔非線性雙頭拉桿）
  dom.reviewsMinRange.addEventListener('input', () => {
    const raw = Number(dom.reviewsMinRange.value);
    state.filters.minReviewsIdx = Math.min(raw, state.filters.maxReviewsIdx);
    syncReviewsSliderUi('min');
    debouncedSliderFetch();
  });
  dom.reviewsMaxRange.addEventListener('input', () => {
    const raw = Number(dom.reviewsMaxRange.value);
    state.filters.maxReviewsIdx = Math.max(raw, state.filters.minReviewsIdx);
    syncReviewsSliderUi('max');
    debouncedSliderFetch();
  });
  for (const chip of dom.reviewsPresetChips) {
    chip.addEventListener('click', () => {
      const [minStr, maxStr] = String(chip.dataset.reviewsPreset || '0,14').split(',');
      state.filters.minReviewsIdx = Number(minStr) || 0;
      state.filters.maxReviewsIdx = Number(maxStr) || REVIEW_SLIDER_MAX;
      syncReviewsSliderUi();
      state.page = 1;
      fetchGames();
    });
  }

  // 類型分類展開與清除
  dom.toggleMoreCategoriesBtn.addEventListener('click', () => {
    state.categoriesExpanded = !state.categoriesExpanded;
    renderCategoryPills();
  });

  dom.clearCategoriesBtn.addEventListener('click', () => {
    state.filters.tags.clear();
    renderCategoryPills();
    syncActiveFiltersUi();
    updateModeHintUi();
    state.page = 1;
    fetchGames();
  });

  // 核取方塊篩選
  const checkboxBindings = [
    [dom.filterOnSale, 'onSale'],
    [dom.filterSteamOnly, 'steamOnly'],
    [dom.filterTwOnly, 'twOnly'],
    [dom.filterExcludeLocked, 'excludeLockedSku'],
    [dom.filterExcludeThree, 'excludeThreeCurrency'],
  ];

  for (const [inputEl, key] of checkboxBindings) {
    inputEl.addEventListener('change', () => {
      state.filters[key] = inputEl.checked;
      syncActiveFiltersUi();
      state.page = 1;
      fetchGames();
    });
  }

  // 快速排序下拉
  dom.quickSortSelect.addEventListener('change', () => {
    const [sortKey, dir] = String(dom.quickSortSelect.value || 'ratio:asc').split(':');
    setSortAndFetch(sortKey, dir);
  });

  // 每頁筆數
  dom.pageSizeSelect.value = String(state.pageSize);
  dom.pageSizeSelect.addEventListener('change', () => {
    const nextSize = Number(dom.pageSizeSelect.value);
    if ([50, 100, 200].includes(nextSize)) {
      state.pageSize = nextSize;
      writeStorage(STORAGE_KEYS.pageSize, String(nextSize));
      state.page = 1;
      fetchGames();
    }
  });

  // 重設、重試、匯出 CSV
  dom.resetFiltersBtn.addEventListener('click', resetAllFilters);
  dom.retryFetchBtn.addEventListener('click', () => fetchGames());
  dom.exportCsvBtn.addEventListener('click', triggerCsvExport);

  // 鍵盤快捷鍵：按 / 快速聚焦搜尋框
  document.addEventListener('keydown', (event) => {
    if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return;
    if (hasAnyOpenDialog()) return;
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    event.preventDefault();
    dom.filterQ.focus();
  });

  // 初始化 4 組雙頭拉桿、高評價與 Active Chips
  syncRatioSliderUi();
  syncUsdSliderUi();
  syncPositiveSliderUi();
  syncReviewsSliderUi();
  syncHighRatedUi();
  syncActiveFiltersUi();
}

/* ==========================================================================
   啟動流程
   ========================================================================== */

async function bootstrap() {
  applyTheme(state.theme);
  glassTooltip.bind();
  fxEngine.bind();
  bindSortableTable();
  bindDetailDialog();
  bindLuckyDialog();
  bindControls();

  try {
    await fetchMeta();
    await fetchGames();
  } catch (err) {
    showErrorBanner(err.message || '初始化失敗，請確認本機伺服器是否正在運行。');
    renderEmptyTableState('無法連線至後端 API，請啟動 server.py 後重新整理頁面。');
  }
}

bootstrap();
