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

import {
  SUPPORTED_LANGS,
  LANG_META,
  LANG_STORAGE_KEY,
  USER_REGION_STORAGE_KEY,
  MAJOR_REGIONS,
  TIMEZONE_TO_REGION,
  TAG_I18N,
  STEAM_REVIEW_I18N,
  MESSAGES,
  normalizeLang,
  detectLang,
  initLang,
  getLang,
  setLang,
  getIntlLocale,
  shouldPreferZhTitle,
  t,
  getRegionInfoByCountry,
  getRegionInfoByCurrency,
  getRegionName,
  getRegionShortName,
  getLocalizedCurrencyName,
  getLocalizedTagName,
  getLocalizedSteamReviewLabel,
  detectUserRegion,
  getSavedUserRegionSetting,
  saveUserRegionSetting,
  applyDomI18n,
} from './i18n.js';

const SVG_NS = 'http://www.w3.org/2000/svg';

const STATIC_LINK_PREFIX = 'https://www.indiegala.com/store/game/';
const STATIC_IMG_PREFIX = 'https://www.indiegalacdn.com/store-img_game/games/';
const STATIC_EXPORT_MAX_ROWS = 20000;

const CSV_COLUMNS = Object.freeze([
  ['id', '商品ID'],
  ['title', '遊戲名稱'],
  ['title_zh', '繁中譯名'],
  ['publisher', '發行商'],
  ['developer', '開發商'],
  ['steam_positive_pct', 'Steam好評率(%)'],
  ['steam_review_count', 'Steam評論數'],
  ['steam_review_label', 'Steam評價'],
  ['tags', '類型標籤'],
  ['is_dlc', '內容類型'],
  ['is_nsfw', '分級(SFW/NSFW)'],
  ['drm', 'DRM'],
  ['platforms', '平台'],
  ['on_sale', '特價中'],
  ['discount_end', '特價結束'],
  ['usd_base', '美區原價(USD)'],
  ['usd_final', '美區實價(USD)'],
  ['usd_discount_pct', '美區折扣(%)'],
  ['target_currency', '目標幣別'],
  ['target_base', '目標原價'],
  ['target_local', '目標實價'],
  ['target_usd', '目標折合(USD)'],
  ['ratio', '佔美區比例'],
  ['save_usd', '省下金額(USD)'],
  ['hist_low_usd', '歷史最低(USD)'],
  ['hist_low_cur', '史低幣別'],
  ['hist_low_date', '史低日期'],
  ['hist_status', '價格動態'],
  ['price_drop_pct', '今日降幅(%)'],
  ['twd_final', '台區實價(TWD)'],
  ['twd_usd', '台區折合(USD)'],
  ['tw_available', '台灣可售'],
  ['currency_count', '計價幣別數'],
  ['region_lock_hint', '鎖區提示'],
  ['data_source', '資料來源'],
  ['steamdb_packages_url', 'SteamDB Packages連結'],
  ['link', 'IndieGala連結'],
]);

const HIST_STATUS_CSV_LABELS = Object.freeze({
  new_low: '破新史低',
  dropped: '今日降價',
  at_low: '平史低',
  normal: '持平/回漲',
  baseline: '首日基準',
});

const PRICE_TREND_LABELS = Object.freeze({
  any_drop: '今日降價',
  new_low: '破新史低',
  dropped: '今日降價（非史低）',
  at_low: '平史低',
});

const STORAGE_KEYS = Object.freeze({
  theme: 'ig_price_theme',
  displayCurrency: 'ig_price_display_currency',
  mode: 'ig_price_mode',
  singleCurrency: 'ig_price_single_currency',
  selectedCurrencies: 'ig_price_selected_currencies',
  pageSize: 'ig_price_page_size',
  fxEnabled: 'ig_price_fx_enabled',
  perfMode: 'ig_perf_mode_v1',
  advancedOpen: 'ig_price_advanced_open',
  nsfwMode: 'ig_price_nsfw_mode',
  watchLater: 'ig_watch_later_v1',
  showcaseOpen: 'ig_price_showcase_open',
});

const PERF_MODE_STORAGE_KEY = STORAGE_KEYS.perfMode;

const WATCH_LATER_STORAGE_KEY = STORAGE_KEYS.watchLater;
const WATCH_LATER_MAX_ITEMS = 500;
const WATCH_LATER_NOTE_MAX_LEN = 120;
const WATCH_LATER_TITLE_MAX_LEN = 200;
const WATCH_LATER_URL_MAX_LEN = 500;
const WATCH_LATER_IMPORT_MAX_BYTES = 2 * 1024 * 1024;
const WATCH_LATER_CLEAR_RESET_MS = 3000;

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
  price_drop_pct: '今日降幅',
  usd_final: '美區實價',
  usd_discount_pct: '美區折扣',
  target_usd: '折合基準價',
  ratio: '佔美區 %',
  save_usd: '省下金額',
  twd_final: '台區實價',
  home_final: '本地實價',
});

function getSortLabel(sortKey) {
  switch (sortKey) {
    case 'title':
      return t('table.colGame');
    case 'review_pct':
      return t('table.colReview');
    case 'review_count':
      return t('sliders.reviewsTitle');
    case 'value_score':
      return t('controls.valueSortBtn');
    case 'price_drop_pct':
      return t('table.sortOptDrop');
    case 'usd_final':
      return t('table.colUsd');
    case 'usd_discount_pct':
      return t('table.colDiscount');
    case 'target_usd':
      return isLocalDisplayActive()
        ? t('table.colBaseLocal', { currency: getHomeCurrencyCode() })
        : t('table.colBaseUsd');
    case 'ratio':
      return t('table.colRatio');
    case 'save_usd':
      return t('table.colSave');
    case 'twd_final':
    case 'home_final':
      return t('table.colHomePrice', {
        regionShort: getRegionShortName(state.userRegion.country),
      });
    default:
      return SORT_LABELS[sortKey] || sortKey;
  }
}

function getPriceTrendLabel(trendKey) {
  switch (trendKey) {
    case 'any_drop':
      return t('histBadge.trendAnyDrop');
    case 'new_low':
      return t('histBadge.trendNewLow');
    case 'dropped':
      return t('histBadge.trendDropped');
    case 'at_low':
      return t('histBadge.trendAtLow');
    default:
      return PRICE_TREND_LABELS[trendKey] || trendKey;
  }
}

function getHistStatusCsvLabel(statusCode) {
  switch (statusCode) {
    case 'new_low':
      return t('histBadge.csvNewLow');
    case 'dropped':
      return t('histBadge.csvDropped');
    case 'at_low':
      return t('histBadge.csvAtLow');
    case 'normal':
      return t('histBadge.csvNormal');
    case 'baseline':
      return t('histBadge.csvBaseline');
    default:
      return HIST_STATUS_CSV_LABELS[statusCode] || statusCode;
  }
}

const DEFAULT_DESC_SORTS = new Set([
  'save_usd',
  'usd_discount_pct',
  'review_pct',
  'review_count',
  'value_score',
  'price_drop_pct',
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

const noHoverQuery =
  typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(hover: none)')
    : null;

const mobileTopbarQuery =
  typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(max-width: 860px)')
    : null;

function isTouchOnlyDevice() {
  return Boolean(coarsePointerQuery?.matches || noHoverQuery?.matches);
}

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

const intFormattersCache = new Map();

function formatInt(val) {
  const num = toFiniteNumber(val);
  if (num === null) return '—';
  const loc = getIntlLocale();
  if (!intFormattersCache.has(loc)) {
    intFormattersCache.set(loc, new Intl.NumberFormat(loc));
  }
  return intFormattersCache.get(loc).format(Math.round(num));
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
  if (val === null) return t('sliders.unlimited');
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

function getHomeCurrencyCode() {
  return String(state.userRegion?.currency || 'TWD').toUpperCase();
}

function getHomeCountryCode() {
  return String(state.userRegion?.country || 'TW').toUpperCase();
}

function getHomeCurrencyMeta() {
  const code = getHomeCurrencyCode();
  const fromMap = state.currencyMap.get(code);
  if (fromMap) return fromMap;
  const fromMajor = getRegionInfoByCurrency(code);
  return {
    currency: code,
    symbol: fromMajor?.symbol || code,
    decimals: Number.isInteger(fromMajor?.decimals) ? fromMajor.decimals : 2,
    usd_rate: code === 'TWD' ? toFiniteNumber(state.meta?.twd_rate) : code === 'USD' ? 1.0 : null,
  };
}

function getHomeCurrencyRate() {
  const code = getHomeCurrencyCode();
  if (code === 'USD') return 1.0;
  const meta = getHomeCurrencyMeta();
  const rate = toFiniteNumber(meta?.usd_rate);
  if (rate !== null && rate > 0) return rate;
  if (code === 'TWD') {
    const fallback = toFiniteNumber(state.meta?.twd_rate);
    if (fallback !== null && fallback > 0) return fallback;
  }
  return null;
}

function isLocalDisplayActive() {
  if (state.displayCurrency === 'USD') return false;
  const code = getHomeCurrencyCode();
  if (code === 'USD') return false;
  const rate = getHomeCurrencyRate();
  return rate !== null && rate > 0;
}

function formatHomeConverted(usdVal) {
  const num = toFiniteNumber(usdVal);
  const rate = getHomeCurrencyRate();
  if (num === null || rate === null || rate <= 0) return null;
  const meta = getHomeCurrencyMeta();
  const code = getHomeCurrencyCode();
  const converted = num * rate;
  const sign = converted < 0 ? '-' : '';
  const absVal = Math.abs(converted);
  const decimals = Number.isInteger(meta.decimals) ? meta.decimals : 2;
  const displayVal = decimals === 0 ? Math.round(absVal) : absVal;
  return `${sign}${formatLocalAmount(displayVal, meta.symbol, decimals, code)}`;
}

function formatHomeZero() {
  const meta = getHomeCurrencyMeta();
  const code = getHomeCurrencyCode();
  return formatLocalAmount(0, meta.symbol, meta.decimals, code);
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
  if (!shouldPreferZhTitle()) return false;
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
  return parsed.toLocaleString(getIntlLocale(), {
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
  if (diffMs <= 0) return t('countdown.expired');
  const totalMinutes = Math.floor(diffMs / 60000);
  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor((totalMinutes % 1440) / 60);
  const minutes = totalMinutes % 60;
  if (days > 0) return t('countdown.daysHours', { days, hours });
  if (hours > 0) return t('countdown.hoursMins', { hours, mins: minutes });
  return t('countdown.mins', { mins: Math.max(1, minutes) });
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

const SKU_LOCK_REGIONS = Object.freeze({
  US_SKU: 'US',
  EU_SKU: 'EU',
  LATAM_SKU: 'LATAM',
  EMEA_SKU: 'EMEA',
  JP_SKU: 'JP',
  RU_SKU: 'RU/CIS',
  CN_SKU: 'CN',
  ROW_SKU: 'ROW',
});

function parseRegionLockHint(rawHint) {
  const code = String(rawHint || '').trim().toUpperCase();
  if (!code || code === 'WORLDWIDE' || code === 'NONE') {
    return { level: 'none', badgeText: '', detailText: '' };
  }
  if (code === 'RESTRICTED') {
    return {
      level: 'restricted',
      badgeText: t('lock.restrictedBadge'),
      detailText: t('lock.restrictedDetail'),
    };
  }
  const regionTag = SKU_LOCK_REGIONS[code] || (code.endsWith('_SKU') ? code.replace(/_SKU$/, '') : '');
  const readable = regionTag
    ? t('lock.skuBadge', { region: regionTag })
    : t('lock.genericBadge', { code });
  return {
    level: 'sku',
    badgeText: readable,
    detailText: t('lock.skuDetail', { label: readable, code }),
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
    ? t('table.badgeDlcParentTip', { parentId })
    : t('table.badgeDlcTip');
  return el('span', {
    className: 'badge badge-dlc',
    'data-tooltip': tip,
    text: 'DLC',
  });
}

function isNsfwItem(item) {
  if (!item) return false;
  if (typeof item.is_nsfw === 'boolean') return item.is_nsfw;
  if (typeof item.is_nsfw === 'number') return item.is_nsfw !== 0;
  const str = String(item.is_nsfw || '').trim().toLowerCase();
  return Boolean(str && str !== '0' && str !== 'false' && str !== 'none' && str !== 'sfw');
}

function buildNsfwBadgeNode() {
  return el('span', {
    className: 'badge badge-nsfw',
    'data-tip': t('table.badgeNsfwTip'),
    text: '18+',
  });
}

function buildHistStatusTooltip(item) {
  const lowUsd = toFiniteNumber(item?.hist_low_usd);
  const lowCur = String(item?.hist_low_cur || '').trim().toUpperCase();
  const lowDate = String(item?.hist_low_date || '').trim();
  const dropUsd = toFiniteNumber(item?.price_drop_usd) || 0;
  const dropPct = toFiniteNumber(item?.price_drop_pct) || 0;
  const parts = [];
  if (lowUsd !== null) {
    const meta = lowCur ? ` (${lowCur}${lowDate ? ` · ${lowDate}` : ''})` : lowDate ? ` (${lowDate})` : '';
    parts.push(t('histBadge.tipLow', { usd: formatUsd(lowUsd), meta }));
  }
  if (dropUsd >= 0.005 || dropPct >= 0.5) {
    parts.push(t('histBadge.tipDrop', { usd: formatUsd(dropUsd), pct: Math.round(dropPct) }));
  }
  return parts.join(' | ') || t('histBadge.tipFallback');
}

function buildHistStatusBadgeNode(item) {
  const status = String(item?.hist_status || '').trim().toLowerCase();
  const dropPct = toFiniteNumber(item?.price_drop_pct) || 0;
  const tip = buildHistStatusTooltip(item);

  if (status === 'new_low') {
    const label = dropPct >= 1 ? t('histBadge.newLowPct', { pct: Math.round(dropPct) }) : t('histBadge.newLow');
    return el(
      'span',
      {
        className: 'badge badge-hist-new-low num',
        'data-tip': tip,
      },
      svgIcon('ig-icon-flame', { width: 11, height: 11 }),
      el('span', { text: label })
    );
  }
  if (status === 'dropped') {
    const label = dropPct >= 1 ? `-${Math.round(dropPct)}%` : t('histBadge.dropped');
    return el(
      'span',
      {
        className: 'badge badge-hist-dropped num',
        'data-tip': tip,
      },
      svgIcon('ig-icon-trend-down', { width: 11, height: 11 }),
      el('span', { text: label })
    );
  }
  if (status === 'at_low') {
    return el(
      'span',
      {
        className: 'badge badge-hist-at-low',
        'data-tip': tip,
      },
      svgIcon('ig-icon-diamond', { width: 11, height: 11 }),
      el('span', { text: t('histBadge.atLow') })
    );
  }
  return null;
}

function debounce(fn, delayMs) {
  let timer = null;
  const wrapped = (...args) => {
    if (timer !== null) clearTimeout(timer);
    timer = setTimeout(() => {
      timer = null;
      fn(...args);
    }, delayMs);
  };
  wrapped.cancel = () => {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  };
  return wrapped;
}

function createDynamicDebounce(fn, getDelayMs) {
  let timer = null;
  const wrapped = (...args) => {
    if (timer !== null) clearTimeout(timer);
    const delay = Math.max(0, Number(getDelayMs()) || 0);
    if (delay <= 0) {
      timer = null;
      fn(...args);
      return;
    }
    timer = setTimeout(() => {
      timer = null;
      fn(...args);
    }, delay);
  };
  wrapped.cancel = () => {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  };
  return wrapped;
}

function isDarkThemeActive() {
  if (typeof document === 'undefined') return false;
  const explicit = document.documentElement?.dataset?.theme;
  if (explicit === 'dark') return true;
  if (explicit === 'light') return false;
  return Boolean(
    typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-color-scheme: dark)').matches
  );
}

function normalizeSearchText(raw) {
  if (!raw) return '';
  return String(raw)
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

function roundDigits(val, digits) {
  const factor = Math.pow(10, digits);
  return Math.round(val * factor) / factor;
}

function expandStaticUrl(rel, prefix) {
  const clean = String(rel || '').trim();
  if (!clean) return '';
  if (/^https?:\/\//i.test(clean)) return clean;
  return `${prefix}${clean}`;
}

function buildSteamLinksForGame(steamAppId, title) {
  const aid = toFiniteNumber(steamAppId);
  if (aid !== null && aid > 0) {
    const intAid = Math.trunc(aid);
    return {
      steamdb_packages_url: `https://steamdb.info/app/${intAid}/subs/`,
      steam_store_url: `https://store.steampowered.com/app/${intAid}/`,
    };
  }
  const encodedTitle = encodeURIComponent(String(title || '')).replace(/%20/g, '+');
  return {
    steamdb_packages_url: `https://steamdb.info/search/?a=sub&q=${encodedTitle}`,
    steam_store_url: null,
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

/* ==========================================================================
   統一遊戲網址解析器（與後端 db.parse_game_link_query 規則 100% 一致）
   ========================================================================== */

const MAX_LINK_INPUT_LEN = 2048;
const CTRL_CHARS_RE = /[\x00-\x1f\x7f]+/g;
const DANGEROUS_SCHEME_RE = /(?:javascript|data|vbscript|file|blob|about)\s*:/i;
const SHORTCUT_STEAM_RE = /^steam:([1-9]\d{0,7})$/i;
const SHORTCUT_IG_RE = /^ig:([A-Za-z0-9][A-Za-z0-9_-]{0,63})$/i;
const SAFE_GAME_ID_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const CANDIDATE_STEAM_APPID_PREFIX_RE = /^([1-9]\d{2,7})(?:$|_)/;
const STEAM_PROTOCOL_RE =
  /^steam:\/\/(?:store|run|rungameid|nav\/games\/details)\/([1-9]\d{0,7})(?:[/?#]|$)/i;
const INDIEGALA_PATH_RE = /^\/store\/(?:game|product)\/([^/?#]+)\/([^/?#]+)(?:\/|$)/i;
const STEAM_STORE_PATH_RE = /^\/(?:agecheck\/)?app\/([1-9]\d{0,7})(?:\/([^/?#]*))?(?:\/|$)/i;
const STEAM_COMMUNITY_PATH_RE = /^\/(?:app|games)\/([1-9]\d{0,7})(?:\/|$)/i;
const APP_PATH_RE = /^\/app\/([1-9]\d{0,7})(?:\/|$)/i;
const STEAMGRIDDB_PATH_RE = /^\/steam\/([1-9]\d{0,7})(?:\/|$)/i;
const GGDEALS_PATH_RE = /^\/(?:[a-z]{2}\/)?(?:game|dlc)\/([^/?#]+)(?:\/|$)/i;
const ITAD_PATH_RE = /^\/game\/([^/?#]+)(?:\/|$)/i;
const POSITIVE_APPID_RE = /^[1-9]\d{0,7}$/;
const BARE_HOST_DISALLOWED_LEFT_RE = /[A-Za-z0-9._@/\\-]/;
const TRAILING_LINK_PUNCT_RE = /[.,;:!?)}\]>'"，。！？）】》」』、]+$/;

const STEAM_RESERVED_SEGMENTS = new Set([
  '',
  'discussions',
  'reviews',
  'announcements',
  'news',
  'events',
  'images',
  'videos',
  'workshop',
  'broadcasts',
  'guides',
  'sub',
  'bundle',
  'subs',
  'charts',
  'info',
]);

const LINK_CANDIDATE_RE =
  /(?:https?|steam):\/\/[^\s<>"'`\u3000\u3001\u3002\uff0c\uff01\uff1f\uff08\uff09\u3010\u3011\u300c\u300d\u300e\u300f]+|(?:www\.)?(?:indiegala\.com|store\.steampowered\.com|steamcommunity\.com|steamdb\.info|protondb\.com|steamcharts\.com|steamgriddb\.com|pcgamingwiki\.com|gg\.deals|isthereanydeal\.com)\/[^\s<>"'`\u3000\u3001\u3002\uff0c\uff01\uff1f\uff08\uff09\u3010\u3011\u300c\u300d\u300e\u300f]+/gi;

function safeDecodeUriComponent(raw) {
  try {
    return decodeURIComponent(String(raw || ''));
  } catch {
    return String(raw || '');
  }
}

function slugToKeywords(slug) {
  if (!slug) return '';
  const decoded = safeDecodeUriComponent(slug);
  return decoded
    .replace(/[-_+/]+/g, ' ')
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 120);
}

function extractCandidateSteamAppId(gameId) {
  const m = CANDIDATE_STEAM_APPID_PREFIX_RE.exec(String(gameId || ''));
  return m ? Number(m[1]) : null;
}

function parseSingleLinkToken(rawToken) {
  const token = String(rawToken || '').replace(TRAILING_LINK_PUNCT_RE, '');
  if (!token) return null;

  const lowToken = token.toLowerCase();
  if (lowToken.startsWith('steam://')) {
    const m = STEAM_PROTOCOL_RE.exec(token);
    if (!m) return null;
    const appId = Number(m[1]);
    return {
      source: 'steam',
      sourceLabel: 'Steam',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: '',
      canonicalQuery: `steam:${appId}`,
      rawUrl: token,
    };
  }

  let urlForParse = '';
  if (lowToken.startsWith('http://') || lowToken.startsWith('https://')) {
    urlForParse = token;
  } else if (token.includes('://')) {
    return null;
  } else {
    urlForParse = `https://${token}`;
  }

  let parts;
  try {
    parts = new URL(urlForParse);
  } catch {
    return null;
  }

  const scheme = String(parts.protocol || '').toLowerCase();
  if (scheme !== 'http:' && scheme !== 'https:') return null;
  if (parts.username || parts.password) return null;

  const host = String(parts.hostname || '').toLowerCase();
  if (!host) return null;
  const pathname = parts.pathname || '';

  // 1. IndieGala
  if (host === 'indiegala.com' || host === 'www.indiegala.com') {
    const m = INDIEGALA_PATH_RE.exec(pathname);
    if (!m) return null;
    const slugRaw = m[1];
    const gid = safeDecodeUriComponent(m[2]).trim();
    if (!SAFE_GAME_ID_RE.test(gid)) return null;
    const candAppId = extractCandidateSteamAppId(gid);
    const kw = slugToKeywords(slugRaw);
    return {
      source: 'indiegala',
      sourceLabel: 'IndieGala',
      mode: 'game_id',
      gameId: gid,
      steamAppId: candAppId,
      fallbackKeywords: kw,
      canonicalQuery: `ig:${gid}`,
      rawUrl: token,
    };
  }

  // 2. Steam Store
  if (host === 'store.steampowered.com') {
    const m = STEAM_STORE_PATH_RE.exec(pathname);
    if (!m) return null;
    const appId = Number(m[1]);
    const slugSeg = m[2] || '';
    const kw =
      slugSeg && !STEAM_RESERVED_SEGMENTS.has(slugSeg.trim().toLowerCase())
        ? slugToKeywords(slugSeg)
        : '';
    return {
      source: 'steam',
      sourceLabel: 'Steam',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: kw,
      canonicalQuery: `steam:${appId}`,
      rawUrl: token,
    };
  }

  // 3. Steam Community
  if (host === 'steamcommunity.com' || host === 'www.steamcommunity.com') {
    const m = STEAM_COMMUNITY_PATH_RE.exec(pathname);
    if (!m) return null;
    const appId = Number(m[1]);
    return {
      source: 'steam',
      sourceLabel: 'Steam',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: '',
      canonicalQuery: `steam:${appId}`,
      rawUrl: token,
    };
  }

  // 4. SteamDB
  if (host === 'steamdb.info' || host === 'www.steamdb.info') {
    const m = APP_PATH_RE.exec(pathname);
    if (!m) return null;
    const appId = Number(m[1]);
    return {
      source: 'steamdb',
      sourceLabel: 'SteamDB',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: '',
      canonicalQuery: `steam:${appId}`,
      rawUrl: token,
    };
  }

  // 5. ProtonDB
  if (host === 'protondb.com' || host === 'www.protondb.com') {
    const m = APP_PATH_RE.exec(pathname);
    if (!m) return null;
    const appId = Number(m[1]);
    return {
      source: 'protondb',
      sourceLabel: 'ProtonDB',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: '',
      canonicalQuery: `steam:${appId}`,
      rawUrl: token,
    };
  }

  // 6. SteamCharts
  if (host === 'steamcharts.com' || host === 'www.steamcharts.com') {
    const m = APP_PATH_RE.exec(pathname);
    if (!m) return null;
    const appId = Number(m[1]);
    return {
      source: 'steamcharts',
      sourceLabel: 'SteamCharts',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: '',
      canonicalQuery: `steam:${appId}`,
      rawUrl: token,
    };
  }

  // 7. SteamGridDB
  if (host === 'steamgriddb.com' || host === 'www.steamgriddb.com') {
    const m = STEAMGRIDDB_PATH_RE.exec(pathname);
    if (!m) return null;
    const appId = Number(m[1]);
    return {
      source: 'steamgriddb',
      sourceLabel: 'SteamGridDB',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: '',
      canonicalQuery: `steam:${appId}`,
      rawUrl: token,
    };
  }

  // 8. PCGamingWiki
  if (host === 'pcgamingwiki.com' || host === 'www.pcgamingwiki.com') {
    if (pathname.toLowerCase() !== '/api/appid.php') return null;
    const rawAppId = String(parts.searchParams.get('appid') || '').trim();
    if (!POSITIVE_APPID_RE.test(rawAppId)) return null;
    const appId = Number(rawAppId);
    return {
      source: 'pcgamingwiki',
      sourceLabel: 'PCGamingWiki',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: '',
      canonicalQuery: `steam:${appId}`,
      rawUrl: token,
    };
  }

  // 9. GG.deals
  if (host === 'gg.deals' || host === 'www.gg.deals') {
    const m = GGDEALS_PATH_RE.exec(pathname);
    if (!m) return null;
    const kw = slugToKeywords(m[1]);
    if (!kw) return null;
    return {
      source: 'ggdeals',
      sourceLabel: 'GG.deals',
      mode: 'slug',
      gameId: null,
      steamAppId: null,
      fallbackKeywords: kw,
      canonicalQuery: kw,
      rawUrl: token,
    };
  }

  // 10. IsThereAnyDeal
  if (host === 'isthereanydeal.com' || host === 'www.isthereanydeal.com') {
    const m = ITAD_PATH_RE.exec(pathname);
    if (!m) return null;
    const kw = slugToKeywords(m[1]);
    if (!kw) return null;
    return {
      source: 'itad',
      sourceLabel: 'IsThereAnyDeal',
      mode: 'slug',
      gameId: null,
      steamAppId: null,
      fallbackKeywords: kw,
      canonicalQuery: kw,
      rawUrl: token,
    };
  }

  return null;
}

function parsePastedGameLink(rawText) {
  if (typeof rawText !== 'string') return null;
  let text = rawText.trim();
  if (!text) return null;
  if (text.length > MAX_LINK_INPUT_LEN) {
    text = text.slice(0, MAX_LINK_INPUT_LEN);
  }

  // 嚴格封鎖危險協定（含控制字元繞過）
  const ctrlStripped = text.replace(CTRL_CHARS_RE, '');
  if (DANGEROUS_SCHEME_RE.test(ctrlStripped)) {
    return null;
  }

  // 快捷前綴：steam:<appid> / ig:<game_id>
  const mSteam = SHORTCUT_STEAM_RE.exec(text);
  if (mSteam) {
    const appId = Number(mSteam[1]);
    return {
      source: 'steam',
      sourceLabel: 'Steam',
      mode: 'steam_appid',
      gameId: null,
      steamAppId: appId,
      fallbackKeywords: '',
      canonicalQuery: `steam:${appId}`,
      rawUrl: `steam:${appId}`,
    };
  }

  const mIg = SHORTCUT_IG_RE.exec(text);
  if (mIg) {
    const gid = mIg[1];
    return {
      source: 'indiegala',
      sourceLabel: 'IndieGala',
      mode: 'game_id',
      gameId: gid,
      steamAppId: extractCandidateSteamAppId(gid),
      fallbackKeywords: '',
      canonicalQuery: `ig:${gid}`,
      rawUrl: `ig:${gid}`,
    };
  }

  // 掃描完整連結或裸網域（支援夾在分享文字中）
  LINK_CANDIDATE_RE.lastIndex = 0;
  let match;
  while ((match = LINK_CANDIDATE_RE.exec(text)) !== null) {
    const token = match[0];
    const start = match.index;
    const end = start + token.length;
    if (!token.includes('://') && start > 0) {
      const prevCh = text.charAt(start - 1);
      if (BARE_HOST_DISALLOWED_LEFT_RE.test(prevCh)) {
        continue;
      }
    }
    if (end < text.length) {
      const nextCh = text.charAt(end);
      if (nextCh === "'" || nextCh === '"' || nextCh === '`') {
        const hasMatchingOpen = start > 0 && text.charAt(start - 1) === nextCh;
        if (!hasMatchingOpen) continue;
      }
    }
    const parsed = parseSingleLinkToken(token);
    if (parsed) return parsed;
  }

  return null;
}

function extractInitialQueryFromLocation(searchStr) {
  if (!searchStr || typeof searchStr !== 'string') return '';
  let params;
  try {
    params = new URLSearchParams(searchStr);
  } catch {
    return '';
  }
  const linkParam = String(params.get('link') || '').trim();
  if (linkParam) return linkParam;
  const qParam = String(params.get('q') || '').trim();
  if (qParam) return qParam;
  const appParam = String(params.get('app') || '').trim();
  if (POSITIVE_APPID_RE.test(appParam)) {
    return `steam:${Number(appParam)}`;
  }
  return '';
}

function formatParsedLinkChipLabel(parsed) {
  if (!parsed) return '';
  if (parsed.mode === 'game_id' && parsed.gameId) {
    return t('link.chipIg', { source: parsed.sourceLabel, id: parsed.gameId });
  }
  if (parsed.mode === 'steam_appid' && parsed.steamAppId) {
    return t('link.chipApp', { source: parsed.sourceLabel, appid: parsed.steamAppId });
  }
  return t('link.chipSlug', {
    source: parsed.sourceLabel,
    keywords: parsed.fallbackKeywords || parsed.canonicalQuery || '',
  });
}

function formatParsedLinkToastText(parsed) {
  if (!parsed) return '';
  if (parsed.mode === 'game_id' && parsed.gameId) {
    return t('link.toastIg', { source: parsed.sourceLabel, id: parsed.gameId });
  }
  if (parsed.mode === 'steam_appid' && parsed.steamAppId) {
    return t('link.toastApp', { source: parsed.sourceLabel, appid: parsed.steamAppId });
  }
  return t('link.toastSlug', {
    source: parsed.sourceLabel,
    keywords: parsed.fallbackKeywords || parsed.canonicalQuery || '',
  });
}

function resolveInitialFxEnabled() {
  const saved = readStorage(STORAGE_KEYS.fxEnabled, null);
  if (saved === '1') return true;
  if (saved === '0') return false;
  const prefersReduced = Boolean(reducedMotionQuery?.matches);
  const isCoarse = isTouchOnlyDevice();
  return !prefersReduced && !isCoarse;
}

function resolveInitialPerfMode() {
  const saved = String(readStorage(STORAGE_KEYS.perfMode, '0') || '0').trim().toLowerCase();
  return saved === '1' || saved === 'low' || saved === 'true';
}

/* ==========================================================================
   應用程式狀態與 DOM 參照
   ========================================================================== */

function resolveInitialUserRegionState() {
  const setting = getSavedUserRegionSetting();
  if (setting !== 'auto') {
    return detectUserRegion({ savedRegion: setting });
  }
  if (typeof globalThis !== 'undefined' && globalThis.__IG_TEST_MODE__) {
    return { country: 'TW', currency: 'TWD', source: 'fallback', manual: false };
  }
  return detectUserRegion({ savedRegion: 'auto' });
}

const state = {
  lang: getLang(),
  userRegionSetting: getSavedUserRegionSetting(),
  userRegion: resolveInitialUserRegionState(),
  theme: readStorage(STORAGE_KEYS.theme, 'auto'),
  displayCurrency: (() => {
    const saved = String(readStorage(STORAGE_KEYS.displayCurrency, 'USD') || 'USD').toUpperCase();
    return saved === 'LOCAL' || saved === 'TWD' ? 'LOCAL' : 'USD';
  })(),
  mode: readStorage(STORAGE_KEYS.mode, 'multi') === 'single' ? 'single' : 'multi',
  singleCurrency: (readStorage(STORAGE_KEYS.singleCurrency, 'UAH') || 'UAH').toUpperCase(),
  fxEnabled: resolveInitialFxEnabled(),
  perfMode: resolveInitialPerfMode(),
  mobileTopbarOpen: false,
  advancedOpen: readStorage(STORAGE_KEYS.advancedOpen, '0') === '1',
  showcaseOpen: readStorage(STORAGE_KEYS.showcaseOpen, '1') !== '0',
  advTab: 'categories',
  activeParsedLink: null,
  hiddenLinkRescue: null,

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
    onlyWatchLater: false,
    contentType: 'all', // 'all' | 'game' | 'dlc'
    nsfwMode: (() => {
      const saved = String(readStorage(STORAGE_KEYS.nsfwMode, 'all') || 'all').trim().toLowerCase();
      return ['all', 'sfw', 'nsfw'].includes(saved) ? saved : 'all';
    })(),
    priceTrend: 'all', // 'all' | 'any_drop' | 'new_low' | 'dropped' | 'at_low'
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

  showcaseItems: [],
  showcaseAbortController: null,

  watchLater: { v: 1, items: {} },
  watchLaterLiveMap: new Map(),
  watchLaterSort: 'added_desc',
  watchLaterAbortController: null,
  watchLaterClearConfirmTimer: null,
  watchLaterClearConfirming: false,
};

const dom = {
  // 全局氣泡 Tooltip 與輕量液態玻璃 Toast
  glassTooltip: document.getElementById('glass-tooltip'),
  glassTooltipBody: document.getElementById('glass-tooltip-body'),
  glassToast: document.getElementById('glass-toast'),
  glassToastIcon: document.getElementById('glass-toast-icon'),
  glassToastIconUse: document.getElementById('glass-toast-icon-use'),
  glassToastText: document.getElementById('glass-toast-text'),

  // 頂部列
  siteTopbar: document.getElementById('site-topbar'),
  mobileTopbarMoreBtn: document.getElementById('mobile-topbar-more-btn'),
  topbarActions: document.getElementById('topbar-actions'),
  metaTimestamps: document.getElementById('meta-timestamps'),
  mobileMetaTimestamps: document.getElementById('mobile-meta-timestamps'),
  fxRateBadge: document.getElementById('fx-rate-badge'),
  fxRateValue: document.getElementById('fx-rate-value'),
  langSelect: document.getElementById('lang-select'),
  userRegionSelect: document.getElementById('user-region-select'),
  displayCurrencyGroup: document.getElementById('display-currency-group'),
  displayCurrencyLocalBtn: document.getElementById('display-currency-local-btn'),
  footerBuildInfo: document.getElementById('footer-build-info'),
  btnWatchLater: document.getElementById('btn-watch-later'),
  watchLaterBtnIconUse: document.getElementById('watch-later-btn-icon-use'),
  watchLaterBadge: document.getElementById('watch-later-badge'),
  watchLaterDropDot: document.getElementById('watch-later-drop-dot'),
  topbarLuckyBtn: document.getElementById('topbar-lucky-btn'),
  fxToggleBtn: document.getElementById('fx-toggle-btn'),
  perfModeBtn: document.getElementById('perf-mode-btn'),
  btnShortcuts: document.getElementById('btn-shortcuts'),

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

  // 歷史追蹤摘要條
  historySummaryBar: document.getElementById('history-summary-bar'),
  historyTrackedSummary: document.getElementById('history-tracked-summary'),
  historyBaselinePill: document.getElementById('history-baseline-pill'),
  historyNewLowChip: document.getElementById('history-new-low-chip'),
  historyNewLowCount: document.getElementById('history-new-low-count'),
  historyDroppedChip: document.getElementById('history-dropped-chip'),
  historyDroppedCount: document.getElementById('history-dropped-count'),
  historyAtLowChip: document.getElementById('history-at-low-chip'),
  historyAtLowCount: document.getElementById('history-at-low-count'),

  displayCurrencyButtons: Array.from(document.querySelectorAll('[data-display-currency]')),
  themeButtons: Array.from(document.querySelectorAll('[data-theme-choice]')),

  // 主工具列（第一層）
  searchInputWrap: document.getElementById('search-input-wrap'),
  searchLeadingIconUse: document.getElementById('search-leading-icon-use'),
  filterQ: document.getElementById('filter-q'),
  searchKbdHint: document.getElementById('search-kbd-hint'),
  clearQBtn: document.getElementById('clear-q-btn'),
  tabMulti: document.getElementById('tab-multi'),
  tabSingle: document.getElementById('tab-single'),
  singleCurrencyWrap: document.getElementById('single-currency-wrap'),
  singleCurrencySelect: document.getElementById('single-currency-select'),
  contentTypeButtons: Array.from(document.querySelectorAll('[data-content-type]')),
  nsfwModeGroup: document.getElementById('nsfw-mode-group'),
  nsfwModeButtons: Array.from(document.querySelectorAll('[data-nsfw-mode]')),
  priceTrendGroup: document.getElementById('price-trend-group'),
  priceTrendButtons: Array.from(document.querySelectorAll('[data-price-trend]')),

  filterHighRatedBtn: document.getElementById('filter-high-rated-btn'),
  filterOnSale: document.getElementById('filter-on-sale'),
  filterSteamOnly: document.getElementById('filter-steam-only'),
  filterHomeOnlyLabel: document.getElementById('filter-home-only-label'),
  filterHomeOnlyText: document.getElementById('filter-home-only-text'),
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
  sortOptHomeFinal: document.getElementById('sort-opt-home-final'),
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
  homeColLabel: document.getElementById('home-col-label'),

  // 詳情彈窗
  detailDialog: document.getElementById('detail-dialog'),
  detailThumbWrap: document.getElementById('detail-thumb-wrap'),
  detailTitle: document.getElementById('detail-title'),
  detailNsfwSlot: document.getElementById('detail-nsfw-slot'),
  detailSubtitle: document.getElementById('detail-subtitle'),
  detailBadges: document.getElementById('detail-badges'),
  detailBookmarkBtn: document.getElementById('detail-bookmark-btn'),
  detailBookmarkIconUse: document.getElementById('detail-bookmark-icon-use'),
  detailBookmarkLabel: document.getElementById('detail-bookmark-label'),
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
  detailHomeKpiLabel: document.getElementById('detail-home-kpi-label'),
  detailTwPrice: document.getElementById('detail-tw-price'),
  detailTwSub: document.getElementById('detail-tw-sub'),
  detailSaleStatus: document.getElementById('detail-sale-status'),
  detailSaleEnd: document.getElementById('detail-sale-end'),
  detailCurrencyCoverage: document.getElementById('detail-currency-coverage'),
  detailBestSummary: document.getElementById('detail-best-summary'),
  detailHistorySection: document.getElementById('detail-history-section'),
  detailHistoryStatusSlot: document.getElementById('detail-history-status-slot'),
  detailHistLowVal: document.getElementById('detail-hist-low-val'),
  detailHistLowSub: document.getElementById('detail-hist-low-sub'),
  detailHistUsLowVal: document.getElementById('detail-hist-us-low-val'),
  detailHistUsLowSub: document.getElementById('detail-hist-us-low-sub'),
  detailHistDaysVal: document.getElementById('detail-hist-days-val'),
  detailHistDaysSub: document.getElementById('detail-hist-days-sub'),
  detailHistoryChartWrap: document.getElementById('detail-history-chart-wrap'),
  detailHistoryChart: document.getElementById('detail-history-chart'),
  detailHistoryReadout: document.getElementById('detail-history-readout'),
  detailHistoryNote: document.getElementById('detail-history-note'),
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
  luckyNsfwSlot: document.getElementById('lucky-nsfw-slot'),
  luckyBookmarkBtn: document.getElementById('lucky-bookmark-btn'),
  luckyBookmarkIconUse: document.getElementById('lucky-bookmark-icon-use'),
  luckyBookmarkLabel: document.getElementById('lucky-bookmark-label'),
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

  // 高評價神價推薦卡片區
  highRatedShowcase: document.getElementById('high-rated-showcase'),
  highRatedShowcaseSub: document.getElementById('high-rated-showcase-sub'),
  showcaseViewAllBtn: document.getElementById('showcase-view-all-btn'),
  showcaseToggleBtn: document.getElementById('showcase-toggle-btn'),
  showcaseToggleLabel: document.getElementById('showcase-toggle-label'),
  highRatedCards: document.getElementById('high-rated-cards'),

  // 稍後觀看管理彈窗
  watchLaterDialog: document.getElementById('watch-later-dialog'),
  watchLaterSubtitle: document.getElementById('watch-later-subtitle'),
  watchLaterCloseBtn: document.getElementById('watch-later-close-btn'),
  wlCloseFooterBtn: document.getElementById('wl-close-footer-btn'),
  wlStatCount: document.getElementById('wl-stat-count'),
  wlStatCountSub: document.getElementById('wl-stat-count-sub'),
  wlStatBestTotal: document.getElementById('wl-stat-best-total'),
  wlStatBestSub: document.getElementById('wl-stat-best-sub'),
  wlStatUsTotal: document.getElementById('wl-stat-us-total'),
  wlStatSavings: document.getElementById('wl-stat-savings'),
  wlStatDroppedCount: document.getElementById('wl-stat-dropped-count'),
  wlStatDroppedSub: document.getElementById('wl-stat-dropped-sub'),
  wlFilterMainBtn: document.getElementById('wl-filter-main-btn'),
  wlFilterMainLabel: document.getElementById('wl-filter-main-label'),
  wlSortSelect: document.getElementById('wl-sort-select'),
  wlExportJsonBtn: document.getElementById('wl-export-json-btn'),
  wlImportJsonBtn: document.getElementById('wl-import-json-btn'),
  wlImportFile: document.getElementById('wl-import-file'),
  wlExportCsvBtn: document.getElementById('wl-export-csv-btn'),
  wlClearAllBtn: document.getElementById('wl-clear-all-btn'),
  wlClearAllLabel: document.getElementById('wl-clear-all-label'),
  wlLoadingBar: document.getElementById('wl-loading-bar'),
  wlEmptyState: document.getElementById('wl-empty-state'),
  wlList: document.getElementById('wl-list'),
  wlFooterHint: document.getElementById('wl-footer-hint'),

  // 鍵盤快捷鍵說明彈窗
  shortcutsDialog: document.getElementById('shortcuts-dialog'),
  shortcutsCloseBtn: document.getElementById('shortcuts-close-btn'),
  shortcutsCloseFooterBtn: document.getElementById('shortcuts-close-footer-btn'),

  // 視覺特效覆蓋層與背景貓咪圖層
  fxOverlay: document.getElementById('fx-overlay'),
  fxTrailSvg: document.getElementById('fx-trail-svg'),
  fxTrailGlowSegments: document.getElementById('fx-trail-glow-segments'),
  fxTrailSegments: document.getElementById('fx-trail-segments'),
  fxTrailSparkles: document.getElementById('fx-trail-sparkles'),
  fxBurstSvg: document.getElementById('fx-burst-svg'),
  fxBurstPool: document.getElementById('fx-burst-pool'),
  fxCatLayer: document.getElementById('fx-cat-layer'),
  fxCatSvg: document.getElementById('fx-cat-svg'),
  fxAutoscrollAnchor: document.getElementById('fx-autoscroll-anchor'),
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

  const TOOLTIP_SELECTOR = '[data-tooltip], [data-tip]';

  function getTooltipText(anchor) {
    if (!anchor) return '';
    return String(anchor.getAttribute('data-tooltip') || anchor.getAttribute('data-tip') || '').trim();
  }

  function showNow(anchor) {
    const tip = dom.glassTooltip;
    const body = dom.glassTooltipBody;
    if (!tip || !body || !anchor || !anchor.isConnected) return;

    const text = getTooltipText(anchor);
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
    const text = getTooltipText(anchor);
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
      if (event.pointerType === 'touch' || isTouchOnlyDevice()) return;
      if (hasAnyOpenGlassSelect()) return;
      const target = event.target instanceof Element ? event.target.closest(TOOLTIP_SELECTOR) : null;
      if (!target) return;
      if (target === activeAnchor && (isShown || showTimer !== null)) return;
      scheduleShow(target, 140);
    });

    document.addEventListener('pointerout', (event) => {
      if (!activeAnchor) return;
      const related = event.relatedTarget instanceof Element ? event.relatedTarget : null;
      if (related && activeAnchor.contains(related)) return;
      if (hasAnyOpenGlassSelect()) {
        hide();
        return;
      }
      const nextTooltipAnchor = related?.closest(TOOLTIP_SELECTOR) || null;
      if (nextTooltipAnchor && nextTooltipAnchor !== activeAnchor) {
        scheduleShow(nextTooltipAnchor, 90);
        return;
      }
      hide();
    });

    document.addEventListener('focusin', (event) => {
      if (isTouchOnlyDevice()) return;
      if (hasAnyOpenGlassSelect()) return;
      const target = event.target instanceof Element ? event.target.closest(TOOLTIP_SELECTOR) : null;
      if (!target) return;
      scheduleShow(target, 80);
    });

    document.addEventListener('focusout', () => hide());
    document.addEventListener('pointerdown', () => hide(), { passive: true });
    document.addEventListener('touchstart', () => hide(), { passive: true });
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
   全局 Apple 26 Liquid Glass 輕量 Toast 回饋（popover="manual" 彈窗上層可見）
   ========================================================================== */

const glassToast = (() => {
  let hideTimer = null;

  function clearTimer() {
    if (hideTimer !== null) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
  }

  function hide() {
    clearTimer();
    const toast = dom.glassToast;
    if (!toast) return;
    toast.classList.remove('is-visible', 'is-fallback-open');
    if (supportsPopover) {
      try {
        if (toast.matches(':popover-open')) {
          toast.hidePopover();
        }
      } catch {
        // 忽略已關閉狀態
      }
    }
  }

  function show(message, { icon = 'ig-icon-bookmark', tone = 'amber', durationMs = 2400 } = {}) {
    const toast = dom.glassToast;
    const textNode = dom.glassToastText;
    if (!toast || !textNode || !message) return;

    clearTimer();
    textNode.textContent = String(message);
    toast.dataset.tone = tone;
    if (dom.glassToastIconUse) {
      dom.glassToastIconUse.setAttribute('href', `#${icon}`);
    }

    if (supportsPopover) {
      try {
        if (toast.matches(':popover-open')) {
          toast.hidePopover();
        }
        toast.showPopover();
      } catch {
        toast.classList.add('is-fallback-open');
      }
    } else {
      toast.classList.add('is-fallback-open');
    }

    requestAnimationFrame(() => {
      toast.classList.add('is-visible');
    });

    hideTimer = setTimeout(() => {
      hideTimer = null;
      hide();
    }, Math.max(1000, Number(durationMs) || 2400));
  }

  return { show, hide };
})();

/* ==========================================================================
   Apple 26 Liquid Glass 自訂下拉選單元件（GlassSelect + Top-Layer Popover）
   涵蓋全站 6 個 <select>：
     #user-region-select / #lang-select / #single-currency-select /
     #quick-sort-select / #page-size-select / #wl-sort-select
   設計重點：
   - 保留底層語意 <select> 的 value / options / change 事件，100% 相容既有業務與測試
   - 使用 popover="auto" 掛載於最近 <dialog>（若有）或 document.body，自然浮於彈窗上層且非 inert
   - 選項數 > 8 自動啟用即時搜尋（4 語國家名、英文名、ISO 國碼、幣別代碼秒篩）
   - 智慧邊緣防裁切（flip-block 上下翻轉、flip-inline 右緣自動對齊、捲動/縮放自動重算）
   - 完整鍵盤無障礙（ArrowUp/Down/Home/End/Enter/Escape）與 Top-Layer 游標安全交接
   ========================================================================== */

const GLASS_SELECT_IDS = Object.freeze([
  'user-region-select',
  'lang-select',
  'single-currency-select',
  'quick-sort-select',
  'page-size-select',
  'wl-sort-select',
]);

const GLASS_SELECT_SEARCH_THRESHOLD = 8;

const GLASS_SELECT_DEFAULTS = Object.freeze({
  'user-region-select': { kind: 'region', icon: 'ig-icon-pin', minWidth: 300, maxWidth: 356 },
  'lang-select': { kind: 'lang', icon: 'ig-icon-translate', minWidth: 256, maxWidth: 304 },
  'single-currency-select': { kind: 'currency', icon: 'ig-icon-globe', minWidth: 304, maxWidth: 372 },
  'quick-sort-select': { kind: 'sort', icon: 'ig-icon-sort-both', minWidth: 238, maxWidth: 310 },
  'page-size-select': { kind: 'pagesize', icon: '', minWidth: 112, maxWidth: 164 },
  'wl-sort-select': { kind: 'wl-sort', icon: 'ig-icon-sort-both', minWidth: 242, maxWidth: 312 },
});

const glassSelectByEl = new WeakMap();
const glassSelectInstances = new Set();
let glassSelectIdSeq = 0;
let onGlassSelectCursorStateChange = null;

function hasAnyOpenGlassSelect({ exclude = null } = {}) {
  for (const inst of glassSelectInstances) {
    if (inst !== exclude && inst.isOpen()) return true;
  }
  return false;
}

function syncGlassSelectCursorGuard() {
  if (typeof document === 'undefined' || !document.body) return;
  const anyOpen = hasAnyOpenGlassSelect();
  document.body.classList.toggle('has-open-glass-select', anyOpen);
  if (anyOpen) {
    dom.fxCursorSvg?.classList.remove('is-visible', 'is-pressing');
  } else {
    onGlassSelectCursorStateChange?.();
  }
}

function closeAllGlassSelects({ except = null, restoreFocus = false } = {}) {
  for (const inst of glassSelectInstances) {
    if (inst !== except && inst.isOpen()) {
      inst.close({ restoreFocus });
    }
  }
  syncGlassSelectCursorGuard();
}

function buildLangSelectEntries(rawOptions = null) {
  const values =
    Array.isArray(rawOptions) && rawOptions.length > 0
      ? rawOptions.map((o) => String(o.value || ''))
      : SUPPORTED_LANGS;

  const extraKeywords = {
    'zh-Hant': ['zh-hant', 'zh-tw', 'tw', 'hk', 'traditional', 'chinese', '繁體', '繁体', '中文', '台灣', '台湾'],
    'zh-Hans': ['zh-hans', 'zh-cn', 'cn', 'sg', 'simplified', 'chinese', '简体', '簡體', '中文', '中国', '中國'],
    en: ['en', 'en-us', 'en-gb', 'english', 'international', '英文', '英語', '英语', '英語'],
    ja: ['ja', 'jp', 'ja-jp', 'japanese', '日本語', '日文', '日语', '日本'],
  };

  return values.map((val) => {
    const meta = LANG_META[val] || {
      code: val,
      nativeName: val,
      shortCode: String(val).toUpperCase(),
      badge: String(val).slice(0, 2).toUpperCase(),
      enSubtitle: String(val),
    };
    const kw = [
      meta.code,
      meta.nativeName,
      meta.shortCode,
      meta.badge,
      meta.enSubtitle,
      ...(extraKeywords[meta.code] || []),
    ];
    return {
      type: 'option',
      value: meta.code,
      badge: meta.badge,
      badgeVariant: 'lang',
      primaryText: meta.nativeName,
      subText: meta.enSubtitle,
      tailPill: '',
      tailTone: '',
      shortCode: meta.shortCode,
      disabled: false,
      dividerAfter: false,
      searchText: kw.join(' ').toLowerCase(),
    };
  });
}

function buildRegionSelectEntries(rawOptions = null, { lang = getLang(), autoDetected = null } = {}) {
  const detected = autoDetected || detectUserRegion({ savedRegion: 'auto' });
  const autoName = getRegionName(detected.country, lang);
  const detectedReg = getRegionInfoByCountry(detected.country);
  const sourceOpts =
    Array.isArray(rawOptions) && rawOptions.length > 0
      ? rawOptions
      : [
          { value: 'auto', text: '', disabled: false },
          ...MAJOR_REGIONS.map((r) => ({ value: r.country, text: '', disabled: false })),
        ];

  const entries = [];
  for (const opt of sourceOpts) {
    const val = String(opt.value ?? '');
    if (val === 'auto') {
      const kw = [
        'auto',
        '自動',
        '自动',
        'automatic',
        detected.country,
        detected.currency,
        autoName,
        ...(detectedReg?.name ? Object.values(detectedReg.name) : []),
        ...(detectedReg?.currencyName ? Object.values(detectedReg.currencyName) : []),
      ];
      entries.push({
        type: 'option',
        value: 'auto',
        badge: 'AUTO',
        badgeVariant: 'auto',
        primaryText: t('topbar.regionAutoTitle', { name: autoName, currency: detected.currency }, lang),
        subText: t('topbar.regionAutoSub', null, lang),
        tailPill: detected.currency,
        tailTone: '',
        disabled: Boolean(opt.disabled),
        dividerAfter: true,
        searchText: kw.join(' ').toLowerCase(),
      });
      continue;
    }

    const reg = getRegionInfoByCountry(val);
    if (reg) {
      const kw = [
        reg.country,
        reg.currency,
        reg.symbol || '',
        ...Object.values(reg.name || {}),
        ...Object.values(reg.short || {}),
        ...Object.values(reg.currencyName || {}),
      ];
      entries.push({
        type: 'option',
        value: reg.country,
        badge: reg.country,
        badgeVariant: 'code',
        primaryText: getRegionName(reg.country, lang),
        subText: '',
        tailPill: reg.currency,
        tailTone: '',
        disabled: Boolean(opt.disabled),
        dividerAfter: false,
        searchText: kw.join(' ').toLowerCase(),
      });
    } else {
      const labelText = String(opt.text || val);
      entries.push({
        type: 'option',
        value: val,
        badge: val.slice(0, 4).toUpperCase(),
        badgeVariant: 'code',
        primaryText: labelText,
        subText: '',
        tailPill: '',
        tailTone: '',
        disabled: Boolean(opt.disabled),
        dividerAfter: false,
        searchText: `${val} ${labelText}`.toLowerCase(),
      });
    }
  }
  return entries;
}

function buildCurrencySelectEntries(rawNodes, { lang = getLang(), currencyMap = state.currencyMap } = {}) {
  const entries = [];
  const pushOption = (opt) => {
    const code = String(opt.value || '').toUpperCase();
    const curInfo = currencyMap?.get(code) || null;
    const majorReg = getRegionInfoByCurrency(code);
    const locName = getLocalizedCurrencyName(code, curInfo?.name_zh || '', lang);
    const countryCodes = Array.isArray(curInfo?.country_codes)
      ? curInfo.country_codes
      : majorReg
        ? [majorReg.country]
        : [];
    const primaryRegionName = majorReg ? getRegionName(majorReg.country, lang) : '';

    let tailPill = '';
    let tailTone = '';
    if (curInfo?.is_anomaly_fx) {
      tailPill = t('advanced.tagAnomalyFx', null, lang);
      tailTone = 'warn';
    } else if (code === 'RUB') {
      tailPill = t('advanced.tagDefaultExcluded', null, lang);
      tailTone = 'rub';
    } else if (majorReg) {
      tailPill = majorReg.country;
    } else if (countryCodes.length > 0) {
      tailPill = countryCodes[0];
    }

    const subParts = [];
    if (primaryRegionName && primaryRegionName !== locName) {
      subParts.push(primaryRegionName);
    } else if (countryCodes.length > 0) {
      subParts.push(countryCodes.slice(0, 4).join(', '));
    }

    const kw = [
      code,
      locName,
      curInfo?.name_zh || '',
      String(opt.text || ''),
      ...countryCodes,
      ...(majorReg?.name ? Object.values(majorReg.name) : []),
      ...(majorReg?.short ? Object.values(majorReg.short) : []),
      ...(majorReg?.currencyName ? Object.values(majorReg.currencyName) : []),
    ];

    entries.push({
      type: 'option',
      value: String(opt.value || ''),
      badge: code,
      badgeVariant: 'code',
      primaryText: locName || code,
      subText: subParts.join(' · '),
      tailPill,
      tailTone,
      disabled: Boolean(opt.disabled),
      dividerAfter: false,
      searchText: kw.join(' ').toLowerCase(),
    });
  };

  for (const node of rawNodes) {
    if (node.kind === 'group') {
      if (node.label) {
        entries.push({ type: 'group', label: node.label });
      }
      for (const childOpt of node.options) {
        pushOption(childOpt);
      }
    } else {
      pushOption(node);
    }
  }
  return entries;
}

function extractRawSelectStructure(selectEl) {
  const nodes = [];
  const flatOptions = [];
  if (!selectEl) return { nodes, flatOptions };

  const children = Array.from(selectEl.children || []);
  if (children.length > 0) {
    for (const child of children) {
      const tag = String(child.tagName || '').toUpperCase();
      if (tag === 'OPTGROUP') {
        const groupOpts = Array.from(child.children || [])
          .filter((c) => String(c.tagName || '').toUpperCase() === 'OPTION')
          .map((opt) => ({
            kind: 'option',
            value: String(opt.value ?? ''),
            text: String(opt.textContent || '').trim(),
            disabled: Boolean(opt.disabled),
          }));
        nodes.push({ kind: 'group', label: String(child.label || child.getAttribute?.('label') || '').trim(), options: groupOpts });
        flatOptions.push(...groupOpts);
      } else if (tag === 'OPTION') {
        const item = {
          kind: 'option',
          value: String(child.value ?? ''),
          text: String(child.textContent || '').trim(),
          disabled: Boolean(child.disabled),
        };
        nodes.push(item);
        flatOptions.push(item);
      }
    }
  } else if (selectEl.options) {
    for (const opt of Array.from(selectEl.options)) {
      const item = {
        kind: 'option',
        value: String(opt.value ?? ''),
        text: String(opt.textContent || '').trim(),
        disabled: Boolean(opt.disabled),
      };
      nodes.push(item);
      flatOptions.push(item);
    }
  }
  return { nodes, flatOptions };
}

function buildGlassSelectEntriesFromSelect(
  selectEl,
  kind,
  { lang = getLang(), autoDetected = null, currencyMap = state.currencyMap } = {}
) {
  const { nodes, flatOptions } = extractRawSelectStructure(selectEl);

  if (kind === 'lang') {
    return buildLangSelectEntries(flatOptions);
  }
  if (kind === 'region') {
    return buildRegionSelectEntries(flatOptions, { lang, autoDetected });
  }
  if (kind === 'currency') {
    return buildCurrencySelectEntries(nodes, { lang, currencyMap });
  }

  const entries = [];
  const pushPlain = (opt) => {
    const labelText = String(opt.text || opt.value || '');
    entries.push({
      type: 'option',
      value: String(opt.value ?? ''),
      badge: '',
      badgeVariant: '',
      primaryText: labelText,
      subText: '',
      tailPill: '',
      tailTone: '',
      disabled: Boolean(opt.disabled),
      dividerAfter: false,
      searchText: `${opt.value || ''} ${labelText}`.toLowerCase(),
    });
  };

  for (const node of nodes) {
    if (node.kind === 'group') {
      if (node.label) entries.push({ type: 'group', label: node.label });
      for (const childOpt of node.options) pushPlain(childOpt);
    } else {
      pushPlain(node);
    }
  }
  return entries;
}

function filterGlassSelectEntries(entries, rawQuery) {
  const needle = String(rawQuery || '').trim().toLowerCase();
  if (!needle) return entries;
  const tokens = needle.split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return entries;

  const matchesOption = (item) => {
    const hay = String(item.searchText || '');
    return tokens.every((tok) => hay.includes(tok));
  };

  const out = [];
  let pendingGroup = null;
  for (const entry of entries) {
    if (entry.type === 'group') {
      pendingGroup = entry;
      continue;
    }
    if (entry.type === 'option' && matchesOption(entry)) {
      if (pendingGroup) {
        out.push(pendingGroup);
        pendingGroup = null;
      }
      out.push({ ...entry, dividerAfter: false });
    }
  }
  return out;
}

function buildGlassSelectTriggerModel(
  selectEl,
  kind,
  entries,
  { lang = getLang(), autoDetected = null, icon = '' } = {}
) {
  const currentValue = String(selectEl?.value ?? '');
  const optionEntries = entries.filter((e) => e.type === 'option');
  const selected = optionEntries.find((e) => e.value === currentValue) || optionEntries[0] || null;

  if (kind === 'lang') {
    const meta = LANG_META[selected?.value || currentValue] || LANG_META['zh-Hant'];
    return {
      icon: icon || 'ig-icon-translate',
      primaryText: meta.nativeName,
      codeBadge: meta.shortCode,
      tailPill: '',
    };
  }

  if (kind === 'region') {
    const detected = autoDetected || detectUserRegion({ savedRegion: 'auto' });
    if (!currentValue || currentValue === 'auto') {
      return {
        icon: icon || 'ig-icon-pin',
        primaryText: t('topbar.regionAutoShort', { country: detected.country }, lang),
        codeBadge: '',
        tailPill: detected.currency,
      };
    }
    const reg = getRegionInfoByCountry(currentValue);
    if (reg) {
      return {
        icon: icon || 'ig-icon-pin',
        primaryText: getRegionName(reg.country, lang),
        codeBadge: '',
        tailPill: reg.currency,
      };
    }
  }

  if (kind === 'currency' && selected) {
    return {
      icon: icon || 'ig-icon-globe',
      primaryText: selected.primaryText,
      codeBadge: '',
      tailPill: selected.badge || selected.value,
    };
  }

  return {
    icon,
    primaryText: selected ? selected.primaryText : '',
    codeBadge: '',
    tailPill: '',
  };
}

function mountGlassSelect(selectEl, options = {}) {
  if (!selectEl || typeof document === 'undefined') return null;
  if (glassSelectByEl.has(selectEl)) {
    const existing = glassSelectByEl.get(selectEl);
    existing.refresh();
    return existing;
  }

  const preset = GLASS_SELECT_DEFAULTS[selectEl.id] || {};
  const hostEl =
    selectEl.closest?.('.glass-select-host') ||
    (() => {
      const wrap = el('div', { className: 'glass-select-host' });
      selectEl.parentNode?.insertBefore(wrap, selectEl);
      wrap.append(selectEl);
      return wrap;
    })();

  const kind = options.kind || hostEl.dataset?.glassSelect || preset.kind || 'generic';
  const icon = options.icon ?? hostEl.dataset?.glassIcon ?? preset.icon ?? '';
  const minWidth = Number(options.minWidth || preset.minWidth || 180);
  const maxWidth = Number(options.maxWidth || preset.maxWidth || 340);

  glassSelectIdSeq += 1;
  const listboxId = `glass-select-listbox-${glassSelectIdSeq}`;

  // 隱藏原生 <select> 但完整保留在 DOM（value / options / change 事件 100% 相容）
  hostEl.classList.add('is-enhanced');
  selectEl.classList.add('glass-select-native--hidden');
  selectEl.tabIndex = -1;
  selectEl.setAttribute('aria-hidden', 'true');

  // 建立液態玻璃觸發膠囊按鈕
  const triggerBtn = el('button', {
    type: 'button',
    className: `glass-select-trigger glass-select-trigger--${kind}`,
    'aria-haspopup': 'listbox',
    'aria-expanded': 'false',
    'aria-controls': listboxId,
  });
  hostEl.append(triggerBtn);

  // 建立 Top-Layer 液態玻璃浮層面板（若在 <dialog> 內則掛載於該 <dialog> 避免 inert 阻擋點擊）
  const popoverEl = el('div', {
    className: `glass-select-popover glass-select-popover--${kind}`,
    popover: 'auto',
    dataset: {
      glassSelectPopover: kind,
      placement: 'bottom',
      align: 'start',
    },
  });

  const headerEl = el('div', { className: 'glass-select-header', hidden: true });
  const searchWrapEl = el('div', { className: 'glass-select-search-wrap', hidden: true });
  const searchInputEl = el('input', {
    type: 'search',
    className: 'glass-select-search-input',
    autocomplete: 'off',
    spellcheck: 'false',
  });
  const searchClearBtn = el(
    'button',
    {
      type: 'button',
      className: 'glass-select-search-clear',
      hidden: true,
    },
    svgIcon('ig-icon-close', { width: 12, height: 12 })
  );
  searchWrapEl.append(
    svgIcon('ig-icon-search', { width: 14, height: 14, className: 'svg-icon glass-select-search-icon' }),
    searchInputEl,
    searchClearBtn
  );

  const listEl = el('div', {
    id: listboxId,
    className: 'glass-select-list',
    role: 'listbox',
    tabindex: '-1',
  });

  popoverEl.append(headerEl, searchWrapEl, listEl);
  const mountRoot = selectEl.closest?.('dialog') || document.body;
  mountRoot?.append(popoverEl);

  let allEntries = [];
  let visibleOptions = [];
  let optionButtons = [];
  let activeIndex = -1;
  let searchQuery = '';
  let isSearchEnabled = false;
  let openFlag = false;
  let wasOpenAtPointerDown = false;
  let typeaheadBuf = '';
  let typeaheadTimer = null;

  function isOpen() {
    if (popoverEl.classList.contains('is-fallback-open')) {
      return true;
    }
    if (supportsPopover) {
      try {
        return popoverEl.matches(':popover-open');
      } catch {
        return openFlag;
      }
    }
    return openFlag;
  }

  function syncTriggerAttrs() {
    const ariaLabel = selectEl.getAttribute('aria-label') || '';
    if (ariaLabel) {
      triggerBtn.setAttribute('aria-label', ariaLabel);
      listEl.setAttribute('aria-label', ariaLabel);
    }
    const tipText = selectEl.getAttribute('data-tip') || selectEl.getAttribute('data-tooltip') || '';
    if (tipText) {
      triggerBtn.setAttribute('data-tip', tipText);
    } else {
      triggerBtn.removeAttribute('data-tip');
    }
    triggerBtn.disabled = Boolean(selectEl.disabled);
  }

  function renderTriggerContent() {
    const model = buildGlassSelectTriggerModel(selectEl, kind, allEntries, { icon });
    const leadChildren = [];
    if (model.icon) {
      leadChildren.push(
        svgIcon(model.icon, {
          width: kind === 'lang' ? 15 : 14,
          height: kind === 'lang' ? 15 : 14,
          className: 'svg-icon glass-select-trigger-icon',
        })
      );
    }
    leadChildren.push(el('span', { className: 'glass-select-trigger-text', text: model.primaryText }));
    if (model.codeBadge) {
      leadChildren.push(el('span', { className: 'glass-select-lang-code', text: model.codeBadge }));
    }
    if (model.tailPill) {
      leadChildren.push(el('span', { className: 'glass-select-trigger-pill', text: model.tailPill }));
    }

    triggerBtn.replaceChildren(
      el('span', { className: 'glass-select-trigger-lead' }, ...leadChildren),
      svgIcon('ig-icon-chevron-down', {
        width: 13,
        height: 13,
        className: 'svg-icon glass-select-chevron',
      })
    );
  }

  function renderPopoverChrome() {
    if (kind === 'lang') {
      headerEl.hidden = false;
      headerEl.replaceChildren(
        el(
          'span',
          { className: 'glass-select-header-lead' },
          svgIcon('ig-icon-translate', { width: 14, height: 14 }),
          el('span', { text: t('select.langMenuHeader') })
        )
      );
    } else if (kind === 'region') {
      headerEl.hidden = false;
      headerEl.replaceChildren(
        el(
          'span',
          { className: 'glass-select-header-lead' },
          svgIcon('ig-icon-pin', { width: 13, height: 13 }),
          el('span', { text: t('select.regionMenuHeader') })
        )
      );
    } else {
      headerEl.hidden = true;
      headerEl.replaceChildren();
    }

    const totalOptionCount = allEntries.filter((e) => e.type === 'option').length;
    isSearchEnabled = totalOptionCount > GLASS_SELECT_SEARCH_THRESHOLD;
    searchWrapEl.hidden = !isSearchEnabled;

    if (isSearchEnabled) {
      const placeholderKey =
        kind === 'region'
          ? 'select.searchRegionPlaceholder'
          : kind === 'currency'
            ? 'select.searchCurrencyPlaceholder'
            : 'select.searchGenericPlaceholder';
      searchInputEl.setAttribute('placeholder', t(placeholderKey));
      searchInputEl.setAttribute('aria-label', t(placeholderKey));
      searchClearBtn.setAttribute('aria-label', t('select.searchClearAria'));
      searchClearBtn.hidden = searchQuery === '';
    }
  }

  function setActiveOptionIndex(idx, { scroll = true } = {}) {
    if (optionButtons.length === 0) {
      activeIndex = -1;
      return;
    }
    const clamped = Math.max(0, Math.min(optionButtons.length - 1, idx));
    activeIndex = clamped;
    for (let i = 0; i < optionButtons.length; i += 1) {
      optionButtons[i].classList.toggle('is-active', i === clamped);
    }
    if (scroll && optionButtons[clamped]?.scrollIntoView) {
      optionButtons[clamped].scrollIntoView({ block: 'nearest' });
    }
  }

  function selectValueAndClose(nextValue) {
    const valStr = String(nextValue ?? '');
    const changed = selectEl.value !== valStr;
    if (changed) {
      selectEl.value = valStr;
    }
    renderTriggerContent();
    close({ restoreFocus: true });
    if (changed) {
      selectEl.dispatchEvent(new Event('change', { bubbles: true }));
    }
  }

  function renderOptionsList() {
    const filtered = isSearchEnabled ? filterGlassSelectEntries(allEntries, searchQuery) : allEntries;
    const currentValue = String(selectEl.value ?? '');
    const frag = document.createDocumentFragment();
    visibleOptions = [];
    optionButtons = [];

    let selectedIdx = -1;
    for (const entry of filtered) {
      if (entry.type === 'group') {
        frag.append(el('div', { className: 'glass-select-group-label', role: 'presentation', text: entry.label }));
        continue;
      }

      const idx = visibleOptions.length;
      const isSelected = entry.value === currentValue;
      if (isSelected && selectedIdx === -1) selectedIdx = idx;
      visibleOptions.push(entry);

      const children = [];
      if (entry.badge) {
        const badgeCls =
          entry.badgeVariant === 'auto'
            ? 'glass-select-badge glass-select-badge--auto'
            : entry.badgeVariant === 'lang'
              ? 'glass-select-badge glass-select-badge--lang'
              : 'glass-select-badge';
        children.push(el('span', { className: badgeCls, text: entry.badge }));
      }

      const mainNodes = [el('span', { className: 'glass-select-opt-title', text: entry.primaryText })];
      if (entry.subText) {
        mainNodes.push(el('span', { className: 'glass-select-opt-sub', text: entry.subText }));
      }
      children.push(el('span', { className: 'glass-select-opt-main' }, ...mainNodes));

      const tailNodes = [];
      if (entry.tailPill) {
        const pillCls =
          entry.tailTone === 'warn'
            ? 'glass-select-cur-pill glass-select-cur-pill--warn'
            : entry.tailTone === 'rub'
              ? 'glass-select-cur-pill glass-select-cur-pill--rub'
              : 'glass-select-cur-pill';
        tailNodes.push(el('span', { className: pillCls, text: entry.tailPill }));
      }
      tailNodes.push(
        el(
          'span',
          { className: 'glass-select-check', 'aria-hidden': 'true' },
          svgIcon('ig-icon-check', { width: 14, height: 14 })
        )
      );
      children.push(el('span', { className: 'glass-select-opt-tail' }, ...tailNodes));

      const optBtn = el(
        'button',
        {
          type: 'button',
          className: 'glass-select-option',
          role: 'option',
          tabindex: '-1',
          disabled: entry.disabled,
          'aria-selected': String(isSelected),
          dataset: { value: entry.value },
          onPointerEnter: () => setActiveOptionIndex(idx, { scroll: false }),
          onClick: (event) => {
            event.preventDefault();
            event.stopPropagation();
            if (!entry.disabled) {
              selectValueAndClose(entry.value);
            }
          },
        },
        ...children
      );

      optionButtons.push(optBtn);
      frag.append(optBtn);

      if (entry.dividerAfter) {
        frag.append(el('div', { className: 'glass-select-divider', role: 'separator' }));
      }
    }

    if (visibleOptions.length === 0) {
      frag.append(
        el('div', {
          className: 'glass-select-empty',
          role: 'status',
          text: t('select.emptySearch', { query: searchQuery.trim() }),
        })
      );
    }

    listEl.replaceChildren(frag);
    if (visibleOptions.length > 0) {
      setActiveOptionIndex(selectedIdx >= 0 ? selectedIdx : 0, { scroll: false });
    } else {
      activeIndex = -1;
    }
  }

  function positionPopover() {
    if (!isOpen() || !triggerBtn.isConnected) return;
    const rect = triggerBtn.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const isNarrowMobile = vw <= 640;
    const EDGE = isNarrowMobile ? 8 : 12;
    const GAP = 6;

    // 若觸發鈕已完全滾出可視區域，優雅收起避免浮層懸空飄浮
    if (rect.width === 0 && rect.height === 0) {
      close({ restoreFocus: false });
      return;
    }
    if (rect.bottom < -12 || rect.top > vh + 12) {
      close({ restoreFocus: false });
      return;
    }

    const desiredWidth = Math.min(vw - EDGE * 2, Math.max(rect.width, minWidth));
    const cappedWidth = Math.min(vw - EDGE * 2, Math.min(desiredWidth, Math.max(rect.width, maxWidth)));
    popoverEl.style.width = `${Math.round(cappedWidth)}px`;

    const spaceBelow = Math.max(0, vh - rect.bottom - EDGE - GAP);
    const spaceAbove = Math.max(0, rect.top - EDGE - GAP);

    const headerH = headerEl.hidden ? 0 : headerEl.offsetHeight || 34;
    const searchH = searchWrapEl.hidden ? 0 : searchWrapEl.offsetHeight || 46;
    const chromeH = headerH + searchH + 4;

    // 決定上下放置（flip-block：下方空間不足且上方較充裕時向上翻轉）
    const maxPanelCap = isNarrowMobile ? Math.min(420, Math.floor(vh * 0.68)) : 380;
    const preferredListH = Math.min(maxPanelCap - chromeH, Math.max(120, listEl.scrollHeight || 220));
    const needTotalH = chromeH + preferredListH;
    let placement = 'bottom';
    if (spaceBelow < Math.min(needTotalH, 240) && spaceAbove > spaceBelow) {
      placement = 'top';
    }

    const availBlock = Math.max(120, Math.min(maxPanelCap, placement === 'bottom' ? spaceBelow : spaceAbove));
    const listMaxH = Math.max(88, Math.min(isNarrowMobile ? 300 : 340, availBlock - chromeH));
    listEl.style.maxHeight = `${Math.round(listMaxH)}px`;

    const actualPanelW = popoverEl.offsetWidth || cappedWidth;
    const actualPanelH = popoverEl.offsetHeight || Math.min(needTotalH, availBlock);

    // 決定水平放置（flip-inline：右側溢出時自動靠右對齊觸發鈕右緣）
    let align = 'start';
    let left = rect.left;
    if (left + actualPanelW > vw - EDGE) {
      align = 'end';
      left = rect.right - actualPanelW;
    }
    left = Math.max(EDGE, Math.min(vw - actualPanelW - EDGE, left));

    let top = placement === 'bottom' ? rect.bottom + GAP : rect.top - actualPanelH - GAP;
    top = Math.max(EDGE, Math.min(vh - actualPanelH - EDGE, top));

    popoverEl.dataset.placement = placement;
    popoverEl.dataset.align = align;
    popoverEl.style.left = `${Math.round(left)}px`;
    popoverEl.style.top = `${Math.round(top)}px`;
  }

  function handleWindowScroll(event) {
    if (!isOpen()) return;
    const target = event?.target;
    if (target instanceof Node && popoverEl.contains(target)) return;
    positionPopover();
  }

  function handleWindowResize() {
    if (!isOpen()) return;
    positionPopover();
  }

  function handleFallbackOutsidePointerDown(event) {
    if (!isOpen() || supportsPopover) return;
    const target = event.target;
    if (target instanceof Node && (popoverEl.contains(target) || triggerBtn.contains(target))) {
      return;
    }
    close({ restoreFocus: false });
  }

  function onOpenedState() {
    openFlag = true;
    triggerBtn.classList.add('is-open');
    triggerBtn.setAttribute('aria-expanded', 'true');
    glassTooltip.hide();
    syncGlassSelectCursorGuard();

    window.addEventListener('scroll', handleWindowScroll, { capture: true, passive: true });
    window.addEventListener('resize', handleWindowResize, { passive: true });
    if (!supportsPopover) {
      document.addEventListener('pointerdown', handleFallbackOutsidePointerDown, true);
    }

    positionPopover();
    requestAnimationFrame(() => {
      if (!isOpen()) return;
      positionPopover();
      if (activeIndex >= 0 && optionButtons[activeIndex]?.scrollIntoView) {
        optionButtons[activeIndex].scrollIntoView({ block: 'nearest' });
      }
      if (isSearchEnabled && !isTouchOnlyDevice()) {
        searchInputEl.focus({ preventScroll: true });
      } else {
        listEl.focus({ preventScroll: true });
      }
    });
  }

  function onClosedState({ restoreFocus = false } = {}) {
    openFlag = false;
    triggerBtn.classList.remove('is-open');
    triggerBtn.setAttribute('aria-expanded', 'false');
    window.removeEventListener('scroll', handleWindowScroll, { capture: true });
    window.removeEventListener('resize', handleWindowResize);
    if (!supportsPopover) {
      document.removeEventListener('pointerdown', handleFallbackOutsidePointerDown, true);
    }

    if (searchQuery) {
      searchQuery = '';
      searchInputEl.value = '';
      searchClearBtn.hidden = true;
    }
    syncGlassSelectCursorGuard();
    if (restoreFocus && triggerBtn.isConnected) {
      triggerBtn.focus({ preventScroll: true });
    }
  }

  function open() {
    if (selectEl.disabled) return;
    refresh();
    glassTooltip.hide();
    closeAllGlassSelects({ except: instance, restoreFocus: false });
    searchQuery = '';
    searchInputEl.value = '';
    searchClearBtn.hidden = true;
    renderOptionsList();

    if (supportsPopover) {
      try {
        if (!popoverEl.matches(':popover-open')) {
          popoverEl.showPopover();
          syncGlassSelectCursorGuard();
        } else {
          onOpenedState();
        }
      } catch {
        popoverEl.classList.add('is-fallback-open');
        onOpenedState();
      }
    } else {
      popoverEl.classList.add('is-fallback-open');
      onOpenedState();
    }
  }

  function close({ restoreFocus = false } = {}) {
    if (!isOpen()) return;
    if (supportsPopover) {
      try {
        if (popoverEl.matches(':popover-open')) {
          popoverEl.hidePopover();
          popoverEl.classList.remove('is-fallback-open');
          syncGlassSelectCursorGuard();
          if (restoreFocus && triggerBtn.isConnected) {
            triggerBtn.focus({ preventScroll: true });
          }
          return;
        }
      } catch {
        // 退回手動狀態清理
      }
    }
    popoverEl.classList.remove('is-fallback-open');
    onClosedState({ restoreFocus });
  }

  function handlePopoverKeydown(event) {
    if (!isOpen()) return;
    const key = event.key;
    if (key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      close({ restoreFocus: true });
      return;
    }
    if (key === 'Tab') {
      close({ restoreFocus: false });
      return;
    }
    if (key === 'ArrowDown') {
      event.preventDefault();
      if (optionButtons.length > 0) {
        setActiveOptionIndex((activeIndex + 1) % optionButtons.length);
      }
      return;
    }
    if (key === 'ArrowUp') {
      event.preventDefault();
      if (optionButtons.length > 0) {
        setActiveOptionIndex((activeIndex - 1 + optionButtons.length) % optionButtons.length);
      }
      return;
    }
    if (key === 'Home') {
      if (event.target === searchInputEl && searchInputEl.value) return;
      event.preventDefault();
      if (optionButtons.length > 0) setActiveOptionIndex(0);
      return;
    }
    if (key === 'End') {
      if (event.target === searchInputEl && searchInputEl.value) return;
      event.preventDefault();
      if (optionButtons.length > 0) setActiveOptionIndex(optionButtons.length - 1);
      return;
    }
    if (key === 'Enter' || (key === ' ' && event.target !== searchInputEl)) {
      event.preventDefault();
      const chosen = visibleOptions[activeIndex];
      if (chosen && !chosen.disabled) {
        selectValueAndClose(chosen.value);
      }
      return;
    }

    // 非搜尋面板支援快捷字元跳轉
    if (
      !isSearchEnabled &&
      key.length === 1 &&
      !event.ctrlKey &&
      !event.metaKey &&
      !event.altKey
    ) {
      typeaheadBuf += key.toLowerCase();
      clearTimeout(typeaheadTimer);
      typeaheadTimer = setTimeout(() => {
        typeaheadBuf = '';
      }, 650);
      const hitIdx = visibleOptions.findIndex((item) =>
        String(item.searchText || '').includes(typeaheadBuf)
      );
      if (hitIdx >= 0) {
        setActiveOptionIndex(hitIdx);
      }
    }
  }

  function refresh() {
    allEntries = buildGlassSelectEntriesFromSelect(selectEl, kind);
    syncTriggerAttrs();
    renderTriggerContent();
    renderPopoverChrome();
    if (isOpen()) {
      renderOptionsList();
      positionPopover();
    }
  }

  // 事件綁定
  triggerBtn.addEventListener('pointerdown', () => {
    wasOpenAtPointerDown = isOpen();
  });

  triggerBtn.addEventListener('click', (event) => {
    event.preventDefault();
    if (wasOpenAtPointerDown) {
      wasOpenAtPointerDown = false;
      close({ restoreFocus: true });
      return;
    }
    if (isOpen()) {
      close({ restoreFocus: true });
    } else {
      open();
    }
  });

  triggerBtn.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp' || event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      if (!isOpen()) {
        open();
      }
    }
  });

  popoverEl.addEventListener('beforetoggle', (event) => {
    if (event.newState === 'open') {
      document.body?.classList?.toggle('has-open-glass-select', true);
      dom.fxCursorSvg?.classList.remove('is-visible', 'is-pressing');
    } else if (event.newState === 'closed') {
      queueMicrotask(() => {
        syncGlassSelectCursorGuard();
      });
    }
  });

  popoverEl.addEventListener('toggle', (event) => {
    if (event.newState === 'open') {
      onOpenedState();
    } else {
      popoverEl.classList.remove('is-fallback-open');
      onClosedState({ restoreFocus: false });
    }
  });

  popoverEl.addEventListener('keydown', handlePopoverKeydown);

  searchInputEl.addEventListener('input', () => {
    searchQuery = searchInputEl.value;
    searchClearBtn.hidden = searchQuery === '';
    renderOptionsList();
    positionPopover();
  });

  searchClearBtn.addEventListener('click', (event) => {
    event.preventDefault();
    event.stopPropagation();
    searchQuery = '';
    searchInputEl.value = '';
    searchClearBtn.hidden = true;
    renderOptionsList();
    positionPopover();
    searchInputEl.focus({ preventScroll: true });
  });

  // 同步外部程式直接對原 <select> 的 change 或 label 點擊焦點導轉
  selectEl.addEventListener('change', () => {
    refresh();
  });
  selectEl.addEventListener('focus', () => {
    triggerBtn.focus({ preventScroll: true });
  });

  if (selectEl.id) {
    const boundLabels = document.querySelectorAll?.(`label[for="${selectEl.id}"]`) || [];
    for (const lbl of boundLabels) {
      lbl.addEventListener('click', (event) => {
        event.preventDefault();
        triggerBtn.focus({ preventScroll: true });
        if (!isOpen()) open();
      });
    }
  }

  // MutationObserver 自動監聽底層 <select> 的 option 重建與屬性更新
  let mo = null;
  if (typeof MutationObserver !== 'undefined') {
    mo = new MutationObserver(() => {
      refresh();
    });
    mo.observe(selectEl, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: ['data-tip', 'data-tooltip', 'aria-label', 'disabled'],
    });
  }

  const instance = {
    selectEl,
    hostEl,
    triggerBtn,
    popoverEl,
    listEl,
    searchInputEl,
    kind,
    open,
    close,
    isOpen,
    refresh,
    destroy() {
      close({ restoreFocus: false });
      mo?.disconnect();
      triggerBtn.remove();
      popoverEl.remove();
      selectEl.classList.remove('glass-select-native--hidden');
      selectEl.removeAttribute('aria-hidden');
      selectEl.tabIndex = 0;
      hostEl.classList.remove('is-enhanced');
      glassSelectByEl.delete(selectEl);
      glassSelectInstances.delete(instance);
      syncGlassSelectCursorGuard();
    },
  };

  glassSelectByEl.set(selectEl, instance);
  glassSelectInstances.add(instance);
  refresh();
  return instance;
}

function refreshGlassSelect(selectEl) {
  if (!selectEl) return;
  const inst = glassSelectByEl.get(selectEl);
  if (inst) {
    inst.refresh();
  }
}

function refreshAllGlassSelects() {
  for (const inst of glassSelectInstances) {
    inst.refresh();
  }
}

function initAllGlassSelects() {
  const mounted = [];
  for (const id of GLASS_SELECT_IDS) {
    const sel = document.getElementById(id);
    if (sel) {
      const inst = mountGlassSelect(sel);
      if (inst) mounted.push(inst);
    }
  }
  return mounted;
}

/* ==========================================================================
   原生 <dialog open> Top-Layer 游標保護（確保游標在任何彈窗下 100% 可見）
   ========================================================================== */

function hasAnyOpenDialog() {
  return Boolean(
    dom.detailDialog?.open ||
      dom.luckyDialog?.open ||
      dom.watchLaterDialog?.open ||
      dom.shortcutsDialog?.open ||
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
   - 雙切面水晶幾何摺紙鼠標（指尖 (2,2) 零延遲貼合 + Hover 微光菱形 + 中鍵防 Autoscroll 覆蓋保護）
   - 小雪風純 SVG 白貓跟隨夥伴（456 px/s 輕快追逐、安全 84px 停靠不擋點擊、停穩自動移交純 CSS 待機）
   - 雙層極光流光絲帶（底層 16 段 1.5→8.5px 霓虹柔光 + 內層 16 段 0.8→3.4px 高對比亮芯）+ 12 顆星芒/菱形星塵
   - 3 層次超明顯華麗純 SVG 點擊粒子（780ms、22px 中心閃星 + 雙粗亮波紋 + 20 顆高飽和粒子，4 槽位物件池零 GC）
   ========================================================================== */

const fxEngine = (() => {
  const MAX_TRAIL_POINTS = 17; // 17 點構成 16 條獨立線段
  const TRAIL_SEGMENTS = MAX_TRAIL_POINTS - 1;
  const TRAIL_TTL_MS = 260;
  const TRAIL_SPARKLE_POOL = 12;

  const BURST_POOL_SIZE = 4;
  const BURST_DURATION_MS = 780;
  const BURST_STREAKS = 6;
  const BURST_STARS = 6;
  const BURST_DIAMONDS = 4;
  const BURST_DOTS = 4;

  // 小雪風白貓夥伴物理與停機常數（位於背景毛玻璃後方，親密貼近鼠標約 33px 且永不擋前景點擊，追逐極速 456 px/s）
  const CAT_FOLLOW_OFFSET_X = 26;
  const CAT_FOLLOW_OFFSET_Y = 20; // 中心距指尖約 32.8px，黏在游標旁又於毛玻璃下方絕不擋點擊
  const CAT_SAFE_DIST = Math.hypot(CAT_FOLLOW_OFFSET_X, CAT_FOLLOW_OFFSET_Y); // 約 32.80px
  const CAT_SAFE_MIN_CLEARANCE = 24; // 視口邊界翻折時保持自然距離
  const CAT_RUN_START_DIST = 42; // 滑鼠稍移就歡快黏上來追
  const CAT_AVOID_MIN_DIST = 16; // 僅在游標幾乎重疊貓咪中心時輕微讓開
  const CAT_STEER_BUFFER_DIST = 28; // 平滑繞行感應半徑
  const CAT_SETTLE_DIST = 2.4;
  const CAT_SETTLE_SPEED = 18;
  const CAT_IDLE_RAF_GRACE_MS = 300;
  const CAT_MAX_SPEED = 456; // 輕快活潑追逐極速 (760 × 0.6 = 456 px/s)
  const CAT_APPROACH_GAIN = 5.4; // 平滑緩停比例增益（臨界阻尼近零過衝）
  const CAT_AVOID_GAIN = 6.8; // 主動避讓時輕快讓位的起步增益
  const CAT_VELOCITY_SMOOTH = 10.5; // 幀率無關阻尼平滑係數
  const CAT_EDGE_MARGIN = 32;

  // 純 SVG 液態玻璃中鍵自動捲動常數（支援單擊鎖定與按住拖曳雙手勢）
  const AUTOSCROLL_DEADZONE = 12;
  const AUTOSCROLL_CLICK_MAX_MS = 240;
  const AUTOSCROLL_CLICK_MAX_DIST = 8;

  // 高飽和雙主題點擊粒子色盤：淺色背景採深飽和寶石色防止被白底吃掉，深色背景採高亮度霓虹色
  const SEMANTIC_PALETTES_LIGHT = {
    brand: ['#0284c7', '#2563eb', '#7c3aed', '#db2777', '#0891b2'],
    lucky: ['#d97706', '#ea580c', '#e11d48', '#b45309', '#9333ea'],
    emerald: ['#059669', '#0d9488', '#0284c7', '#16a34a', '#2563eb'],
    steamdb: ['#0369a1', '#0284c7', '#4f46e5', '#0e7490', '#7c3aed'],
  };

  const SEMANTIC_PALETTES_DARK = {
    brand: ['#38bdf8', '#60a5fa', '#c084fc', '#f472b6', '#22d3ee'],
    lucky: ['#fde047', '#fbbf24', '#fb7185', '#f97316', '#f472b6'],
    emerald: ['#34d399', '#2dd4bf', '#38bdf8', '#a3e635', '#6ee7b7'],
    steamdb: ['#38bdf8', '#22d3ee', '#818cf8', '#c084fc', '#7dd3fc'],
  };

  // 雙層極光流光 4 停點（尾段霓虹紫粉 -> 中段電光藍 -> 指尖亮天青）
  const AURORA_STOPS_DARK = [
    [244, 114, 182], // #f472b6 尾段霓虹粉
    [192, 132, 252], // #c084fc 霓虹紫
    [96, 165, 250],  // #60a5fa 中段電光藍
    [56, 189, 248],  // #38bdf8 指尖亮天青
  ];
  const AURORA_STOPS_LIGHT = [
    [219, 39, 119],  // #db2777 飽滿洋紅粉
    [147, 51, 234],  // #9333ea 飽滿紫晶
    [37, 99, 235],   // #2563eb 飽滿電光藍
    [2, 132, 199],   // #0284c7 飽滿亮天青
  ];

  function sampleAuroraHex(frac, dark) {
    const stops = dark ? AURORA_STOPS_DARK : AURORA_STOPS_LIGHT;
    const clamped = Math.max(0, Math.min(1, frac));
    const scaled = clamped * (stops.length - 1);
    const idx = Math.min(stops.length - 2, Math.floor(scaled));
    const localT = scaled - idx;
    const c0 = stops[idx];
    const c1 = stops[idx + 1];
    const r = Math.round(c0[0] + (c1[0] - c0[0]) * localT);
    const g = Math.round(c0[1] + (c1[1] - c0[1]) * localT);
    const b = Math.round(c0[2] + (c1[2] - c0[2]) * localT);
    return `rgb(${r},${g},${b})`;
  }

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
  const trailGlowSegmentEls = [];
  const trailSegmentEls = [];
  const trailSparkles = [];
  let nextSparkleIdx = 0;

  const burstSlots = [];
  let nextBurstSlot = 0;

  // 純 SVG 液態玻璃中鍵自動捲動狀態
  let autoScrollActive = false;
  let autoScrollMode = null; // 'holding' | 'locked'
  let autoScrollAnchorX = 0;
  let autoScrollAnchorY = 0;
  let autoScrollStartTs = 0;
  let autoScrollMovedBeyondDrag = false;
  let autoScrollHorizEl = null;
  let suppressNextClick = false;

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
      !state.perfMode &&
      !Boolean(reducedMotionQuery?.matches) &&
      !isTouchOnlyDevice()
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

    // 軌跡星塵（放大 1.6 倍：半徑 6.4px 四角星芒 + 5.6px 微型菱形晶粒）
    const trailStarPath = 'M0 -6.4 L1.75 -1.75 L6.4 0 L1.75 1.75 L0 6.4 L-1.75 1.75 L-6.4 0 L-1.75 -1.75 Z';
    const trailDiamondPath = 'M0 -5.6 L4.6 0 L0 5.6 L-4.6 0 Z';
    // 點擊粒子（全面放大 1.8–2.2 倍：半徑 22px 中心閃星 + 12.5px 大四角星 + 9.5px 空心菱形）
    const flashStarPath = 'M0 -22 L4.6 -4.6 L22 0 L4.6 4.6 L0 22 L-4.6 4.6 L-22 0 L-4.6 -4.6 Z';
    const sharpStarPath = 'M0 -12.5 L3.0 -3.0 L12.5 0 L3.0 3.0 L0 12.5 L-3.0 3.0 L-12.5 0 L-3.0 -3.0 Z';
    const hollowDiamondPath = 'M0 -9.5 L9.5 0 L0 9.5 L-9.5 0 Z';

    // 1a. 預建 16 條底層霓虹柔光帶線段（尾部 1.5px -> 指尖 8.5px，極光漸變色）
    const glowFrag = document.createDocumentFragment();
    for (let i = 0; i < TRAIL_SEGMENTS; i += 1) {
      const glowSeg = svgEl('line', {
        x1: 0,
        y1: 0,
        x2: 0,
        y2: 0,
        stroke: '#38bdf8',
        'stroke-width': '2',
        'stroke-linecap': 'round',
        opacity: '0',
      });
      trailGlowSegmentEls.push(glowSeg);
      glowFrag.append(glowSeg);
    }
    dom.fxTrailGlowSegments?.replaceChildren(glowFrag);

    // 1b. 預建 16 條內層高對比亮芯光帶線段（尾部 0.8px -> 指尖 3.4px，opacity 0 -> 0.96）
    const segFrag = document.createDocumentFragment();
    for (let i = 0; i < TRAIL_SEGMENTS; i += 1) {
      const seg = svgEl('line', {
        x1: 0,
        y1: 0,
        x2: 0,
        y2: 0,
        stroke: '#ffffff',
        'stroke-width': '1',
        'stroke-linecap': 'round',
        opacity: '0',
      });
      trailSegmentEls.push(seg);
      segFrag.append(seg);
    }
    dom.fxTrailSegments?.replaceChildren(segFrag);

    // 2. 預建 12 顆沿軌跡飄散的發光四角星芒與微型菱形晶粒（壽命約 360ms）
    const spkFrag = document.createDocumentFragment();
    for (let i = 0; i < TRAIL_SPARKLE_POOL; i += 1) {
      const isDiamond = i % 2 === 1;
      const node = svgEl('path', {
        d: isDiamond ? trailDiamondPath : trailStarPath,
        fill: '#38bdf8',
        stroke: '#ffffff',
        'stroke-width': isDiamond ? '1.1' : '0.85',
        'stroke-linejoin': 'round',
        opacity: '0',
      });
      spkFrag.append(node);
      trailSparkles.push({
        el: node,
        isDiamond,
        active: false,
        bornTs: 0,
        ttl: 360,
        x: 0,
        y: 0,
        vx: 0,
        vy: 0,
        rot: 0,
        rotSpeed: 150,
        scale: 1,
      });
    }
    dom.fxTrailSparkles?.replaceChildren(spkFrag);

    // 3. 預建 4 槽位 3 層次超明顯華麗點擊粒子池（1 中心 22px 閃星 + 2 粗亮波紋 + 20 顆大粒子）
    const burstFrag = document.createDocumentFragment();
    for (let s = 0; s < BURST_POOL_SIZE; s += 1) {
      const group = svgEl('g', { opacity: '0' });

      // Layer 1: 大號中心銳利閃光四角星（半徑 22px，純白亮芯 + 語意彩光邊）
      const flashStar = svgEl('path', {
        d: flashStarPath,
        fill: '#ffffff',
        stroke: '#38bdf8',
        'stroke-width': '2.3',
        'stroke-linejoin': 'round',
        opacity: '0',
      });
      group.append(flashStar);

      // Layer 2: 內環加粗實線波紋（3.4px, 6->50px）+ 外環延遲 70ms 旋轉虛線波紋（2.3px, 10->78px）
      const innerRing = svgEl('circle', {
        cx: 0,
        cy: 0,
        r: 6,
        fill: 'none',
        stroke: '#38bdf8',
        'stroke-width': '3.4',
        opacity: '0',
      });
      const outerRing = svgEl('circle', {
        cx: 0,
        cy: 0,
        r: 10,
        fill: 'none',
        stroke: '#60a5fa',
        'stroke-width': '2.3',
        'stroke-dasharray': '8 6',
        opacity: '0',
      });
      group.append(innerRing, outerRing);

      // Layer 3: 20 顆放大 1.8–2.2 倍高飽和物理微粒（6 光絲 + 6 大四角星 + 4 空心菱形 + 4 大圓點）
      const streaks = [];
      for (let i = 0; i < BURST_STREAKS; i += 1) {
        const line = svgEl('line', {
          x1: 0,
          y1: 0,
          x2: 0,
          y2: 0,
          stroke: '#38bdf8',
          'stroke-width': '3.8',
          'stroke-linecap': 'round',
          opacity: '0',
        });
        group.append(line);
        streaks.push({ el: line, angle: 0, dist: 95, len: 32, phase: 0 });
      }

      const stars = [];
      for (let i = 0; i < BURST_STARS; i += 1) {
        const node = svgEl('path', {
          d: sharpStarPath,
          fill: '#60a5fa',
          stroke: '#ffffff',
          'stroke-width': '0.95',
          'stroke-linejoin': 'round',
          opacity: '0',
        });
        group.append(node);
        stars.push({
          el: node,
          angle: 0,
          dist: 96,
          gravity: 22,
          rotStart: 0,
          rotDelta: 170,
          scale: 1,
          phase: 0,
        });
      }

      const diamonds = [];
      for (let i = 0; i < BURST_DIAMONDS; i += 1) {
        const node = svgEl('path', {
          d: hollowDiamondPath,
          fill: 'none',
          stroke: '#c084fc',
          'stroke-width': '2.5',
          'stroke-linejoin': 'round',
          opacity: '0',
        });
        group.append(node);
        diamonds.push({
          el: node,
          angle: 0,
          dist: 76,
          gravity: 16,
          rotStart: 0,
          rotDelta: 155,
          scale: 1,
          phase: 0,
        });
      }

      const dots = [];
      for (let i = 0; i < BURST_DOTS; i += 1) {
        const node = svgEl('circle', {
          cx: 0,
          cy: 0,
          r: 4.6,
          fill: '#38bdf8',
          stroke: '#ffffff',
          'stroke-width': '1.1',
          opacity: '0',
        });
        group.append(node);
        dots.push({
          el: node,
          angle: 0,
          dist: 60,
          gravity: 24,
          baseR: 4.6,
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
        duration: BURST_DURATION_MS,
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
        '#topbar-lucky-btn, #filter-lucky-btn, #lucky-reroll-btn, .btn-lucky, .quick-pill-amber, #btn-watch-later, .btn-watch-later, .btn-bookmark'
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
    const dark = isDarkThemeActive();
    const color = sampleAuroraHex(0.25 + Math.random() * 0.75, dark);
    const angle = Math.random() * Math.PI * 2;
    const speed = 14 + Math.random() * 24;
    spk.active = true;
    spk.bornTs = now;
    spk.ttl = 330 + Math.random() * 70; // 均值 ~365ms
    spk.x = x + (Math.random() - 0.5) * 9;
    spk.y = y + (Math.random() - 0.5) * 9;
    spk.vx = Math.cos(angle) * speed;
    spk.vy = Math.sin(angle) * speed + 9;
    spk.rot = Math.random() * 140;
    spk.rotSpeed = (Math.random() > 0.5 ? 1 : -1) * (120 + Math.random() * 140);
    spk.scale = 0.78 + Math.random() * 0.52;
    spk.el.setAttribute('fill', color);
    spk.el.setAttribute('stroke', dark ? '#ffffff' : '#f8fafc');
  }

  function spawnClickBurst(x, y, semantic = 'brand') {
    if (!active || document.hidden || hasAnyOpenDialog()) return;
    const dark = isDarkThemeActive();
    const paletteMap = dark ? SEMANTIC_PALETTES_DARK : SEMANTIC_PALETTES_LIGHT;
    const palette = paletteMap[semantic] || paletteMap.brand;
    const slot = burstSlots[nextBurstSlot];
    nextBurstSlot = (nextBurstSlot + 1) % BURST_POOL_SIZE;

    slot.active = true;
    slot.startTs = performance.now();
    slot.duration = BURST_DURATION_MS;
    slot.cx = x;
    slot.cy = y;

    slot.group.setAttribute('opacity', '1');
    slot.flashStar.setAttribute('fill', '#ffffff');
    slot.flashStar.setAttribute('stroke', palette[0]);
    slot.flashStar.setAttribute('stroke-width', dark ? '2.1' : '2.6');

    slot.innerRing.setAttribute('cx', x.toFixed(1));
    slot.innerRing.setAttribute('cy', y.toFixed(1));
    slot.innerRing.setAttribute('stroke', palette[0]);

    slot.outerRing.setAttribute('cx', x.toFixed(1));
    slot.outerRing.setAttribute('cy', y.toFixed(1));
    slot.outerRing.setAttribute('stroke', palette[2]);

    const baseAngle = Math.random() * Math.PI * 0.5;
    const rimStroke = dark ? '#ffffff' : 'rgba(255,255,255,0.92)';

    // 6 條長且粗亮的徑向煙火光絲（射程 64–125px）
    for (let i = 0; i < slot.streaks.length; i += 1) {
      const st = slot.streaks[i];
      st.angle = baseAngle + (Math.PI * 2 * i) / BURST_STREAKS + (Math.random() - 0.5) * 0.24;
      st.dist = 64 + Math.random() * 61; // 64–125px
      st.len = 26 + Math.random() * 18;
      st.phase = Math.random() * Math.PI * 2;
      st.el.setAttribute('stroke', palette[i % palette.length]);
    }

    // 6 顆大號銳利四角星芒（射程 56–124px）
    for (let i = 0; i < slot.stars.length; i += 1) {
      const star = slot.stars[i];
      star.angle = baseAngle + Math.PI / 6 + (Math.PI * 2 * i) / BURST_STARS + (Math.random() - 0.5) * 0.26;
      star.dist = 56 + Math.random() * 68; // 56–124px
      star.gravity = 18 + Math.random() * 18;
      star.rotStart = Math.random() * 180;
      star.rotDelta = (Math.random() > 0.5 ? 1 : -1) * (135 + Math.random() * 175);
      star.scale = 0.85 + Math.random() * 0.48;
      star.phase = Math.random() * Math.PI * 2;
      star.el.setAttribute('fill', palette[(i + 1) % palette.length]);
      star.el.setAttribute('stroke', rimStroke);
    }

    // 4 顆醒目空心幾何菱形框（射程 48–98px）
    for (let i = 0; i < slot.diamonds.length; i += 1) {
      const dm = slot.diamonds[i];
      dm.angle = baseAngle + Math.PI / 8 + (Math.PI * 2 * i) / BURST_DIAMONDS + (Math.random() - 0.5) * 0.3;
      dm.dist = 48 + Math.random() * 50; // 48–98px
      dm.gravity = 14 + Math.random() * 14;
      dm.rotStart = Math.random() * 180;
      dm.rotDelta = (Math.random() > 0.5 ? 1 : -1) * (115 + Math.random() * 155);
      dm.scale = 0.82 + Math.random() * 0.42;
      dm.phase = Math.random() * Math.PI * 2;
      dm.el.setAttribute('stroke', palette[(i + 2) % palette.length]);
    }

    // 4 顆大高光實心圓點（射程 42–82px）
    for (let i = 0; i < slot.dots.length; i += 1) {
      const dt = slot.dots[i];
      dt.angle = baseAngle + (Math.PI * 3) / 8 + (Math.PI * 2 * i) / BURST_DOTS + (Math.random() - 0.5) * 0.34;
      dt.dist = 42 + Math.random() * 40; // 42–82px
      dt.gravity = 20 + Math.random() * 16;
      dt.baseR = 3.8 + Math.random() * 2.2;
      dt.phase = Math.random() * Math.PI * 2;
      dt.el.setAttribute('fill', palette[(i + 3) % palette.length]);
      dt.el.setAttribute('stroke', rimStroke);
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
    for (const seg of trailGlowSegmentEls) {
      seg.setAttribute('opacity', '0');
    }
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

    // 步頻與上下彈跳對齊 456 px/s 輕快活潑追逐：清晰小跑步伐，緩停時幅度平滑歸零收步
    const speedNorm = Math.min(1, nextSpeed / CAT_MAX_SPEED);
    const gaitAmp = Math.min(1, nextSpeed / 220);
    const strideFreq = 8.0 + speedNorm * 11.5;
    catRunPhase += strideFreq * dt;

    const hopWave = Math.abs(Math.sin(catRunPhase));
    const bounceY = -hopWave * (4.4 * gaitAmp);
    const tiltDeg = 6.8 * speedNorm;
    const shadowScale = 1 - hopWave * (0.16 * gaitAmp);

    const legSwing = Math.sin(catRunPhase) * (26 * gaitAmp);
    const pawCross = Math.cos(catRunPhase) * (13.5 * gaitAmp);
    const tailSwing = Math.sin(catRunPhase * 1.08) * (17 * gaitAmp) - 6 * gaitAmp;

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

    // 1. 游標 1:1 零延遲指尖貼合 + 雙層極光流光絲帶（底層 1.5->8.5px 霓虹柔光 + 內層 0.8->3.4px 高對比亮芯）
    if (pointerVisible && !dialogOpen) {
      dom.fxCursorSvg.style.transform = `translate3d(${pointerX.toFixed(1)}px, ${pointerY.toFixed(1)}px, 0)`;

      // 依壽命 260ms 自然清除過期點
      while (trailPoints.length > 0 && now - trailPoints[0].bornTs > TRAIL_TTL_MS) {
        trailPoints.shift();
      }

      const ptCount = trailPoints.length;
      if (ptCount >= 2) {
        keepRunning = true;
        const dark = isDarkThemeActive();
        const glowPeakOpacity = dark ? 0.36 : 0.44;
        const segCount = ptCount - 1;
        for (let i = 0; i < TRAIL_SEGMENTS; i += 1) {
          const glowSeg = trailGlowSegmentEls[i];
          const seg = trailSegmentEls[i];
          if (i < segCount) {
            const p0 = trailPoints[i];
            const p1 = trailPoints[i + 1];
            const orderFrac = (i + 1) / segCount; // 尾部接近 0 -> 指尖為 1
            const lifeFrac = Math.max(0, 1 - (now - p1.bornTs) / TRAIL_TTL_MS);
            const weight = orderFrac * lifeFrac;
            const x1 = p0.x.toFixed(1);
            const y1 = p0.y.toFixed(1);
            const x2 = p1.x.toFixed(1);
            const y2 = p1.y.toFixed(1);
            const auroraColor = sampleAuroraHex(orderFrac, dark);

            // 底層霓虹柔光帶：線寬 1.5px -> 8.5px，透明度 0 -> 0.36(深)/0.44(淺)
            glowSeg.setAttribute('x1', x1);
            glowSeg.setAttribute('y1', y1);
            glowSeg.setAttribute('x2', x2);
            glowSeg.setAttribute('y2', y2);
            glowSeg.setAttribute('stroke', auroraColor);
            glowSeg.setAttribute('stroke-width', (1.5 + weight * 7.0).toFixed(2));
            glowSeg.setAttribute('opacity', (weight * glowPeakOpacity).toFixed(2));

            // 內層高對比亮芯光帶：線寬 0.8px -> 3.4px，透明度 0 -> 0.96
            seg.setAttribute('x1', x1);
            seg.setAttribute('y1', y1);
            seg.setAttribute('x2', x2);
            seg.setAttribute('y2', y2);
            seg.setAttribute(
              'stroke',
              dark ? (orderFrac > 0.65 ? '#ffffff' : '#e0f2fe') : orderFrac > 0.72 ? '#f0f9ff' : auroraColor
            );
            seg.setAttribute('stroke-width', (0.8 + weight * 2.6).toFixed(2));
            seg.setAttribute('opacity', (weight * 0.96).toFixed(2));
          } else {
            glowSeg.setAttribute('opacity', '0');
            seg.setAttribute('opacity', '0');
          }
        }
      } else {
        for (let i = 0; i < TRAIL_SEGMENTS; i += 1) {
          trailGlowSegmentEls[i].setAttribute('opacity', '0');
          trailSegmentEls[i].setAttribute('opacity', '0');
        }
        if (ptCount === 1) keepRunning = true;
      }

      // 沿軌跡輕微飄散的 12 顆明顯發光四角星芒與微型菱形晶粒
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
        const sc = spk.scale * (1 - t * 0.45);
        spk.el.setAttribute(
          'transform',
          `translate(${sx.toFixed(1)} ${sy.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${sc.toFixed(2)})`
        );
        spk.el.setAttribute('opacity', ((1 - t) * 0.92).toFixed(2));
      }
    } else if (trailPoints.length > 0) {
      clearTrail();
    }

    // 2. 3 層次超明顯華麗純 SVG 點擊粒子（780ms、22px 中心閃星 + 雙粗亮波紋 + 20 顆大粒子）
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

      // Layer 1: 大號中心閃光四角星（半徑 22px，210ms 爆發縮滅）
      const flashT = elapsed / 210;
      if (flashT < 1) {
        const flashScale =
          flashT < 0.32 ? 0.4 + (flashT / 0.32) * 0.95 : 1.35 * (1 - (flashT - 0.32) / 0.68);
        const flashRot = flashT * 52;
        slot.flashStar.setAttribute(
          'transform',
          `translate(${cx.toFixed(1)} ${cy.toFixed(1)}) rotate(${flashRot.toFixed(1)}) scale(${Math.max(0.05, flashScale).toFixed(2)})`
        );
        slot.flashStar.setAttribute('opacity', (1 - flashT * 0.95).toFixed(2));
      } else {
        slot.flashStar.setAttribute('opacity', '0');
      }

      // Layer 2a: 內環加粗實線波紋（3.4px, 6px -> 50px, 起始 opacity 0.96, 0..440ms）
      const innerT = elapsed / 440;
      if (innerT < 1) {
        const ie = 1 - Math.pow(1 - innerT, 3);
        slot.innerRing.setAttribute('r', (6 + ie * 44).toFixed(1));
        slot.innerRing.setAttribute('stroke-width', (3.4 * (1 - innerT * 0.58)).toFixed(2));
        slot.innerRing.setAttribute('opacity', ((1 - innerT) * 0.96).toFixed(2));
      } else {
        slot.innerRing.setAttribute('opacity', '0');
      }

      // Layer 2b: 外環旋轉虛線波紋（延遲 70ms, 2.3px, 10px -> 78px, 起始 opacity 0.85, 70..680ms）
      const outerElapsed = elapsed - 70;
      const outerT = outerElapsed / 610;
      if (outerT > 0 && outerT < 1) {
        const oe = 1 - Math.pow(1 - outerT, 3);
        const oRot = oe * 88;
        slot.outerRing.setAttribute('r', (10 + oe * 68).toFixed(1));
        slot.outerRing.setAttribute('stroke-width', (2.3 * (1 - outerT * 0.52)).toFixed(2));
        slot.outerRing.setAttribute(
          'transform',
          `rotate(${oRot.toFixed(1)} ${cx.toFixed(1)} ${cy.toFixed(1)})`
        );
        slot.outerRing.setAttribute('opacity', ((1 - outerT) * 0.85).toFixed(2));
      } else {
        slot.outerRing.setAttribute('opacity', '0');
      }

      // Layer 3: 20 顆多型態物理微粒（急爆緩停 1-(1-t)^4 + 微重力 + 尾段閃爍）
      const easeBurst = 1 - Math.pow(1 - t, 4);
      const fadeBase = Math.max(0, 1 - Math.pow(t, 1.55));

      // 3a: 6 條長且粗亮的徑向煙火光絲（0..560ms）
      const streakT = Math.min(1, elapsed / 560);
      if (streakT < 1) {
        const headEase = 1 - Math.pow(1 - streakT, 4);
        const tailEase = 1 - Math.pow(1 - Math.max(0, streakT - 0.18) / 0.82, 3);
        const sAlpha = Math.max(0, 1 - Math.pow(streakT, 1.35));
        for (const st of slot.streaks) {
          const cos = Math.cos(st.angle);
          const sin = Math.sin(st.angle);
          const headDist = st.dist * headEase;
          const tailDist = Math.max(0, st.dist * tailEase - st.len * (1 - streakT));
          st.el.setAttribute('x1', (cx + cos * tailDist).toFixed(1));
          st.el.setAttribute('y1', (cy + sin * tailDist).toFixed(1));
          st.el.setAttribute('x2', (cx + cos * headDist).toFixed(1));
          st.el.setAttribute('y2', (cy + sin * headDist).toFixed(1));
          st.el.setAttribute('stroke-width', (3.8 * (1 - streakT * 0.55)).toFixed(2));
          st.el.setAttribute('opacity', (sAlpha * 0.98).toFixed(2));
        }
      } else {
        for (const st of slot.streaks) st.el.setAttribute('opacity', '0');
      }

      // 3b: 6 顆大號銳利四角星芒
      for (const star of slot.stars) {
        const px = cx + Math.cos(star.angle) * star.dist * easeBurst;
        const py = cy + Math.sin(star.angle) * star.dist * easeBurst + t * t * star.gravity;
        const rot = star.rotStart + star.rotDelta * easeBurst;
        const sc = star.scale * (1 - t * 0.42);
        const twinkle = t > 0.48 ? 0.65 + 0.35 * Math.sin(t * 30 + star.phase) : 1;
        star.el.setAttribute(
          'transform',
          `translate(${px.toFixed(1)} ${py.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${sc.toFixed(2)})`
        );
        star.el.setAttribute('opacity', (fadeBase * twinkle * 0.98).toFixed(2));
      }

      // 3c: 4 顆醒目空心幾何菱形框
      for (const dm of slot.diamonds) {
        const px = cx + Math.cos(dm.angle) * dm.dist * easeBurst;
        const py = cy + Math.sin(dm.angle) * dm.dist * easeBurst + t * t * dm.gravity;
        const rot = dm.rotStart + dm.rotDelta * easeBurst;
        const sc = dm.scale * (1 - t * 0.36);
        const twinkle = t > 0.52 ? 0.7 + 0.3 * Math.sin(t * 26 + dm.phase) : 1;
        dm.el.setAttribute(
          'transform',
          `translate(${px.toFixed(1)} ${py.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${sc.toFixed(2)})`
        );
        dm.el.setAttribute('opacity', (fadeBase * twinkle * 0.94).toFixed(2));
      }

      // 3d: 4 顆大高光實心圓點
      for (const dt of slot.dots) {
        const px = cx + Math.cos(dt.angle) * dt.dist * easeBurst;
        const py = cy + Math.sin(dt.angle) * dt.dist * easeBurst + t * t * dt.gravity;
        const twinkle = t > 0.45 ? 0.65 + 0.35 * Math.sin(t * 34 + dt.phase) : 1;
        dt.el.setAttribute('cx', px.toFixed(1));
        dt.el.setAttribute('cy', py.toFixed(1));
        dt.el.setAttribute('r', Math.max(0.8, dt.baseR * (1 - t * 0.48)).toFixed(2));
        dt.el.setAttribute('opacity', (fadeBase * twinkle * 0.98).toFixed(2));
      }
    }

    // 2.5 純 SVG 液態玻璃中鍵自動捲動（超過 12px 死區後平滑加速捲動，幀率無關）
    if (autoScrollActive) {
      if (dialogOpen) {
        stopAutoScroll();
      } else {
        keepRunning = true;
        const frameScale = dt * 60;
        const dy = pointerY - autoScrollAnchorY;
        const absDy = Math.abs(dy);
        let vy = 0;
        if (absDy > AUTOSCROLL_DEADZONE) {
          vy =
            Math.sign(dy) *
            Math.min(48, Math.pow((absDy - AUTOSCROLL_DEADZONE) / 14, 1.55) * 4.5) *
            frameScale;
          window.scrollBy(0, vy);
        }
        dom.fxAutoscrollAnchor?.classList.toggle('is-scroll-up', dy < -AUTOSCROLL_DEADZONE);
        dom.fxAutoscrollAnchor?.classList.toggle('is-scroll-down', dy > AUTOSCROLL_DEADZONE);

        if (autoScrollHorizEl && autoScrollHorizEl.isConnected) {
          const dx = pointerX - autoScrollAnchorX;
          const absDx = Math.abs(dx);
          if (absDx > 24) {
            const vx =
              Math.sign(dx) *
              Math.min(36, Math.pow((absDx - 24) / 16, 1.45) * 3.5) *
              frameScale;
            autoScrollHorizEl.scrollLeft += vx;
          }
        }
      }
    }

    if (keepRunning) {
      rafId = requestAnimationFrame(tick);
    }
  }

  function findHorizontalScrollContainer(targetEl) {
    let cur = targetEl instanceof Element ? targetEl : null;
    while (cur && cur !== document.body && cur !== document.documentElement) {
      if (cur.scrollWidth > cur.clientWidth + 2) {
        const overflowX = window.getComputedStyle(cur).overflowX;
        if (overflowX === 'auto' || overflowX === 'scroll') {
          return cur;
        }
      }
      cur = cur.parentElement;
    }
    return null;
  }

  function startAutoScroll(x, y, targetEl) {
    autoScrollActive = true;
    autoScrollMode = 'holding';
    autoScrollAnchorX = x;
    autoScrollAnchorY = y;
    autoScrollStartTs = performance.now();
    autoScrollMovedBeyondDrag = false;
    autoScrollHorizEl = findHorizontalScrollContainer(targetEl);
    pointerX = x;
    pointerY = y;
    if (dom.fxAutoscrollAnchor) {
      dom.fxAutoscrollAnchor.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`;
      dom.fxAutoscrollAnchor.classList.remove('is-scroll-up', 'is-scroll-down');
      dom.fxAutoscrollAnchor.classList.add('is-visible');
    }
    ensureLoop();
  }

  function stopAutoScroll() {
    if (!autoScrollActive) return;
    autoScrollActive = false;
    autoScrollMode = null;
    autoScrollMovedBeyondDrag = false;
    autoScrollHorizEl = null;
    dom.fxAutoscrollAnchor?.classList.remove('is-visible', 'is-scroll-up', 'is-scroll-down');
  }

  function syncCursorActiveState() {
    if (!active) return;
    const dialogOpen = hasAnyOpenDialog();
    const selectOpen = hasAnyOpenGlassSelect();
    document.body.classList.toggle('fx-cursor-active', active);
    document.body.classList.toggle('has-open-dialog', dialogOpen);
    document.body.classList.toggle('has-open-glass-select', selectOpen);
    if (dialogOpen || selectOpen) {
      stopAutoScroll();
      dom.fxCursorSvg?.classList.remove('is-visible', 'is-pressing');
    } else if (pointerVisible && dom.fxCursorSvg) {
      dom.fxCursorSvg.style.transform = `translate3d(${pointerX.toFixed(1)}px, ${pointerY.toFixed(1)}px, 0)`;
      dom.fxCursorSvg.classList.add('is-visible');
    }
  }

  function handlePointerMove(event) {
    if (!active || event.pointerType !== 'mouse') return;
    if (hasAnyOpenDialog()) {
      pointerX = event.clientX;
      pointerY = event.clientY;
      pointerVisible = true;
      lastSparkleX = pointerX;
      lastSparkleY = pointerY;
      stopAutoScroll();
      syncDialogCursorGuard();
      return;
    }
    if (hasAnyOpenGlassSelect()) {
      pointerX = event.clientX;
      pointerY = event.clientY;
      pointerVisible = true;
      lastSparkleX = pointerX;
      lastSparkleY = pointerY;
      stopAutoScroll();
      syncGlassSelectCursorGuard();
      return;
    }

    const now = performance.now();
    pointerX = event.clientX;
    pointerY = event.clientY;

    if (
      autoScrollActive &&
      autoScrollMode === 'holding' &&
      Math.hypot(pointerX - autoScrollAnchorX, pointerY - autoScrollAnchorY) >=
        AUTOSCROLL_CLICK_MAX_DIST
    ) {
      autoScrollMovedBeyondDrag = true;
    }

    if (!pointerVisible) {
      pointerVisible = true;
      lastSparkleX = pointerX;
      lastSparkleY = pointerY;
    }
    syncCursorActiveState();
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

    // 沿軌跡每移動約 20px 飄散 1 顆發光星芒／菱形星塵
    if (Math.hypot(pointerX - lastSparkleX, pointerY - lastSparkleY) >= 20) {
      lastSparkleX = pointerX;
      lastSparkleY = pointerY;
      spawnTrailSparkle(pointerX, pointerY, now);
    }

    updateHoverState(event.target);
    ensureLoop();
  }

  // 純 SVG 液態玻璃自訂中鍵自動捲動：
  // 僅於自訂鼠標啟用且無 <dialog> 開啟、且非 a[href] 連結時攔截系統醜黑四向游標並啟動平滑自動捲動；
  // 支援單擊鎖定與按住拖曳雙手勢，並 100% 保留中鍵點擊連結開新分頁與特效關閉時原生態行為
  function handleMouseDown(event) {
    if (!active || hasAnyOpenDialog() || hasAnyOpenGlassSelect()) return;

    if (autoScrollActive && autoScrollMode === 'locked') {
      event.preventDefault();
      stopAutoScroll();
      if (event.button === 0) {
        suppressNextClick = true;
      }
      syncCursorActiveState();
      return;
    }

    if (event.button === 1) {
      const inLink = event.target instanceof Element && Boolean(event.target.closest('a[href]'));
      if (!inLink) {
        event.preventDefault();
        startAutoScroll(event.clientX, event.clientY, event.target);
      }
      syncCursorActiveState();
    }
  }

  function handleWindowMouseUp(event) {
    if (!autoScrollActive || autoScrollMode !== 'holding' || event.button !== 1) return;
    const elapsed = performance.now() - autoScrollStartTs;
    const dist = Math.hypot(pointerX - autoScrollAnchorX, pointerY - autoScrollAnchorY);
    if (
      elapsed < AUTOSCROLL_CLICK_MAX_MS &&
      !autoScrollMovedBeyondDrag &&
      dist < AUTOSCROLL_CLICK_MAX_DIST
    ) {
      // 單擊切換模式：原地輕點中鍵後放開，保持自動捲動鎖定
      autoScrollMode = 'locked';
    } else {
      // 按住拖曳模式：放開中鍵立即停止捲動並隱藏錨點
      stopAutoScroll();
    }
    syncCursorActiveState();
  }

  function handleDocumentClickCapture(event) {
    if (suppressNextClick) {
      suppressNextClick = false;
      event.preventDefault();
      event.stopPropagation();
    }
  }

  function handleAutoScrollKeyDown(event) {
    if (autoScrollActive && event.key === 'Escape') {
      stopAutoScroll();
    }
  }

  function handlePointerDown(event) {
    if (!active) return;
    if (autoScrollActive) return;
    if (
      event.button === 1 &&
      event.pointerType === 'mouse' &&
      !hasAnyOpenDialog() &&
      !hasAnyOpenGlassSelect()
    ) {
      syncCursorActiveState();
      return;
    }
    if (event.button !== 0) return;
    if (event.pointerType === 'mouse' && !hasAnyOpenDialog() && !hasAnyOpenGlassSelect()) {
      dom.fxCursorSvg?.classList.add('is-pressing');
      const semantic = detectClickSemantic(event.target);
      spawnClickBurst(event.clientX, event.clientY, semantic);
      catLastActivityTs = performance.now();
      triggerCatReaction(semantic === 'lucky' ? 'star' : 'heart', { hop: true });
    }
  }

  function handlePointerUp() {
    dom.fxCursorSvg?.classList.remove('is-pressing');
    syncCursorActiveState();
  }

  function handleWindowFocus() {
    syncCursorActiveState();
    syncDialogCursorGuard();
    syncGlassSelectCursorGuard();
  }

  function handleWindowBlur() {
    stopAutoScroll();
    handleMouseLeave();
  }

  function handleMouseLeave() {
    if (autoScrollActive && autoScrollMode === 'holding') return;
    pointerVisible = false;
    dom.fxCursorSvg?.classList.remove('is-visible', 'is-pressing', 'is-text-input');
    hideCatCompanion({ resetPosition: false });
    clearTrail();
  }

  function applyState() {
    buildPoolsOnce();
    const effectiveFx = state.fxEnabled && !state.perfMode;
    const shouldRun = canRunMotionFx();
    active = shouldRun;

    document.documentElement.dataset.fx = effectiveFx ? 'on' : 'off';
    document.body.classList.toggle('fx-enabled', shouldRun);
    document.body.classList.toggle('fx-cursor-active', shouldRun);

    if (dom.fxToggleBtn) {
      dom.fxToggleBtn.classList.toggle('is-active', effectiveFx);
      dom.fxToggleBtn.classList.toggle('is-perf-suppressed', state.perfMode);
      dom.fxToggleBtn.setAttribute('aria-pressed', String(effectiveFx));
      dom.fxToggleBtn.setAttribute(
        'data-tooltip',
        state.perfMode ? t('topbar.fxSuppressedTip') : t('topbar.fxToggleTip')
      );
    }

    if (!shouldRun) {
      stopAutoScroll();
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
    syncGlassSelectCursorGuard();
  }

  function bind() {
    buildPoolsOnce();
    window.addEventListener('resize', syncViewportBox, { passive: true });
    document.addEventListener('mousedown', handleMouseDown, { passive: false });
    window.addEventListener('mouseup', handleWindowMouseUp, { passive: true });
    document.addEventListener('click', handleDocumentClickCapture, true);
    document.addEventListener('keydown', handleAutoScrollKeyDown);
    document.addEventListener('auxclick', syncCursorActiveState, { passive: true });
    document.addEventListener('pointermove', handlePointerMove, { passive: true });
    document.addEventListener('pointerdown', handlePointerDown, { passive: true });
    document.addEventListener('pointerup', handlePointerUp, { passive: true });
    document.addEventListener('mouseleave', handleMouseLeave);
    window.addEventListener('focus', handleWindowFocus);
    window.addEventListener('blur', handleWindowBlur);

    document.addEventListener('visibilitychange', () => {
      document.documentElement.classList.toggle('is-tab-hidden', document.hidden);
      if (document.hidden) {
        stopAutoScroll();
        if (rafId !== null) {
          cancelAnimationFrame(rafId);
          rafId = null;
        }
      }
    });

    if (reducedMotionQuery?.addEventListener) {
      reducedMotionQuery.addEventListener('change', applyState);
    }
    if (coarsePointerQuery?.addEventListener) {
      coarsePointerQuery.addEventListener('change', applyState);
    }
    if (noHoverQuery?.addEventListener) {
      noHoverQuery.addEventListener('change', applyState);
    }

    applyState();
  }

  onGlassSelectCursorStateChange = syncCursorActiveState;

  return { bind, applyState, canRunMotionFx, triggerCatReaction, syncCursorActiveState };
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
  if (!state.fxEnabled || state.perfMode || Boolean(reducedMotionQuery?.matches)) return;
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

function renderUserRegionOptions() {
  if (!dom.userRegionSelect) return;
  const autoDetected = detectUserRegion({ savedRegion: 'auto' });
  const autoRegionName = getRegionName(autoDetected.country);
  const frag = document.createDocumentFragment();
  frag.append(
    el('option', {
      value: 'auto',
      text: t('topbar.regionAutoOption', {
        name: autoRegionName,
        currency: autoDetected.currency,
      }),
    })
  );
  for (const reg of MAJOR_REGIONS) {
    frag.append(
      el('option', {
        value: reg.country,
        text: t('topbar.regionOption', {
          name: getRegionName(reg.country),
          currency: reg.currency,
        }),
      })
    );
  }
  dom.userRegionSelect.replaceChildren(frag);
  dom.userRegionSelect.value = state.userRegionSetting || 'auto';
  refreshGlassSelect(dom.userRegionSelect);
}

function syncPageSizeOptionsUi() {
  if (!dom.pageSizeSelect) return;
  for (const opt of Array.from(dom.pageSizeSelect.options)) {
    const num = Number(opt.value);
    if (Number.isFinite(num) && num > 0) {
      opt.textContent = t('table.perPageOpt', { count: num });
    }
  }
  refreshGlassSelect(dom.pageSizeSelect);
}

function getTableColumnLabels() {
  const homeCountry = getHomeCountryCode();
  const homeCurrency = getHomeCurrencyCode();
  const regionShort = getRegionShortName(homeCountry);
  const showLocal = isLocalDisplayActive();
  return {
    game: t('table.colGame'),
    review: t('table.colReview'),
    usd: t('table.colUsd'),
    target:
      state.mode === 'single'
        ? t('table.colTargetSingle', { currency: state.singleCurrency })
        : t('table.colTargetMulti'),
    base: showLocal ? t('table.colBaseLocal', { currency: homeCurrency }) : t('table.colBaseUsd'),
    ratio: t('table.colRatio'),
    save: t('table.colSave'),
    home: t('table.colHomePrice', { regionShort }),
    actions: t('table.colActions'),
  };
}

function syncTableCellColLabels(tbodyRoot = dom.priceTbody) {
  if (!tbodyRoot || typeof tbodyRoot.querySelectorAll !== 'function') return null;
  const labels = getTableColumnLabels();
  const colSelectorMap = [
    ['.col-game', labels.game],
    ['.col-review', labels.review],
    ['.col-usd', labels.usd],
    ['.col-target', labels.target],
    ['.col-base', labels.base],
    ['.col-ratio', labels.ratio],
    ['.col-save', labels.save],
    ['.col-twd', labels.home],
    ['.col-actions', labels.actions],
  ];
  for (const [selector, text] of colSelectorMap) {
    const cells = tbodyRoot.querySelectorAll(`tr:not(.state-row) > td${selector}`);
    for (const cell of cells) {
      cell.setAttribute('data-col-label', text);
      cell.setAttribute('data-label', text);
    }
  }
  return labels;
}

function setMobileTopbarOpen(isOpen, { topbarEl = dom.siteTopbar, actionsEl = dom.topbarActions, btnEl = dom.mobileTopbarMoreBtn } = {}) {
  const next = Boolean(isOpen);
  state.mobileTopbarOpen = next;
  topbarEl?.classList?.toggle('is-mobile-menu-open', next);
  actionsEl?.classList?.toggle('is-mobile-open', next);
  if (btnEl) {
    btnEl.setAttribute('aria-expanded', String(next));
    btnEl.classList?.toggle('is-open', next);
  }
  glassTooltip.hide();
  return next;
}

function syncUserRegionUi() {
  const homeCountry = getHomeCountryCode();
  const homeCurrency = getHomeCurrencyCode();
  const regionName = getRegionName(homeCountry);
  const regionShort = getRegionShortName(homeCountry);
  const curName = getLocalizedCurrencyName(
    homeCurrency,
    state.currencyMap.get(homeCurrency)?.name_zh || ''
  );

  // 1. 表頭本地實價欄與排序選單
  if (dom.homeColLabel) {
    dom.homeColLabel.textContent = t('table.colHomePrice', { regionShort });
  }
  if (dom.sortOptHomeFinal) {
    dom.sortOptHomeFinal.textContent = t('table.sortOptHomeFinal', { regionShort });
    refreshGlassSelect(dom.quickSortSelect);
  }

  // 2. 快捷開關：「{region}可售」與 tooltip
  if (dom.filterHomeOnlyText) {
    dom.filterHomeOnlyText.textContent = t('controls.homeAvailBtn', { region: regionName });
  }
  if (dom.filterHomeOnlyLabel) {
    const tip = t('controls.homeAvailBtnTip', { region: regionName, country: homeCountry });
    dom.filterHomeOnlyLabel.setAttribute('data-tooltip', tip);
    dom.filterHomeOnlyLabel.setAttribute('data-tip', tip);
  }

  // 3. 右上角顯示幣別切換（USD ↔ 本地幣別；本地即 USD 時隱藏第二鈕）
  const isUsdHome = homeCurrency === 'USD';
  if (dom.displayCurrencyLocalBtn) {
    dom.displayCurrencyLocalBtn.hidden = isUsdHome;
    dom.displayCurrencyLocalBtn.textContent = homeCurrency;
    const localTip = t('topbar.displayCurrencyLocalTip', {
      name: curName,
      currency: homeCurrency,
    });
    dom.displayCurrencyLocalBtn.setAttribute('data-tooltip', localTip);
    dom.displayCurrencyLocalBtn.setAttribute('data-tip', localTip);
  }
  if (isUsdHome && state.displayCurrency !== 'USD') {
    state.displayCurrency = 'USD';
  }

  // 4. 頂欄即時匯率膠囊（USD → 本地幣別）
  const rate = getHomeCurrencyRate();
  if (dom.fxRateValue) {
    if (isUsdHome) {
      dom.fxRateValue.textContent = t('topbar.fxValueUsd');
    } else if (rate !== null && rate > 0) {
      const rateFmt = rate >= 100 ? rate.toFixed(1) : rate >= 10 ? rate.toFixed(2) : rate.toFixed(3);
      dom.fxRateValue.textContent = t('topbar.fxValue', { rate: rateFmt, currency: homeCurrency });
    } else {
      dom.fxRateValue.textContent = t('topbar.fxValueMissing', { currency: homeCurrency });
    }
  }
  if (dom.fxRateBadge) {
    const fxTip = isUsdHome
      ? t('topbar.fxTipUsd')
      : t('topbar.fxTip', { currency: homeCurrency, name: curName });
    dom.fxRateBadge.setAttribute('data-tooltip', fxTip);
    dom.fxRateBadge.setAttribute('data-tip', fxTip);
  }

  // 5. 詳情彈窗 KPI 第 2 格標題
  if (dom.detailHomeKpiLabel) {
    dom.detailHomeKpiLabel.textContent = t('detail.kpiHomeTitle', { region: regionName });
  }

  // 6. 同步行動端比價卡片所有單元格的動態本地地區 data-col-label
  syncTableCellColLabels();
}

function applyUserRegion(countryOrAuto, { persist = true, shouldFetch = true } = {}) {
  const normalizedSetting = persist
    ? saveUserRegionSetting(countryOrAuto)
    : (() => {
        const clean = String(countryOrAuto || 'auto').trim().toUpperCase();
        if (!clean || clean === 'AUTO') return 'auto';
        const byCc = getRegionInfoByCountry(clean);
        if (byCc) return byCc.country;
        const byCur = getRegionInfoByCurrency(clean);
        return byCur ? byCur.country : 'auto';
      })();

  state.userRegionSetting = normalizedSetting;
  state.userRegion =
    normalizedSetting === 'auto'
      ? detectUserRegion({ savedRegion: 'auto' })
      : detectUserRegion({ savedRegion: normalizedSetting });

  if (dom.userRegionSelect) {
    dom.userRegionSelect.value = state.userRegionSetting;
    refreshGlassSelect(dom.userRegionSelect);
  }

  syncUserRegionUi();
  applyDisplayCurrency(state.displayCurrency, { persist: false });
  syncActiveFiltersUi();

  if (state.currentDetail && dom.detailDialog?.open) {
    renderGameDetail(state.currentDetail);
  }
  if (shouldFetch && DATA_ENGINE.mode) {
    state.page = 1;
    fetchGames();
  }
}

function applyPerfMode(enabled, { persist = true, showToast = false } = {}) {
  const next = Boolean(enabled);
  state.perfMode = next;
  if (persist) {
    writeStorage(STORAGE_KEYS.perfMode, next ? '1' : '0');
  }
  if (next) {
    document.documentElement.dataset.perf = 'low';
  } else {
    delete document.documentElement.dataset.perf;
  }
  if (dom.perfModeBtn) {
    dom.perfModeBtn.classList.toggle('is-active', next);
    dom.perfModeBtn.setAttribute('aria-pressed', String(next));
  }
  fxEngine.applyState();
  if (showToast) {
    glassToast.show(next ? t('shortcuts.toastPerfOn') : t('shortcuts.toastPerfOff'), {
      icon: 'ig-icon-bolt',
      tone: next ? 'emerald' : 'neutral',
      durationMs: 2200,
    });
  }
  return next;
}

function applyLang(nextLang, { persist = true, rerender = true } = {}) {
  const valid = setLang(nextLang, { persist });
  state.lang = valid;
  if (dom.langSelect) {
    dom.langSelect.value = valid;
  }
  applyDomI18n(document, valid);
  syncPageSizeOptionsUi();
  renderUserRegionOptions();
  syncUserRegionUi();
  refreshAllGlassSelects();
  syncGlassSelectCursorGuard();
  if (dom.fxToggleBtn && state.perfMode) {
    dom.fxToggleBtn.setAttribute('data-tooltip', t('topbar.fxSuppressedTip'));
  }

  if (!rerender) return;

  if (state.meta) {
    renderMetaSummary();
  }
  if (state.currencies.length > 0) {
    renderVpnCurrencyGrids();
    renderSingleCurrencyOptions();
  }
  renderCategoryPills();
  syncRatioSliderUi();
  syncUsdSliderUi();
  syncPositiveSliderUi();
  syncReviewsSliderUi();
  syncActiveFiltersUi();
  updateModeHintUi();
  syncWatchLaterBadgeUi();
  applyShowcaseOpenState(state.showcaseOpen);
  applyDisplayCurrency(state.displayCurrency, { persist: false });

  if (state.lastResponse) {
    renderTableRows(state.lastResponse.items || []);
    renderPagination(
      Number(state.lastResponse.total) || 0,
      Number(state.lastResponse.page) || 1,
      Number(state.lastResponse.page_size) || state.pageSize,
      Number(state.lastResponse.total_pages) || 0
    );
  }
  if (state.showcaseItems.length > 0) {
    renderHighRatedShowcase();
  }
  if (state.currentDetail && dom.detailDialog?.open) {
    renderGameDetail(state.currentDetail);
  }
  if (state.currentLuckyItem && dom.luckyDialog?.open) {
    renderLuckyResultCard(state.currentLuckyItem);
  }
  if (dom.watchLaterDialog?.open) {
    renderWatchLaterDialog();
  }
}

function applyDisplayCurrency(currency, { persist = true } = {}) {
  const raw = String(currency || 'USD').toUpperCase();
  const wantLocal = raw === 'LOCAL' || raw === 'TWD';
  const homeCurrency = getHomeCurrencyCode();
  const valid = wantLocal && homeCurrency !== 'USD' ? 'LOCAL' : 'USD';
  state.displayCurrency = valid;
  if (persist) {
    writeStorage(STORAGE_KEYS.displayCurrency, valid);
  }

  for (const btn of dom.displayCurrencyButtons) {
    const active = btn.dataset.displayCurrency === valid;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-pressed', String(active));
  }

  const showLocal = isLocalDisplayActive();
  if (dom.baseColLabel) {
    dom.baseColLabel.textContent = showLocal
      ? t('table.colBaseLocal', { currency: homeCurrency })
      : t('table.colBaseUsd');
  }
  if (dom.matrixBaseCol) {
    dom.matrixBaseCol.textContent = showLocal
      ? t('detail.matrixColBaseLocal', { currency: homeCurrency })
      : t('detail.matrixColBaseUsd');
  }

  if (state.lastResponse) {
    renderTableRows(state.lastResponse.items || []);
  } else {
    syncTableCellColLabels();
  }
  if (state.currentDetail && dom.detailDialog?.open) {
    renderDetailPriceHistory(state.currentDetail);
    renderDetailMatrix();
  }
  if (state.currentLuckyItem && dom.luckyDialog?.open) {
    renderLuckyResultCard(state.currentLuckyItem);
  }
  if (state.showcaseItems.length > 0) {
    renderHighRatedShowcase();
  }
  if (dom.watchLaterDialog?.open) {
    renderWatchLaterDialog();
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
    refreshHighRatedShowcase();
  }
}

function applyNsfwMode(nextMode, shouldFetch = true) {
  const valid = ['all', 'sfw', 'nsfw'].includes(nextMode) ? nextMode : 'all';
  state.filters.nsfwMode = valid;
  writeStorage(STORAGE_KEYS.nsfwMode, valid);
  for (const btn of dom.nsfwModeButtons) {
    const active = btn.dataset.nsfwMode === valid;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-pressed', String(active));
  }
  syncActiveFiltersUi();
  updateModeHintUi();
  if (shouldFetch) {
    state.page = 1;
    fetchGames();
    refreshHighRatedShowcase();
  }
}

function applyPriceTrend(nextTrend, shouldFetch = true) {
  const valid = ['all', 'any_drop', 'new_low', 'dropped', 'at_low'].includes(nextTrend)
    ? nextTrend
    : 'all';
  state.filters.priceTrend = valid;
  for (const btn of dom.priceTrendButtons) {
    const active = btn.dataset.priceTrend === valid;
    btn.classList.toggle('is-active', active);
    btn.setAttribute('aria-pressed', String(active));
  }
  dom.historyNewLowChip?.classList.toggle('is-active', valid === 'new_low');
  dom.historyDroppedChip?.classList.toggle('is-active', valid === 'any_drop');
  dom.historyAtLowChip?.classList.toggle('is-active', valid === 'at_low');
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
  const maxLabel = maxVal >= RATIO_SLIDER_MAX ? t('sliders.unlimited') : `${maxVal}%`;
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
  const maxLabel = maxVal >= USD_SLIDER_MAX ? t('sliders.unlimited') : `$${maxVal}`;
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
    minVal === 0 && maxVal === POSITIVE_SLIDER_MAX
      ? t('sliders.positiveAllReadout')
      : `${minLabel} — ${maxLabel}`;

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
    REVIEW_STOPS[minIdx] === null
      ? t('sliders.unlimited')
      : t('sliders.reviewsCountAria', { val: minLabel })
  );
  dom.reviewsMaxRange.setAttribute(
    'aria-valuetext',
    REVIEW_STOPS[maxIdx] === null
      ? t('sliders.unlimited')
      : t('sliders.reviewsCountAria', { val: maxLabel })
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
  const addChip = (label, onRemove, extraClass = '', iconId = null) => {
    chips.push(
      el(
        'button',
        {
          type: 'button',
          className: `active-chip${extraClass ? ` ${extraClass}` : ''}`,
          'data-tooltip': t('controls.removeChipTip', { label }),
          onClick: () => {
            glassTooltip.hide();
            onRemove();
            state.page = 1;
            fetchGames();
          },
        },
        iconId
          ? el(
              'span',
              { className: 'active-chip-icon', 'aria-hidden': 'true' },
              svgIcon(iconId, { width: 12, height: 12 })
            )
          : null,
        el('span', { text: label }),
        el(
          'span',
          { className: 'active-chip-close', 'aria-hidden': 'true' },
          svgIcon('ig-icon-close', { width: 10, height: 10 })
        )
      )
    );
  };

  if (state.activeParsedLink && state.filters.q.trim() !== '') {
    addChip(
      formatParsedLinkChipLabel(state.activeParsedLink),
      () => {
        clearSearchQueryOnly();
      },
      'active-chip-link',
      'ig-icon-link'
    );
  }

  if (state.filters.onlyWatchLater) {
    const wlCount = getWatchLaterIds().length;
    addChip(
      t('chips.onlyWatchLater', { count: wlCount }),
      () => {
        setOnlyWatchLaterFilter(false, { shouldFetch: false });
      },
      'active-chip-watch-later'
    );
  }

  if (state.filters.contentType === 'game') {
    addChip(t('chips.onlyGame'), () => applyContentType('all', false));
  } else if (state.filters.contentType === 'dlc') {
    addChip(t('chips.onlyDlc'), () => applyContentType('all', false));
  }

  if (state.filters.nsfwMode === 'sfw') {
    addChip(t('chips.onlySfw'), () => applyNsfwMode('all', false));
  } else if (state.filters.nsfwMode === 'nsfw') {
    addChip(t('chips.onlyNsfw'), () => applyNsfwMode('all', false));
  }

  if (state.filters.priceTrend !== 'all') {
    const trendLabel = getPriceTrendLabel(state.filters.priceTrend);
    addChip(t('chips.priceTrend', { label: trendLabel }), () => applyPriceTrend('all', false));
  }

  if (state.filters.highRated) {
    addChip(t('chips.highRated'), () => {
      state.filters.highRated = false;
      syncHighRatedUi();
    });
  }

  if (state.filters.onSale) {
    addChip(t('chips.onSale'), () => {
      state.filters.onSale = false;
      dom.filterOnSale.checked = false;
      syncActiveFiltersUi();
    });
  }

  if (state.filters.steamOnly) {
    addChip(t('chips.steamOnly'), () => {
      state.filters.steamOnly = false;
      dom.filterSteamOnly.checked = false;
      syncActiveFiltersUi();
    });
  }

  if (state.filters.twOnly) {
    addChip(t('chips.homeAvailable', { region: getRegionName(getHomeCountryCode()) }), () => {
      state.filters.twOnly = false;
      dom.filterTwOnly.checked = false;
      syncActiveFiltersUi();
    });
  }

  if (state.filters.minRatioPct > 0 || state.filters.maxRatioPct < RATIO_SLIDER_MAX) {
    const maxTxt =
      state.filters.maxRatioPct >= RATIO_SLIDER_MAX
        ? t('sliders.unlimited')
        : `${state.filters.maxRatioPct}%`;
    addChip(t('chips.ratioRange', { min: state.filters.minRatioPct, max: maxTxt }), () => {
      state.filters.minRatioPct = 0;
      state.filters.maxRatioPct = RATIO_SLIDER_MAX;
      syncRatioSliderUi();
    });
  }

  if (state.filters.minUsd > 0 || state.filters.maxUsd < USD_SLIDER_MAX) {
    const maxTxt =
      state.filters.maxUsd >= USD_SLIDER_MAX
        ? t('sliders.unlimited')
        : `$${state.filters.maxUsd}`;
    addChip(t('chips.usdRange', { min: state.filters.minUsd, max: maxTxt }), () => {
      state.filters.minUsd = 0;
      state.filters.maxUsd = USD_SLIDER_MAX;
      syncUsdSliderUi();
    });
  }

  if (state.filters.minPositivePct > 0 || state.filters.maxPositivePct < POSITIVE_SLIDER_MAX) {
    addChip(
      t('chips.positiveRange', {
        min: state.filters.minPositivePct,
        max: state.filters.maxPositivePct,
      }),
      () => {
        state.filters.minPositivePct = 0;
        state.filters.maxPositivePct = POSITIVE_SLIDER_MAX;
        syncPositiveSliderUi();
      }
    );
  }

  if (state.filters.minReviewsIdx > 0 || state.filters.maxReviewsIdx < REVIEW_SLIDER_MAX) {
    addChip(
      t('chips.reviewsRange', {
        min: formatReviewStop(state.filters.minReviewsIdx),
        max: formatReviewStop(state.filters.maxReviewsIdx),
      }),
      () => {
        state.filters.minReviewsIdx = 0;
        state.filters.maxReviewsIdx = REVIEW_SLIDER_MAX;
        syncReviewsSliderUi();
      }
    );
  }

  if (state.filters.excludeLockedSku) {
    addChip(t('chips.excludeLocked'), () => {
      state.filters.excludeLockedSku = false;
      dom.filterExcludeLocked.checked = false;
      syncActiveFiltersUi();
    });
  }

  if (state.filters.excludeThreeCurrency) {
    addChip(t('chips.excludeThree'), () => {
      state.filters.excludeThreeCurrency = false;
      dom.filterExcludeThree.checked = false;
      syncActiveFiltersUi();
    });
  }

  for (const tagId of state.filters.tags) {
    const cat = state.categoryMap.get(tagId);
    const label = getLocalizedTagName(tagId, cat ? cat.name : '');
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
    addChip(t('chips.customVpn', { count: curCount }), () => {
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
      el('span', { className: 'region-code-empty', text: t('advanced.catEmpty') })
    );
    dom.toggleMoreCategoriesBtn.hidden = true;
    return;
  }

  const hasMore = categories.length > CATEGORY_COLLAPSE_LIMIT;
  dom.toggleMoreCategoriesBtn.hidden = !hasMore;
  dom.toggleMoreCategoriesBtn.setAttribute('aria-expanded', String(state.categoriesExpanded));
  dom.toggleMoreCategoriesLabel.textContent = state.categoriesExpanded
    ? t('advanced.catCollapse')
    : t('advanced.catMoreCount', { count: categories.length });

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
    const localizedName = getLocalizedTagName(tagId, cat.name);

    const btn = el(
      'button',
      {
        type: 'button',
        className: `cat-pill${active ? ' is-active' : ''}`,
        'aria-pressed': String(active),
        dataset: { tagId: String(tagId) },
        'data-tooltip': t('advanced.catPillTip', { name: localizedName, count: formatInt(cat.count) }),
        onClick: () => toggleCategoryTag(tagId),
      },
      svgIcon(symbolId, { width: 14, height: 14 }),
      el('span', { text: localizedName }),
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
  refreshGlassSelect(dom.quickSortSelect);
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
    dom.currencySelectionSummary.textContent = t('advanced.vpnSummaryEmpty');
  } else if (isDefault) {
    dom.currencySelectionSummary.textContent = t('advanced.vpnSummaryDefault', { count });
  } else {
    dom.currencySelectionSummary.textContent = t('advanced.vpnSummaryCustom', {
      count,
      rubStatus: hasRub ? t('advanced.vpnWithRub') : t('advanced.vpnWithoutRub'),
    });
  }

  dom.vpnEmptyWarning.hidden = count > 0;
  dom.presetAddRub.classList.toggle('is-active', hasRub);
  if (hasRub) {
    dom.presetAddRub.replaceChildren(
      svgIcon('ig-icon-check', { width: 13, height: 13 }),
      el('span', { text: t('advanced.vpnPresetAddedRub') })
    );
  } else {
    dom.presetAddRub.replaceChildren(el('span', { text: t('advanced.vpnPresetAddRub') }));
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
    const locName = getLocalizedCurrencyName(cur.currency, cur.name_zh || '');
    const regName = getRegionName(cur.currency);
    if (needle) {
      const codeMatch = cur.currency.toLowerCase().includes(needle);
      const nameZhMatch = (cur.name_zh || '').toLowerCase().includes(needle);
      const locNameMatch = locName.toLowerCase().includes(needle);
      const regNameMatch = regName.toLowerCase().includes(needle);
      const countriesMatch = Array.isArray(cur.country_codes)
        ? cur.country_codes.some((cc) => String(cc).toLowerCase().includes(needle))
        : false;
      if (!codeMatch && !nameZhMatch && !locNameMatch && !regNameMatch && !countriesMatch) continue;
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
      refreshHighRatedShowcase();
      refreshWatchLaterLivePrices();
    });

    const tags = [];
    if (cur.is_anomaly_fx) {
      tags.push(el('span', { className: 'currency-tag currency-tag-warn', text: t('advanced.tagAnomalyFx') }));
    } else if (cur.currency === 'RUB') {
      tags.push(el('span', { className: 'currency-tag currency-tag-rub', text: t('advanced.tagDefaultExcluded') }));
    }

    const tooltipParts = [`${cur.currency} ${locName}`.trim()];
    if (Array.isArray(cur.country_codes) && cur.country_codes.length > 0) {
      tooltipParts.push(t('advanced.countryCodesLabel', { codes: cur.country_codes.join(', ') }));
    }
    if (toFiniteNumber(cur.usd_rate) !== null) {
      tooltipParts.push(`1 USD = ${cur.usd_rate} ${cur.currency}`);
    } else {
      tooltipParts.push(t('advanced.fxMissing'));
    }

    const labelNode = el(
      'label',
      {
        className: `currency-check${checked ? ' is-checked' : ''}`,
        'data-tooltip': tooltipParts.join(' | '),
      },
      checkbox,
      el('span', { className: 'currency-check-code', text: cur.currency }),
      el('span', { className: 'currency-check-name', text: locName || cur.currency }),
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
      : [el('span', { className: 'region-code-empty', text: t('advanced.vpnMajorEmpty') })])
  );
  dom.vpnOtherGrid.replaceChildren(
    ...(otherNodes.length
      ? otherNodes
      : [el('span', { className: 'region-code-empty', text: t('advanced.vpnOtherEmpty') })])
  );

  updateSelectionSummaryUi();
}

function renderSingleCurrencyOptions() {
  const majorGroup = el('optgroup', { label: t('advanced.vpnMajorTitle') });
  const otherGroup = el('optgroup', { label: t('advanced.vpnOtherTitle') });

  for (const cur of state.currencies) {
    const locName = getLocalizedCurrencyName(cur.currency, cur.name_zh || '');
    const suffix = cur.is_anomaly_fx
      ? ` [${t('advanced.tagAnomalyFx')}]`
      : cur.currency === 'RUB'
        ? ` [${t('advanced.tagDefaultExcluded')}]`
        : '';
    const option = el('option', {
      value: cur.currency,
      text: `${cur.currency} — ${locName || cur.currency}${suffix}`,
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
  refreshGlassSelect(dom.singleCurrencySelect);
  syncSingleQuickChips();
}

function syncSingleQuickChips() {
  for (const chip of dom.singleQuickChips) {
    const code = chip.dataset.singleCurrency;
    const active = code === state.singleCurrency;
    chip.classList.toggle('is-active', active);
    if (code) {
      const regName = getRegionName(code);
      chip.textContent = regName && regName !== code ? `${code} ${regName}` : code;
    }
  }
}

function updateModeHintUi() {
  const extraParts = [];
  if (state.filters.onlyWatchLater) extraParts.push(t('chips.onlyWatchLaterShort'));
  if (state.filters.contentType === 'game') extraParts.push(t('chips.onlyGame'));
  if (state.filters.contentType === 'dlc') extraParts.push(t('chips.onlyDlc'));
  if (state.filters.nsfwMode === 'sfw') extraParts.push('SFW');
  if (state.filters.nsfwMode === 'nsfw') extraParts.push('NSFW');
  if (state.filters.priceTrend !== 'all') {
    extraParts.push(getPriceTrendLabel(state.filters.priceTrend));
  }
  if (state.filters.highRated) extraParts.push(t('chips.highRatedShort'));
  if (state.filters.tags.size > 0) extraParts.push(t('chips.hintTagsCount', { count: state.filters.tags.size }));
  const extraSuffix = extraParts.length > 0 ? ` · ${extraParts.join(' / ')}` : '';

  if (state.mode === 'multi') {
    dom.targetColLabel.textContent = t('table.colTargetMulti');
    const baseText = isUsingDefaultSelection()
      ? t('stats.modeHintMultiDefault')
      : t('stats.modeHintMultiCustom', { count: state.selectedCurrencies.size });
    dom.statModeHint.textContent = `${baseText}${extraSuffix}`;
  } else {
    const info = state.currencyMap.get(state.singleCurrency);
    const curName = getLocalizedCurrencyName(state.singleCurrency, info?.name_zh || '');
    const label = `${state.singleCurrency} ${curName}`.trim();
    dom.targetColLabel.textContent = t('table.colTargetSingle', { currency: state.singleCurrency });
    dom.statModeHint.textContent = `${t('stats.modeHintSingle', { label })}${extraSuffix}`;
  }
  syncTableCellColLabels();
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
  dom.advTabVpnLabel.textContent = isMulti ? t('advanced.tabVpnMulti') : t('advanced.tabVpnSingle');

  dom.exportCsvBtn.disabled = isMulti && state.selectedCurrencies.size === 0;
  syncActiveFiltersUi();
  updateModeHintUi();

  if (shouldFetch) {
    state.page = 1;
    fetchGames();
    refreshHighRatedShowcase();
    refreshWatchLaterLivePrices();
  }
}

/* ==========================================================================
   查詢參數組裝與 API 請求（v2.1 全新參數對接）
   ========================================================================== */

function getEffectiveSearchQueryForBackend() {
  const raw = String(state.filters.q || '').trim();
  if (!raw) return '';
  const active = state.activeParsedLink;
  if (
    active &&
    active.rawUrl &&
    active.fallbackKeywords &&
    raw === active.canonicalQuery &&
    active.mode !== 'slug'
  ) {
    return active.rawUrl;
  }
  return raw;
}

function buildFilterQueryParams({ includePagination = true, includeSort = true } = {}) {
  const params = new URLSearchParams();
  params.set('mode', state.mode);

  if (state.mode === 'single') {
    params.set('currency', state.singleCurrency);
  } else if (!isUsingDefaultSelection() && state.selectedCurrencies.size > 0) {
    params.set('currencies', Array.from(state.selectedCurrencies).sort().join(','));
  }

  const effectiveQ = getEffectiveSearchQueryForBackend();
  if (effectiveQ !== '') {
    params.set('q', effectiveQ);
  }

  if (state.filters.contentType !== 'all') {
    params.set('content_type', state.filters.contentType);
  }

  if (state.filters.nsfwMode !== 'all') {
    params.set('nsfw_mode', state.filters.nsfwMode);
  }

  if (state.filters.priceTrend !== 'all') {
    params.set('price_trend', state.filters.priceTrend);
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

  // 僅看稍後觀看清單（本機 API 傳 ids 或 watch_later_empty=1）
  if (state.filters.onlyWatchLater) {
    const wlIds = getWatchLaterIds();
    if (wlIds.length > 0) {
      params.set('ids', wlIds.join(','));
    } else {
      params.set('watch_later_empty', '1');
    }
  }

  // 類型分類多選 tag_id
  if (state.filters.tags.size > 0) {
    const sortedTags = Array.from(state.filters.tags).sort((a, b) => a - b);
    params.set('tags', sortedTags.join(','));
  }

  params.set('on_sale', state.filters.onSale ? '1' : '0');
  params.set('steam_only', state.filters.steamOnly ? '1' : '0');
  const homeCur = getHomeCurrencyCode();
  const homeCc = getHomeCountryCode();
  params.set('home_currency', homeCur);
  params.set('home_country', homeCc);
  params.set('home_only', state.filters.twOnly ? '1' : '0');
  params.set('tw_only', state.filters.twOnly && homeCur === 'TWD' && homeCc === 'TW' ? '1' : '0');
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
  return `${fallbackPrefix}: ${detailMsg}`;
}

/* ==========================================================================
   雙模資料引擎（本機 SQLite API 模式 + GitHub Pages 純瀏覽器靜態秒搜模式）
   ========================================================================== */

const DATA_ENGINE = {
  mode: null, // 'api' | 'static'
  manifest: null,
  versionQuery: '',
  // Static engine 核心快取（啟動時並行解壓 catalog.json.gz + prices_major.json.gz）
  rawCurList: [],
  games: [],
  gamesById: new Map(),
  tagNames: new Map(),
  majorCurList: [],
  majorCurSet: new Set(),
  majorPricesByGame: null,
  // 按需懶載入快取（選到非主力幣別或首次開詳情時並行載入並常駐記憶體）
  allCurList: null,
  allPricesByGame: null,
  allPricesPromise: null,
  detailsExtraByGame: null,
  detailsExtraPromise: null,
  bannedRegionSetCache: new Map(),
  priceHistoryPayload: null,
  priceHistoryPromise: null,
};

function isLocalHostEnvironment() {
  if (typeof window === 'undefined' || !window.location) return false;
  const host = String(window.location.hostname || '').toLowerCase();
  return host === 'localhost' || host === '127.0.0.1' || host === '[::1]';
}

function toRelativeStaticPath(relPath) {
  const clean = String(relPath || '').trim().replace(/^\/+/, '');
  if (!clean) return './';
  if (/^https?:\/\//i.test(clean) || clean.startsWith('./') || clean.startsWith('../')) {
    return clean;
  }
  return `./${clean}`;
}

function appendVersionQuery(pathStr) {
  if (!DATA_ENGINE.versionQuery) return pathStr;
  const sep = pathStr.includes('?') ? '&' : '?';
  return `${pathStr}${sep}${DATA_ENGINE.versionQuery}`;
}

async function fetchGzipJson(relPath, { signal } = {}) {
  const url = appendVersionQuery(toRelativeStaticPath(relPath));
  const response = await fetch(url, { signal });
  if (!response.ok) {
    throw new Error(t('err.staticFileLoad', { file: relPath, status: response.status }));
  }
  const buf = await response.arrayBuffer();
  const bytes = new Uint8Array(buf);
  // 檢查 Gzip 魔術位元組 0x1F 0x8B，原生 DecompressionStream('gzip') 零外部依賴解壓
  if (bytes.length >= 2 && bytes[0] === 0x1f && bytes[1] === 0x8b) {
    if (typeof DecompressionStream === 'undefined') {
      throw new Error(t('err.noDecompressionStream'));
    }
    const ds = new DecompressionStream('gzip');
    const decompressedStream = new Blob([bytes]).stream().pipeThrough(ds);
    const text = await new Response(decompressedStream).text();
    return JSON.parse(text);
  }
  const text = new TextDecoder('utf-8').decode(bytes);
  return JSON.parse(text);
}

function applyMetaBundleToState(data) {
  state.meta = data.meta || {};
  state.currencies = (Array.isArray(data.currencies) ? data.currencies : []).map((c) => ({
    ...c,
    currency: String(c.currency || '').toUpperCase(),
    decimals: Number.isInteger(Number(c.decimals)) ? Number(c.decimals) : 2,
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
}

function computePriceMetrics(finalPrice, basePrice, curInfo, usdFinal) {
  const usdRate = curInfo ? toFiniteNumber(curInfo.usd_rate) : null;
  const finalUsd =
    usdRate !== null && usdRate > 0 ? roundDigits(finalPrice / usdRate, 6) : null;
  const ratio =
    finalUsd !== null && usdFinal !== null && usdFinal > 0
      ? roundDigits(finalUsd / usdFinal, 6)
      : null;
  const saveUsd =
    finalUsd !== null && usdFinal !== null ? roundDigits(usdFinal - finalUsd, 4) : null;
  const discountPct =
    basePrice > 0 && finalPrice < basePrice
      ? roundDigits((1 - finalPrice / basePrice) * 100, 1)
      : 0;
  return { finalUsd, ratio, saveUsd, discountPct };
}

function computeValueScore(game, ratio) {
  if (game.steam_positive_pct === null || game.steam_positive_pct === undefined) return null;
  const cnt = Number(game.steam_review_count) || 0;
  if (cnt <= 0) return null;
  let weight = 0.6;
  if (cnt >= 1000) weight = 1.5;
  else if (cnt >= 200) weight = 1.3;
  else if (cnt >= 50) weight = 1.15;
  else if (cnt >= 10) weight = 1.0;
  const effRatio = ratio !== null && ratio !== undefined && Number.isFinite(ratio) ? ratio : 1.0;
  const denom = Math.max(effRatio, 0.12);
  return (weight * game.steam_positive_pct) / denom;
}

function initStaticEngineFromPayloads(
  catalogPayload,
  pricesMajorPayload,
  {
    manifest = null,
    pricesAllPayload = null,
    detailsExtraPayload = null,
    priceHistoryPayload = null,
  } = {}
) {
  DATA_ENGINE.mode = 'static';
  if (manifest) {
    DATA_ENGINE.manifest = manifest;
    DATA_ENGINE.versionQuery = manifest.version
      ? `v=${encodeURIComponent(String(manifest.version))}`
      : '';
  }

  applyMetaBundleToState({
    meta: catalogPayload.meta || {},
    currencies: catalogPayload.currencies || [],
    categories: catalogPayload.categories || [],
  });

  const allCurList = Array.isArray(catalogPayload.cur_list)
    ? catalogPayload.cur_list.map((c) => String(c).toUpperCase())
    : [];
  DATA_ENGINE.rawCurList = allCurList;

  const tagNamesMap = new Map();
  const rawTagNames = catalogPayload.tag_names || {};
  for (const [k, v] of Object.entries(rawTagNames)) {
    const tid = Number(k);
    const tname = String(v || '').trim();
    if (Number.isInteger(tid) && tid > 0 && tname) {
      tagNamesMap.set(tid, tname);
    }
  }
  DATA_ENGINE.tagNames = tagNamesMap;

  const rawGames = Array.isArray(catalogPayload.games) ? catalogPayload.games : [];
  const expandedGames = new Array(rawGames.length);
  const gamesById = new Map();

  // 嚴格對齊 build_static_site.py CATALOG_FIELDS (共 40 欄，index 0..39)
  for (let i = 0; i < rawGames.length; i += 1) {
    const row = rawGames[i];
    const id = String(row[0] ?? '');
    const title = String(row[1] ?? '');
    const titleZh = String(row[2] ?? '');
    const publisher = String(row[3] ?? '');
    const developer = String(row[4] ?? '');
    const linkRel = String(row[5] ?? '');
    const imgRel = String(row[6] ?? '');
    const drm = String(row[7] ?? '');
    const platforms = Array.isArray(row[8]) ? row[8].map(String) : [];
    const isDlc = Boolean(row[9]);
    const dataSource = String(row[10] || 'rss');
    const onSale = Boolean(row[11]);
    const discountEnd = String(row[12] ?? '');
    const usdBase = row[13] === null || row[13] === undefined ? null : Number(row[13]);
    const usdFinal = row[14] === null || row[14] === undefined ? null : Number(row[14]);
    const usdDiscountPct = Number(row[15] || 0);
    const twdFinal = row[16] === null || row[16] === undefined ? null : Number(row[16]);
    const twdUsd = row[17] === null || row[17] === undefined ? null : Number(row[17]);
    const twAvailable = Boolean(row[18]);
    const currencyCount = Number(row[19] || 0);
    const regionLockHint = String(row[20] || 'WORLDWIDE');
    const steamAppId = row[21] === null || row[21] === undefined ? null : Number(row[21]);
    const steamReviewCount = Number(row[22] || 0);
    const steamPositivePct = row[23] === null || row[23] === undefined ? null : Number(row[23]);
    const steamReviewScore = Number(row[24] || 0);
    const steamReviewLabel = String(row[25] ?? '');
    const tagIds = Array.isArray(row[26]) ? row[26].map(Number).filter((n) => Number.isInteger(n) && n > 0) : [];
    const bestCurIdx = row[27];
    const bestCurCode =
      bestCurIdx !== null && bestCurIdx !== undefined && bestCurIdx >= 0 && bestCurIdx < allCurList.length
        ? allCurList[bestCurIdx]
        : null;
    const bestCurInfo = bestCurCode ? state.currencyMap.get(bestCurCode) : null;
    const bestMajorBase = row[28] === null || row[28] === undefined ? null : Number(row[28]);
    const bestMajorLocal = row[29] === null || row[29] === undefined ? null : Number(row[29]);
    const bestMajorUsd = row[30] === null || row[30] === undefined ? null : Number(row[30]);
    const bestMajorRatio = row[31] === null || row[31] === undefined ? null : Number(row[31]);
    const bestMajorSaveUsd = row[32] === null || row[32] === undefined ? null : Number(row[32]);

    // 歷史價格摘要與 NSFW 分級（index 33..39）
    const histLowUsd = row[33] === null || row[33] === undefined ? null : Number(row[33]);
    const histLowCurIdx = row[34];
    const histLowCur =
      histLowCurIdx !== null &&
      histLowCurIdx !== undefined &&
      histLowCurIdx >= 0 &&
      histLowCurIdx < allCurList.length
        ? allCurList[histLowCurIdx]
        : '';
    const histLowDate = String(row[35] ?? '');
    const priceDropUsd = Number(row[36] || 0);
    const priceDropPct = Number(row[37] || 0);
    const histStatus = String(row[38] || 'baseline');
    const isNsfw = Boolean(row[39]);

    const tagSet = new Set(tagIds);
    const allTagObjs = [];
    const tagNameTexts = [];
    for (let t = 0; t < tagIds.length; t += 1) {
      const tid = tagIds[t];
      const tname = tagNamesMap.get(tid);
      if (tname) {
        allTagObjs.push({ id: tid, name: tname });
        tagNameTexts.push(tname);
      }
    }

    const links = buildSteamLinksForGame(steamAppId, title);
    const linkSlug = linkRel && !/^https?:\/\//i.test(linkRel) ? linkRel.split('/')[0] : '';

    const gameObj = {
      id,
      title,
      title_zh: titleZh,
      publisher,
      developer,
      link: expandStaticUrl(linkRel, STATIC_LINK_PREFIX),
      image_url: expandStaticUrl(imgRel, STATIC_IMG_PREFIX),
      drm,
      platforms,
      is_dlc: isDlc,
      parent_game_id: '',
      data_source: dataSource,
      on_sale: onSale,
      discount_end: discountEnd,
      usd_base: usdBase,
      usd_final: usdFinal,
      usd_discount_pct: usdDiscountPct,
      twd_final: twdFinal,
      twd_usd: twdUsd,
      tw_available: twAvailable,
      currency_count: currencyCount,
      region_lock_hint: regionLockHint,
      steam_appid: steamAppId,
      steam_review_count: steamReviewCount,
      steam_positive_pct: steamPositivePct,
      steam_review_score: steamReviewScore,
      steam_review_label: steamReviewLabel,
      tag_ids: tagIds,
      tagSet,
      tags: allTagObjs.slice(0, 4),
      _detailTags: allTagObjs.slice(0, 8),
      best_major_currency: bestCurCode,
      best_major_symbol: bestCurInfo ? bestCurInfo.symbol : null,
      best_major_decimals: bestCurInfo ? bestCurInfo.decimals : 2,
      best_major_base: bestMajorBase,
      best_major_local: bestMajorLocal,
      best_major_usd: bestMajorUsd,
      best_major_ratio: bestMajorRatio,
      best_major_save_usd: bestMajorSaveUsd,
      hist_low_usd: histLowUsd,
      hist_low_cur: histLowCur,
      hist_low_date: histLowDate,
      price_drop_usd: priceDropUsd,
      price_drop_pct: priceDropPct,
      hist_status: histStatus,
      is_nsfw: isNsfw,
      steamdb_packages_url: links.steamdb_packages_url,
      steam_store_url: links.steam_store_url,
      _drmLower: drm.toLowerCase(),
      _titleLower: title.toLowerCase(),
      _isLockedSku: regionLockHint.toUpperCase().endsWith('_SKU'),
      _search: normalizeSearchText(
        `${id}\n${title}\n${titleZh}\n${publisher}\n${developer}\n${linkSlug}\n${tagNameTexts.join(' ')}`
      ),
    };

    expandedGames[i] = gameObj;
    gamesById.set(id, gameObj);
  }

  DATA_ENGINE.games = expandedGames;
  DATA_ENGINE.gamesById = gamesById;

  const majorCurList = Array.isArray(pricesMajorPayload?.cur_list)
    ? pricesMajorPayload.cur_list.map((c) => String(c).toUpperCase())
    : [];
  DATA_ENGINE.majorCurList = majorCurList;
  DATA_ENGINE.majorCurSet = new Set(majorCurList);
  DATA_ENGINE.majorPricesByGame = pricesMajorPayload?.prices || {};

  if (pricesAllPayload) {
    DATA_ENGINE.allCurList = Array.isArray(pricesAllPayload.cur_list)
      ? pricesAllPayload.cur_list.map((c) => String(c).toUpperCase())
      : allCurList;
    DATA_ENGINE.allPricesByGame = pricesAllPayload.prices || {};
  } else {
    DATA_ENGINE.allCurList = null;
    DATA_ENGINE.allPricesByGame = null;
    DATA_ENGINE.allPricesPromise = null;
  }

  DATA_ENGINE.bannedRegionSetCache = new Map();
  if (detailsExtraPayload) {
    DATA_ENGINE.detailsExtraByGame = detailsExtraPayload;
  } else {
    DATA_ENGINE.detailsExtraByGame = null;
    DATA_ENGINE.detailsExtraPromise = null;
  }

  if (priceHistoryPayload) {
    DATA_ENGINE.priceHistoryPayload = priceHistoryPayload;
    DATA_ENGINE.priceHistoryPromise = null;
  } else {
    DATA_ENGINE.priceHistoryPayload = null;
    DATA_ENGINE.priceHistoryPromise = null;
  }
}

async function ensureStaticAllPrices() {
  if (DATA_ENGINE.allPricesByGame && DATA_ENGINE.allCurList) {
    return;
  }
  if (!DATA_ENGINE.allPricesPromise) {
    const fileRel = DATA_ENGINE.manifest?.files?.prices_all || 'data/prices_all.json.gz';
    DATA_ENGINE.allPricesPromise = fetchGzipJson(fileRel)
      .then((payload) => {
        DATA_ENGINE.allCurList = Array.isArray(payload?.cur_list)
          ? payload.cur_list.map((c) => String(c).toUpperCase())
          : DATA_ENGINE.rawCurList;
        DATA_ENGINE.allPricesByGame = payload?.prices || {};
      })
      .catch((err) => {
        DATA_ENGINE.allPricesPromise = null;
        throw err;
      });
  }
  await DATA_ENGINE.allPricesPromise;
}

async function ensureStaticDetailsExtra() {
  if (DATA_ENGINE.detailsExtraByGame) {
    return;
  }
  if (!DATA_ENGINE.detailsExtraPromise) {
    const fileRel = DATA_ENGINE.manifest?.files?.details_extra || 'data/details_extra.json.gz';
    DATA_ENGINE.detailsExtraPromise = fetchGzipJson(fileRel)
      .then((payload) => {
        DATA_ENGINE.detailsExtraByGame = payload || {};
        DATA_ENGINE.bannedRegionSetCache = new Map();
      })
      .catch((err) => {
        DATA_ENGINE.detailsExtraPromise = null;
        throw err;
      });
  }
  await DATA_ENGINE.detailsExtraPromise;
}

async function ensureStaticPriceHistory() {
  if (DATA_ENGINE.priceHistoryPayload) {
    return;
  }
  if (!DATA_ENGINE.priceHistoryPromise) {
    const fileRel = DATA_ENGINE.manifest?.files?.price_history || 'data/price_history.json.gz';
    DATA_ENGINE.priceHistoryPromise = fetchGzipJson(fileRel)
      .then((payload) => {
        DATA_ENGINE.priceHistoryPayload =
          payload && typeof payload === 'object' ? payload : { days: [], games: {} };
      })
      .catch(() => {
        DATA_ENGINE.priceHistoryPromise = null;
        return null;
      });
  }
  await DATA_ENGINE.priceHistoryPromise;
}

function expandCompactHistoryEntry(rawEntry, daysList, fallbackGame = null) {
  const days = Array.isArray(daysList)
    ? daysList.map((d) => String(d || '').trim()).filter(Boolean)
    : [];
  const latestDay = days.length > 0 ? days[days.length - 1] : '';

  if (!Array.isArray(rawEntry) || rawEntry.length < 6) {
    const fbLow = toFiniteNumber(fallbackGame?.hist_low_usd);
    const fbCur = String(fallbackGame?.hist_low_cur || fallbackGame?.best_major_currency || '').toUpperCase();
    const fbDate = String(fallbackGame?.hist_low_date || latestDay || '');
    const fbPoints =
      fbLow !== null && fbDate
        ? [
            {
              date: fbDate,
              day_idx: Math.max(0, days.indexOf(fbDate)),
              best_usd: fbLow,
              best_cur: fbCur || 'USD',
              usd_final: toFiniteNumber(fallbackGame?.usd_final),
            },
          ]
        : [];
    return {
      tracked_days: days.length || (fbPoints.length > 0 ? 1 : 0),
      latest_day: latestDay || fbDate,
      days,
      lo_usd: fbLow,
      lo_cur: fbCur,
      lo_date: fbDate,
      us_lo: toFiniteNumber(fallbackGame?.usd_final),
      prev_usd: null,
      points: fbPoints,
    };
  }

  const loUsd = toFiniteNumber(rawEntry[0]);
  const loCur = String(rawEntry[1] || '').trim().toUpperCase();
  const loDate = String(rawEntry[2] || '').trim();
  const usLo = toFiniteNumber(rawEntry[3]);
  const prevUsd = toFiniteNumber(rawEntry[4]);
  const rawPts = Array.isArray(rawEntry[5]) ? rawEntry[5] : [];
  const points = [];

  for (let i = 0; i < rawPts.length; i += 1) {
    const pt = rawPts[i];
    if (!Array.isArray(pt) || pt.length < 3) continue;
    const dIdx = Math.trunc(Number(pt[0]));
    if (!Number.isInteger(dIdx) || dIdx < 0 || dIdx >= days.length) continue;
    const bestUsd = toFiniteNumber(pt[1]);
    if (bestUsd === null) continue;
    const bestCur = String(pt[2] || 'USD').trim().toUpperCase() || 'USD';
    const usdFinal = pt.length > 3 ? toFiniteNumber(pt[3]) : null;
    points.push({
      date: days[dIdx],
      day_idx: dIdx,
      best_usd: bestUsd,
      best_cur: bestCur,
      usd_final: usdFinal,
    });
  }

  return {
    tracked_days: days.length,
    latest_day: latestDay,
    days,
    lo_usd: loUsd,
    lo_cur: loCur,
    lo_date: loDate,
    us_lo: usLo,
    prev_usd: prevUsd,
    points,
  };
}

function normalizeStaticQueryOptions(raw = {}) {
  const mode = String(raw.mode || 'multi').trim().toLowerCase() === 'single' ? 'single' : 'multi';
  const currency = String(raw.currency || 'UAH').trim().toUpperCase() || 'UAH';

  let currencies = [];
  if (Array.isArray(raw.currencies)) {
    const seen = new Set();
    for (const c of raw.currencies) {
      const code = String(c || '').trim().toUpperCase();
      if (code && !seen.has(code)) {
        seen.add(code);
        currencies.push(code);
      }
    }
  } else if (typeof raw.currencies === 'string' && raw.currencies.trim()) {
    const seen = new Set();
    for (const part of raw.currencies.split(',')) {
      const code = part.trim().toUpperCase();
      if (code && !seen.has(code)) {
        seen.add(code);
        currencies.push(code);
      }
    }
  }

  let tags = [];
  if (Array.isArray(raw.tags)) {
    const seen = new Set();
    for (const t of raw.tags) {
      const n = Number(t);
      if (Number.isInteger(n) && n > 0 && !seen.has(n)) {
        seen.add(n);
        tags.push(n);
      }
    }
  } else if (raw.tags instanceof Set) {
    for (const t of raw.tags) {
      const n = Number(t);
      if (Number.isInteger(n) && n > 0) tags.push(n);
    }
  } else if (typeof raw.tags === 'string' && raw.tags.trim()) {
    const seen = new Set();
    for (const part of raw.tags.split(',')) {
      const n = Number(part.trim());
      if (Number.isInteger(n) && n > 0 && !seen.has(n)) {
        seen.add(n);
        tags.push(n);
      }
    }
  }

  let minRatio = toFiniteNumber(raw.min_ratio);
  let maxRatio = toFiniteNumber(raw.max_ratio);
  if (minRatio !== null && maxRatio !== null && minRatio > maxRatio) {
    [minRatio, maxRatio] = [maxRatio, minRatio];
  }

  let minUsd = toFiniteNumber(raw.min_usd);
  let maxUsd = toFiniteNumber(raw.max_usd);
  if (minUsd !== null && maxUsd !== null && minUsd > maxUsd) {
    [minUsd, maxUsd] = [maxUsd, minUsd];
  }

  let minPct = toFiniteNumber(raw.min_positive_pct);
  let maxPct = toFiniteNumber(raw.max_positive_pct);
  if (minPct !== null) minPct = Math.trunc(minPct);
  if (maxPct !== null) maxPct = Math.trunc(maxPct);
  if (minPct !== null && maxPct !== null && minPct > maxPct) {
    [minPct, maxPct] = [maxPct, minPct];
  }

  let minRev = toFiniteNumber(raw.min_reviews);
  let maxRev = toFiniteNumber(raw.max_reviews);
  if (minRev !== null) minRev = Math.trunc(minRev);
  if (maxRev !== null) maxRev = Math.trunc(maxRev);
  if (minRev !== null && maxRev !== null && minRev > maxRev) {
    [minRev, maxRev] = [maxRev, minRev];
  }

  const highRated = Boolean(raw.high_rated);
  if (highRated) {
    minPct = minPct !== null ? Math.max(85, minPct) : 85;
    minRev = minRev !== null ? Math.max(100, minRev) : 100;
  }

  const ctRaw = String(raw.content_type || 'all').trim().toLowerCase();
  const contentType = ctRaw === 'game' || ctRaw === 'dlc' ? ctRaw : 'all';

  const nsfwRaw = String(raw.nsfw_mode || 'all').trim().toLowerCase();
  const nsfwMode = nsfwRaw === 'sfw' || nsfwRaw === 'nsfw' ? nsfwRaw : 'all';

  const trendRaw = String(raw.price_trend || 'all').trim().toLowerCase();
  const priceTrend = ['any_drop', 'new_low', 'dropped', 'at_low'].includes(trendRaw)
    ? trendRaw
    : 'all';

  const sortRaw = String(raw.sort || 'ratio').trim().toLowerCase();
  const sort = Object.prototype.hasOwnProperty.call(SORT_LABELS, sortRaw) ? sortRaw : 'ratio';
  const order = String(raw.order || 'asc').trim().toLowerCase() === 'desc' ? 'desc' : 'asc';

  const page = Math.max(1, Math.trunc(toFiniteNumber(raw.page) || 1));
  const pageSize = Math.max(
    1,
    Math.min(WATCH_LATER_MAX_ITEMS, Math.trunc(toFiniteNumber(raw.page_size) || 50))
  );

  // 稍後觀看 / 指定商品 ID 篩選（相容 game_ids、ids 與 watch_later_empty）
  let gameIdSet = null;
  if (Boolean(raw.watch_later_empty)) {
    gameIdSet = new Set();
  } else if (raw.game_ids !== undefined && raw.game_ids !== null) {
    gameIdSet = new Set();
    const src =
      typeof raw.game_ids === 'string'
        ? raw.game_ids.split(',')
        : raw.game_ids instanceof Set || Array.isArray(raw.game_ids)
          ? raw.game_ids
          : [];
    for (const entry of src) {
      const gid = String(entry || '').trim();
      if (gid) {
        gameIdSet.add(gid);
        if (gameIdSet.size >= WATCH_LATER_MAX_ITEMS) break;
      }
    }
  } else if (raw.ids !== undefined && raw.ids !== null) {
    gameIdSet = new Set();
    const src =
      typeof raw.ids === 'string'
        ? raw.ids.split(',')
        : raw.ids instanceof Set || Array.isArray(raw.ids)
          ? raw.ids
          : [];
    for (const entry of src) {
      const gid = String(entry || '').trim();
      if (gid) {
        gameIdSet.add(gid);
        if (gameIdSet.size >= WATCH_LATER_MAX_ITEMS) break;
      }
    }
  }

  const homeCurRaw = String(raw.home_currency || 'TWD').trim().toUpperCase();
  const homeCurrency = /^[A-Z]{3}$/.test(homeCurRaw) ? homeCurRaw : 'TWD';
  const homeCcRaw = String(raw.home_country || '').trim().toUpperCase();
  let homeCountry = /^[A-Z]{2}$/.test(homeCcRaw) ? homeCcRaw : '';
  if (!homeCountry) {
    const curMeta = state.currencyMap.get(homeCurrency);
    if (curMeta && Array.isArray(curMeta.country_codes) && curMeta.country_codes.length > 0) {
      homeCountry = String(curMeta.country_codes[0]).trim().toUpperCase();
    } else {
      const regInfo = getRegionInfoByCurrency(homeCurrency);
      homeCountry = regInfo ? regInfo.country : 'TW';
    }
  }
  const twOnly = Boolean(raw.tw_only);
  const homeOnly =
    Boolean(raw.home_only) || (twOnly && homeCurrency === 'TWD' && homeCountry === 'TW');

  return {
    mode,
    currency,
    currencies,
    q: String(raw.q || '').trim(),
    minRatio,
    maxRatio,
    minUsd,
    maxUsd,
    minPct,
    maxPct,
    minRev,
    maxRev,
    highRated,
    contentType,
    nsfwMode,
    priceTrend,
    onSale: Boolean(raw.on_sale),
    steamOnly: Boolean(raw.steam_only),
    twOnly,
    homeCurrency,
    homeCountry,
    homeOnly,
    excludeLockedSku: Boolean(raw.exclude_locked_sku),
    excludeThreeCurrency: Boolean(raw.exclude_three_currency),
    tags,
    gameIdSet,
    sort,
    order,
    page,
    pageSize,
  };
}

function isSameSetAsDefault(currenciesList) {
  if (currenciesList.length !== state.defaultSelectedSet.size) return false;
  for (let i = 0; i < currenciesList.length; i += 1) {
    if (!state.defaultSelectedSet.has(currenciesList[i])) return false;
  }
  return true;
}

function staticQueryNeedsAllPrices(opts) {
  if (
    opts.homeCurrency &&
    !(opts.homeCurrency === 'TWD' && opts.homeCountry === 'TW') &&
    !DATA_ENGINE.majorCurSet.has(opts.homeCurrency)
  ) {
    return true;
  }
  if (opts.mode === 'single') {
    return !DATA_ENGINE.majorCurSet.has(opts.currency);
  }
  if (opts.currencies.length === 0 || isSameSetAsDefault(opts.currencies)) {
    return false;
  }
  for (let i = 0; i < opts.currencies.length; i += 1) {
    if (!DATA_ENGINE.majorCurSet.has(opts.currencies[i])) return true;
  }
  return false;
}

function isCountryBannedForGame(gameId, countryCode) {
  const cc = String(countryCode || '').trim().toUpperCase();
  if (!cc || !DATA_ENGINE.detailsExtraByGame) return false;
  const gid = String(gameId || '');
  let bannedSet = DATA_ENGINE.bannedRegionSetCache.get(gid);
  if (bannedSet === undefined) {
    const extra = DATA_ENGINE.detailsExtraByGame[gid];
    const rawStr = extra ? String(extra[1] || '').trim() : '';
    if (!rawStr) {
      bannedSet = null;
    } else {
      bannedSet = new Set();
      const parts = rawStr.split(',');
      for (let i = 0; i < parts.length; i += 1) {
        const code = parts[i].trim().toUpperCase();
        if (code) bannedSet.add(code);
      }
    }
    DATA_ENGINE.bannedRegionSetCache.set(gid, bannedSet);
  }
  return bannedSet !== null && bannedSet.has(cc);
}

function resolveHomePriceForGame(game, homeCurrency = 'TWD', homeCountry = 'TW') {
  const curCode = String(homeCurrency || 'TWD').trim().toUpperCase() || 'TWD';
  const cc = String(homeCountry || 'TW').trim().toUpperCase() || 'TW';
  const curInfo = state.currencyMap.get(curCode);
  const regFallback = getRegionInfoByCurrency(curCode);
  const homeSymbol = curInfo?.symbol || regFallback?.symbol || curCode;
  const homeDecimals = Number.isInteger(curInfo?.decimals)
    ? curInfo.decimals
    : Number.isInteger(regFallback?.decimals)
      ? regFallback.decimals
      : 2;

  if (curCode === 'TWD' && cc === 'TW') {
    return {
      home_currency: 'TWD',
      home_country: 'TW',
      home_symbol: homeSymbol,
      home_decimals: homeDecimals,
      home_final: game.twd_final,
      home_usd: game.twd_usd,
      home_available: Boolean(game.tw_available),
      home_banned: isCountryBannedForGame(game.id, 'TW'),
    };
  }

  const banned = isCountryBannedForGame(game.id, cc);
  if (banned) {
    return {
      home_currency: curCode,
      home_country: cc,
      home_symbol: homeSymbol,
      home_decimals: homeDecimals,
      home_final: null,
      home_usd: null,
      home_available: false,
      home_banned: true,
    };
  }

  const useMajor = DATA_ENGINE.majorCurSet.has(curCode);
  const curList = useMajor ? DATA_ENGINE.majorCurList : DATA_ENGINE.allCurList;
  const priceMap = useMajor ? DATA_ENGINE.majorPricesByGame : DATA_ENGINE.allPricesByGame;
  const entries = priceMap ? priceMap[game.id] : null;
  if (entries && entries.length > 0 && curList) {
    for (let i = 0; i < entries.length; i += 1) {
      const entry = entries[i];
      if (!useMajor && !entry[3]) continue;
      if (curList[entry[0]] !== curCode) continue;
      const finalPrice = Number(entry[1]);
      const basePrice = Number(entry[2]);
      const metrics = computePriceMetrics(finalPrice, basePrice, curInfo, game.usd_final);
      return {
        home_currency: curCode,
        home_country: cc,
        home_symbol: homeSymbol,
        home_decimals: homeDecimals,
        home_final: finalPrice,
        home_usd: metrics.finalUsd,
        home_available: true,
        home_banned: false,
      };
    }
  }

  return {
    home_currency: curCode,
    home_country: cc,
    home_symbol: homeSymbol,
    home_decimals: homeDecimals,
    home_final: null,
    home_usd: null,
    home_available: false,
    home_banned: false,
  };
}

function resolveTargetPriceForGame(game, opts, allowedCurSet, useAllPrices) {
  // 1. 預設多區快速路徑：直接使用預計算 best_major_*
  if (opts.mode === 'multi' && allowedCurSet === null) {
    if (game.best_major_usd === null || !game.best_major_currency) return null;
    return {
      target_currency: game.best_major_currency,
      target_symbol: game.best_major_symbol,
      target_decimals: game.best_major_decimals,
      target_base: game.best_major_base,
      target_local: game.best_major_local,
      target_usd: game.best_major_usd,
      ratio: game.best_major_ratio,
      save_usd: game.best_major_save_usd,
    };
  }

  const curList = useAllPrices ? DATA_ENGINE.allCurList : DATA_ENGINE.majorCurList;
  const priceMap = useAllPrices ? DATA_ENGINE.allPricesByGame : DATA_ENGINE.majorPricesByGame;
  const entries = priceMap ? priceMap[game.id] : null;
  if (!entries || entries.length === 0 || !curList) return null;

  // 2. 單區檢視模式
  if (opts.mode === 'single') {
    const targetCode = opts.currency;
    for (let i = 0; i < entries.length; i += 1) {
      const entry = entries[i];
      if (useAllPrices && !entry[3]) continue; // stock_flag === 0
      const code = curList[entry[0]];
      if (code !== targetCode) continue;
      const curInfo = state.currencyMap.get(code);
      const finalPrice = Number(entry[1]);
      const basePrice = Number(entry[2]);
      const metrics = computePriceMetrics(finalPrice, basePrice, curInfo, game.usd_final);
      if (metrics.finalUsd === null) return null;
      return {
        target_currency: code,
        target_symbol: curInfo ? curInfo.symbol : code,
        target_decimals: curInfo ? curInfo.decimals : 2,
        target_base: basePrice,
        target_local: finalPrice,
        target_usd: metrics.finalUsd,
        ratio: metrics.ratio,
        save_usd: metrics.saveUsd,
      };
    }
    return null;
  }

  // 3. 多區自訂幣別白名單模式（取有庫存且折合 USD 最低之幣別）
  let best = null;
  for (let i = 0; i < entries.length; i += 1) {
    const entry = entries[i];
    if (useAllPrices && !entry[3]) continue;
    const code = curList[entry[0]];
    if (!allowedCurSet.has(code)) continue;
    const curInfo = state.currencyMap.get(code);
    const finalPrice = Number(entry[1]);
    const basePrice = Number(entry[2]);
    const metrics = computePriceMetrics(finalPrice, basePrice, curInfo, game.usd_final);
    if (metrics.finalUsd === null) continue;
    if (
      best === null ||
      metrics.finalUsd < best.target_usd ||
      (metrics.finalUsd === best.target_usd && code < best.target_currency)
    ) {
      best = {
        target_currency: code,
        target_symbol: curInfo ? curInfo.symbol : code,
        target_decimals: curInfo ? curInfo.decimals : 2,
        target_base: basePrice,
        target_local: finalPrice,
        target_usd: metrics.finalUsd,
        ratio: metrics.ratio,
        save_usd: metrics.saveUsd,
      };
    }
  }
  return best;
}

function buildStaticListItem(game, targetPrice, { includeShortDesc = false, homePrice = null } = {}) {
  const hp = homePrice || resolveHomePriceForGame(game, 'TWD', 'TW');
  const item = {
    id: game.id,
    title: game.title,
    title_zh: game.title_zh,
    publisher: game.publisher,
    developer: game.developer,
    link: game.link,
    image_url: game.image_url,
    drm: game.drm,
    platforms: game.platforms,
    is_dlc: game.is_dlc,
    parent_game_id: game.parent_game_id,
    on_sale: game.on_sale,
    discount_end: game.discount_end,
    usd_base: game.usd_base,
    usd_final: game.usd_final,
    usd_discount_pct: game.usd_discount_pct,
    twd_final: game.twd_final,
    twd_usd: game.twd_usd,
    tw_available: game.tw_available,
    home_currency: hp.home_currency,
    home_country: hp.home_country,
    home_symbol: hp.home_symbol,
    home_decimals: hp.home_decimals,
    home_final: hp.home_final,
    home_usd: hp.home_usd,
    home_available: hp.home_available,
    home_banned: hp.home_banned,
    currency_count: game.currency_count,
    region_lock_hint: game.region_lock_hint,
    target_currency: targetPrice.target_currency,
    target_symbol: targetPrice.target_symbol,
    target_decimals: targetPrice.target_decimals,
    target_base: targetPrice.target_base,
    target_local: targetPrice.target_local,
    target_usd: targetPrice.target_usd,
    ratio: targetPrice.ratio,
    save_usd: targetPrice.save_usd,
    steam_appid: game.steam_appid,
    steam_review_count: game.steam_review_count,
    steam_positive_pct: game.steam_positive_pct,
    steam_review_score: game.steam_review_score,
    steam_review_label: game.steam_review_label,
    tags: game.tags,
    steamdb_packages_url: game.steamdb_packages_url,
    steam_store_url: game.steam_store_url,
    data_source: game.data_source,
    hist_low_usd: game.hist_low_usd,
    hist_low_cur: game.hist_low_cur,
    hist_low_date: game.hist_low_date,
    price_drop_usd: game.price_drop_usd,
    price_drop_pct: game.price_drop_pct,
    hist_status: game.hist_status,
    is_nsfw: game.is_nsfw,
  };
  if (includeShortDesc) {
    const extra = DATA_ENGINE.detailsExtraByGame ? DATA_ENGINE.detailsExtraByGame[game.id] : null;
    item.short_desc_zh = extra ? String(extra[0] || '') : '';
    if (extra && extra[3]) item.parent_game_id = String(extra[3]);
  }
  return item;
}

function cmpNumNullsLast(a, b, dir = 1) {
  const aNull = a === null || a === undefined || !Number.isFinite(a);
  const bNull = b === null || b === undefined || !Number.isFinite(b);
  if (aNull && bNull) return 0;
  if (aNull) return 1;
  if (bNull) return -1;
  if (a === b) return 0;
  return (a - b) * dir;
}

function cmpStrAscii(a, b, dir = 1) {
  if (a === b) return 0;
  return (a < b ? -1 : 1) * dir;
}

function sortStaticMatches(matches, sortKey, order) {
  const dir = order === 'desc' ? -1 : 1;

  if (sortKey === 'value_score') {
    for (let i = 0; i < matches.length; i += 1) {
      matches[i]._vscore = computeValueScore(matches[i].game, matches[i].price.ratio);
    }
  }

  matches.sort((a, b) => {
    const ga = a.game;
    const gb = b.game;
    const pa = a.price;
    const pb = b.price;
    let diff = 0;

    switch (sortKey) {
      case 'ratio':
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, dir);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.target_usd, pb.target_usd, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'target_usd':
        diff = cmpNumNullsLast(pa.target_usd, pb.target_usd, dir);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'save_usd':
        diff = cmpNumNullsLast(pa.save_usd, pb.save_usd, dir);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'usd_final':
        diff = cmpNumNullsLast(ga.usd_final, gb.usd_final, dir);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'usd_discount_pct':
        diff = cmpNumNullsLast(ga.usd_discount_pct, gb.usd_discount_pct, dir);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'twd_final':
        diff = cmpNumNullsLast(ga.twd_final, gb.twd_final, dir);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'home_final':
        diff = cmpNumNullsLast(a.home?.home_final, b.home?.home_final, dir);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'title':
        diff = cmpStrAscii(ga._titleLower, gb._titleLower, dir);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'review_pct':
        diff = cmpNumNullsLast(ga.steam_positive_pct, gb.steam_positive_pct, dir);
        if (diff !== 0) return diff;
        diff = (gb.steam_review_count || 0) - (ga.steam_review_count || 0);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'review_count':
        diff = ((ga.steam_review_count || 0) - (gb.steam_review_count || 0)) * dir;
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(ga.steam_positive_pct, gb.steam_positive_pct, -1);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'value_score':
        diff = cmpNumNullsLast(a._vscore, b._vscore, dir);
        if (diff !== 0) return diff;
        diff = (gb.steam_review_count || 0) - (ga.steam_review_count || 0);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      case 'price_drop_pct': {
        diff = ((ga.price_drop_pct || 0) - (gb.price_drop_pct || 0)) * dir;
        if (diff !== 0) return diff;
        const rank = (s) => (s === 'new_low' ? 0 : s === 'dropped' ? 1 : s === 'at_low' ? 2 : 3);
        diff = rank(ga.hist_status) - rank(gb.hist_status);
        if (diff !== 0) return diff;
        diff = cmpNumNullsLast(pa.ratio, pb.ratio, 1);
        if (diff !== 0) return diff;
        return cmpStrAscii(ga.id, gb.id, 1);
      }
      default:
        return cmpStrAscii(ga.id, gb.id, 1);
    }
  });
}

function resolveStaticLinkQueryPlan(rawQ) {
  const parsed = parsePastedGameLink(rawQ);
  if (!parsed) return null;

  const games = DATA_ENGINE.games || [];
  const fallbackKw = parsed.fallbackKeywords || '';

  const hasAppIdMatch = (appId) => {
    const strId = String(appId);
    const prefix = `${strId}_`;
    for (let i = 0; i < games.length; i += 1) {
      const g = games[i];
      if (g.steam_appid === appId || g.id === strId || g.id.startsWith(prefix)) {
        return true;
      }
    }
    return false;
  };

  if (parsed.mode === 'slug') {
    return {
      parsed,
      matchType: 'keywords',
      keywords: fallbackKw,
      exactGameId: null,
      steamAppId: null,
      fallbackUsed: false,
    };
  }

  if (parsed.mode === 'steam_appid') {
    const appId = Number(parsed.steamAppId);
    if (!hasAppIdMatch(appId) && fallbackKw) {
      return {
        parsed,
        matchType: 'keywords',
        keywords: fallbackKw,
        exactGameId: null,
        steamAppId: null,
        fallbackUsed: true,
      };
    }
    return {
      parsed,
      matchType: 'steam_appid',
      keywords: '',
      exactGameId: null,
      steamAppId: appId,
      fallbackUsed: false,
    };
  }

  // mode === 'game_id'
  const gid = String(parsed.gameId || '');
  const gidLower = gid.toLowerCase();
  let exactGame = DATA_ENGINE.gamesById?.get(gid) || null;
  if (!exactGame) {
    for (let i = 0; i < games.length; i += 1) {
      if (games[i].id.toLowerCase() === gidLower) {
        exactGame = games[i];
        break;
      }
    }
  }

  if (exactGame) {
    const relatedAppId =
      exactGame.steam_appid !== null && exactGame.steam_appid !== undefined
        ? Number(exactGame.steam_appid)
        : parsed.steamAppId;
    return {
      parsed,
      matchType: 'exact_game_id',
      keywords: '',
      exactGameId: exactGame.id,
      steamAppId: relatedAppId,
      fallbackUsed: false,
    };
  }

  if (parsed.steamAppId && hasAppIdMatch(parsed.steamAppId)) {
    return {
      parsed,
      matchType: 'steam_appid',
      keywords: '',
      exactGameId: null,
      steamAppId: parsed.steamAppId,
      fallbackUsed: true,
    };
  }

  if (fallbackKw) {
    return {
      parsed,
      matchType: 'keywords',
      keywords: fallbackKw,
      exactGameId: null,
      steamAppId: null,
      fallbackUsed: true,
    };
  }

  return {
    parsed,
    matchType: 'exact_game_id',
    keywords: '',
    exactGameId: gid,
    steamAppId: parsed.steamAppId,
    fallbackUsed: false,
  };
}

async function countStaticHiddenLinkMatches(rawQuery) {
  const parsed = parsePastedGameLink(rawQuery);
  if (!parsed || (parsed.mode !== 'steam_appid' && parsed.mode !== 'game_id')) {
    return 0;
  }
  const { matched } = await collectStaticMatches({
    mode: 'multi',
    q: String(rawQuery || '').trim(),
  });
  return matched.length;
}

async function collectStaticMatches(rawParams) {
  const opts = normalizeStaticQueryOptions(rawParams);
  const useAllPrices = staticQueryNeedsAllPrices(opts);
  const needsHomeBannedInfo =
    !(opts.homeCurrency === 'TWD' && opts.homeCountry === 'TW') &&
    !DATA_ENGINE.detailsExtraByGame &&
    Boolean(DATA_ENGINE.manifest);

  const lazyLoads = [];
  if (useAllPrices) {
    lazyLoads.push(ensureStaticAllPrices());
  }
  if (needsHomeBannedInfo) {
    lazyLoads.push(ensureStaticDetailsExtra().catch(() => null));
  }
  if (lazyLoads.length > 0) {
    await Promise.all(lazyLoads);
  }

  const allowedCurSet =
    opts.mode === 'multi' && opts.currencies.length > 0 && !isSameSetAsDefault(opts.currencies)
      ? new Set(opts.currencies)
      : null;

  const linkPlan = opts.q ? resolveStaticLinkQueryPlan(opts.q) : null;
  const effectiveKeywordQ = linkPlan
    ? linkPlan.matchType === 'keywords'
      ? linkPlan.keywords
      : ''
    : opts.q;
  const qTerms = effectiveKeywordQ
    ? normalizeSearchText(effectiveKeywordQ).split(/\s+/).filter(Boolean)
    : [];
  const qLen = qTerms.length;
  const linkMatchType = linkPlan ? linkPlan.matchType : null;
  const linkExactIdLower =
    linkPlan && linkPlan.exactGameId ? String(linkPlan.exactGameId).toLowerCase() : '';
  const linkSteamAppId = linkPlan && linkPlan.steamAppId ? Number(linkPlan.steamAppId) : null;
  const linkSteamAppIdStr = linkSteamAppId !== null ? String(linkSteamAppId) : '';
  const linkSteamAppIdPrefix = linkSteamAppId !== null ? `${linkSteamAppIdStr}_` : '';
  const tagLen = opts.tags.length;
  const games = DATA_ENGINE.games;
  const matched = [];

  if (opts.gameIdSet !== null && opts.gameIdSet.size === 0) {
    return { opts, matched, linkPlan };
  }

  for (let i = 0; i < games.length; i += 1) {
    const g = games[i];

    // 0. 指定商品 ID（稍後觀看篩選）優先極速過濾
    if (opts.gameIdSet !== null && !opts.gameIdSet.has(g.id)) continue;

    // 0.5 貼連結精準過濾（與後端 db.py 規則 100% 一致）
    if (linkMatchType === 'steam_appid') {
      const hitApp =
        g.steam_appid === linkSteamAppId ||
        g.id === linkSteamAppIdStr ||
        g.id.startsWith(linkSteamAppIdPrefix);
      if (!hitApp) continue;
    } else if (linkMatchType === 'exact_game_id') {
      const hitExact = g.id.toLowerCase() === linkExactIdLower;
      const hitRelated =
        linkSteamAppId !== null &&
        (g.steam_appid === linkSteamAppId ||
          g.id === linkSteamAppIdStr ||
          g.id.startsWith(linkSteamAppIdPrefix));
      if (!hitExact && !hitRelated) continue;
    }

    // 1. 遊戲層級快速布林／枚舉過濾
    if (opts.contentType === 'game' && g.is_dlc) continue;
    if (opts.contentType === 'dlc' && !g.is_dlc) continue;
    if (opts.nsfwMode === 'sfw' && g.is_nsfw) continue;
    if (opts.nsfwMode === 'nsfw' && !g.is_nsfw) continue;
    if (opts.priceTrend === 'any_drop' && g.hist_status !== 'new_low' && g.hist_status !== 'dropped') {
      continue;
    }
    if (opts.priceTrend === 'new_low' && g.hist_status !== 'new_low') continue;
    if (opts.priceTrend === 'dropped' && g.hist_status !== 'dropped') continue;
    if (opts.priceTrend === 'at_low' && g.hist_status !== 'new_low' && g.hist_status !== 'at_low') {
      continue;
    }
    if (opts.onSale && !g.on_sale) continue;
    if (opts.steamOnly && !g._drmLower.includes('steam')) continue;
    if (opts.twOnly && !g.tw_available) continue;
    if (opts.excludeLockedSku && g._isLockedSku) continue;
    if (opts.excludeThreeCurrency && g.currency_count <= 3) continue;

    // 2. 美區實價雙向區間
    if (opts.minUsd !== null) {
      if (g.usd_final === null || g.usd_final < opts.minUsd) continue;
    }
    if (opts.maxUsd !== null) {
      if (g.usd_final === null || g.usd_final > opts.maxUsd) continue;
    }

    // 3. Steam 好評率與評論數雙向區間（含高評價推薦）
    if (opts.minPct !== null || opts.maxPct !== null) {
      if (g.steam_positive_pct === null) continue;
      if (opts.minPct !== null && g.steam_positive_pct < opts.minPct) continue;
      if (opts.maxPct !== null && g.steam_positive_pct > opts.maxPct) continue;
    }
    if (opts.maxRev !== null) {
      if (g.steam_appid === null || g.steam_review_count > opts.maxRev) continue;
    }
    if (opts.minRev !== null && g.steam_review_count < opts.minRev) continue;

    // 4. Steam 類型標籤多選交集（AND）
    if (tagLen > 0) {
      let allTagsHit = true;
      for (let tIdx = 0; tIdx < tagLen; tIdx += 1) {
        if (!g.tagSet.has(opts.tags[tIdx])) {
          allTagsHit = false;
          break;
        }
      }
      if (!allTagsHit) continue;
    }

    // 5. 多關鍵字空白分割全命中 AND 搜尋（比對預先建立之小寫合併 _search）
    if (qLen > 0) {
      let allTermsHit = true;
      for (let k = 0; k < qLen; k += 1) {
        if (!g._search.includes(qTerms[k])) {
          allTermsHit = false;
          break;
        }
      }
      if (!allTermsHit) continue;
    }

    // 5.5 本地地區實價與可售判定
    const homePrice = resolveHomePriceForGame(g, opts.homeCurrency, opts.homeCountry);
    if (opts.homeOnly && !homePrice.home_available) continue;

    // 6. 目標區價格解析與佔美區比例區間篩選
    const targetPrice = resolveTargetPriceForGame(g, opts, allowedCurSet, useAllPrices);
    if (!targetPrice) continue;

    if (opts.minRatio !== null) {
      if (targetPrice.ratio === null || targetPrice.ratio < opts.minRatio) continue;
    }
    if (opts.maxRatio !== null) {
      if (targetPrice.ratio === null || targetPrice.ratio > opts.maxRatio) continue;
    }

    matched.push({ game: g, price: targetPrice, home: homePrice });
  }

  return { opts, matched, linkPlan };
}

async function staticQueryGames(rawParams) {
  const { opts, matched, linkPlan } = await collectStaticMatches(rawParams);
  const isDefaultPreSorted =
    opts.mode === 'multi' &&
    opts.sort === 'ratio' &&
    opts.order === 'asc' &&
    (opts.currencies.length === 0 || isSameSetAsDefault(opts.currencies));

  if (!isDefaultPreSorted && matched.length > 1) {
    sortStaticMatches(matched, opts.sort, opts.order);
  }

  const exactId =
    linkPlan && linkPlan.matchType === 'exact_game_id' && linkPlan.exactGameId
      ? String(linkPlan.exactGameId)
      : null;
  const exactIdLower = exactId ? exactId.toLowerCase() : '';
  if (exactIdLower && matched.length > 1) {
    const exactIdx = matched.findIndex((entry) => entry.game.id.toLowerCase() === exactIdLower);
    if (exactIdx > 0) {
      const [exactEntry] = matched.splice(exactIdx, 1);
      matched.unshift(exactEntry);
    }
  }

  const total = matched.length;
  const totalPages = total > 0 ? Math.ceil(total / opts.pageSize) : 0;
  const offset = (opts.page - 1) * opts.pageSize;
  const slice = matched.slice(offset, offset + opts.pageSize);
  const items = slice.map((entry) => {
    const built = buildStaticListItem(entry.game, entry.price, { homePrice: entry.home });
    if (exactIdLower && entry.game.id.toLowerCase() === exactIdLower) {
      built.exact_link_match = true;
    }
    return built;
  });

  const payload = {
    total,
    page: opts.page,
    page_size: opts.pageSize,
    total_pages: totalPages,
    items,
  };
  if (linkPlan) {
    payload.parsed_link = {
      source: linkPlan.parsed.source,
      source_label: linkPlan.parsed.sourceLabel,
      mode: linkPlan.parsed.mode,
      game_id: linkPlan.parsed.gameId,
      steam_appid: linkPlan.parsed.steamAppId,
      fallback_keywords: linkPlan.parsed.fallbackKeywords,
      canonical_query: linkPlan.parsed.canonicalQuery,
      raw_url: linkPlan.parsed.rawUrl,
      matched_exact_id: exactId,
      fallback_used: Boolean(linkPlan.fallbackUsed),
    };
  }
  return payload;
}

async function staticGetGameDetail(gameId) {
  const gid = String(gameId || '').trim();
  const game = DATA_ENGINE.gamesById.get(gid);
  if (!game) {
    throw new Error(t('err.detailNotFound', { id: gid }));
  }

  await Promise.all([
    ensureStaticAllPrices(),
    ensureStaticDetailsExtra(),
    ensureStaticPriceHistory(),
  ]);

  const histPayload = DATA_ENGINE.priceHistoryPayload || {};
  const histDays = Array.isArray(histPayload.days) ? histPayload.days : [];
  const rawHistEntry = histPayload.games ? histPayload.games[gid] : null;
  const priceHistory = expandCompactHistoryEntry(rawHistEntry, histDays, game);

  const extra = DATA_ENGINE.detailsExtraByGame ? DATA_ENGINE.detailsExtraByGame[gid] : null;
  const shortDescZh = extra ? String(extra[0] || '') : '';
  const notAvailStr = extra ? String(extra[1] || '') : '';
  const notAvailableRegions = notAvailStr
    ? notAvailStr.split(',').map((s) => s.trim().toUpperCase()).filter(Boolean)
    : [];
  const regionStockCount = extra ? Number(extra[2] || 0) : 0;
  const parentGameId = extra ? String(extra[3] || '') : '';
  const steamPublisher = extra ? String(extra[4] || '') : '';

  const curList = DATA_ENGINE.allCurList || DATA_ENGINE.rawCurList;
  const rawEntries = DATA_ENGINE.allPricesByGame ? DATA_ENGINE.allPricesByGame[gid] || [] : [];
  const prices = [];
  let twdBase = null;

  for (let i = 0; i < rawEntries.length; i += 1) {
    const entry = rawEntries[i];
    const code = curList[entry[0]];
    if (!code) continue;
    const curInfo = state.currencyMap.get(code);
    const finalPrice = Number(entry[1]);
    const basePrice = Number(entry[2]);
    const stockAvail = Boolean(entry[3]);
    const metrics = computePriceMetrics(finalPrice, basePrice, curInfo, game.usd_final);
    if (code === 'TWD') twdBase = basePrice;

    prices.push({
      currency: code,
      name_zh: curInfo ? curInfo.name_zh : code,
      symbol: curInfo ? curInfo.symbol : code,
      decimals: curInfo ? curInfo.decimals : 2,
      country_codes: curInfo ? curInfo.country_codes : [],
      tier: curInfo ? curInfo.tier : 'other',
      default_selected: Boolean(curInfo?.default_selected),
      is_anomaly_fx: Boolean(curInfo?.is_anomaly_fx),
      base_price: basePrice,
      final_price: finalPrice,
      discount_pct: metrics.discountPct,
      final_usd: metrics.finalUsd,
      ratio_to_usd: metrics.ratio,
      save_usd: metrics.saveUsd,
      stock_available: stockAvail,
    });
  }

  return {
    id: game.id,
    sku: '',
    title: game.title,
    title_zh: game.title_zh,
    publisher: game.publisher,
    steam_publisher: steamPublisher,
    developer: game.developer,
    short_desc_zh: shortDescZh,
    link: game.link,
    image_url: game.image_url,
    image_small_url: '',
    drm: game.drm,
    platforms: game.platforms,
    is_dlc: game.is_dlc,
    parent_game_id: parentGameId,
    state: '',
    release_date: '',
    on_sale: game.on_sale,
    discount_start: '',
    discount_end: game.discount_end,
    usd_base: game.usd_base,
    usd_final: game.usd_final,
    usd_discount_pct: game.usd_discount_pct,
    twd_base: twdBase,
    twd_final: game.twd_final,
    twd_usd: game.twd_usd,
    tw_available: game.tw_available,
    currency_count: game.currency_count,
    region_lock_hint: game.region_lock_hint,
    not_available_regions: notAvailableRegions,
    region_stock_available: [],
    region_stock_count: regionStockCount,
    best_major_currency: game.best_major_currency,
    best_major_symbol: game.best_major_symbol,
    best_major_decimals: game.best_major_decimals,
    best_major_base: game.best_major_base,
    best_major_local: game.best_major_local,
    best_major_usd: game.best_major_usd,
    best_major_ratio: game.best_major_ratio,
    best_major_save_usd: game.best_major_save_usd,
    steam_appid: game.steam_appid,
    steam_review_count: game.steam_review_count,
    steam_positive_pct: game.steam_positive_pct,
    steam_review_score: game.steam_review_score,
    steam_review_label: game.steam_review_label,
    tags: game._detailTags,
    steamdb_packages_url: game.steamdb_packages_url,
    steam_store_url: game.steam_store_url,
    data_source: game.data_source,
    hist_low_usd: game.hist_low_usd,
    hist_low_cur: game.hist_low_cur,
    hist_low_date: game.hist_low_date,
    prev_best_usd: priceHistory.prev_usd,
    price_drop_usd: game.price_drop_usd,
    price_drop_pct: game.price_drop_pct,
    hist_status: game.hist_status,
    is_nsfw: game.is_nsfw,
    price_history: priceHistory,
    prices,
  };
}

async function staticPickLucky(rawParams) {
  const { matched } = await collectStaticMatches(rawParams);
  const poolSize = matched.length;
  if (poolSize === 0) {
    return { pool_size: 0, picked: null, reel: [] };
  }

  // Fisher-Yates 部分隨機抽樣最多 12 筆作為中獎與輪盤候選
  const sampleCount = Math.min(12, poolSize);
  const indices = Array.from({ length: poolSize }, (_, i) => i);
  const chosen = [];
  for (let i = 0; i < sampleCount; i += 1) {
    const pickIdx = i + Math.floor(Math.random() * (poolSize - i));
    const tmp = indices[i];
    indices[i] = indices[pickIdx];
    indices[pickIdx] = tmp;
    chosen.push(matched[indices[i]]);
  }

  const picked = buildStaticListItem(chosen[0].game, chosen[0].price, {
    includeShortDesc: true,
    homePrice: chosen[0].home,
  });
  const reel = chosen.map((entry) => ({
    id: entry.game.id,
    title: entry.game.title,
    title_zh: entry.game.title_zh,
    target_currency: entry.price.target_currency,
    target_local: entry.price.target_local,
    ratio: entry.price.ratio,
  }));

  return {
    pool_size: poolSize,
    picked,
    reel,
  };
}

function formatStaticCsvCell(key, value) {
  if (value === null || value === undefined) return '';
  if (key === 'on_sale' || key === 'tw_available' || key === 'home_available') {
    return value ? t('csv.yes') : t('csv.no');
  }
  if (key === 'is_dlc') return value ? t('csv.dlc') : t('csv.baseGame');
  if (key === 'is_nsfw') return value ? 'NSFW' : 'SFW';
  if (key === 'hist_status') {
    const code = String(value || '').trim().toLowerCase();
    return getHistStatusCsvLabel(code);
  }
  if (key === 'tags') {
    if (Array.isArray(value)) {
      return value
        .map((tg) =>
          tg && typeof tg === 'object'
            ? getLocalizedTagName(tg.id, tg.name || '')
            : String(tg || '').trim()
        )
        .filter(Boolean)
        .join('/');
    }
    return String(value);
  }
  if (Array.isArray(value)) {
    return value.map((v) => String(v)).join('/');
  }
  return String(value);
}

function escapeCsvField(raw) {
  const str = String(raw ?? '');
  if (str.includes('"') || str.includes(',') || str.includes('\n') || str.includes('\r')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function buildStaticCsvString(items) {
  const isZhHant = getLang() === 'zh-Hant';
  const homeCur = getHomeCurrencyCode();
  const homeCc = getHomeCountryCode();
  const homeRegionName = getRegionName(homeCc);
  const useHomeCols = !(homeCur === 'TWD' && homeCc === 'TW');

  const cols = CSV_COLUMNS.map(([key, defaultHeader]) => {
    let effKey = key;
    let header = defaultHeader;
    if (useHomeCols && key === 'twd_final') {
      effKey = 'home_final';
      header = t('csv.col.home_final', { currency: homeCur });
    } else if (useHomeCols && key === 'twd_usd') {
      effKey = 'home_usd';
      header = t('csv.col.home_usd');
    } else if (useHomeCols && key === 'tw_available') {
      effKey = 'home_available';
      header = t('csv.col.home_available', { region: homeRegionName });
    } else if (!isZhHant) {
      header = t(`csv.col.${key}`);
    }
    return [effKey, header];
  });

  const lines = [cols.map(([, header]) => escapeCsvField(header)).join(',')];
  for (let i = 0; i < items.length; i += 1) {
    const row = items[i];
    const cells = cols.map(([key]) => escapeCsvField(formatStaticCsvCell(key, row[key])));
    lines.push(cells.join(','));
  }
  return `\uFEFF${lines.join('\r\n')}\r\n`;
}

function buildCurrentStaticQueryOptions({ includePagination = true, includeSort = true } = {}) {
  const homeCur = getHomeCurrencyCode();
  const homeCc = getHomeCountryCode();
  const opts = {
    mode: state.mode,
    currency: state.singleCurrency,
    currencies:
      state.mode === 'multi' && !isUsingDefaultSelection() && state.selectedCurrencies.size > 0
        ? Array.from(state.selectedCurrencies).sort()
        : null,
    q: getEffectiveSearchQueryForBackend(),
    content_type: state.filters.contentType,
    nsfw_mode: state.filters.nsfwMode,
    price_trend: state.filters.priceTrend,
    min_ratio: state.filters.minRatioPct > 0 ? Number((state.filters.minRatioPct / 100).toFixed(2)) : null,
    max_ratio:
      state.filters.maxRatioPct < RATIO_SLIDER_MAX
        ? Number((state.filters.maxRatioPct / 100).toFixed(2))
        : null,
    min_usd: state.filters.minUsd > 0 ? state.filters.minUsd : null,
    max_usd: state.filters.maxUsd < USD_SLIDER_MAX ? state.filters.maxUsd : null,
    min_positive_pct: state.filters.minPositivePct > 0 ? state.filters.minPositivePct : null,
    max_positive_pct:
      state.filters.maxPositivePct < POSITIVE_SLIDER_MAX ? state.filters.maxPositivePct : null,
    min_reviews: (() => {
      const v = REVIEW_STOPS[state.filters.minReviewsIdx];
      return v !== null && v > 0 ? v : null;
    })(),
    max_reviews: REVIEW_STOPS[state.filters.maxReviewsIdx],
    high_rated: state.filters.highRated,
    tags: state.filters.tags.size > 0 ? Array.from(state.filters.tags).sort((a, b) => a - b) : null,
    game_ids: state.filters.onlyWatchLater ? getWatchLaterIds() : null,
    on_sale: state.filters.onSale,
    steam_only: state.filters.steamOnly,
    home_currency: homeCur,
    home_country: homeCc,
    home_only: state.filters.twOnly,
    tw_only: state.filters.twOnly && homeCur === 'TWD' && homeCc === 'TW',
    exclude_locked_sku: state.filters.excludeLockedSku,
    exclude_three_currency: state.filters.excludeThreeCurrency,
  };
  if (includeSort) {
    opts.sort = state.sort;
    opts.order = state.order;
  }
  if (includePagination) {
    opts.page = state.page;
    opts.page_size = state.pageSize;
  }
  return opts;
}

function setInitialLoadingStatus(message) {
  if (dom.metaTimestamps) dom.metaTimestamps.textContent = message;
  if (dom.mobileMetaTimestamps) dom.mobileMetaTimestamps.textContent = message;
  if (dom.resultRangeText) dom.resultRangeText.textContent = message;
  if (dom.priceTbody) {
    dom.priceTbody.replaceChildren(
      el('tr', { className: 'state-row' }, el('td', { colspan: '9', text: message }))
    );
  }
}

async function loadStaticModeFromManifest(manifest) {
  DATA_ENGINE.mode = 'static';
  DATA_ENGINE.manifest = manifest;
  DATA_ENGINE.versionQuery = manifest?.version
    ? `v=${encodeURIComponent(String(manifest.version))}`
    : '';

  const totalCountStr = manifest?.total_games ? formatInt(manifest.total_games) : formatInt(13478);
  setInitialLoadingStatus(t('brand.loadingStaticData', { count: totalCountStr }));

  const catalogFile = manifest?.files?.catalog || 'data/catalog.json.gz';
  const pricesMajorFile = manifest?.files?.prices_major || 'data/prices_major.json.gz';
  const [catalogPayload, pricesMajorPayload] = await Promise.all([
    fetchGzipJson(catalogFile),
    fetchGzipJson(pricesMajorFile),
  ]);

  initStaticEngineFromPayloads(catalogPayload, pricesMajorPayload, { manifest });
}

async function fetchMeta() {
  let loadedMode = null;

  // 1. 本機環境（localhost / 127.0.0.1）優先嘗試本機 SQLite API，失敗再無縫降級靜態模式
  if (isLocalHostEnvironment()) {
    try {
      const apiResp = await fetch('/api/meta', {
        headers: { Accept: 'application/json' },
      });
      if (apiResp.ok) {
        const apiData = await apiResp.json();
        if (apiData && Array.isArray(apiData.currencies)) {
          DATA_ENGINE.mode = 'api';
          applyMetaBundleToState(apiData);
          loadedMode = 'api';
        }
      }
    } catch {
      // 本機靜態預覽（如 python -m http.server）時自動降級靜態模式
    }
  }

  // 2. 非本機網域（如 GitHub Pages）零 404 直接走相對路徑 ./data/manifest.json 進入靜態模式
  if (!loadedMode) {
    const manifestResp = await fetch('./data/manifest.json', {
      headers: { Accept: 'application/json' },
    });
    if (!manifestResp.ok) {
      throw new Error(
        isLocalHostEnvironment()
          ? t('err.noBackendOrStatic')
          : t('err.manifestLoadFailed', { status: manifestResp.status })
      );
    }
    const manifest = await manifestResp.json();
    await loadStaticModeFromManifest(manifest);
    loadedMode = 'static';
  }

  loadSavedCurrenciesFromStorage();
  renderUserRegionOptions();
  syncUserRegionUi();
  renderMetaSummary();
  renderCategoryPills();
  renderVpnCurrencyGrids();
  renderSingleCurrencyOptions();
  applyDisplayCurrency(state.displayCurrency, { persist: false });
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
  const sfwGamesCount = toFiniteNumber(m.sfw_games_count);
  const nsfwGamesCount = toFiniteNumber(m.nsfw_games_count);
  const historyTrackedDays = toFiniteNumber(m.history_tracked_days) || 0;
  const historySince = String(m.history_since || '').trim();
  const historyLatest = String(m.history_latest || '').trim();
  const newLowGames = toFiniteNumber(m.new_low_games) || 0;
  const droppedGames = toFiniteNumber(m.dropped_games) || 0;
  const atLowGames = toFiniteNumber(m.at_low_games) || 0;
  const anyDropGames = newLowGames + droppedGames;
  const catalogRegions = Array.isArray(m.catalog_regions)
    ? m.catalog_regions.filter(Boolean).map(String)
    : [];

  // 更新 SFW / NSFW 三態切換氣泡提示款數
  for (const btn of dom.nsfwModeButtons) {
    const modeVal = btn.dataset.nsfwMode;
    if (modeVal === 'all') {
      const tip =
        sfwGamesCount !== null && nsfwGamesCount !== null
          ? t('controls.nsfwAllTipCount', {
              sfw: formatInt(sfwGamesCount),
              nsfw: formatInt(nsfwGamesCount),
            })
          : t('controls.nsfwAllTip');
      btn.setAttribute('data-tip', tip);
    } else if (modeVal === 'sfw') {
      const tip =
        sfwGamesCount !== null
          ? t('controls.nsfwSfwTipCount', { count: formatInt(sfwGamesCount) })
          : t('controls.nsfwSfwTip');
      btn.setAttribute('data-tip', tip);
    } else if (modeVal === 'nsfw') {
      const tip =
        nsfwGamesCount !== null
          ? t('controls.nsfwNsfwTipCount', { count: formatInt(nsfwGamesCount) })
          : t('controls.nsfwNsfwTip');
      btn.setAttribute('data-tip', tip);
    }
  }

  // 更新價格動態分段鈕氣泡提示計數
  for (const btn of dom.priceTrendButtons) {
    const tVal = btn.dataset.priceTrend;
    if (tVal === 'any_drop') {
      btn.setAttribute('data-tip', t('controls.trendAnyDropTipCount', { count: formatInt(anyDropGames) }));
    } else if (tVal === 'new_low') {
      btn.setAttribute('data-tip', t('controls.trendNewLowTipCount', { count: formatInt(newLowGames) }));
    } else if (tVal === 'at_low') {
      btn.setAttribute(
        'data-tip',
        t('controls.trendAtLowTipCount', { count: formatInt(newLowGames + atLowGames) })
      );
    }
  }

  // 更新歷史追蹤狀態摘要條
  if (dom.historyTrackedSummary) {
    if (historyTrackedDays <= 0) {
      dom.historyTrackedSummary.textContent = t('history.empty');
    } else if (historyTrackedDays === 1) {
      const dateStr = historyLatest || historySince;
      dom.historyTrackedSummary.textContent = dateStr
        ? t('history.day1WithDate', { date: dateStr })
        : t('history.day1NoDate');
    } else {
      const rangeStr =
        historySince && historyLatest && historySince !== historyLatest
          ? `${historySince} ~ ${historyLatest}`
          : historyLatest || historySince;
      dom.historyTrackedSummary.textContent = rangeStr
        ? t('history.daysRange', { days: formatInt(historyTrackedDays), range: rangeStr })
        : t('history.daysOnly', { days: formatInt(historyTrackedDays) });
    }
  }
  if (dom.historyBaselinePill) {
    dom.historyBaselinePill.hidden = !(historyTrackedDays === 1 && anyDropGames === 0 && atLowGames === 0);
  }
  if (dom.historyNewLowChip && dom.historyNewLowCount) {
    dom.historyNewLowCount.textContent = formatInt(newLowGames);
    dom.historyNewLowChip.hidden = newLowGames <= 0;
  }
  if (dom.historyDroppedChip && dom.historyDroppedCount) {
    dom.historyDroppedCount.textContent = formatInt(anyDropGames);
    dom.historyDroppedChip.hidden = anyDropGames <= 0;
  }
  if (dom.historyAtLowChip && dom.historyAtLowCount) {
    dom.historyAtLowCount.textContent = formatInt(newLowGames + atLowGames);
    dom.historyAtLowChip.hidden = atLowGames <= 0;
  }

  dom.statTotalGames.textContent = formatInt(totalGames);
  const totalSubParts = [];
  if (baseGamesCount !== null && dlcGamesCount !== null) {
    totalSubParts.push(
      t('stats.baseDlcFmt', { base: formatInt(baseGamesCount), dlc: formatInt(dlcGamesCount) })
    );
  } else {
    totalSubParts.push(t('stats.totalPricesFmt', { count: formatInt(totalPrices) }));
  }
  if (catalogOnlyGames && catalogOnlyGames > 0) {
    totalSubParts.push(t('stats.catalogAddedFmt', { count: formatInt(catalogOnlyGames) }));
  }
  dom.statTotalPrices.textContent = totalSubParts.join(' · ');

  dom.statMultiGames.textContent = formatInt(multiGames);
  if (totalGames && totalGames > 0 && multiGames !== null) {
    dom.statMultiRatio.textContent = t('stats.multiRatioFmt', {
      pct: ((multiGames / totalGames) * 100).toFixed(1),
    });
  } else {
    dom.statMultiRatio.textContent = t('stats.multiRatioEmpty');
  }
  dom.statOnSale.textContent = formatInt(onSaleGames);
  dom.statHighRated.textContent = highRatedGames !== null ? formatInt(highRatedGames) : '—';
  dom.statSteamEnriched.textContent =
    steamEnriched !== null
      ? t('stats.steamEnrichedFmt', { count: formatInt(steamEnriched) })
      : t('stats.highRatedFallbackSub');

  syncUserRegionUi();

  const parts = [];
  if (m.fetched_at) parts.push(t('brand.fetchedAt', { time: formatTimestamp(m.fetched_at) }));
  if (m.fx_updated_at) parts.push(t('brand.fxUpdatedAt', { time: formatTimestamp(m.fx_updated_at) }));
  if (m.steam_updated_at) parts.push(t('brand.steamUpdatedAt', { time: formatTimestamp(m.steam_updated_at) }));
  if (catalogRegions.length > 0) {
    parts.push(t('brand.catalogRegions', { regions: catalogRegions.join(', ') }));
  }
  if (DATA_ENGINE.mode === 'static') parts.push(t('brand.staticEdition'));
  const metaSummaryLine = parts.length ? parts.join(' ｜ ') : t('brand.localDbConnected');
  dom.metaTimestamps.textContent = metaSummaryLine;
  if (dom.mobileMetaTimestamps) {
    dom.mobileMetaTimestamps.textContent = metaSummaryLine;
  }

  if (DATA_ENGINE.mode === 'static' && DATA_ENGINE.manifest?.version) {
    const snapTime = formatTimestamp(DATA_ENGINE.manifest.version);
    dom.footerBuildInfo.textContent = m.rss_build_date
      ? t('brand.footerStaticSnapRss', { snap: snapTime, rss: formatTimestamp(m.rss_build_date) })
      : t('brand.footerStaticSnap', { snap: snapTime });
  } else if (m.rss_build_date) {
    dom.footerBuildInfo.textContent = t('brand.footerRssBuild', {
      rss: formatTimestamp(m.rss_build_date),
    });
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
    renderEmptyTableState(t('table.emptyNoCurrency'));
    renderPagination(0, 1, state.pageSize, 0);
    return;
  }

  if (state.gamesAbortController) {
    state.gamesAbortController.abort();
  }
  const controller = new AbortController();
  state.gamesAbortController = controller;

  const isStatic = DATA_ENGINE.mode === 'static';
  const staticOpts = isStatic
    ? buildCurrentStaticQueryOptions({ includePagination: true, includeSort: true })
    : null;
  const needsLazyAllPrices =
    isStatic &&
    !DATA_ENGINE.allPricesByGame &&
    staticQueryNeedsAllPrices(normalizeStaticQueryOptions(staticOpts));

  if (!isStatic || needsLazyAllPrices) {
    dom.tableLoadingPill.textContent = needsLazyAllPrices
      ? t('table.loadingAllPrices')
      : t('table.updating');
    dom.tableLoadingPill.hidden = false;
    dom.priceTable.classList.add('is-loading');
  }
  hideErrorBanner();

  try {
    let data;
    if (isStatic) {
      data = await staticQueryGames(staticOpts);
    } else {
      const params = buildFilterQueryParams({ includePagination: true, includeSort: true });
      const url = `/api/games?${params.toString()}`;
      const response = await fetch(url, {
        headers: { Accept: 'application/json' },
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error(await readApiErrorMessage(response, t('err.queryFailed')));
      }
      data = await response.json();
    }

    if (controller.signal.aborted) return;

    state.lastResponse = data;
    state.hiddenLinkRescue = null;
    state.page = data.page || 1;
    dom.statMatched.textContent = formatInt(data.total);

    const items = Array.isArray(data.items) ? data.items : [];
    const effectiveQ = getEffectiveSearchQueryForBackend();
    const activeLink = state.activeParsedLink || parsePastedGameLink(effectiveQ);
    if (
      items.length === 0 &&
      activeLink &&
      (activeLink.mode === 'steam_appid' || activeLink.mode === 'game_id') &&
      hasOtherActiveFiltersBesidesQuery()
    ) {
      let hiddenCount = 0;
      try {
        if (isStatic) {
          hiddenCount = await countStaticHiddenLinkMatches(effectiveQ);
        } else {
          const rescueParams = new URLSearchParams();
          rescueParams.set('mode', 'multi');
          rescueParams.set('q', effectiveQ);
          rescueParams.set('page', '1');
          rescueParams.set('page_size', '1');
          const rescueResp = await fetch(`/api/games?${rescueParams.toString()}`, {
            headers: { Accept: 'application/json' },
            signal: controller.signal,
          });
          if (rescueResp.ok) {
            const rescueJson = await rescueResp.json();
            hiddenCount = Number(rescueJson?.total) || 0;
          }
        }
      } catch (rescueErr) {
        if (rescueErr?.name === 'AbortError') return;
      }
      if (controller.signal.aborted) return;
      if (hiddenCount > 0) {
        state.hiddenLinkRescue = { count: hiddenCount, parsed: activeLink };
      }
    }

    renderTableRows(items);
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
    showErrorBanner(err.message || t('err.networkError'));
    renderEmptyTableState(
      DATA_ENGINE.mode === 'static' ? t('err.staticPackRetry') : t('err.serverRetry')
    );
  } finally {
    if (state.gamesAbortController === controller) {
      dom.tableLoadingPill.textContent = t('table.updating');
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
  const row = el('tr', { className: 'state-row' }, el('td', { colspan: '9' }, box));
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
  const label = getLocalizedSteamReviewLabel(item?.steam_review_score, item?.steam_review_label, count);

  if (pct === null || count <= 0) {
    return el('span', { className: 'price-sub', 'data-tooltip': t('review.noData'), text: '—' });
  }

  const tooltip = [
    label || t('review.playerReviews'),
    t('review.pctPositive', { pct: Math.round(pct) }),
    t('review.reviewsCount', { count: formatInt(count) }),
  ].join(' · ');

  const badgeText = compact
    ? `${Math.round(pct)}% · ${formatCompactCount(count)}`
    : t('review.fullBadge', { pct: Math.round(pct), count: formatInt(count) });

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
  const usdNum = toFiniteNumber(usdVal);
  if (usdNum === null) {
    return el('span', { className: 'price-sub', text: '—' });
  }

  if (isLocalDisplayActive()) {
    const localStr = formatHomeConverted(usdNum);
    if (localStr) {
      return el(
        'div',
        { className: 'price-stack num' },
        el('span', { className: 'price-main', text: localStr }),
        el('span', { className: 'price-sub', text: formatUsd(usdNum) })
      );
    }
  }

  return el(
    'div',
    { className: 'price-stack num' },
    el('span', { className: 'price-main', text: formatUsd(usdNum) })
  );
}

function buildSavePriceStack(saveUsd) {
  const num = toFiniteNumber(saveUsd);
  if (num === null) {
    return el('span', { className: 'price-sub', text: '—' });
  }

  const isPositive = num > 0.005;
  const isNegative = num < -0.005;
  const cls = isPositive ? 'save-positive' : isNegative ? 'save-negative' : 'price-sub';

  if (isLocalDisplayActive()) {
    const localAbs = formatHomeConverted(Math.abs(num));
    if (localAbs) {
      const primaryText = isPositive
        ? t('table.savePrefix', { amount: localAbs })
        : isNegative
          ? `+${localAbs}`
          : formatHomeZero();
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
  }

  const text = isPositive
    ? t('table.savePrefix', { amount: formatUsd(num) })
    : isNegative
      ? `+${formatUsd(Math.abs(num))}`
      : '$0.00';
  return el('span', { className: `${cls} num`, text });
}

function renderHiddenLinkRescueState(rescue) {
  const count = Number(rescue?.count) || 0;
  const card = el(
    'div',
    { className: 'empty-rescue-card' },
    el(
      'div',
      { className: 'empty-rescue-icon', 'aria-hidden': 'true' },
      svgIcon('ig-icon-link', { width: 20, height: 20 })
    ),
    el('h3', {
      className: 'empty-rescue-title',
      text: t('link.hiddenTitle', { count: formatInt(count) }),
    }),
    el('p', {
      className: 'empty-rescue-desc',
      text: t('link.hiddenDesc'),
    }),
    el(
      'div',
      { className: 'empty-rescue-actions' },
      el(
        'button',
        {
          type: 'button',
          className: 'btn btn-primary btn-sm',
          id: 'link-rescue-clear-btn',
          onClick: () => clearOtherFiltersKeepLink(),
        },
        svgIcon('ig-icon-reset', { width: 14, height: 14 }),
        el('span', { text: t('link.hiddenClearBtn') })
      ),
      el(
        'button',
        {
          type: 'button',
          className: 'btn btn-ghost btn-sm',
          onClick: () => {
            clearSearchQueryOnly();
            state.page = 1;
            fetchGames();
          },
        },
        svgIcon('ig-icon-close', { width: 13, height: 13 }),
        el('span', { text: t('controls.clearSearch') })
      )
    )
  );
  const row = el('tr', { className: 'state-row' }, el('td', { colspan: '9' }, card));
  dom.priceTbody.replaceChildren(row);
}

function renderTableRows(items) {
  glassTooltip.hide();
  if (!items || items.length === 0) {
    if (state.hiddenLinkRescue && state.hiddenLinkRescue.count > 0) {
      renderHiddenLinkRescueState(state.hiddenLinkRescue);
      return;
    }
    if (state.filters.onlyWatchLater) {
      const wlTotal = getWatchLaterIds().length;
      renderEmptyTableState(
        wlTotal === 0 ? t('table.emptyWatchLaterNone') : t('table.emptyWatchLaterFiltered')
      );
      return;
    }
    const activeLink = state.activeParsedLink || parsePastedGameLink(state.filters.q);
    if (activeLink && (activeLink.mode === 'steam_appid' || activeLink.mode === 'game_id')) {
      renderEmptyTableState(t('link.notFound', { target: formatParsedLinkChipLabel(activeLink) }));
      return;
    }
    renderEmptyTableState(t('table.emptyNoMatch'));
    return;
  }

  const fragment = document.createDocumentFragment();
  const colLabels = getTableColumnLabels();

  for (const item of items) {
    const onSale = Boolean(item.on_sale);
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
    const histBadge = buildHistStatusBadgeNode(item);
    if (histBadge) {
      badges.push(histBadge);
    }
    if (isDlcItem(item)) {
      badges.push(buildDlcBadgeNode(item));
    }
    if (drmLabel) {
      badges.push(el('span', { className: 'badge badge-drm', text: drmLabel }));
    }
    if (onSale) {
      const saleText =
        discountPct > 0
          ? t('table.badgeSalePct', { pct: Math.round(discountPct) })
          : t('table.badgeSale');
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
          'data-tooltip': t('table.badgeCatalogTip'),
          text: t('table.badgeCatalog'),
        })
      );
    } else if (currencyCount !== null && currencyCount <= 3) {
      badges.push(
        el('span', {
          className: 'badge badge-neutral',
          'data-tooltip': t('table.badgeThreeCurTip'),
          text: t('table.badgeThreeCur'),
        })
      );
    }

    const titleTooltipText = showZh
      ? t('table.gameTitleTipZh', { primary: primaryTitle, orig: item.title })
      : t('table.gameTitleTip', { title: primaryTitle });
    const titleBtn = el('button', {
      type: 'button',
      className: 'game-title-btn',
      text: primaryTitle,
      'data-tooltip': titleTooltipText,
      onClick: () => openGameDetail(item.id),
    });

    const sublineItems = [];
    if (item.publisher) {
      sublineItems.push(
        el('span', {
          className: 'game-publisher',
          'data-tooltip': t('table.publisherTip', { publisher: item.publisher }),
          text: item.publisher,
        })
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
              const tagLabel = getLocalizedTagName(tid, tg.name);
              return el('button', {
                type: 'button',
                className: `tag-mini-btn${isSelected ? ' is-selected' : ''}`,
                'data-tooltip': t('table.tagClickTip', { tag: tagLabel }),
                text: tagLabel,
                onClick: () => toggleCategoryTag(tid),
              });
            })
          )
        : null;

    const titleLine = el(
      'div',
      { className: 'game-title-line' },
      titleBtn,
      item.exact_link_match
        ? el(
            'span',
            {
              className: 'badge-exact-link',
              'data-tooltip': t('link.exactBadgeTip'),
            },
            svgIcon('ig-icon-link', { width: 11, height: 11 }),
            el('span', { text: t('link.exactBadge') })
          )
        : null,
      isNsfwItem(item) ? buildNsfwBadgeNode() : null
    );

    const gameCell = el(
      'td',
      { className: 'col-game', 'data-col-label': colLabels.game, 'data-label': colLabels.game },
      el(
        'div',
        { className: 'game-cell' },
        buildThumbnailNode(item.image_url, 'game-thumb-wrap'),
        el(
          'div',
          { className: 'game-meta' },
          titleLine,
          showZh ? el('span', { className: 'game-title-orig', text: item.title }) : null,
          el('div', { className: 'game-subline' }, ...sublineItems, ...badges),
          tagRow
        )
      )
    );

    // 2. Steam 評價欄
    const reviewCell = el(
      'td',
      { className: 'col-num col-review', 'data-col-label': colLabels.review, 'data-label': colLabels.review },
      buildSteamReviewBadgeNode(item)
    );

    // 3. 美區實價（優雅整合原價刪除線與 -XX% 折扣膠囊，省下獨立折扣欄徹底消滅橫向捲軸）
    const usdChildren = [el('span', { className: 'price-main', text: formatUsd(usdFinal) })];
    const hasUsdStrike = usdBase !== null && usdFinal !== null && usdBase > usdFinal + 0.005;
    if (hasUsdStrike || discountPct > 0) {
      const subItems = [];
      if (hasUsdStrike) {
        subItems.push(el('span', { className: 'price-strike', text: formatUsd(usdBase) }));
      }
      if (discountPct > 0) {
        subItems.push(
          el('span', {
            className: 'badge badge-sale badge-sale-inline num',
            text: `-${Math.round(discountPct)}%`,
          })
        );
      }
      usdChildren.push(el('div', { className: 'usd-price-subrow' }, ...subItems));
    }
    const usdCell = el(
      'td',
      { className: 'col-num col-usd', 'data-col-label': colLabels.usd, 'data-label': colLabels.usd },
      el('div', { className: 'price-stack num' }, ...usdChildren)
    );

    // 4. 目標／最低價區
    const targetCode = item.target_currency || '—';
    const targetInfo = state.currencyMap.get(targetCode);
    const targetName = targetInfo ? getLocalizedCurrencyName(targetCode, targetInfo.name_zh || '') : '';
    const targetTip = targetName && targetName !== targetCode ? `${targetCode} ${targetName}` : targetCode;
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
      { className: 'col-target', 'data-col-label': colLabels.target, 'data-label': colLabels.target },
      el(
        'div',
        { className: 'target-cell' },
        el('span', { className: 'badge badge-currency', 'data-tooltip': targetTip, text: targetCode }),
        el('div', { className: 'price-stack price-stack-left' }, ...localPriceChildren)
      )
    );

    // 5. 折合基準價
    const baseCell = el(
      'td',
      { className: 'col-num col-base', 'data-col-label': colLabels.base, 'data-label': colLabels.base },
      buildBasePriceStack(item.target_usd)
    );

    // 6. 佔美區 %
    const ratioCell = el(
      'td',
      { className: 'col-num col-ratio', 'data-col-label': colLabels.ratio, 'data-label': colLabels.ratio },
      el('span', {
        className: getRatioBadgeClass(item.ratio),
        text: formatRatioPercent(item.ratio),
      })
    );

    // 7. 省下金額
    const saveCell = el(
      'td',
      { className: 'col-num col-save', 'data-col-label': colLabels.save, 'data-label': colLabels.save },
      buildSavePriceStack(item.save_usd)
    );

    // 9. 使用者本地地區實價（支援全 37 主力區動態切換與禁售標示）
    const hasHomeFields = item.home_available !== undefined;
    const homeCountry = String(item.home_country || getHomeCountryCode()).toUpperCase();
    const homeCurrency = String(item.home_currency || getHomeCurrencyCode()).toUpperCase();
    const homeMeta = state.currencyMap.get(homeCurrency) || getRegionInfoByCurrency(homeCurrency);
    const homeSymbol = item.home_symbol ?? homeMeta?.symbol ?? homeCurrency;
    const homeDecimals = Number.isInteger(item.home_decimals)
      ? item.home_decimals
      : Number.isInteger(homeMeta?.decimals)
        ? homeMeta.decimals
        : 2;
    const homeAvailable = hasHomeFields ? Boolean(item.home_available) : Boolean(item.tw_available);
    const homeBanned = Boolean(item.home_banned);
    const homeFinal = toFiniteNumber(hasHomeFields ? item.home_final : item.twd_final);
    const homeUsd = toFiniteNumber(hasHomeFields ? item.home_usd : item.twd_usd);
    const homeRegionName = getRegionName(homeCountry);

    let homeContent;
    if (!homeAvailable) {
      if (homeBanned || homeFinal !== null || (homeCountry === 'TW' && !item.tw_available)) {
        homeContent = el(
          'div',
          { className: 'price-stack num' },
          el('span', {
            className: 'tw-banned',
            text: t('table.homeBanned', { region: homeRegionName }),
          }),
          homeFinal !== null
            ? el('span', {
                className: 'price-sub',
                text: formatLocalAmount(homeFinal, homeSymbol, homeDecimals, homeCurrency),
              })
            : null
        );
      } else {
        homeContent = el('span', {
          className: 'price-sub',
          'data-tooltip': t('table.homeUnavailable'),
          text: '—',
        });
      }
    } else if (homeFinal !== null) {
      homeContent = el(
        'div',
        { className: 'price-stack num' },
        el('span', {
          className: 'price-main',
          text: formatLocalAmount(homeFinal, homeSymbol, homeDecimals, homeCurrency),
        }),
        homeCurrency !== 'USD' && homeUsd !== null
          ? el('span', { className: 'price-sub', text: `≈ ${formatUsd(homeUsd)}` })
          : null
      );
    } else {
      homeContent = el('span', { className: 'price-sub', text: '—' });
    }
    const homeCell = el(
      'td',
      { className: 'col-num col-twd', 'data-col-label': colLabels.home, 'data-label': colLabels.home },
      homeContent
    );

    // 9. 操作區（稍後觀看書籤 + 詳情 + SteamDB Packages 鎖區鑰匙按鈕 + IndieGala 商店外連圖示鈕）
    const actionNodes = [
      createBookmarkButtonNode(item, { compact: true }),
      el('button', {
        type: 'button',
        className: 'btn btn-secondary btn-xs',
        text: t('table.btnDetails'),
        'data-tooltip': t('table.btnDetailsTip'),
        onClick: () => openGameDetail(item.id),
      }),
      el(
        'a',
        {
          className: 'btn btn-steamdb btn-xs',
          href: resolveSteamDbUrl(item),
          target: '_blank',
          rel: 'noopener noreferrer',
          'data-tooltip': t('table.btnSteamDbTip'),
        },
        svgIcon('ig-icon-package-key', { width: 13, height: 13 }),
        el('span', { text: 'SteamDB' })
      ),
    ];

    const storeHref = safeHttpUrl(item.link);
    if (storeHref) {
      const storeTipText = t('table.btnStoreTip', { title: primaryTitle });
      actionNodes.push(
        el(
          'a',
          {
            className: 'btn btn-ghost btn-xs btn-store-icon',
            href: storeHref,
            target: '_blank',
            rel: 'noopener noreferrer',
            'aria-label': storeTipText,
            'data-tooltip': storeTipText,
          },
          svgIcon('ig-icon-external', { width: 13, height: 13 })
        )
      );
    }

    const actionCell = el(
      'td',
      { className: 'col-actions', 'data-col-label': colLabels.actions, 'data-label': colLabels.actions },
      el('div', { className: 'row-actions' }, ...actionNodes)
    );

    fragment.append(
      el(
        'tr',
        item.exact_link_match ? { className: 'is-exact-link-row' } : {},
        gameCell,
        reviewCell,
        usdCell,
        targetCell,
        baseCell,
        ratioCell,
        saveCell,
        homeCell,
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
  const safeTotalPages = Math.max(1, Number(totalPages) || 1);
  const safePage = Math.max(1, Math.min(safeTotalPages, Number(page) || 1));

  nodes.push(
    el('button', {
      type: 'button',
      className: 'pager-btn pager-btn-nav',
      text: t('table.prevPage'),
      disabled: disabledAll || page <= 1,
      onClick: () => {
        if (state.page > 1) {
          state.page -= 1;
          fetchGames({ scrollToTable: scrollOnClick });
        }
      },
    })
  );

  nodes.push(
    el('span', {
      className: 'pager-mobile-indicator num',
      text: `${formatInt(safePage)} / ${formatInt(safeTotalPages)}`,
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
            className: `pager-btn pager-btn-num${isCurrent ? ' is-current' : ''}`,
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
      className: 'pager-btn pager-btn-nav',
      text: t('table.nextPage'),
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
    summaryText = t('table.rangeEmpty');
  } else {
    const start = (page - 1) * pageSize + 1;
    const end = Math.min(total, page * pageSize);
    summaryText = t('table.rangeSummary', {
      start: formatInt(start),
      end: formatInt(end),
      total: formatInt(total),
      page: formatInt(page),
      totalPages: formatInt(Math.max(1, totalPages)),
    });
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

  const label = getSortLabel(state.sort);
  const dirText = state.order === 'asc' ? t('table.sortDirAsc') : t('table.sortDirDesc');
  dom.sortStatus.textContent = t('table.sortStatusAnnounce', { label, dir: dirText });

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
    closeAllGlassSelects({ restoreFocus: false });
    syncDialogCursorGuard();
    syncGlassSelectCursorGuard();
  });
  dialogEl.addEventListener('cancel', () => {
    glassTooltip.hide();
    closeAllGlassSelects({ restoreFocus: false });
    syncDialogCursorGuard();
    syncGlassSelectCursorGuard();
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
        dom.detailCopyFeedback.textContent = t('detail.copiedId', { id });
      } else {
        dom.detailCopyFeedback.textContent = t('detail.gameIdFallback', { id });
      }
    } catch {
      dom.detailCopyFeedback.textContent = t('detail.gameIdFallback', { id });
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

  dom.detailTitle.textContent = t('detail.loadingTitle');
  dom.detailNsfwSlot?.replaceChildren();
  dom.detailSubtitle.textContent = `ID #${gameId}`;
  dom.detailBadges.replaceChildren();
  dom.detailThumbWrap.replaceChildren();
  if (dom.detailBookmarkBtn) dom.detailBookmarkBtn.hidden = true;
  dom.detailSteamdbLink.hidden = true;
  dom.detailSteamStoreLink.hidden = true;
  dom.detailSteamBox.hidden = true;
  dom.detailLoading.textContent =
    DATA_ENGINE.mode === 'static' &&
    (!DATA_ENGINE.allPricesByGame || !DATA_ENGINE.detailsExtraByGame || !DATA_ENGINE.priceHistoryPayload)
      ? t('detail.loadingStaticFirst')
      : t('detail.loadingInitial');
  dom.detailLoading.hidden = false;
  dom.detailContent.hidden = true;
  dom.detailStoreLink.hidden = true;

  if (!dom.detailDialog.open) {
    dom.detailDialog.showModal();
  }
  syncDialogCursorGuard();

  try {
    let detail;
    if (DATA_ENGINE.mode === 'static') {
      detail = await staticGetGameDetail(gameId);
    } else {
      const response = await fetch(`/api/games/${encodeURIComponent(String(gameId))}`, {
        headers: { Accept: 'application/json' },
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error(await readApiErrorMessage(response, t('err.detailFailed')));
      }
      detail = await response.json();
    }
    if (controller.signal.aborted) return;

    state.currentDetail = detail;
    renderGameDetail(detail);
  } catch (err) {
    if (err.name === 'AbortError') return;
    dom.detailTitle.textContent = t('detail.loadFailedTitle');
    dom.detailLoading.textContent = err.message || t('detail.loadFailedMsg');
    dom.detailLoading.hidden = false;
    dom.detailContent.hidden = true;
  }
}

function renderGameDetail(detail) {
  dom.detailLoading.hidden = true;
  dom.detailContent.hidden = false;

  const showZh = hasDistinctZhTitle(detail);
  dom.detailTitle.textContent = formatDisplayTitle(detail);
  if (dom.detailNsfwSlot) {
    if (isNsfwItem(detail)) {
      dom.detailNsfwSlot.replaceChildren(buildNsfwBadgeNode());
    } else {
      dom.detailNsfwSlot.replaceChildren();
    }
  }

  const subtitleParts = [];
  if (showZh && detail.title) subtitleParts.push(detail.title);
  if (detail.publisher) subtitleParts.push(t('detail.publisherFmt', { name: detail.publisher }));
  if (detail.developer && detail.developer !== detail.publisher) {
    subtitleParts.push(t('detail.developerFmt', { name: detail.developer }));
  }
  subtitleParts.push(`ID: ${detail.id}`);
  if (detail.sku) subtitleParts.push(`SKU: ${detail.sku}`);
  dom.detailSubtitle.textContent = subtitleParts.join(' ｜ ');

  populateThumbnail(dom.detailThumbWrap, detail.image_url);

  // 頂部快速外部連結與稍後觀看書籤
  syncDetailBookmarkBtn(detail);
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
  const detailHistBadge = buildHistStatusBadgeNode(detail);
  if (detailHistBadge) {
    badgeNodes.push(detailHistBadge);
  }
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
        text: pct > 0 ? t('table.badgeSalePct', { pct: Math.round(pct) }) : t('table.badgeSale'),
      })
    );
  }
  if (detail.data_source === 'catalog') {
    badgeNodes.push(
      el('span', {
        className: 'badge badge-catalog',
        'data-tooltip': t('table.badgeCatalogTip'),
        text: t('table.badgeCatalog'),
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

  // Steam 評價、簡介與全部類型標籤（簡介僅在中文語系顯示繁中摘要，避免英日文殘留中文）
  const hasReview =
    toFiniteNumber(detail.steam_positive_pct) !== null &&
    (toFiniteNumber(detail.steam_review_count) || 0) > 0;
  const detailTags = Array.isArray(detail.tags) ? detail.tags : [];
  const descText = shouldPreferZhTitle() ? String(detail.short_desc_zh || '').trim() : '';

  if (hasReview || detailTags.length > 0 || descText) {
    dom.detailSteamBox.hidden = false;
    dom.detailSteamReview.replaceChildren(
      hasReview
        ? buildSteamReviewBadgeNode(detail, { compact: false })
        : el('span', { className: 'price-sub', text: t('detail.noReviewStats') })
    );

    dom.detailSteamTags.replaceChildren(
      ...detailTags.map((tg) => {
        const tid = Number(tg.id);
        const tagLabel = getLocalizedTagName(tid, tg.name);
        return el('button', {
          type: 'button',
          className: `tag-mini-btn${state.filters.tags.has(tid) ? ' is-selected' : ''}`,
          'data-tooltip': t('table.tagClickTip', { tag: tagLabel }),
          text: tagLabel,
          onClick: () => {
            if (dom.detailDialog.open) dom.detailDialog.close();
            if (!state.filters.tags.has(tid)) {
              toggleCategoryTag(tid, { shouldFetch: true });
            }
          },
        });
      })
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

  // 本地地區可售與報價解析
  const prices = Array.isArray(detail.prices) ? detail.prices : [];
  const banned = Array.isArray(detail.not_available_regions) ? detail.not_available_regions : [];
  const bannedUpper = new Set(banned.map((c) => String(c || '').trim().toUpperCase()));

  const homeCountry = getHomeCountryCode();
  const homeCurrency = getHomeCurrencyCode();
  const homeRegionName = getRegionName(homeCountry);
  const homeCurMeta = state.currencyMap.get(homeCurrency) || getRegionInfoByCurrency(homeCurrency);
  const homePriceEntry =
    prices.find((p) => String(p.currency || '').toUpperCase() === homeCurrency) || null;
  const homeSymbol = homePriceEntry?.symbol ?? homeCurMeta?.symbol ?? homeCurrency;
  const homeDecimals = Number.isInteger(homePriceEntry?.decimals)
    ? homePriceEntry.decimals
    : Number.isInteger(homeCurMeta?.decimals)
      ? homeCurMeta.decimals
      : 2;

  const isTwHome = homeCountry === 'TW' && homeCurrency === 'TWD';
  const homeBanned = bannedUpper.has(homeCountry);
  const homeAvailable = isTwHome
    ? Boolean(detail.tw_available)
    : !homeBanned && Boolean(homePriceEntry?.stock_available);
  const homeFinal = isTwHome
    ? (toFiniteNumber(detail.twd_final) ?? toFiniteNumber(homePriceEntry?.final_price))
    : toFiniteNumber(homePriceEntry?.final_price);
  const homeUsd = isTwHome
    ? (toFiniteNumber(detail.twd_usd) ?? toFiniteNumber(homePriceEntry?.final_usd))
    : toFiniteNumber(homePriceEntry?.final_usd);

  // 提示警示區
  const alertNodes = [];
  const currencyCount = toFiniteNumber(detail.currency_count) ?? (prices.length || 0);
  if (detail.data_source === 'catalog') {
    alertNodes.push(
      el(
        'div',
        { className: 'alert-box alert-box-info' },
        svgIcon('ig-icon-info', { width: 15, height: 15 }),
        el('span', { text: t('detail.alertCatalog') })
      )
    );
  } else if (currencyCount <= 3) {
    alertNodes.push(
      el(
        'div',
        { className: 'alert-box alert-box-info' },
        svgIcon('ig-icon-info', { width: 15, height: 15 }),
        el('span', { text: t('detail.alertThreeCur', { count: currencyCount }) })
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
  if (!homeAvailable && (homeBanned || isTwHome || homePriceEntry !== null)) {
    alertNodes.push(
      el(
        'div',
        { className: 'alert-box alert-box-danger' },
        svgIcon('ig-icon-alert', { width: 15, height: 15 }),
        el('span', {
          text: t('detail.alertHomeUnavailable', { region: homeRegionName, country: homeCountry }),
        })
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
    dom.detailUsdSub.textContent = t('detail.kpiUsdOrigPct', {
      price: formatUsd(usdBase),
      pct: Math.round(pct),
    });
  } else {
    dom.detailUsdSub.textContent = t('detail.kpiUsdNormal');
  }

  if (dom.detailHomeKpiLabel) {
    dom.detailHomeKpiLabel.textContent = t('detail.kpiHomeTitle', { region: homeRegionName });
  }
  if (homeAvailable) {
    dom.detailTwPrice.textContent =
      homeFinal !== null
        ? formatLocalAmount(homeFinal, homeSymbol, homeDecimals, homeCurrency)
        : t('detail.kpiHomeAvail');
    dom.detailTwSub.textContent =
      homeCurrency !== 'USD' && homeUsd !== null
        ? t('detail.kpiHomeAvailSubApprox', { region: homeRegionName, usd: formatUsd(homeUsd) })
        : t('detail.kpiHomeAvailSub', { region: homeRegionName });
  } else if (homeBanned || homeFinal !== null || isTwHome) {
    dom.detailTwPrice.textContent = t('detail.kpiHomeBanned', { region: homeRegionName });
    dom.detailTwSub.textContent =
      homeFinal !== null
        ? t('detail.kpiHomeBannedSubPrice', {
            price: formatLocalAmount(homeFinal, homeSymbol, homeDecimals, homeCurrency),
          })
        : t('detail.kpiHomeBannedSubNo', { region: homeRegionName });
  } else {
    dom.detailTwPrice.textContent = '—';
    dom.detailTwSub.textContent = t('detail.kpiHomeUnpriced');
  }

  if (detail.on_sale) {
    const countdown = formatCountdown(detail.discount_end);
    dom.detailSaleStatus.textContent = countdown
      ? t('detail.kpiSaleActiveCountdown', { countdown })
      : t('detail.kpiSaleActive');
    dom.detailSaleEnd.textContent = detail.discount_end
      ? t('detail.kpiSaleEnd', { time: formatTimestamp(detail.discount_end) })
      : t('detail.kpiSaleNoEnd');
  } else {
    dom.detailSaleStatus.textContent = t('detail.kpiSaleInactive');
    dom.detailSaleEnd.textContent = '—';
  }

  const inStockPrices = prices.filter(
    (p) => Boolean(p.stock_available) && toFiniteNumber(p.final_usd) !== null
  );
  const majorInStock = inStockPrices
    .filter((p) => Boolean(p.default_selected) && !p.is_anomaly_fx)
    .sort((a, b) => Number(a.final_usd) - Number(b.final_usd));

  dom.detailCurrencyCoverage.textContent = t('detail.kpiCoverageVal', {
    total: prices.length,
    inStock: inStockPrices.length,
  });
  if (majorInStock.length > 0) {
    const best = majorInStock[0];
    dom.detailBestSummary.textContent = t('detail.kpiBestSummary', {
      currency: best.currency,
      usd: formatUsd(best.final_usd),
      ratio: formatRatioPercent(best.ratio_to_usd),
    });
  } else {
    dom.detailBestSummary.textContent = t('detail.kpiBestNone');
  }

  // 禁售與有庫存國代碼折疊區
  const stockRegions = Array.isArray(detail.region_stock_available)
    ? detail.region_stock_available
    : [];
  const stockRegionCount =
    stockRegions.length > 0 ? stockRegions.length : toFiniteNumber(detail.region_stock_count) || 0;

  dom.bannedRegionsDetails.open = false;
  dom.stockRegionsDetails.open = false;
  dom.bannedRegionsCount.textContent = String(banned.length);
  dom.stockRegionsCount.textContent = String(stockRegionCount);

  dom.bannedRegionsList.replaceChildren(
    ...(banned.length > 0
      ? banned.map((code) => el('span', { className: 'region-code-chip', text: String(code) }))
      : [el('span', { className: 'region-code-empty', text: t('detail.bannedRegionsEmpty') })])
  );

  dom.stockRegionsList.replaceChildren(
    ...(stockRegions.length > 0
      ? stockRegions.map((code) => el('span', { className: 'region-code-chip', text: String(code) }))
      : stockRegionCount > 0
        ? [
            el('span', {
              className: 'region-code-empty',
              text: t('detail.stockRegionsStaticNote', { count: formatInt(stockRegionCount) }),
            }),
          ]
        : [el('span', { className: 'region-code-empty', text: t('detail.stockRegionsEmpty') })])
  );

  renderDetailPriceHistory(detail);
  renderDetailMatrix();
}

/* ==========================================================================
   歷史價格時間軸展開與純 SVG 響應式互動雙線階梯走勢圖（零外部依賴）
   ========================================================================== */

function parseIsoUtcDayMs(dateStr) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dateStr || '').trim());
  if (!m) return null;
  return Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

function formatUtcDayMs(ms) {
  const d = new Date(ms);
  const y = d.getUTCFullYear();
  const mo = String(d.getUTCMonth() + 1).padStart(2, '0');
  const da = String(d.getUTCDate()).padStart(2, '0');
  return `${y}-${mo}-${da}`;
}

function formatShortAxisDate(dateStr) {
  const clean = String(dateStr || '').trim();
  const m = /^\d{4}-(\d{2})-(\d{2})$/.exec(clean);
  return m ? `${m[1]}/${m[2]}` : clean;
}

function expandHistoryTimeline(priceHistory) {
  const ph = priceHistory && typeof priceHistory === 'object' ? priceHistory : {};
  const rawPts = Array.isArray(ph.points) ? ph.points : [];
  const byDate = new Map();

  for (let i = 0; i < rawPts.length; i += 1) {
    const pt = rawPts[i];
    if (!pt || typeof pt !== 'object') continue;
    const date = String(pt.date || '').trim();
    const bestUsd = toFiniteNumber(pt.best_usd);
    if (!date || bestUsd === null || bestUsd < 0) continue;
    const bestCur = String(pt.best_cur || 'USD').trim().toUpperCase() || 'USD';
    const usdFinal = toFiniteNumber(pt.usd_final);
    byDate.set(date, {
      date,
      best_usd: bestUsd,
      best_cur: bestCur,
      usd_final: usdFinal !== null && usdFinal >= 0 ? usdFinal : null,
      isEvent: true,
    });
  }

  const events = Array.from(byDate.values()).sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
  const latestDay = String(ph.latest_day || '').trim() || (events.length > 0 ? events[events.length - 1].date : '');
  const trackedDays = Math.max(
    toFiniteNumber(ph.tracked_days) || 0,
    Array.isArray(ph.days) ? ph.days.length : 0,
    events.length
  );

  if (events.length === 0) {
    return {
      events: [],
      samples: [],
      extended: false,
      isSingleDay: true,
      trackedDays,
      latestDay,
    };
  }

  const firstDate = events[0].date;
  const lastEventDate = events[events.length - 1].date;
  const targetEndDate = latestDay && latestDay > lastEventDate ? latestDay : lastEventDate;

  let axisDays = null;
  if (Array.isArray(ph.days) && ph.days.length > 0) {
    const filteredDays = ph.days
      .map((d) => String(d || '').trim())
      .filter((d) => d && d >= firstDate && d <= targetEndDate);
    if (filteredDays.length > 0) {
      const mergedSet = new Set(filteredDays);
      for (const ev of events) mergedSet.add(ev.date);
      if (targetEndDate) mergedSet.add(targetEndDate);
      axisDays = Array.from(mergedSet).sort();
    }
  }

  if (!axisDays) {
    const startMs = parseIsoUtcDayMs(firstDate);
    const endMs = parseIsoUtcDayMs(targetEndDate);
    const daySpan = startMs !== null && endMs !== null ? Math.round((endMs - startMs) / 86400000) : 0;
    if (startMs !== null && endMs !== null && daySpan >= 0 && daySpan <= 400) {
      axisDays = [];
      for (let d = 0; d <= daySpan; d += 1) {
        axisDays.push(formatUtcDayMs(startMs + d * 86400000));
      }
    } else {
      axisDays = events.map((e) => e.date);
      if (targetEndDate && axisDays[axisDays.length - 1] !== targetEndDate) {
        axisDays.push(targetEndDate);
      }
    }
  }

  const samples = [];
  let active = events[0];
  let evCursor = 0;

  for (let i = 0; i < axisDays.length; i += 1) {
    const dayStr = axisDays[i];
    let isEvent = false;
    while (evCursor < events.length && events[evCursor].date <= dayStr) {
      active = events[evCursor];
      if (events[evCursor].date === dayStr) isEvent = true;
      evCursor += 1;
    }
    samples.push({
      date: dayStr,
      best_usd: active.best_usd,
      best_cur: active.best_cur,
      usd_final: active.usd_final,
      isEvent,
    });
  }

  const extended = targetEndDate > lastEventDate;
  return {
    events,
    samples,
    extended,
    isSingleDay: samples.length <= 1,
    trackedDays,
    latestDay: targetEndDate,
  };
}

function buildPriceHistoryChartSpec(priceHistory, { width = 680, height = 220 } = {}) {
  const ph = priceHistory && typeof priceHistory === 'object' ? priceHistory : {};
  const timeline = expandHistoryTimeline(ph);
  const pad = { top: 18, right: 20, bottom: 30, left: 56 };
  const plotW = Math.max(40, width - pad.left - pad.right);
  const plotH = Math.max(40, height - pad.top - pad.bottom);

  const loUsdRaw = toFiniteNumber(ph.lo_usd);
  const usLoRaw = toFiniteNumber(ph.us_lo);

  if (timeline.samples.length === 0) {
    return {
      isEmpty: true,
      isSingleDay: true,
      extended: false,
      trackedDays: timeline.trackedDays,
      latestDay: timeline.latestDay,
      loUsd: loUsdRaw,
      loCur: String(ph.lo_cur || '').toUpperCase(),
      loDate: String(ph.lo_date || ''),
      usLo: usLoRaw,
      width,
      height,
      pad,
      yMin: 0,
      yMax: 10,
      yTicks: [],
      xTicks: [],
      lowLineY: null,
      samples: [],
      bestPath: '',
      areaPath: '',
      usPath: '',
      markers: [],
      eventCount: 0,
    };
  }

  const allVals = [];
  let derivedLow = null;
  let derivedUsLow = null;
  for (const s of timeline.samples) {
    allVals.push(s.best_usd);
    if (derivedLow === null || s.best_usd < derivedLow) derivedLow = s.best_usd;
    if (s.usd_final !== null) {
      allVals.push(s.usd_final);
      if (derivedUsLow === null || s.usd_final < derivedUsLow) derivedUsLow = s.usd_final;
    }
  }
  const loUsd = loUsdRaw !== null ? loUsdRaw : derivedLow;
  const usLo = usLoRaw !== null ? usLoRaw : derivedUsLow;
  if (loUsd !== null) allVals.push(loUsd);

  let rawMin = Math.min(...allVals);
  let rawMax = Math.max(...allVals);
  if (rawMax - rawMin < 0.01) {
    const spread = Math.max(0.5, rawMax * 0.25);
    rawMin = Math.max(0, rawMin - spread);
    rawMax += spread;
  } else {
    const margin = (rawMax - rawMin) * 0.14;
    rawMin = Math.max(0, rawMin - margin);
    rawMax += margin;
  }
  const ySpan = Math.max(0.01, rawMax - rawMin);

  const mapY = (val) => roundDigits(pad.top + ((rawMax - val) / ySpan) * plotH, 2);
  const count = timeline.samples.length;
  const mapX = (idx) => {
    if (count <= 1) return roundDigits(pad.left + plotW / 2, 2);
    return roundDigits(pad.left + (idx / (count - 1)) * plotW, 2);
  };

  const samples = timeline.samples.map((s, idx) => ({
    ...s,
    idx,
    x: mapX(idx),
    yBest: mapY(s.best_usd),
    yUs: s.usd_final !== null ? mapY(s.usd_final) : null,
  }));

  // 水平網格刻度（4 條）
  const tickCount = 4;
  const yTicks = [];
  for (let i = 0; i < tickCount; i += 1) {
    const frac = i / (tickCount - 1);
    const val = rawMax - frac * ySpan;
    yTicks.push({
      value: roundDigits(val, 2),
      y: roundDigits(pad.top + frac * plotH, 2),
      label: formatUsd(val),
    });
  }

  // X 軸日期標籤（最多 5 個不擁擠）
  const xTicks = [];
  if (count === 1) {
    xTicks.push({ date: samples[0].date, label: samples[0].date, x: samples[0].x });
  } else {
    const maxLabels = Math.min(5, count);
    const pickedIdx = new Set([0, count - 1]);
    for (let k = 1; k < maxLabels - 1; k += 1) {
      pickedIdx.add(Math.round((k / (maxLabels - 1)) * (count - 1)));
    }
    for (const idx of Array.from(pickedIdx).sort((a, b) => a - b)) {
      xTicks.push({
        date: samples[idx].date,
        label: formatShortAxisDate(samples[idx].date),
        x: samples[idx].x,
      });
    }
  }

  // 階梯主折線 + 柔光面積填充 + 美區虛線階梯
  let bestPath = '';
  let areaPath = '';
  let usPath = '';
  const plotBottom = roundDigits(pad.top + plotH, 2);

  if (samples.length >= 2) {
    const bestCmds = [`M ${samples[0].x} ${samples[0].yBest}`];
    for (let i = 1; i < samples.length; i += 1) {
      const prev = samples[i - 1];
      const cur = samples[i];
      bestCmds.push(`H ${cur.x}`);
      if (Math.abs(cur.yBest - prev.yBest) > 0.01) {
        bestCmds.push(`V ${cur.yBest}`);
      }
    }
    bestPath = bestCmds.join(' ');
    areaPath = `${bestPath} L ${samples[samples.length - 1].x} ${plotBottom} L ${samples[0].x} ${plotBottom} Z`;

    const usCmds = [];
    let prevUs = null;
    for (let i = 0; i < samples.length; i += 1) {
      const cur = samples[i];
      if (cur.yUs === null) {
        prevUs = null;
        continue;
      }
      if (prevUs === null) {
        usCmds.push(`M ${cur.x} ${cur.yUs}`);
      } else {
        usCmds.push(`H ${cur.x}`);
        if (Math.abs(cur.yUs - prevUs.yUs) > 0.01) {
          usCmds.push(`V ${cur.yUs}`);
        }
      }
      prevUs = cur;
    }
    usPath = usCmds.join(' ');
  }

  const markers = samples.filter(
    (s, idx) =>
      s.isEvent ||
      idx === 0 ||
      idx === samples.length - 1 ||
      (loUsd !== null && Math.abs(s.best_usd - loUsd) <= 0.005)
  );

  return {
    isEmpty: false,
    isSingleDay: timeline.isSingleDay,
    extended: timeline.extended,
    trackedDays: timeline.trackedDays,
    latestDay: timeline.latestDay,
    loUsd,
    loCur: String(ph.lo_cur || '').toUpperCase(),
    loDate: String(ph.lo_date || ''),
    usLo,
    width,
    height,
    pad,
    yMin: rawMin,
    yMax: rawMax,
    yTicks,
    xTicks,
    lowLineY: loUsd !== null ? mapY(loUsd) : null,
    samples,
    bestPath,
    areaPath,
    usPath,
    markers,
    eventCount: timeline.events.length,
  };
}

function renderDetailPriceHistory(detail) {
  if (!dom.detailHistorySection || !dom.detailHistoryChart) return;
  const ph = detail?.price_history || {
    tracked_days: toFiniteNumber(state.meta?.history_tracked_days) || 0,
    latest_day: String(state.meta?.history_latest || ''),
    lo_usd: detail?.hist_low_usd ?? null,
    lo_cur: detail?.hist_low_cur || '',
    lo_date: detail?.hist_low_date || '',
    us_lo: detail?.usd_final ?? null,
    prev_usd: detail?.prev_best_usd ?? null,
    points: [],
  };

  const spec = buildPriceHistoryChartSpec(ph);
  const useLocal = isLocalDisplayActive();

  // 狀態徽章
  const statusBadge = buildHistStatusBadgeNode(detail);
  if (dom.detailHistoryStatusSlot) {
    if (statusBadge) {
      dom.detailHistoryStatusSlot.replaceChildren(statusBadge);
    } else {
      dom.detailHistoryStatusSlot.replaceChildren();
    }
  }

  // 1. 歷史摘要三格
  if (spec.loUsd !== null) {
    const lowNodes = [el('span', { text: formatUsd(spec.loUsd) })];
    if (spec.loCur) {
      lowNodes.push(el('span', { className: 'badge badge-currency', text: spec.loCur }));
    }
    dom.detailHistLowVal.replaceChildren(...lowNodes);
    const lowSubParts = [];
    if (useLocal) {
      const localLow = formatHomeConverted(spec.loUsd);
      if (localLow) lowSubParts.push(t('detail.histLowApprox', { local: localLow }));
    }
    if (spec.loDate) lowSubParts.push(t('detail.histLowDate', { date: spec.loDate }));
    dom.detailHistLowSub.textContent = lowSubParts.join(' · ') || t('detail.histLowSubFallback');
  } else {
    dom.detailHistLowVal.textContent = '—';
    dom.detailHistLowSub.textContent = t('detail.histLowNone');
  }

  if (spec.usLo !== null) {
    dom.detailHistUsLowVal.textContent = formatUsd(spec.usLo);
    const localUsLo = useLocal ? formatHomeConverted(spec.usLo) : null;
    dom.detailHistUsLowSub.textContent = localUsLo
      ? t('detail.histUsLowSubApprox', { local: localUsLo })
      : t('detail.histUsLowSub');
  } else {
    dom.detailHistUsLowVal.textContent = '—';
    dom.detailHistUsLowSub.textContent = t('detail.histUsLowNone');
  }

  dom.detailHistDaysVal.textContent =
    spec.trackedDays > 0 ? t('detail.histDaysVal', { days: formatInt(spec.trackedDays) }) : '—';
  if (spec.samples.length > 1) {
    dom.detailHistDaysSub.textContent = `${spec.samples[0].date} ~ ${spec.samples[spec.samples.length - 1].date}`;
  } else if (spec.latestDay) {
    dom.detailHistDaysSub.textContent = t('detail.histDaysBase', { date: spec.latestDay });
  } else {
    dom.detailHistDaysSub.textContent = t('detail.histDaysWaiting');
  }

  // 清空浮動讀數
  if (dom.detailHistoryReadout) {
    dom.detailHistoryReadout.hidden = true;
    dom.detailHistoryReadout.replaceChildren();
  }

  if (spec.isEmpty) {
    dom.detailHistoryChart.replaceChildren(
      el('div', {
        className: 'dialog-loading',
        text: t('detail.histChartEmpty'),
      })
    );
    if (dom.detailHistoryNote) {
      dom.detailHistoryNote.hidden = true;
    }
    return;
  }

  // 2. 建立純 SVG 雙線階梯走勢圖（零 innerHTML、零 filter）
  const { width, height, pad } = spec;
  const plotRight = width - pad.right;
  const plotBottom = height - pad.bottom;

  const grad = svgEl(
    'linearGradient',
    { id: 'ig-hist-area-grad', x1: '0', y1: '0', x2: '0', y2: '1' },
    svgEl('stop', { offset: '0%', 'stop-color': 'var(--chart-best-fill-top)' }),
    svgEl('stop', { offset: '100%', 'stop-color': 'var(--chart-best-fill-bot)' })
  );
  const svg = svgEl('svg', {
    class: 'history-chart-svg',
    viewBox: `0 0 ${width} ${height}`,
    role: 'img',
    'aria-label': t('detail.histChartAria', { title: formatDisplayTitle(detail) }),
  });
  svg.append(svgEl('defs', {}, grad));

  // Y 軸格線與文字
  const gridGroup = svgEl('g', { class: 'history-chart-grid' });
  for (const tick of spec.yTicks) {
    gridGroup.append(
      svgEl('line', {
        class: 'history-chart-grid-line',
        x1: pad.left,
        y1: tick.y,
        x2: plotRight,
        y2: tick.y,
      }),
      svgEl(
        'text',
        {
          class: 'history-chart-axis-text',
          x: pad.left - 8,
          y: tick.y + 3.5,
          'text-anchor': 'end',
        },
        document.createTextNode(tick.label)
      )
    );
  }
  svg.append(gridGroup);

  // X 軸日期文字
  const xAxisGroup = svgEl('g', { class: 'history-chart-xaxis' });
  for (let i = 0; i < spec.xTicks.length; i += 1) {
    const xt = spec.xTicks[i];
    const anchor =
      spec.xTicks.length === 1
        ? 'middle'
        : i === 0
          ? 'start'
          : i === spec.xTicks.length - 1
            ? 'end'
            : 'middle';
    xAxisGroup.append(
      svgEl(
        'text',
        {
          class: 'history-chart-axis-text',
          x: xt.x,
          y: height - 9,
          'text-anchor': anchor,
        },
        document.createTextNode(xt.label)
      )
    );
  }
  svg.append(xAxisGroup);

  // 琥珀水平虛線（歷史最低參考線 + 膠囊金額標籤）
  if (spec.lowLineY !== null && spec.loUsd !== null) {
    const lowLabelText = t('detail.histChartLowPill', { usd: formatUsd(spec.loUsd) });
    const pillW = Math.max(82, lowLabelText.length * 7.6 + 18);
    const pillX = Math.max(pad.left + 4, plotRight - pillW - 4);
    const pillY = Math.max(pad.top + 2, spec.lowLineY - 20);

    svg.append(
      svgEl('line', {
        class: 'history-chart-low-line',
        x1: pad.left,
        y1: spec.lowLineY,
        x2: plotRight,
        y2: spec.lowLineY,
      }),
      svgEl('rect', {
        class: 'history-chart-low-pill-bg',
        x: pillX,
        y: pillY,
        width: pillW,
        height: 17,
        rx: 8.5,
      }),
      svgEl(
        'text',
        {
          class: 'history-chart-low-pill-text',
          x: roundDigits(pillX + pillW / 2, 1),
          y: roundDigits(pillY + 12, 1),
          'text-anchor': 'middle',
        },
        document.createTextNode(lowLabelText)
      )
    );
  }

  // 資料圖層：單日基準 vs 多日雙線階梯走勢
  if (spec.isSingleDay) {
    const pt = spec.samples[0];
    if (pt.yUs !== null && Math.abs(pt.yUs - pt.yBest) > 2) {
      svg.append(
        svgEl('line', {
          x1: pt.x,
          y1: pt.yUs,
          x2: pt.x,
          y2: pt.yBest,
          stroke: 'var(--chart-us-stroke)',
          'stroke-width': '1.6',
          'stroke-dasharray': '3 3',
          opacity: '0.7',
        })
      );
    }
    if (pt.yUs !== null) {
      svg.append(
        svgEl('circle', {
          class: 'history-chart-dot-us',
          cx: pt.x,
          cy: pt.yUs,
          r: 5.5,
        }),
        svgEl(
          'text',
          {
            class: 'history-chart-axis-text',
            x: pt.x + 11,
            y: pt.yUs + 4,
            'text-anchor': 'start',
          },
          document.createTextNode(t('detail.histChartSingleUs', { usd: formatUsd(pt.usd_final) }))
        )
      );
    }
    svg.append(
      svgEl('circle', {
        cx: pt.x,
        cy: pt.yBest,
        r: 11,
        fill: 'var(--chart-best-fill-top)',
      }),
      svgEl('circle', {
        class: 'history-chart-dot-best',
        cx: pt.x,
        cy: pt.yBest,
        r: 6,
      }),
      svgEl(
        'text',
        {
          class: 'history-chart-axis-text',
          x: pt.x + 12,
          y: pt.yBest + 4,
          'text-anchor': 'start',
        },
        document.createTextNode(
          t('detail.histChartSingleBest', { usd: formatUsd(pt.best_usd), currency: pt.best_cur })
        )
      )
    );
  } else {
    if (spec.areaPath) {
      svg.append(svgEl('path', { d: spec.areaPath, fill: 'url(#ig-hist-area-grad)' }));
    }
    if (spec.usPath) {
      svg.append(svgEl('path', { class: 'history-chart-us-line', d: spec.usPath }));
    }
    if (spec.bestPath) {
      svg.append(svgEl('path', { class: 'history-chart-best-line', d: spec.bestPath }));
    }

    const dotsGroup = svgEl('g', { class: 'history-chart-dots' });
    for (const mk of spec.markers) {
      const isAtLow = spec.loUsd !== null && Math.abs(mk.best_usd - spec.loUsd) <= 0.005;
      dotsGroup.append(
        svgEl('circle', {
          class: isAtLow ? 'history-chart-dot-low' : 'history-chart-dot-best',
          cx: mk.x,
          cy: mk.yBest,
          r: isAtLow ? 4.4 : 3.4,
        })
      );
    }
    svg.append(dotsGroup);
  }

  // 互動十字準線與追蹤亮點
  const crosshairLine = svgEl('line', {
    class: 'history-chart-crosshair',
    x1: pad.left,
    y1: pad.top,
    x2: pad.left,
    y2: plotBottom,
    opacity: '0',
  });
  const focusBestDot = svgEl('circle', {
    class: 'history-chart-dot-best',
    cx: 0,
    cy: 0,
    r: 5.5,
    opacity: '0',
  });
  const focusUsDot = svgEl('circle', {
    class: 'history-chart-dot-us',
    cx: 0,
    cy: 0,
    r: 4.5,
    opacity: '0',
  });
  svg.append(crosshairLine, focusUsDot, focusBestDot);

  // 透明互動感應層（支援滑鼠懸停與觸控拖動）
  const hitRect = svgEl('rect', {
    class: 'history-chart-hit-area',
    x: pad.left,
    y: pad.top,
    width: Math.max(10, plotRight - pad.left),
    height: Math.max(10, plotBottom - pad.top),
  });

  const updateReadoutForSample = (sample) => {
    if (!sample) return;
    crosshairLine.setAttribute('x1', String(sample.x));
    crosshairLine.setAttribute('x2', String(sample.x));
    crosshairLine.setAttribute('opacity', '1');

    focusBestDot.setAttribute('cx', String(sample.x));
    focusBestDot.setAttribute('cy', String(sample.yBest));
    focusBestDot.setAttribute('opacity', '1');

    if (sample.yUs !== null) {
      focusUsDot.setAttribute('cx', String(sample.x));
      focusUsDot.setAttribute('cy', String(sample.yUs));
      focusUsDot.setAttribute('opacity', '1');
    } else {
      focusUsDot.setAttribute('opacity', '0');
    }

    if (!dom.detailHistoryReadout) return;
    const deltaUsd = spec.loUsd !== null ? sample.best_usd - spec.loUsd : null;
    let deltaText = '—';
    if (deltaUsd !== null) {
      if (Math.abs(deltaUsd) <= 0.005) {
        deltaText = t('detail.histReadoutAtLow');
      } else if (deltaUsd > 0) {
        const pctDiff = spec.loUsd > 0 ? (deltaUsd / spec.loUsd) * 100 : 0;
        deltaText = `+${formatUsd(deltaUsd)} (+${pctDiff.toFixed(1)}%)`;
      } else {
        deltaText = formatUsd(deltaUsd);
      }
    }

    const localBestStr = useLocal ? formatHomeConverted(sample.best_usd) : null;
    const bestDisplay = localBestStr
      ? `${formatUsd(sample.best_usd)} (${sample.best_cur} · ${localBestStr})`
      : `${formatUsd(sample.best_usd)} (${sample.best_cur})`;

    dom.detailHistoryReadout.replaceChildren(
      el('div', { className: 'history-readout-date', text: sample.date }),
      el(
        'div',
        { className: 'history-readout-row' },
        el('span', { className: 'history-readout-key', text: t('detail.histReadoutBest') }),
        el('span', { className: 'history-readout-val-best', text: bestDisplay })
      ),
      el(
        'div',
        { className: 'history-readout-row' },
        el('span', { className: 'history-readout-key', text: t('detail.histReadoutUs') }),
        el('span', {
          className: 'history-readout-val-us',
          text: sample.usd_final !== null ? formatUsd(sample.usd_final) : '—',
        })
      ),
      el(
        'div',
        { className: 'history-readout-row' },
        el('span', { className: 'history-readout-key', text: t('detail.histReadoutDelta') }),
        el('span', { className: 'history-readout-val-delta', text: deltaText })
      )
    );

    const onRightHalf = sample.x > pad.left + (plotRight - pad.left) * 0.52;
    dom.detailHistoryReadout.style.left = onRightHalf ? '12px' : 'auto';
    dom.detailHistoryReadout.style.right = onRightHalf ? 'auto' : '12px';
    dom.detailHistoryReadout.hidden = false;
  };

  const hideReadout = () => {
    crosshairLine.setAttribute('opacity', '0');
    focusBestDot.setAttribute('opacity', '0');
    focusUsDot.setAttribute('opacity', '0');
    if (dom.detailHistoryReadout) {
      dom.detailHistoryReadout.hidden = true;
    }
  };

  const updateAtClientX = (clientX) => {
    if (!Number.isFinite(clientX)) return;
    const rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    const svgX = ((clientX - rect.left) / rect.width) * width;
    let bestSample = spec.samples[0];
    let bestDist = Infinity;
    for (let i = 0; i < spec.samples.length; i += 1) {
      const dist = Math.abs(spec.samples[i].x - svgX);
      if (dist < bestDist) {
        bestDist = dist;
        bestSample = spec.samples[i];
      }
    }
    updateReadoutForSample(bestSample);
  };

  const handlePointer = (event) => {
    updateAtClientX(event.clientX);
  };

  let touchStartX = null;
  let touchStartY = null;

  const handleTouchStart = (event) => {
    const touch = event.touches?.[0] || event.changedTouches?.[0];
    if (!touch) return;
    touchStartX = touch.clientX;
    touchStartY = touch.clientY;
    updateAtClientX(touch.clientX);
  };

  const handleTouchMove = (event) => {
    const touch = event.touches?.[0] || event.changedTouches?.[0];
    if (!touch) return;
    if (touchStartX !== null && touchStartY !== null) {
      const dx = Math.abs(touch.clientX - touchStartX);
      const dy = Math.abs(touch.clientY - touchStartY);
      // 水平拖動檢視走勢圖時鎖定橫向手勢，垂直捲動仍交給 Bottom Sheet 自然捲動
      if (dx > dy && dx > 4 && event.cancelable) {
        event.preventDefault();
      }
    }
    updateAtClientX(touch.clientX);
  };

  hitRect.addEventListener('pointermove', handlePointer);
  hitRect.addEventListener('pointerdown', handlePointer);
  hitRect.addEventListener('pointerleave', (event) => {
    if (event.pointerType !== 'touch') {
      hideReadout();
    }
  });
  hitRect.addEventListener('touchstart', handleTouchStart, { passive: true });
  hitRect.addEventListener('touchmove', handleTouchMove, { passive: false });
  svg.append(hitRect);

  dom.detailHistoryChart.replaceChildren(svg);

  // 單日基準或穩定價友善文案
  if (dom.detailHistoryNote) {
    if (spec.isSingleDay) {
      dom.detailHistoryNote.replaceChildren(
        svgIcon('ig-icon-info', { width: 14, height: 14 }),
        el('span', { text: t('detail.histNoteSingle') })
      );
      dom.detailHistoryNote.hidden = false;
    } else if (spec.eventCount <= 1 && spec.extended) {
      dom.detailHistoryNote.replaceChildren(
        svgIcon('ig-icon-info', { width: 14, height: 14 }),
        el('span', {
          text: t('detail.histNoteStable', { days: formatInt(spec.trackedDays) }),
        })
      );
      dom.detailHistoryNote.hidden = false;
    } else {
      dom.detailHistoryNote.hidden = true;
      dom.detailHistoryNote.replaceChildren();
    }
  }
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
      const codeStr = String(p.currency || '').toUpperCase();
      const locName = getLocalizedCurrencyName(codeStr, p.name_zh || '');
      const codeMatch = codeStr.toLowerCase().includes(needle);
      const nameMatch =
        String(p.name_zh || '').toLowerCase().includes(needle) ||
        locName.toLowerCase().includes(needle);
      const ccMatch = Array.isArray(p.country_codes)
        ? p.country_codes.some(
            (cc) =>
              String(cc).toLowerCase().includes(needle) ||
              getRegionName(cc).toLowerCase().includes(needle)
          )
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

  dom.matrixCount.textContent = t('detail.matrixCountFmt', {
    shown: filtered.length,
    total: rawPrices.length,
  });

  if (filtered.length === 0) {
    dom.matrixTbody.replaceChildren(
      el(
        'tr',
        { className: 'state-row' },
        el('td', {
          colspan: '6',
          text: t('detail.matrixEmpty'),
        })
      )
    );
    return;
  }

  const fragment = document.createDocumentFragment();
  const homeCurrency = getHomeCurrencyCode();
  const useLocal = isLocalDisplayActive();

  const matrixBaseLabel = useLocal
    ? t('detail.matrixColBaseLocal', { currency: homeCurrency })
    : t('detail.matrixColBaseUsd');
  const matrixLabels = {
    currency: t('detail.matrixColCurrency'),
    local: t('detail.matrixColLocal'),
    base: matrixBaseLabel,
    ratio: t('detail.matrixColRatio'),
    save: t('detail.matrixColSave'),
    stock: t('detail.matrixColStock'),
  };

  for (const p of filtered) {
    const inStock = Boolean(p.stock_available);
    const isAnomaly = Boolean(p.is_anomaly_fx);
    const code = String(p.currency || '').toUpperCase();
    const rowClasses = [];
    if (!inStock) rowClasses.push('matrix-row-out');
    if (code === 'USD' || code === homeCurrency) rowClasses.push('matrix-row-highlight');

    const curDisplayName = getLocalizedCurrencyName(code, p.name_zh || '');
    const curTags = [
      el('span', { className: 'badge badge-currency', text: code }),
      el('span', { className: 'matrix-currency-name', text: curDisplayName }),
    ];
    if (code === 'USD') {
      curTags.push(el('span', { className: 'badge badge-neutral', text: t('detail.matrixTagBase') }));
    }
    if (code === homeCurrency && code !== 'USD') {
      curTags.push(el('span', { className: 'badge badge-neutral', text: t('detail.matrixTagHome') }));
    }
    if (code === 'RUB') {
      curTags.push(
        el('span', { className: 'currency-tag currency-tag-rub', text: t('advanced.tagDefaultExcluded') })
      );
    }
    if (isAnomaly) {
      curTags.push(
        el('span', { className: 'currency-tag currency-tag-warn', text: t('advanced.tagAnomalyFx') })
      );
    }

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
      baseNode = el('span', { className: 'price-sub', text: t('advanced.fxMissing') });
    } else if (useLocal) {
      const localVal = formatHomeConverted(finalUsd);
      baseNode = localVal
        ? el(
            'div',
            { className: 'price-stack num' },
            el('span', { className: 'price-main', text: localVal }),
            el('span', { className: 'price-sub', text: formatUsd(finalUsd) })
          )
        : el('span', { className: 'price-main num', text: formatUsd(finalUsd) });
    } else {
      baseNode = el('span', { className: 'price-main num', text: formatUsd(finalUsd) });
    }

    const row = el(
      'tr',
      { className: rowClasses.join(' ') },
      el(
        'td',
        { 'data-col-label': matrixLabels.currency, 'data-label': matrixLabels.currency },
        el('div', { className: 'matrix-currency-cell' }, ...curTags)
      ),
      el(
        'td',
        { className: 'col-num', 'data-col-label': matrixLabels.local, 'data-label': matrixLabels.local },
        el('div', { className: 'price-stack' }, ...localNodes)
      ),
      el(
        'td',
        { className: 'col-num', 'data-col-label': matrixLabels.base, 'data-label': matrixLabels.base },
        baseNode
      ),
      el(
        'td',
        { className: 'col-num', 'data-col-label': matrixLabels.ratio, 'data-label': matrixLabels.ratio },
        el('span', {
          className: getRatioBadgeClass(p.ratio_to_usd),
          text: formatRatioPercent(p.ratio_to_usd),
        })
      ),
      el(
        'td',
        { className: 'col-num', 'data-col-label': matrixLabels.save, 'data-label': matrixLabels.save },
        buildSavePriceStack(p.save_usd)
      ),
      el(
        'td',
        { 'data-col-label': matrixLabels.stock, 'data-label': matrixLabels.stock },
        inStock
          ? el('span', { className: 'stock-ok', text: t('detail.matrixStockOk') })
          : el('span', { className: 'stock-out', text: t('detail.matrixStockOut') })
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
  if (dom.luckyNsfwSlot) {
    if (isNsfwItem(picked)) {
      dom.luckyNsfwSlot.replaceChildren(buildNsfwBadgeNode());
    } else {
      dom.luckyNsfwSlot.replaceChildren();
    }
  }

  if (showZh && picked.title) {
    dom.luckyGameOrig.textContent = picked.title;
    dom.luckyGameOrig.hidden = false;
  } else {
    dom.luckyGameOrig.hidden = true;
  }

  const pubParts = [];
  if (picked.publisher) pubParts.push(t('detail.publisherFmt', { name: picked.publisher }));
  if (picked.developer && picked.developer !== picked.publisher) {
    pubParts.push(t('detail.developerFmt', { name: picked.developer }));
  }
  dom.luckyGamePub.textContent = pubParts.join(' ｜ ') || `ID #${picked.id}`;

  const badges = [];
  const luckyHistBadge = buildHistStatusBadgeNode(picked);
  if (luckyHistBadge) {
    badges.push(luckyHistBadge);
  }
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
        text: pct > 0 ? t('table.badgeSalePct', { pct: Math.round(pct) }) : t('table.badgeSale'),
      })
    );
  }
  if (picked.data_source === 'catalog') {
    badges.push(
      el('span', {
        className: 'badge badge-catalog',
        'data-tooltip': t('table.badgeCatalogTip'),
        text: t('table.badgeCatalog'),
      })
    );
  }
  if (Array.isArray(picked.tags)) {
    for (const tg of picked.tags.slice(0, 4)) {
      badges.push(
        el('span', { className: 'badge badge-neutral', text: getLocalizedTagName(tg.id, tg.name) })
      );
    }
  }
  dom.luckyBadges.replaceChildren(...badges);

  const desc = shouldPreferZhTitle() ? String(picked.short_desc_zh || '').trim() : '';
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

  const useLocal = isLocalDisplayActive();
  const targetUsd = toFiniteNumber(picked.target_usd);
  const localTargetStr = useLocal && targetUsd !== null ? formatHomeConverted(targetUsd) : null;
  if (localTargetStr) {
    dom.luckyTargetBase.textContent = t('lucky.approxBase', {
      local: localTargetStr,
      usd: formatUsd(targetUsd),
    });
  } else {
    dom.luckyTargetBase.textContent = t('lucky.convertedBase', { usd: formatUsd(targetUsd) });
  }

  dom.luckyRatioWrap.replaceChildren(
    el('span', {
      className: getRatioBadgeClass(picked.ratio),
      text: formatRatioPercent(picked.ratio),
    })
  );
  dom.luckyUsdRef.textContent = t('lucky.usdRef', { usd: formatUsd(picked.usd_final) });

  const saveUsd = toFiniteNumber(picked.save_usd);
  if (saveUsd !== null && saveUsd > 0.005) {
    const localSaveStr = useLocal ? formatHomeConverted(saveUsd) : null;
    dom.luckySaveAmount.textContent = t('table.savePrefix', {
      amount: localSaveStr || formatUsd(saveUsd),
    });
  } else {
    dom.luckySaveAmount.textContent = t('lucky.noDiff');
  }

  const pct = toFiniteNumber(picked.steam_positive_pct);
  const revCount = toFiniteNumber(picked.steam_review_count) || 0;
  if (pct !== null && revCount > 0) {
    const locLabel = getLocalizedSteamReviewLabel(
      picked.steam_review_score,
      picked.steam_review_label,
      revCount
    );
    const labelSuffix = locLabel ? ` ${locLabel}` : '';
    dom.luckyReviewSummary.textContent = t('lucky.reviewFmt', {
      pct: Math.round(pct),
      count: formatCompactCount(revCount),
      label: labelSuffix,
    });
  } else {
    dom.luckyReviewSummary.textContent = t('review.noData');
  }

  dom.luckyOpenDetailBtn.hidden = false;
  syncLuckyBookmarkBtn(picked);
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
    dom.luckyPoolInfo.textContent = t('lucky.emptyNoCurrencyPool');
    dom.luckyEmptyMsg.textContent = t('lucky.emptyNoCurrencyMsg');
    dom.luckyEmptyState.hidden = false;
    return;
  }

  dom.luckyPoolInfo.textContent = t('lucky.pickingPool');
  dom.luckyReelStage.hidden = false;
  dom.luckyReelTitle.textContent = t('lucky.reelLoading');
  dom.luckyReelMeta.textContent = t('lucky.reelPleaseWait');
  dom.luckyRerollBtn.disabled = true;

  const controller = new AbortController();
  state.luckyAbortController = controller;

  const params = buildFilterQueryParams({ includePagination: false, includeSort: false });

  try {
    let data;
    if (DATA_ENGINE.mode === 'static') {
      const staticOpts = buildCurrentStaticQueryOptions({
        includePagination: false,
        includeSort: false,
      });
      data = await staticPickLucky(staticOpts);
    } else {
      const response = await fetch(`/api/lucky?${params.toString()}`, {
        headers: { Accept: 'application/json' },
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error(await readApiErrorMessage(response, t('err.luckyFailed')));
      }
      data = await response.json();
    }
    if (controller.signal.aborted) return;

    const poolSize = Number(data?.pool_size) || 0;
    const picked = data?.picked || null;
    const reel = Array.isArray(data?.reel) ? data.reel : [];

    if (poolSize <= 0 || !picked) {
      dom.luckyReelStage.hidden = true;
      dom.luckyPoolInfo.textContent = t('lucky.emptyNoMatchPool');
      dom.luckyEmptyMsg.textContent = t('lucky.emptyNoMatchMsg');
      dom.luckyEmptyState.hidden = false;
      dom.luckyRerollBtn.disabled = false;
      return;
    }

    dom.luckyPoolInfo.textContent = t('lucky.poolSuccess', { count: formatInt(poolSize) });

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
      const candTitle = formatDisplayTitle(cand);
      const candRatio = formatRatioPercent(cand.ratio);
      const candCur = cand.target_currency || '';

      dom.luckyReelTitle.textContent = candTitle;
      dom.luckyReelTitle.classList.toggle('is-tick', stepIndex % 2 === 0);
      dom.luckyReelMeta.textContent = t('lucky.reelMetaRatio', {
        currency: candCur,
        ratio: candRatio,
      });

      const delay = intervals[stepIndex];
      stepIndex += 1;
      state.luckyAnimTimer = setTimeout(runStep, delay);
    };

    runStep();
  } catch (err) {
    if (err.name === 'AbortError') return;
    dom.luckyReelStage.hidden = true;
    dom.luckyPoolInfo.textContent = t('lucky.failedPool');
    dom.luckyEmptyMsg.textContent = err.message || t('lucky.failedMsg');
    dom.luckyEmptyState.hidden = false;
    dom.luckyRerollBtn.disabled = false;
  }
}

/* ==========================================================================
   Apple 26 Liquid Glass「稍後觀看（Watch Later）」資料層、降價對比與互動管理
   ========================================================================== */

const WATCH_LATER_CSV_COLUMNS = Object.freeze([
  ['id', '商品ID'],
  ['title', '遊戲名稱'],
  ['titleZh', '繁中譯名'],
  ['note', '個人備註'],
  ['addedAt', '收藏時間'],
  ['savedUsd', '收藏基準價(USD)'],
  ['savedCur', '收藏基準幣別'],
  ['currentUsd', '目前最低價(USD)'],
  ['currentCur', '目前最低幣別'],
  ['dropPct', '較收藏時降幅(%)'],
  ['usUsd', '美區實價(USD)'],
  ['ratioPct', '佔美區比例(%)'],
  ['statusText', '商品狀態'],
  ['steamdbUrl', 'SteamDB Packages連結'],
  ['link', 'IndieGala連結'],
]);

function stripControlChars(raw) {
  return String(raw ?? '').replace(/[\u0000-\u001F\u007F]/g, '');
}

function safeWatchLaterHttpUrl(raw) {
  if (typeof raw !== 'string') return '';
  const trimmed = raw.trim();
  if (!trimmed || trimmed.length > WATCH_LATER_URL_MAX_LEN) return '';
  if (/[\u0000-\u001F\u007F\s]/.test(trimmed)) return '';
  if (!/^https?:\/\//i.test(trimmed)) return '';
  try {
    const parsed = new URL(trimmed);
    if ((parsed.protocol === 'https:' || parsed.protocol === 'http:') && parsed.hostname) {
      return parsed.href;
    }
  } catch {
    return '';
  }
  return '';
}

function sanitizeWatchLaterNote(raw) {
  const cleaned = String(raw ?? '')
    .replace(/[\r\n\t]+/g, ' ')
    .replace(/[\u0000-\u001F\u007F]/g, '')
    .trim();
  return cleaned.length > WATCH_LATER_NOTE_MAX_LEN
    ? cleaned.slice(0, WATCH_LATER_NOTE_MAX_LEN)
    : cleaned;
}

function normalizeAddedAtIso(raw) {
  if (typeof raw === 'number' && Number.isFinite(raw) && raw > 0) {
    const d = new Date(raw);
    if (!Number.isNaN(d.getTime())) return d.toISOString();
  }
  if (typeof raw === 'string' && raw.trim()) {
    const d = new Date(raw.trim());
    if (!Number.isNaN(d.getTime())) return d.toISOString();
  }
  return new Date().toISOString();
}

function sanitizeWatchLaterNumber(raw) {
  const num = toFiniteNumber(raw);
  if (num === null || num < 0) return null;
  return roundDigits(num, 6);
}

function sanitizeWatchLaterEntry(rawId, rawEntry, { stats = null } = {}) {
  const obj = rawEntry && typeof rawEntry === 'object' ? rawEntry : null;
  const candidateId = stripControlChars(rawId || obj?.id || '').trim();
  if (!candidateId || candidateId.length > 80) return null;

  const rawTitle = stripControlChars(obj?.title ?? '').trim().slice(0, WATCH_LATER_TITLE_MAX_LEN);
  const rawTitleZh = stripControlChars(obj?.titleZh ?? obj?.title_zh ?? '')
    .trim()
    .slice(0, WATCH_LATER_TITLE_MAX_LEN);

  const rawImg = typeof obj?.imageUrl === 'string'
    ? obj.imageUrl.trim()
    : typeof obj?.image_url === 'string'
      ? obj.image_url.trim()
      : '';
  const safeImg = safeWatchLaterHttpUrl(rawImg);
  if (rawImg && !safeImg && stats) {
    stats.rejectedUrls += 1;
  }

  const rawLink = typeof obj?.link === 'string' ? obj.link.trim() : '';
  const safeLink = safeWatchLaterHttpUrl(rawLink);
  if (rawLink && !safeLink && stats) {
    stats.rejectedUrls += 1;
  }

  const rawCur = stripControlChars(obj?.savedCur ?? obj?.saved_cur ?? '')
    .trim()
    .toUpperCase();
  const savedCur = /^[A-Z]{2,6}$/.test(rawCur) ? rawCur : '';

  const savedSymbol = stripControlChars(obj?.savedSymbol ?? obj?.saved_symbol ?? '')
    .trim()
    .slice(0, 12);

  const decRaw = toFiniteNumber(obj?.savedDecimals ?? obj?.saved_decimals);
  const savedDecimals =
    decRaw !== null && Number.isInteger(Math.trunc(decRaw)) && decRaw >= 0 && decRaw <= 6
      ? Math.trunc(decRaw)
      : 2;

  return {
    id: candidateId,
    addedAt: normalizeAddedAtIso(obj?.addedAt ?? obj?.added_at),
    title: rawTitle || `#${candidateId}`,
    titleZh: rawTitleZh,
    imageUrl: safeImg,
    link: safeLink,
    savedUsd: sanitizeWatchLaterNumber(obj?.savedUsd ?? obj?.saved_usd),
    savedCur,
    savedLocal: sanitizeWatchLaterNumber(obj?.savedLocal ?? obj?.saved_local),
    savedSymbol,
    savedDecimals,
    savedUsUsd: sanitizeWatchLaterNumber(obj?.savedUsUsd ?? obj?.saved_us_usd),
    note: sanitizeWatchLaterNote(obj?.note ?? ''),
  };
}

function capWatchLaterEntries(itemsMap) {
  const entries = Object.values(itemsMap);
  if (entries.length <= WATCH_LATER_MAX_ITEMS) return itemsMap;
  entries.sort((a, b) => (a.addedAt > b.addedAt ? -1 : a.addedAt < b.addedAt ? 1 : 0));
  const capped = {};
  for (let i = 0; i < WATCH_LATER_MAX_ITEMS; i += 1) {
    capped[entries[i].id] = entries[i];
  }
  return capped;
}

function loadWatchLaterStore() {
  const raw = readStorage(WATCH_LATER_STORAGE_KEY, null);
  if (!raw) return { v: 1, items: {} };
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') {
      return { v: 1, items: {} };
    }
    const rawItems = parsed.items;
    const items = {};
    if (rawItems && typeof rawItems === 'object' && !Array.isArray(rawItems)) {
      for (const [k, v] of Object.entries(rawItems)) {
        const clean = sanitizeWatchLaterEntry(k, v);
        if (clean) items[clean.id] = clean;
      }
    } else if (Array.isArray(rawItems)) {
      for (const entry of rawItems) {
        const clean = sanitizeWatchLaterEntry(entry?.id, entry);
        if (clean) items[clean.id] = clean;
      }
    }
    return { v: 1, items: capWatchLaterEntries(items) };
  } catch {
    return { v: 1, items: {} };
  }
}

function saveWatchLaterStore(store = state.watchLater) {
  const safeStore = {
    v: 1,
    items: capWatchLaterEntries(store && typeof store.items === 'object' ? store.items : {}),
  };
  writeStorage(WATCH_LATER_STORAGE_KEY, JSON.stringify(safeStore));
  return safeStore;
}

function getWatchLaterIds(store = state.watchLater) {
  if (!store || !store.items || typeof store.items !== 'object') return [];
  return Object.keys(store.items).slice(0, WATCH_LATER_MAX_ITEMS);
}

function isInWatchLater(gameId, store = state.watchLater) {
  const gid = String(gameId || '').trim();
  if (!gid || !store || !store.items) return false;
  return Object.prototype.hasOwnProperty.call(store.items, gid);
}

function buildWatchLaterEntryFromGame(gameItem, existingNote = '') {
  const gid = String(gameItem?.id || '').trim();
  if (!gid) return null;

  // 若在靜態模式可精確取得主力最低價；否則優先使用 best_major_* 並退回 target_*
  const staticGame = DATA_ENGINE.gamesById?.get(gid) || null;
  const savedUsd = sanitizeWatchLaterNumber(
    staticGame?.best_major_usd ?? gameItem?.best_major_usd ?? gameItem?.target_usd
  );
  const savedCur = String(
    staticGame?.best_major_currency ?? gameItem?.best_major_currency ?? gameItem?.target_currency ?? ''
  )
    .trim()
    .toUpperCase();
  const savedLocal = sanitizeWatchLaterNumber(
    staticGame?.best_major_local ?? gameItem?.best_major_local ?? gameItem?.target_local
  );
  const savedSymbol = String(
    staticGame?.best_major_symbol ?? gameItem?.best_major_symbol ?? gameItem?.target_symbol ?? ''
  ).trim();
  const savedDecimalsRaw =
    staticGame?.best_major_decimals ?? gameItem?.best_major_decimals ?? gameItem?.target_decimals ?? 2;
  const savedUsUsd = sanitizeWatchLaterNumber(staticGame?.usd_final ?? gameItem?.usd_final);

  return sanitizeWatchLaterEntry(gid, {
    id: gid,
    addedAt: new Date().toISOString(),
    title: gameItem?.title || staticGame?.title || `#${gid}`,
    titleZh: gameItem?.title_zh || gameItem?.titleZh || staticGame?.title_zh || '',
    imageUrl: gameItem?.image_url || gameItem?.imageUrl || staticGame?.image_url || '',
    link: gameItem?.link || staticGame?.link || '',
    savedUsd,
    savedCur,
    savedLocal,
    savedSymbol,
    savedDecimals: savedDecimalsRaw,
    savedUsUsd,
    note: existingNote,
  });
}

function addWatchLaterItem(gameItem, { store = state.watchLater, persist = true } = {}) {
  const gid = String(gameItem?.id || '').trim();
  if (!gid) return { ok: false, reason: 'invalid_id', entry: null };
  const items = store.items || (store.items = {});
  const already = Object.prototype.hasOwnProperty.call(items, gid);
  if (!already && Object.keys(items).length >= WATCH_LATER_MAX_ITEMS) {
    return { ok: false, reason: 'limit_reached', entry: null };
  }
  const existingNote = already ? items[gid].note || '' : '';
  const entry = buildWatchLaterEntryFromGame(gameItem, existingNote);
  if (!entry) return { ok: false, reason: 'invalid_entry', entry: null };
  if (already && items[gid].addedAt) {
    entry.addedAt = items[gid].addedAt;
  }
  items[gid] = entry;
  if (persist) saveWatchLaterStore(store);
  return { ok: true, added: !already, entry };
}

function removeWatchLaterItem(gameId, { store = state.watchLater, persist = true } = {}) {
  const gid = String(gameId || '').trim();
  if (!gid || !store?.items || !Object.prototype.hasOwnProperty.call(store.items, gid)) {
    return false;
  }
  delete store.items[gid];
  if (persist) saveWatchLaterStore(store);
  return true;
}

function updateWatchLaterNote(gameId, noteText, { store = state.watchLater, persist = true } = {}) {
  const gid = String(gameId || '').trim();
  if (!gid || !store?.items || !Object.prototype.hasOwnProperty.call(store.items, gid)) {
    return null;
  }
  const cleaned = sanitizeWatchLaterNote(noteText);
  store.items[gid].note = cleaned;
  if (persist) saveWatchLaterStore(store);
  return cleaned;
}

function clearWatchLaterItems({ store = state.watchLater, persist = true } = {}) {
  const prevCount = Object.keys(store?.items || {}).length;
  store.items = {};
  if (persist) saveWatchLaterStore(store);
  return prevCount;
}

function computeWatchLaterDiff(savedEntry, liveItem) {
  const savedUsd = toFiniteNumber(savedEntry?.savedUsd);
  if (!liveItem) {
    return {
      status: 'missing',
      dropped: false,
      dropUsd: 0,
      dropPct: 0,
      savedUsd,
      currentUsd: null,
    };
  }
  const currentUsd = toFiniteNumber(liveItem?.target_usd ?? liveItem?.best_major_usd);
  if (savedUsd !== null && currentUsd !== null && currentUsd < savedUsd - 0.005) {
    const dropUsd = roundDigits(savedUsd - currentUsd, 4);
    const dropPct = savedUsd > 0 ? roundDigits((dropUsd / savedUsd) * 100, 1) : 0;
    return {
      status: 'dropped',
      dropped: true,
      dropUsd,
      dropPct,
      savedUsd,
      currentUsd,
    };
  }
  if (savedUsd !== null && currentUsd !== null && currentUsd > savedUsd + 0.005) {
    const riseUsd = roundDigits(currentUsd - savedUsd, 4);
    const risePct = savedUsd > 0 ? roundDigits((riseUsd / savedUsd) * 100, 1) : 0;
    return {
      status: 'risen',
      dropped: false,
      dropUsd: -riseUsd,
      dropPct: -risePct,
      savedUsd,
      currentUsd,
    };
  }
  return {
    status: 'same',
    dropped: false,
    dropUsd: 0,
    dropPct: 0,
    savedUsd,
    currentUsd,
  };
}

function computeWatchLaterSummary(store = state.watchLater, liveMap = state.watchLaterLiveMap) {
  const entries = Object.values(store?.items || {});
  let availableCount = 0;
  let missingCount = 0;
  let bestTotalUsd = 0;
  let usTotalUsd = 0;
  let droppedSinceSavedCount = 0;
  let histDropCount = 0;
  let alertDropCount = 0;

  for (const entry of entries) {
    const live = liveMap?.get(entry.id) || null;
    const diff = computeWatchLaterDiff(entry, live);
    if (!live) {
      missingCount += 1;
      continue;
    }
    availableCount += 1;
    const curBest = toFiniteNumber(live.target_usd ?? live.best_major_usd);
    const curUs = toFiniteNumber(live.usd_final);
    if (curBest !== null) bestTotalUsd += curBest;
    if (curUs !== null) {
      usTotalUsd += curUs;
    } else if (curBest !== null) {
      usTotalUsd += curBest;
    }

    const histSt = String(live.hist_status || '').toLowerCase();
    const isHistDrop = histSt === 'new_low' || histSt === 'dropped';
    if (diff.dropped) droppedSinceSavedCount += 1;
    if (isHistDrop) histDropCount += 1;
    if (diff.dropped || isHistDrop) alertDropCount += 1;
  }

  bestTotalUsd = roundDigits(bestTotalUsd, 2);
  usTotalUsd = roundDigits(usTotalUsd, 2);
  const totalSaveUsd = roundDigits(Math.max(0, usTotalUsd - bestTotalUsd), 2);

  return {
    totalCount: entries.length,
    availableCount,
    missingCount,
    bestTotalUsd,
    usTotalUsd,
    totalSaveUsd,
    droppedSinceSavedCount,
    histDropCount,
    alertDropCount,
  };
}

function exportWatchLaterJsonPayload(store = state.watchLater) {
  const cleanItems = {};
  for (const entry of Object.values(store?.items || {})) {
    const safe = sanitizeWatchLaterEntry(entry.id, entry);
    if (safe) cleanItems[safe.id] = safe;
  }
  return {
    app: 'indiegala-price-compare',
    v: 1,
    exportedAt: new Date().toISOString(),
    items: cleanItems,
  };
}

function importWatchLaterJsonText(rawText, currentStore = state.watchLater) {
  if (typeof rawText !== 'string' || !rawText.trim()) {
    return { ok: false, error: t('wl.errEmptyFile') };
  }
  if (rawText.length > WATCH_LATER_IMPORT_MAX_BYTES) {
    return { ok: false, error: t('wl.errTooLarge') };
  }

  let parsed;
  try {
    parsed = JSON.parse(rawText);
  } catch {
    return { ok: false, error: t('wl.errInvalidJson') };
  }

  if (!parsed || typeof parsed !== 'object') {
    return { ok: false, error: t('wl.errInvalidRoot') };
  }

  const rawItems = parsed.items;
  if (!rawItems || typeof rawItems !== 'object') {
    return { ok: false, error: t('wl.errMissingItems') };
  }

  const pairs = Array.isArray(rawItems)
    ? rawItems.map((entry) => [entry?.id, entry])
    : Object.entries(rawItems);

  const merged = { v: 1, items: {} };
  for (const [k, v] of Object.entries(currentStore?.items || {})) {
    const clean = sanitizeWatchLaterEntry(k, v);
    if (clean) merged.items[clean.id] = clean;
  }

  const stats = { added: 0, updated: 0, skipped: 0, rejectedUrls: 0, capped: 0 };

  for (const [rawId, rawEntry] of pairs) {
    const clean = sanitizeWatchLaterEntry(rawId, rawEntry, { stats });
    if (!clean) {
      stats.skipped += 1;
      continue;
    }
    if (Object.prototype.hasOwnProperty.call(merged.items, clean.id)) {
      const existing = merged.items[clean.id];
      let touched = false;
      if (!existing.note && clean.note) {
        existing.note = clean.note;
        touched = true;
      }
      if (!existing.link && clean.link) {
        existing.link = clean.link;
        touched = true;
      }
      if (!existing.imageUrl && clean.imageUrl) {
        existing.imageUrl = clean.imageUrl;
        touched = true;
      }
      if (touched) stats.updated += 1;
      else stats.skipped += 1;
    } else if (Object.keys(merged.items).length >= WATCH_LATER_MAX_ITEMS) {
      stats.capped += 1;
    } else {
      merged.items[clean.id] = clean;
      stats.added += 1;
    }
  }

  return { ok: true, store: merged, stats };
}

const WATCH_LATER_CSV_I18N_KEY_MAP = Object.freeze({
  id: 'csv.col.id',
  title: 'csv.col.title',
  titleZh: 'csv.col.title_zh',
  note: 'csv.wl.note',
  addedAt: 'csv.wl.addedAt',
  savedUsd: 'csv.wl.savedUsd',
  savedCur: 'csv.wl.savedCur',
  currentUsd: 'csv.wl.currentUsd',
  currentCur: 'csv.wl.currentCur',
  dropPct: 'csv.wl.dropPct',
  usUsd: 'csv.col.usd_final',
  ratioPct: 'csv.wl.ratioPct',
  statusText: 'csv.wl.statusText',
  steamdbUrl: 'csv.col.steamdb_packages_url',
  link: 'csv.col.link',
});

function buildWatchLaterCsvString(store = state.watchLater, liveMap = state.watchLaterLiveMap) {
  const entries = Object.values(store?.items || {});
  const isZhHant = getLang() === 'zh-Hant';
  const headers = WATCH_LATER_CSV_COLUMNS.map(([key, defaultHeader]) => {
    if (isZhHant) return defaultHeader;
    const i18nKey = WATCH_LATER_CSV_I18N_KEY_MAP[key];
    return i18nKey ? t(i18nKey) : defaultHeader;
  });
  const lines = [headers.map((header) => escapeCsvField(header)).join(',')];

  for (const entry of entries) {
    const live = liveMap?.get(entry.id) || null;
    const diff = computeWatchLaterDiff(entry, live);
    const ratioNum = toFiniteNumber(live?.ratio);
    const rowObj = {
      id: entry.id,
      title: live?.title || entry.title || '',
      titleZh: live?.title_zh || entry.titleZh || '',
      note: entry.note || '',
      addedAt: entry.addedAt || '',
      savedUsd: entry.savedUsd !== null ? entry.savedUsd : '',
      savedCur: entry.savedCur || '',
      currentUsd: diff.currentUsd !== null ? diff.currentUsd : '',
      currentCur: live?.target_currency || live?.best_major_currency || '',
      dropPct: diff.dropped ? diff.dropPct : '',
      usUsd: toFiniteNumber(live?.usd_final) ?? entry.savedUsUsd ?? '',
      ratioPct: ratioNum !== null ? roundDigits(ratioNum * 100, 1) : '',
      statusText: live ? t('wl.statusOnSale') : t('wl.statusMissing'),
      steamdbUrl: live
        ? resolveSteamDbUrl(live)
        : `https://steamdb.info/search/?a=sub&q=${encodeURIComponent(entry.title || entry.id)}`,
      link: safeWatchLaterHttpUrl(live?.link || entry.link || ''),
    };
    const cells = WATCH_LATER_CSV_COLUMNS.map(([key]) => escapeCsvField(rowObj[key]));
    lines.push(cells.join(','));
  }

  return `\uFEFF${lines.join('\r\n')}\r\n`;
}

function formatWatchLaterMoney(usdVal) {
  const num = toFiniteNumber(usdVal);
  if (num === null) return '—';
  if (isLocalDisplayActive()) {
    const localStr = formatHomeConverted(num);
    if (localStr) return localStr;
  }
  return formatUsd(num);
}

function applyBookmarkBtnState(
  btn,
  iconUse,
  labelEl,
  saved,
  { labelAdd = t('detail.bookmarkAdd'), labelSaved = t('detail.bookmarkSaved'), pop = false } = {}
) {
  if (!btn) return;
  btn.classList.toggle('is-saved', saved);
  btn.setAttribute('aria-pressed', String(saved));
  btn.setAttribute('data-tip', saved ? t('detail.bookmarkRemoveTip') : t('detail.bookmarkAdd'));
  if (iconUse) {
    iconUse.setAttribute('href', saved ? '#ig-icon-bookmark' : '#ig-icon-bookmark-outline');
  }
  if (labelEl) {
    labelEl.textContent = saved ? labelSaved : labelAdd;
  }
  if (pop) {
    btn.classList.remove('is-pop');
    void btn.offsetWidth;
    btn.classList.add('is-pop');
  }
}

function createBookmarkButtonNode(
  item,
  {
    compact = true,
    labelAdd = t('detail.bookmarkAdd'),
    labelSaved = t('wl.labelSavedCompact'),
    extraClass = '',
  } = {}
) {
  const gid = String(item?.id || '').trim();
  const saved = isInWatchLater(gid);
  const titleStr = formatDisplayTitle(item);
  const iconSvg = svgIcon(saved ? 'ig-icon-bookmark' : 'ig-icon-bookmark-outline', {
    width: compact ? 14 : 14,
    height: compact ? 14 : 14,
  });
  const btnProps = {
    type: 'button',
    className: `btn btn-bookmark btn-xs${compact ? ' btn-bookmark-icon' : ''}${saved ? ' is-saved' : ''}${extraClass ? ` ${extraClass}` : ''}`,
    'aria-pressed': String(saved),
    'aria-label': saved ? t('wl.ariaRemove', { title: titleStr }) : t('wl.ariaAdd', { title: titleStr }),
    'data-tip': saved ? t('detail.bookmarkRemoveTip') : t('detail.bookmarkAdd'),
    dataset: {
      bookmarkId: gid,
      bookmarkCompact: compact ? '1' : '0',
      labelAdd,
      labelSaved,
    },
    onClick: (event) => {
      event.stopPropagation();
      toggleWatchLaterItem(item, { triggerPop: true });
    },
  };
  if (compact) {
    return el('button', btnProps, iconSvg);
  }
  return el('button', btnProps, iconSvg, el('span', { className: 'wl-bm-label', text: saved ? labelSaved : labelAdd }));
}

function syncDetailBookmarkBtn(detail, { pop = false } = {}) {
  if (!dom.detailBookmarkBtn) return;
  if (!detail || !detail.id) {
    dom.detailBookmarkBtn.hidden = true;
    return;
  }
  dom.detailBookmarkBtn.hidden = false;
  dom.detailBookmarkBtn.dataset.bookmarkId = String(detail.id);
  const saved = isInWatchLater(detail.id);
  applyBookmarkBtnState(
    dom.detailBookmarkBtn,
    dom.detailBookmarkIconUse,
    dom.detailBookmarkLabel,
    saved,
    { labelAdd: t('detail.bookmarkAdd'), labelSaved: t('detail.bookmarkSaved'), pop }
  );
}

function syncLuckyBookmarkBtn(picked, { pop = false } = {}) {
  if (!dom.luckyBookmarkBtn) return;
  if (!picked || !picked.id) {
    dom.luckyBookmarkBtn.hidden = true;
    return;
  }
  dom.luckyBookmarkBtn.hidden = false;
  dom.luckyBookmarkBtn.dataset.bookmarkId = String(picked.id);
  const saved = isInWatchLater(picked.id);
  applyBookmarkBtnState(
    dom.luckyBookmarkBtn,
    dom.luckyBookmarkIconUse,
    dom.luckyBookmarkLabel,
    saved,
    { labelAdd: t('lucky.bookmarkAdd'), labelSaved: t('lucky.bookmarkSaved'), pop }
  );
}

function syncWatchLaterBadgeUi() {
  const summary = computeWatchLaterSummary(state.watchLater, state.watchLaterLiveMap);
  const count = summary.totalCount;
  const hasDrop = summary.alertDropCount > 0;

  if (dom.watchLaterBadge) {
    dom.watchLaterBadge.textContent = String(count);
  }
  if (dom.btnWatchLater) {
    dom.btnWatchLater.classList.toggle('has-items', count > 0);
    dom.btnWatchLater.classList.toggle('is-filtering', state.filters.onlyWatchLater);
    const tipText =
      count === 0
        ? t('topbar.watchLaterTipEmpty')
        : hasDrop
          ? t('topbar.watchLaterTipDrops', {
              count: formatInt(count),
              drops: formatInt(summary.alertDropCount),
            })
          : t('topbar.watchLaterTipItems', { count: formatInt(count) });
    dom.btnWatchLater.setAttribute('data-tip', tipText);
  }
  if (dom.watchLaterBtnIconUse) {
    dom.watchLaterBtnIconUse.setAttribute(
      'href',
      count > 0 ? '#ig-icon-bookmark' : '#ig-icon-bookmark-outline'
    );
  }
  if (dom.watchLaterDropDot) {
    dom.watchLaterDropDot.hidden = !hasDrop;
  }
  if (dom.wlFilterMainBtn && dom.wlFilterMainLabel) {
    dom.wlFilterMainLabel.textContent = state.filters.onlyWatchLater
      ? t('wl.filterMainBtnActive')
      : t('wl.filterMainBtn');
  }
}

function syncAllBookmarkButtonsUi(changedId = null, { pop = false } = {}) {
  const buttons = document.querySelectorAll('[data-bookmark-id]');
  for (const btn of buttons) {
    const gid = btn.dataset.bookmarkId;
    if (!gid) continue;
    if (changedId !== null && gid !== changedId) continue;
    const saved = isInWatchLater(gid);
    const useEl = btn.querySelector('use');
    const labelEl = btn.querySelector('.wl-bm-label, #detail-bookmark-label, #lucky-bookmark-label');
    const isDetail = btn.id === 'detail-bookmark-btn';
    const isLucky = btn.id === 'lucky-bookmark-btn';
    applyBookmarkBtnState(btn, useEl, labelEl, saved, {
      labelAdd: isDetail
        ? t('detail.bookmarkAdd')
        : isLucky
          ? t('lucky.bookmarkAdd')
          : t('detail.bookmarkAdd'),
      labelSaved: isDetail
        ? t('detail.bookmarkSaved')
        : isLucky
          ? t('lucky.bookmarkSaved')
          : t('wl.labelSavedCompact'),
      pop: pop && gid === changedId,
    });
  }
  syncWatchLaterBadgeUi();
  if (state.filters.onlyWatchLater) {
    syncActiveFiltersUi();
  }
}

function toggleWatchLaterItem(gameItem, { triggerPop = true } = {}) {
  const gid = String(gameItem?.id || '').trim();
  if (!gid) return false;
  const displayName = formatDisplayTitle(gameItem);

  if (isInWatchLater(gid)) {
    removeWatchLaterItem(gid);
    syncAllBookmarkButtonsUi(gid, { pop: triggerPop });
    glassToast.show(t('wl.toastRemoved', { title: displayName }), {
      icon: 'ig-icon-bookmark-outline',
      tone: 'neutral',
    });
    if (dom.watchLaterDialog?.open) {
      renderWatchLaterDialog();
    }
    if (state.filters.onlyWatchLater) {
      state.page = 1;
      fetchGames();
    }
    return false;
  }

  const res = addWatchLaterItem(gameItem);
  if (!res.ok) {
    if (res.reason === 'limit_reached') {
      glassToast.show(t('wl.toastLimitReached', { max: WATCH_LATER_MAX_ITEMS }), {
        icon: 'ig-icon-alert',
        tone: 'danger',
        durationMs: 3000,
      });
    }
    return false;
  }

  if (gameItem && (gameItem.target_usd !== undefined || gameItem.best_major_usd !== undefined)) {
    state.watchLaterLiveMap.set(gid, gameItem);
  }
  syncAllBookmarkButtonsUi(gid, { pop: triggerPop });

  const histSt = String(gameItem?.hist_status || '').toLowerCase();
  if (fxEngine.canRunMotionFx()) {
    fxEngine.triggerCatReaction(histSt === 'new_low' ? 'star' : 'heart', { hop: true });
  }

  glassToast.show(t('wl.toastAdded', { title: displayName }), {
    icon: 'ig-icon-bookmark',
    tone: 'amber',
  });

  if (dom.watchLaterDialog?.open) {
    renderWatchLaterDialog();
  }
  if (state.filters.onlyWatchLater) {
    state.page = 1;
    fetchGames();
  }
  return true;
}

function setOnlyWatchLaterFilter(enabled, { shouldFetch = true, closeDialog = false } = {}) {
  state.filters.onlyWatchLater = Boolean(enabled);
  syncWatchLaterBadgeUi();
  syncActiveFiltersUi();
  updateModeHintUi();
  if (closeDialog && dom.watchLaterDialog?.open) {
    dom.watchLaterDialog.close();
  }
  if (shouldFetch) {
    state.page = 1;
    fetchGames();
  }
}

async function refreshWatchLaterLivePrices({ showLoading = false } = {}) {
  const ids = getWatchLaterIds();
  if (ids.length === 0) {
    state.watchLaterLiveMap.clear();
    syncWatchLaterBadgeUi();
    if (dom.watchLaterDialog?.open) renderWatchLaterDialog();
    return;
  }

  const homeCur = getHomeCurrencyCode();
  const homeCc = getHomeCountryCode();

  if (DATA_ENGINE.mode === 'static') {
    const opts = normalizeStaticQueryOptions({
      mode: state.mode,
      currency: state.singleCurrency,
      currencies:
        state.mode === 'multi' && !isUsingDefaultSelection() && state.selectedCurrencies.size > 0
          ? Array.from(state.selectedCurrencies)
          : null,
      home_currency: homeCur,
      home_country: homeCc,
    });
    const useAllPrices = staticQueryNeedsAllPrices(opts);
    if (useAllPrices) {
      if (showLoading && dom.wlLoadingBar) dom.wlLoadingBar.hidden = false;
      try {
        await ensureStaticAllPrices();
      } catch {
        // 退回既有主力價
      } finally {
        if (dom.wlLoadingBar) dom.wlLoadingBar.hidden = true;
      }
    }

    const allowedCurSet =
      opts.mode === 'multi' && opts.currencies.length > 0 && !isSameSetAsDefault(opts.currencies)
        ? new Set(opts.currencies)
        : null;

    const nextMap = new Map();
    for (const gid of ids) {
      const g = DATA_ENGINE.gamesById.get(gid);
      if (!g) continue;
      const targetPrice = resolveTargetPriceForGame(g, opts, allowedCurSet, useAllPrices);
      if (targetPrice) {
        const homePrice = resolveHomePriceForGame(g, homeCur, homeCc);
        nextMap.set(gid, buildStaticListItem(g, targetPrice, { homePrice }));
      }
    }
    state.watchLaterLiveMap = nextMap;
    syncWatchLaterBadgeUi();
    if (dom.watchLaterDialog?.open) renderWatchLaterDialog();
    return;
  }

  if (DATA_ENGINE.mode !== 'api') return;

  if (state.watchLaterAbortController) {
    state.watchLaterAbortController.abort();
  }
  const controller = new AbortController();
  state.watchLaterAbortController = controller;

  if (showLoading && dom.wlLoadingBar) {
    dom.wlLoadingBar.hidden = false;
  }

  try {
    const params = new URLSearchParams();
    params.set('mode', state.mode);
    if (state.mode === 'single') {
      params.set('currency', state.singleCurrency);
    } else if (!isUsingDefaultSelection() && state.selectedCurrencies.size > 0) {
      params.set('currencies', Array.from(state.selectedCurrencies).sort().join(','));
    }
    params.set('home_currency', homeCur);
    params.set('home_country', homeCc);
    params.set('ids', ids.join(','));
    params.set('page', '1');
    params.set('page_size', String(WATCH_LATER_MAX_ITEMS));

    const resp = await fetch(`/api/games?${params.toString()}`, {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    const payload = await resp.json();
    if (controller.signal.aborted) return;

    const nextMap = new Map();
    for (const item of Array.isArray(payload?.items) ? payload.items : []) {
      if (item?.id) nextMap.set(String(item.id), item);
    }
    state.watchLaterLiveMap = nextMap;
    syncWatchLaterBadgeUi();
    if (dom.watchLaterDialog?.open) renderWatchLaterDialog();
  } catch (err) {
    if (err.name === 'AbortError') return;
    syncWatchLaterBadgeUi();
  } finally {
    if (state.watchLaterAbortController === controller) {
      state.watchLaterAbortController = null;
    }
    if (dom.wlLoadingBar) {
      dom.wlLoadingBar.hidden = true;
    }
  }
}

function resetWatchLaterClearConfirm() {
  if (state.watchLaterClearConfirmTimer !== null) {
    clearTimeout(state.watchLaterClearConfirmTimer);
    state.watchLaterClearConfirmTimer = null;
  }
  state.watchLaterClearConfirming = false;
  dom.wlClearAllBtn?.classList.remove('is-confirming');
  if (dom.wlClearAllLabel) {
    dom.wlClearAllLabel.textContent = t('wl.clearAll');
  }
}

function sortWatchLaterRows(rows, sortKey) {
  const list = [...rows];
  list.sort((a, b) => {
    switch (sortKey) {
      case 'price_asc': {
        const diff = cmpNumNullsLast(a.diff.currentUsd, b.diff.currentUsd, 1);
        if (diff !== 0) return diff;
        return a.entry.addedAt > b.entry.addedAt ? -1 : 1;
      }
      case 'ratio_asc': {
        const diff = cmpNumNullsLast(
          toFiniteNumber(a.live?.ratio),
          toFiniteNumber(b.live?.ratio),
          1
        );
        if (diff !== 0) return diff;
        return cmpNumNullsLast(a.diff.currentUsd, b.diff.currentUsd, 1);
      }
      case 'drop_desc': {
        const aDrop = a.diff.dropped ? a.diff.dropPct : -999;
        const bDrop = b.diff.dropped ? b.diff.dropPct : -999;
        if (bDrop !== aDrop) return bDrop - aDrop;
        return cmpNumNullsLast(a.diff.currentUsd, b.diff.currentUsd, 1);
      }
      case 'added_desc':
      default:
        return a.entry.addedAt > b.entry.addedAt ? -1 : a.entry.addedAt < b.entry.addedAt ? 1 : 0;
    }
  });
  return list;
}

function renderWatchLaterDialog() {
  if (!dom.wlList || !dom.wlEmptyState) return;
  const entries = Object.values(state.watchLater.items || {});
  const summary = computeWatchLaterSummary(state.watchLater, state.watchLaterLiveMap);
  const useLocal = isLocalDisplayActive();

  if (dom.wlStatCount) dom.wlStatCount.textContent = formatInt(summary.totalCount);
  if (dom.wlStatCountSub) {
    dom.wlStatCountSub.textContent = t('wl.statCountSub', {
      avail: formatInt(summary.availableCount),
      missing: formatInt(summary.missingCount),
    });
  }
  if (dom.wlStatBestTotal) {
    dom.wlStatBestTotal.textContent = formatWatchLaterMoney(summary.bestTotalUsd);
  }
  if (dom.wlStatBestSub) {
    dom.wlStatBestSub.textContent = useLocal
      ? t('wl.statBestSubApprox', { usd: formatUsd(summary.bestTotalUsd) })
      : state.mode === 'single'
        ? t('wl.statBestSubSingle', { currency: state.singleCurrency })
        : t('wl.statBestSubMulti');
  }
  if (dom.wlStatUsTotal) {
    dom.wlStatUsTotal.textContent = formatWatchLaterMoney(summary.usTotalUsd);
  }
  if (dom.wlStatSavings) {
    dom.wlStatSavings.textContent = t('wl.statSavings', {
      amount: formatWatchLaterMoney(summary.totalSaveUsd),
    });
  }
  if (dom.wlStatDroppedCount) {
    dom.wlStatDroppedCount.textContent = formatInt(summary.droppedSinceSavedCount);
  }
  if (dom.wlStatDroppedSub) {
    dom.wlStatDroppedSub.textContent = t('wl.statDroppedSub', {
      count: formatInt(summary.histDropCount),
    });
  }

  const isEmpty = entries.length === 0;
  dom.wlEmptyState.hidden = !isEmpty;
  dom.wlList.hidden = isEmpty;
  if (dom.wlExportJsonBtn) dom.wlExportJsonBtn.disabled = isEmpty;
  if (dom.wlExportCsvBtn) dom.wlExportCsvBtn.disabled = isEmpty;
  if (dom.wlClearAllBtn) dom.wlClearAllBtn.disabled = isEmpty;
  if (dom.wlFilterMainBtn) {
    dom.wlFilterMainBtn.disabled = isEmpty && !state.filters.onlyWatchLater;
  }
  syncWatchLaterBadgeUi();

  if (isEmpty) {
    dom.wlList.replaceChildren();
    return;
  }

  const rows = entries.map((entry) => {
    const live = state.watchLaterLiveMap.get(entry.id) || null;
    const diff = computeWatchLaterDiff(entry, live);
    return { entry, live, diff };
  });

  const sorted = sortWatchLaterRows(rows, state.watchLaterSort);
  const frag = document.createDocumentFragment();

  for (const { entry, live, diff } of sorted) {
    const isMissing = !live;
    const displayObj = live || {
      id: entry.id,
      title: entry.title,
      title_zh: entry.titleZh,
    };
    const primaryTitle = formatDisplayTitle(displayObj);
    const showZh = hasDistinctZhTitle(displayObj);
    const imgUrl = live?.image_url || entry.imageUrl || '';
    const storeHref = safeWatchLaterHttpUrl(live?.link || entry.link || '');
    const steamdbUrl = live
      ? resolveSteamDbUrl(live)
      : `https://steamdb.info/search/?a=sub&q=${encodeURIComponent(entry.title || entry.id)}`;

    const thumbWrap = buildThumbnailNode(imgUrl, 'wl-thumb-wrap');
    const thumbAriaText = isMissing
      ? t('wl.itemMissingAria', { title: primaryTitle })
      : t('wl.itemOpenAria', { title: primaryTitle });
    const thumbBtn = el(
      'button',
      {
        type: 'button',
        className: 'wl-thumb-btn',
        disabled: isMissing,
        'aria-label': thumbAriaText,
        onClick: () => {
          if (isMissing) return;
          if (dom.watchLaterDialog?.open) dom.watchLaterDialog.close();
          openGameDetail(entry.id);
        },
      },
      thumbWrap
    );

    const titleBadges = [];
    if (live && isNsfwItem(live)) titleBadges.push(buildNsfwBadgeNode());
    if (live && isDlcItem(live)) titleBadges.push(buildDlcBadgeNode(live));
    if (live) {
      const hb = buildHistStatusBadgeNode(live);
      if (hb) titleBadges.push(hb);
    }

    const titleBtn = el('button', {
      type: 'button',
      className: 'wl-item-title-btn',
      disabled: isMissing,
      text: primaryTitle,
      onClick: () => {
        if (isMissing) return;
        if (dom.watchLaterDialog?.open) dom.watchLaterDialog.close();
        openGameDetail(entry.id);
      },
    });

    const priceNodes = [];
    if (isMissing) {
      priceNodes.push(
        el(
          'span',
          {
            className: 'wl-missing-badge',
            'data-tip': t('wl.missingTip'),
          },
          svgIcon('ig-icon-alert', { width: 12, height: 12 }),
          el('span', { text: t('wl.missingBadge') })
        )
      );
      if (entry.savedUsd !== null) {
        priceNodes.push(
          el('span', {
            className: 'wl-price-sub num',
            text: t('wl.savedAtPrice', {
              cur: entry.savedCur ? `${entry.savedCur} ` : '',
              price: formatWatchLaterMoney(entry.savedUsd),
            }),
          })
        );
      }
    } else {
      const targetCode = live.target_currency || '—';
      priceNodes.push(
        el('span', { className: 'badge badge-currency', text: targetCode }),
        el('span', {
          className: 'wl-price-live num',
          text: `${formatLocalAmount(live.target_local, live.target_symbol, live.target_decimals, targetCode)} (${formatWatchLaterMoney(live.target_usd)})`,
        }),
        el('span', {
          className: getRatioBadgeClass(live.ratio),
          text: formatRatioPercent(live.ratio),
        })
      );

      if (diff.dropped) {
        const dropText = t('wl.dropBadge', {
          pct: Math.round(diff.dropPct),
          amount: formatWatchLaterMoney(diff.dropUsd),
        });
        priceNodes.push(
          el(
            'span',
            {
              className: 'wl-drop-badge num',
              'data-tip': t('wl.dropTip', {
                saved: formatUsd(diff.savedUsd),
                current: formatUsd(diff.currentUsd),
              }),
            },
            svgIcon('ig-icon-trend-down', { width: 12, height: 12 }),
            el('span', { text: dropText })
          )
        );
      } else if (diff.status === 'risen') {
        priceNodes.push(
          el('span', {
            className: 'wl-rise-badge num',
            'data-tip': t('wl.dropTip', {
              saved: formatUsd(diff.savedUsd),
              current: formatUsd(diff.currentUsd),
            }),
            text: t('wl.riseBadge', { pct: Math.round(Math.abs(diff.dropPct)) }),
          })
        );
      } else if (diff.savedUsd !== null) {
        priceNodes.push(
          el('span', {
            className: 'wl-price-sub num',
            text: t('wl.savedBaseline', { price: formatWatchLaterMoney(diff.savedUsd) }),
          })
        );
      }
    }

    // 單行個人備註欄（blur / Enter 自動儲存至 localStorage，上限 120 字）
    const savedHint = el('span', { className: 'wl-note-saved', text: t('wl.noteSaved'), hidden: true });
    let savedHintTimer = null;
    const noteAriaText = t('wl.noteAria', { title: primaryTitle });
    const noteInput = el('input', {
      type: 'text',
      className: 'wl-note-input',
      maxlength: String(WATCH_LATER_NOTE_MAX_LEN),
      value: entry.note || '',
      placeholder: t('wl.notePlaceholder'),
      'aria-label': noteAriaText,
    });

    const commitNote = () => {
      const prev = state.watchLater.items[entry.id]?.note || '';
      const next = updateWatchLaterNote(entry.id, noteInput.value);
      if (next !== null) {
        noteInput.value = next;
        if (next !== prev) {
          savedHint.hidden = false;
          if (savedHintTimer !== null) clearTimeout(savedHintTimer);
          savedHintTimer = setTimeout(() => {
            savedHint.hidden = true;
          }, 1500);
        }
      }
    };

    noteInput.addEventListener('blur', commitNote);
    noteInput.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        commitNote();
        noteInput.blur();
      }
    });

    const noteRow = el(
      'div',
      { className: 'wl-note-row' },
      svgIcon('ig-icon-note', { width: 13, height: 13, className: 'svg-icon wl-note-icon' }),
      noteInput,
      savedHint
    );

    const actionBtns = [];
    if (!isMissing) {
      actionBtns.push(
        el(
          'button',
          {
            type: 'button',
            className: 'btn btn-secondary btn-xs',
            'data-tip': t('wl.btnTrendDetailTip'),
            onClick: () => {
              if (dom.watchLaterDialog?.open) dom.watchLaterDialog.close();
              openGameDetail(entry.id);
            },
          },
          svgIcon('ig-icon-chart-line', { width: 13, height: 13 }),
          el('span', { text: t('wl.btnTrendDetail') })
        )
      );
    }
    if (storeHref) {
      actionBtns.push(
        el(
          'a',
          {
            className: 'btn btn-ghost btn-xs',
            href: storeHref,
            target: '_blank',
            rel: 'noopener noreferrer',
            'data-tip': t('wl.btnStoreTip'),
          },
          el('span', { text: t('wl.btnStore') }),
          svgIcon('ig-icon-external', { width: 12, height: 12 })
        )
      );
    }
    const removeBtnAriaText = t('wl.btnRemoveAria', { title: primaryTitle });
    actionBtns.push(
      el(
        'a',
        {
          className: 'btn btn-steamdb btn-xs',
          href: steamdbUrl,
          target: '_blank',
          rel: 'noopener noreferrer',
          'data-tip': t('wl.btnSteamDbTip'),
        },
        svgIcon('ig-icon-package-key', { width: 13, height: 13 }),
        el('span', { text: 'SteamDB' })
      ),
      el(
        'button',
        {
          type: 'button',
          className: 'btn btn-danger-ghost btn-xs',
          'aria-label': removeBtnAriaText,
          'data-tip': t('wl.btnRemoveTip'),
          onClick: () => {
            glassTooltip.hide();
            removeWatchLaterItem(entry.id);
            syncAllBookmarkButtonsUi(entry.id, { pop: false });
            renderWatchLaterDialog();
            glassToast.show(t('wl.toastRemoved', { title: primaryTitle }), {
              icon: 'ig-icon-trash',
              tone: 'neutral',
            });
            if (state.filters.onlyWatchLater) {
              state.page = 1;
              fetchGames();
            }
          },
        },
        svgIcon('ig-icon-trash', { width: 13, height: 13 })
      )
    );

    const cardClass = `wl-item-card${isMissing ? ' is-missing' : diff.dropped ? ' is-dropped' : ''}`;
    const addedDateStr = entry.addedAt ? formatTimestamp(entry.addedAt) : '';

    frag.append(
      el(
        'article',
        { className: cardClass, role: 'listitem' },
        thumbBtn,
        el(
          'div',
          { className: 'wl-item-main' },
          el('div', { className: 'wl-item-title-row' }, titleBtn, ...titleBadges),
          showZh && displayObj.title
            ? el('span', { className: 'wl-item-orig', text: displayObj.title })
            : null,
          el('div', { className: 'wl-item-prices' }, ...priceNodes),
          noteRow
        ),
        el(
          'div',
          { className: 'wl-item-actions' },
          el('div', { className: 'wl-item-action-row' }, ...actionBtns),
          addedDateStr
            ? el('span', {
                className: 'wl-added-date num',
                text: t('wl.addedAtFmt', { time: addedDateStr }),
              })
            : null
        )
      )
    );
  }

  dom.wlList.replaceChildren(frag);
}

async function openWatchLaterDialog() {
  if (!dom.watchLaterDialog) return;
  glassTooltip.hide();
  resetWatchLaterClearConfirm();
  state.watchLater = loadWatchLaterStore();
  renderWatchLaterDialog();

  if (!dom.watchLaterDialog.open) {
    dom.watchLaterDialog.showModal();
  }
  refreshGlassSelect(dom.wlSortSelect);
  syncDialogCursorGuard();

  await refreshWatchLaterLivePrices({ showLoading: true });
}

function downloadBlobText(content, filename, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const blobUrl = URL.createObjectURL(blob);
  const link = el('a', { href: blobUrl, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(blobUrl), 2000);
}

function bindWatchLaterDialog() {
  if (!dom.watchLaterDialog) return;
  bindLightDismissDialog(dom.watchLaterDialog, [dom.watchLaterCloseBtn, dom.wlCloseFooterBtn]);

  dom.watchLaterDialog.addEventListener('close', () => {
    resetWatchLaterClearConfirm();
  });

  dom.btnWatchLater?.addEventListener('click', () => {
    openWatchLaterDialog();
  });

  dom.detailBookmarkBtn?.addEventListener('click', () => {
    if (state.currentDetail) {
      toggleWatchLaterItem(state.currentDetail, { triggerPop: true });
    }
  });

  dom.luckyBookmarkBtn?.addEventListener('click', () => {
    if (state.currentLuckyItem) {
      toggleWatchLaterItem(state.currentLuckyItem, { triggerPop: true });
    }
  });

  dom.wlFilterMainBtn?.addEventListener('click', () => {
    const next = !state.filters.onlyWatchLater;
    setOnlyWatchLaterFilter(next, { shouldFetch: true, closeDialog: true });
    glassToast.show(next ? t('wl.toastFilterOn') : t('wl.toastFilterOff'), {
      icon: 'ig-icon-filter',
      tone: next ? 'emerald' : 'neutral',
    });
  });

  dom.wlSortSelect?.addEventListener('change', () => {
    state.watchLaterSort = dom.wlSortSelect.value || 'added_desc';
    renderWatchLaterDialog();
  });

  dom.wlExportJsonBtn?.addEventListener('click', () => {
    const payload = exportWatchLaterJsonPayload(state.watchLater);
    const dateTag = new Date().toISOString().slice(0, 10);
    downloadBlobText(
      JSON.stringify(payload, null, 2),
      `indiegala_watch_later_${dateTag}.json`,
      'application/json;charset=utf-8'
    );
    glassToast.show(
      t('wl.toastExportJson', { count: formatInt(Object.keys(payload.items).length) }),
      {
        icon: 'ig-icon-check',
        tone: 'emerald',
      }
    );
  });

  dom.wlImportJsonBtn?.addEventListener('click', () => {
    if (!dom.wlImportFile) return;
    dom.wlImportFile.value = '';
    dom.wlImportFile.click();
  });

  dom.wlImportFile?.addEventListener('change', async () => {
    const file = dom.wlImportFile.files?.[0];
    if (!file) return;
    if (file.size > WATCH_LATER_IMPORT_MAX_BYTES) {
      glassToast.show(t('wl.toastImportTooLarge'), {
        icon: 'ig-icon-alert',
        tone: 'danger',
        durationMs: 3200,
      });
      return;
    }
    try {
      const text = await file.text();
      const result = importWatchLaterJsonText(text, state.watchLater);
      if (!result.ok) {
        glassToast.show(result.error || t('wl.toastImportFailed'), {
          icon: 'ig-icon-alert',
          tone: 'danger',
          durationMs: 3200,
        });
        return;
      }
      state.watchLater = saveWatchLaterStore(result.store);
      syncAllBookmarkButtonsUi();
      await refreshWatchLaterLivePrices({ showLoading: true });
      renderWatchLaterDialog();
      if (state.filters.onlyWatchLater) {
        state.page = 1;
        fetchGames();
      }
      const { added, updated, rejectedUrls, capped } = result.stats;
      const msgParts = [t('wl.toastImportAdded', { count: added })];
      if (updated > 0) msgParts.push(t('wl.toastImportUpdated', { count: updated }));
      if (rejectedUrls > 0) msgParts.push(t('wl.toastImportRejected', { count: rejectedUrls }));
      if (capped > 0) msgParts.push(t('wl.toastImportCapped', { count: capped }));
      const sep = getLang() === 'en' ? ', ' : '，';
      glassToast.show(t('wl.toastImportDone', { parts: msgParts.join(sep) }), {
        icon: 'ig-icon-check',
        tone: 'emerald',
        durationMs: 3200,
      });
    } catch {
      glassToast.show(t('wl.toastImportReadError'), {
        icon: 'ig-icon-alert',
        tone: 'danger',
      });
    }
  });

  dom.wlExportCsvBtn?.addEventListener('click', () => {
    const csvText = buildWatchLaterCsvString(state.watchLater, state.watchLaterLiveMap);
    const dateTag = new Date().toISOString().slice(0, 10);
    downloadBlobText(csvText, `indiegala_watch_later_${dateTag}.csv`, 'text/csv;charset=utf-8');
    glassToast.show(t('wl.toastExportCsv'), {
      icon: 'ig-icon-check',
      tone: 'emerald',
    });
  });

  // 無阻塞二段確認清空（3 秒自動復位，絕不使用原生阻斷視窗）
  dom.wlClearAllBtn?.addEventListener('click', () => {
    if (getWatchLaterIds().length === 0) return;
    if (!state.watchLaterClearConfirming) {
      state.watchLaterClearConfirming = true;
      dom.wlClearAllBtn.classList.add('is-confirming');
      if (dom.wlClearAllLabel) {
        dom.wlClearAllLabel.textContent = t('wl.clearAllConfirm');
      }
      state.watchLaterClearConfirmTimer = setTimeout(() => {
        resetWatchLaterClearConfirm();
      }, WATCH_LATER_CLEAR_RESET_MS);
      return;
    }

    resetWatchLaterClearConfirm();
    const removedCount = clearWatchLaterItems();
    state.watchLaterLiveMap.clear();
    syncAllBookmarkButtonsUi();
    renderWatchLaterDialog();
    if (state.filters.onlyWatchLater) {
      state.page = 1;
      fetchGames();
    }
    glassToast.show(t('wl.toastCleared', { count: formatInt(removedCount) }), {
      icon: 'ig-icon-trash',
      tone: 'neutral',
    });
  });

  // 多分頁 localStorage 即時同步（稍後觀看 + 介面語系 + 本地地區）
  window.addEventListener('storage', (event) => {
    if (event.key === WATCH_LATER_STORAGE_KEY) {
      state.watchLater = loadWatchLaterStore();
      syncAllBookmarkButtonsUi();
      refreshWatchLaterLivePrices();
      if (state.filters.onlyWatchLater) {
        state.page = 1;
        fetchGames();
      }
    } else if (event.key === LANG_STORAGE_KEY && event.newValue) {
      applyLang(event.newValue, { persist: false, rerender: true });
    } else if (event.key === USER_REGION_STORAGE_KEY) {
      applyUserRegion(event.newValue || 'auto', { persist: false, shouldFetch: true });
    }
  });
}

/* ==========================================================================
   高評價神價推薦卡片區（每張卡片內建書籤按鈕，雙模一致）
   ========================================================================== */

function applyShowcaseOpenState(isOpen) {
  state.showcaseOpen = Boolean(isOpen);
  writeStorage(STORAGE_KEYS.showcaseOpen, state.showcaseOpen ? '1' : '0');
  if (dom.highRatedCards) dom.highRatedCards.hidden = !state.showcaseOpen;
  if (dom.showcaseToggleBtn) {
    dom.showcaseToggleBtn.setAttribute('aria-expanded', String(state.showcaseOpen));
  }
  if (dom.showcaseToggleLabel) {
    dom.showcaseToggleLabel.textContent = state.showcaseOpen
      ? t('showcase.collapse')
      : t('showcase.expand');
  }
}

function renderHighRatedShowcase() {
  if (!dom.highRatedCards) return;
  const items = state.showcaseItems;
  if (!Array.isArray(items) || items.length === 0) {
    dom.highRatedCards.replaceChildren(
      el('div', {
        className: 'showcase-empty-msg',
        text: t('showcase.empty'),
      })
    );
    return;
  }

  const frag = document.createDocumentFragment();
  for (const item of items) {
    const primaryTitle = formatDisplayTitle(item);
    const targetCode = item.target_currency || '—';
    const pct = toFiniteNumber(item.steam_positive_pct);
    const revCnt = toFiniteNumber(item.steam_review_count) || 0;

    const bookmarkBtn = createBookmarkButtonNode(item, { compact: true });

    const cardTipText = t('showcase.cardTip', { title: primaryTitle });
    const titleBtn = el('button', {
      type: 'button',
      className: 'showcase-game-btn',
      text: primaryTitle,
      'data-tip': cardTipText,
      onClick: () => openGameDetail(item.id),
    });

    const badgeRow = [];
    if (pct !== null && revCnt > 0) {
      badgeRow.push(
        el(
          'span',
          {
            className: getReviewBadgeClass(pct),
            'data-tip': t('showcase.reviewTip', {
              pct: Math.round(pct),
              count: formatInt(revCnt),
            }),
          },
          svgIcon('ig-icon-star', { width: 10, height: 10 }),
          el('span', { text: `${Math.round(pct)}%` })
        )
      );
    }
    if (isNsfwItem(item)) badgeRow.push(buildNsfwBadgeNode());
    const hb = buildHistStatusBadgeNode(item);
    if (hb) badgeRow.push(hb);

    const card = el(
      'article',
      { className: 'showcase-card', role: 'listitem' },
      el(
        'div',
        { className: 'showcase-card-top' },
        buildThumbnailNode(item.image_url, 'showcase-thumb-wrap'),
        el(
          'div',
          { className: 'showcase-card-head' },
          el('div', { className: 'showcase-title-row' }, titleBtn, bookmarkBtn),
          el('div', { className: 'badge-row' }, ...badgeRow)
        )
      ),
      el(
        'div',
        { className: 'showcase-card-meta' },
        el(
          'div',
          { className: 'showcase-price-pair' },
          el('span', { className: 'badge badge-currency', text: targetCode }),
          el('span', {
            className: 'showcase-price-main num',
            text: formatWatchLaterMoney(item.target_usd),
          })
        ),
        el('span', {
          className: getRatioBadgeClass(item.ratio),
          text: formatRatioPercent(item.ratio),
        })
      )
    );

    frag.append(card);
  }

  dom.highRatedCards.replaceChildren(frag);
}

async function refreshHighRatedShowcase() {
  if (!dom.highRatedCards) return;
  if (state.mode === 'multi' && state.selectedCurrencies.size === 0) {
    state.showcaseItems = [];
    renderHighRatedShowcase();
    return;
  }

  if (state.showcaseAbortController) {
    state.showcaseAbortController.abort();
  }
  const controller = new AbortController();
  state.showcaseAbortController = controller;

  const homeCur = getHomeCurrencyCode();
  const homeCc = getHomeCountryCode();

  try {
    let data;
    if (DATA_ENGINE.mode === 'static') {
      data = await staticQueryGames({
        mode: state.mode,
        currency: state.singleCurrency,
        currencies:
          state.mode === 'multi' && !isUsingDefaultSelection() && state.selectedCurrencies.size > 0
            ? Array.from(state.selectedCurrencies).sort()
            : null,
        content_type: state.filters.contentType,
        nsfw_mode: state.filters.nsfwMode,
        home_currency: homeCur,
        home_country: homeCc,
        high_rated: true,
        sort: 'value_score',
        order: 'desc',
        page: 1,
        page_size: 4,
      });
    } else if (DATA_ENGINE.mode === 'api') {
      const params = new URLSearchParams();
      params.set('mode', state.mode);
      if (state.mode === 'single') {
        params.set('currency', state.singleCurrency);
      } else if (!isUsingDefaultSelection() && state.selectedCurrencies.size > 0) {
        params.set('currencies', Array.from(state.selectedCurrencies).sort().join(','));
      }
      if (state.filters.contentType !== 'all') {
        params.set('content_type', state.filters.contentType);
      }
      if (state.filters.nsfwMode !== 'all') {
        params.set('nsfw_mode', state.filters.nsfwMode);
      }
      params.set('home_currency', homeCur);
      params.set('home_country', homeCc);
      params.set('high_rated', '1');
      params.set('sort', 'value_score');
      params.set('order', 'desc');
      params.set('page', '1');
      params.set('page_size', '4');

      const resp = await fetch(`/api/games?${params.toString()}`, {
        headers: { Accept: 'application/json' },
        signal: controller.signal,
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      data = await resp.json();
    } else {
      return;
    }

    if (controller.signal.aborted) return;
    state.showcaseItems = Array.isArray(data?.items) ? data.items : [];
    renderHighRatedShowcase();
  } catch (err) {
    if (err.name === 'AbortError') return;
  }
}

/* ==========================================================================
   篩選互動、重設與 CSV 匯出
   ========================================================================== */

function syncSearchLinkVisualState() {
  const hasVal = Boolean(dom.filterQ && dom.filterQ.value !== '');
  if (dom.clearQBtn) dom.clearQBtn.hidden = !hasVal;
  if (dom.searchKbdHint) dom.searchKbdHint.hidden = hasVal;
  const isLink = Boolean(state.activeParsedLink && hasVal);
  dom.searchInputWrap?.classList.toggle('is-link-mode', isLink);
  dom.searchLeadingIconUse?.setAttribute('href', isLink ? '#ig-icon-link' : '#ig-icon-search');
}

function clearSearchQueryOnly() {
  state.filters.q = '';
  state.activeParsedLink = null;
  state.hiddenLinkRescue = null;
  if (dom.filterQ) dom.filterQ.value = '';
  syncSearchLinkVisualState();
  syncActiveFiltersUi();
}

function hasOtherActiveFiltersBesidesQuery() {
  if (state.filters.onlyWatchLater) return true;
  if (state.filters.contentType !== 'all') return true;
  if (state.filters.nsfwMode !== 'all') return true;
  if (state.filters.priceTrend !== 'all') return true;
  if (state.filters.minRatioPct > 0 || state.filters.maxRatioPct < RATIO_SLIDER_MAX) return true;
  if (state.filters.minUsd > 0 || state.filters.maxUsd < USD_SLIDER_MAX) return true;
  if (state.filters.minPositivePct > 0 || state.filters.maxPositivePct < POSITIVE_SLIDER_MAX) {
    return true;
  }
  if (state.filters.minReviewsIdx > 0 || state.filters.maxReviewsIdx < REVIEW_SLIDER_MAX) {
    return true;
  }
  if (state.filters.highRated) return true;
  if (state.filters.tags.size > 0) return true;
  if (state.filters.onSale) return true;
  if (state.filters.steamOnly) return true;
  if (state.filters.twOnly) return true;
  if (state.filters.excludeLockedSku) return true;
  if (state.filters.excludeThreeCurrency) return true;
  if (state.mode === 'single') return true;
  if (state.defaultSelectedSet.size > 0 && !isUsingDefaultSelection()) return true;
  return false;
}

function clearOtherFiltersKeepLink() {
  glassTooltip.hide();
  const keptQ = state.filters.q;
  const keptLink = state.activeParsedLink;
  const keptInputVal = dom.filterQ ? dom.filterQ.value : keptQ;

  state.filters.onlyWatchLater = false;
  state.filters.contentType = 'all';
  state.filters.nsfwMode = 'all';
  state.filters.priceTrend = 'all';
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
  state.hiddenLinkRescue = null;

  if (state.mode !== 'multi') {
    applyMode('multi', false);
  }
  if (state.defaultSelectedSet.size > 0 && !isUsingDefaultSelection()) {
    state.selectedCurrencies = new Set(state.defaultSelectedSet);
    persistSelectedCurrencies();
    renderVpnCurrencyGrids();
  }

  state.filters.q = keptQ;
  state.activeParsedLink = keptLink;
  if (dom.filterQ) dom.filterQ.value = keptInputVal;

  if (dom.filterOnSale) dom.filterOnSale.checked = false;
  if (dom.filterSteamOnly) dom.filterSteamOnly.checked = false;
  if (dom.filterTwOnly) dom.filterTwOnly.checked = false;
  if (dom.filterExcludeLocked) dom.filterExcludeLocked.checked = false;
  if (dom.filterExcludeThree) dom.filterExcludeThree.checked = false;

  applyContentType('all', false);
  applyNsfwMode('all', false);
  applyPriceTrend('all', false);
  syncRatioSliderUi();
  syncUsdSliderUi();
  syncPositiveSliderUi();
  syncReviewsSliderUi();
  syncHighRatedUi();
  syncWatchLaterBadgeUi();
  syncSearchLinkVisualState();
  renderCategoryPills();
  syncActiveFiltersUi();
  updateModeHintUi();

  state.page = 1;
  fetchGames();
  glassToast.show(t('link.hiddenClearedToast'), {
    icon: 'ig-icon-link',
    tone: 'emerald',
    durationMs: 2200,
  });
}

function applySearchInputValue(
  rawText,
  { canonicalize = false, showToast = false, scrollToTable = false, shouldFetch = true } = {}
) {
  const str = String(rawText ?? '');
  const trimmed = str.trim();
  const prevLink = state.activeParsedLink;
  let parsed = null;
  if (trimmed) {
    if (prevLink && trimmed === prevLink.canonicalQuery) {
      parsed = prevLink;
    } else {
      parsed = parsePastedGameLink(trimmed);
    }
  }

  state.activeParsedLink = parsed;
  state.hiddenLinkRescue = null;

  const displayVal = parsed && canonicalize ? parsed.canonicalQuery : str;
  state.filters.q = parsed && canonicalize ? parsed.canonicalQuery : trimmed;
  if (dom.filterQ && dom.filterQ.value !== displayVal) {
    dom.filterQ.value = displayVal;
  }

  syncSearchLinkVisualState();
  syncActiveFiltersUi();

  if (parsed && showToast) {
    glassToast.show(formatParsedLinkToastText(parsed), {
      icon: 'ig-icon-link',
      tone: 'emerald',
      durationMs: 2600,
    });
  }

  if (shouldFetch) {
    state.page = 1;
    fetchGames({ scrollToTable });
  }
  return parsed;
}

function resetAllFilters() {
  glassTooltip.hide();
  state.filters.q = '';
  state.activeParsedLink = null;
  state.hiddenLinkRescue = null;
  state.filters.onlyWatchLater = false;
  state.filters.contentType = 'all';
  state.filters.nsfwMode = 'all';
  state.filters.priceTrend = 'all';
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
  syncSearchLinkVisualState();
  dom.filterOnSale.checked = false;
  dom.filterSteamOnly.checked = false;
  dom.filterTwOnly.checked = false;
  dom.filterExcludeLocked.checked = false;
  dom.filterExcludeThree.checked = false;

  applyContentType('all', false);
  applyNsfwMode('all', false);
  applyPriceTrend('all', false);
  syncRatioSliderUi();
  syncUsdSliderUi();
  syncPositiveSliderUi();
  syncReviewsSliderUi();
  syncHighRatedUi();
  syncWatchLaterBadgeUi();
  renderCategoryPills();
  syncActiveFiltersUi();
  updateModeHintUi();

  state.page = 1;
  fetchGames();
  refreshHighRatedShowcase();
}

async function triggerCsvExport() {
  if (state.mode === 'multi' && state.selectedCurrencies.size === 0) return;

  if (DATA_ENGINE.mode === 'static') {
    const prevDisabled = dom.exportCsvBtn.disabled;
    dom.exportCsvBtn.disabled = true;
    try {
      const staticOpts = buildCurrentStaticQueryOptions({
        includePagination: false,
        includeSort: true,
      });
      const { opts, matched } = await collectStaticMatches(staticOpts);
      const isDefaultPreSorted =
        opts.mode === 'multi' &&
        opts.sort === 'ratio' &&
        opts.order === 'asc' &&
        (opts.currencies.length === 0 || isSameSetAsDefault(opts.currencies));
      if (!isDefaultPreSorted && matched.length > 1) {
        sortStaticMatches(matched, opts.sort, opts.order);
      }
      const capped = matched
        .slice(0, STATIC_EXPORT_MAX_ROWS)
        .map((entry) => buildStaticListItem(entry.game, entry.price, { homePrice: entry.home }));
      const csvText = buildStaticCsvString(capped);
      const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8' });
      const blobUrl = URL.createObjectURL(blob);
      const link = el('a', {
        href: blobUrl,
        download: 'indiegala_prices.csv',
      });
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 2000);
    } catch (err) {
      showErrorBanner(err.message || t('err.csvExportFailed'));
    } finally {
      dom.exportCsvBtn.disabled = prevDisabled;
    }
    return;
  }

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
  // 主題、介面語言、本地地區、基準幣別、視覺特效開關
  for (const btn of dom.themeButtons) {
    btn.addEventListener('click', () => applyTheme(btn.dataset.themeChoice));
  }
  dom.langSelect?.addEventListener('change', () => {
    applyLang(dom.langSelect.value, { persist: true, rerender: true });
  });
  dom.userRegionSelect?.addEventListener('change', () => {
    applyUserRegion(dom.userRegionSelect.value, { persist: true, shouldFetch: true });
  });
  for (const btn of dom.displayCurrencyButtons) {
    btn.addEventListener('click', () => applyDisplayCurrency(btn.dataset.displayCurrency));
  }

  dom.fxToggleBtn.addEventListener('click', () => {
    if (state.perfMode) {
      // 處於性能模式時點擊「視覺特效」：自動退出性能模式並恢復開啟特效，避免雙鈕打架
      state.fxEnabled = true;
      writeStorage(STORAGE_KEYS.fxEnabled, '1');
      applyPerfMode(false, { persist: true, showToast: false });
      glassToast.show(t('shortcuts.toastPerfExitForFx'), {
        icon: 'ig-icon-sparkles',
        tone: 'emerald',
        durationMs: 2200,
      });
      return;
    }
    state.fxEnabled = !state.fxEnabled;
    writeStorage(STORAGE_KEYS.fxEnabled, state.fxEnabled ? '1' : '0');
    fxEngine.applyState();
  });

  dom.perfModeBtn?.addEventListener('click', () => {
    applyPerfMode(!state.perfMode, { persist: true, showToast: true });
  });

  // 手機頂欄「更多工具」折疊面板（≤ 860px）
  dom.mobileTopbarMoreBtn?.addEventListener('click', () => {
    setMobileTopbarOpen(!state.mobileTopbarOpen);
  });

  document.addEventListener('pointerdown', (event) => {
    if (!state.mobileTopbarOpen) return;
    const target = event.target instanceof Node ? event.target : null;
    if (!target) return;
    if (dom.siteTopbar?.contains(target)) return;
    if (target instanceof Element && target.closest('.glass-select-popover')) return;
    setMobileTopbarOpen(false);
  });

  if (mobileTopbarQuery?.addEventListener) {
    mobileTopbarQuery.addEventListener('change', (ev) => {
      if (!ev.matches && state.mobileTopbarOpen) {
        setMobileTopbarOpen(false);
      }
    });
  }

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

  // SFW / NSFW 三態分級切換（持久化至 localStorage）
  applyNsfwMode(state.filters.nsfwMode, false);
  for (const btn of dom.nsfwModeButtons) {
    btn.addEventListener('click', () => applyNsfwMode(btn.dataset.nsfwMode, true));
  }

  // 歷史價格動態分段器與頂部摘要條快捷膠囊
  applyPriceTrend(state.filters.priceTrend, false);
  for (const btn of dom.priceTrendButtons) {
    btn.addEventListener('click', () => applyPriceTrend(btn.dataset.priceTrend, true));
  }
  dom.historyNewLowChip?.addEventListener('click', () => {
    applyPriceTrend(state.filters.priceTrend === 'new_low' ? 'all' : 'new_low', true);
  });
  dom.historyDroppedChip?.addEventListener('click', () => {
    applyPriceTrend(state.filters.priceTrend === 'any_drop' ? 'all' : 'any_drop', true);
  });
  dom.historyAtLowChip?.addEventListener('click', () => {
    applyPriceTrend(state.filters.priceTrend === 'at_low' ? 'all' : 'at_low', true);
  });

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
    refreshHighRatedShowcase();
    refreshWatchLaterLivePrices();
  });

  dom.presetAddRub.addEventListener('click', () => {
    if (state.currencyMap.has('RUB')) {
      state.selectedCurrencies.add('RUB');
      persistSelectedCurrencies();
      renderVpnCurrencyGrids();
      state.page = 1;
      fetchGames();
      refreshHighRatedShowcase();
      refreshWatchLaterLivePrices();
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
    refreshHighRatedShowcase();
    refreshWatchLaterLivePrices();
  });

  dom.presetClear.addEventListener('click', () => {
    state.selectedCurrencies = new Set();
    persistSelectedCurrencies();
    renderVpnCurrencyGrids();
    state.page = 1;
    fetchGames();
    refreshHighRatedShowcase();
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
    refreshHighRatedShowcase();
    refreshWatchLaterLivePrices();
  });

  for (const chip of dom.singleQuickChips) {
    chip.addEventListener('click', () => {
      const code = chip.dataset.singleCurrency;
      if (!code || !state.currencyMap.has(code)) return;
      state.singleCurrency = code;
      dom.singleCurrencySelect.value = code;
      refreshGlassSelect(dom.singleCurrencySelect);
      writeStorage(STORAGE_KEYS.singleCurrency, code);
      syncSingleQuickChips();
      updateModeHintUi();
      state.page = 1;
      fetchGames();
      refreshHighRatedShowcase();
      refreshWatchLaterLivePrices();
    });
  }

  // 關鍵字與連結查價（支援直接貼上 Steam/IndieGala/SteamDB 等連結；Enter 立即 0ms 查詢）
  const debouncedSearch = createDynamicDebounce(
    () => {
      applySearchInputValue(dom.filterQ.value, {
        canonicalize: false,
        showToast: false,
        scrollToTable: false,
        shouldFetch: true,
      });
    },
    () => (DATA_ENGINE.mode === 'static' ? 40 : 120)
  );

  syncSearchLinkVisualState();

  dom.filterQ.addEventListener('paste', (event) => {
    const pasted = event.clipboardData?.getData('text/plain') || '';
    const parsed = parsePastedGameLink(pasted);
    if (!parsed) return;
    event.preventDefault();
    debouncedSearch.cancel();
    applySearchInputValue(pasted, {
      canonicalize: true,
      showToast: true,
      scrollToTable: false,
      shouldFetch: true,
    });
  });

  dom.filterQ.addEventListener('input', () => {
    const curVal = dom.filterQ.value.trim();
    if (!curVal) {
      state.activeParsedLink = null;
      state.hiddenLinkRescue = null;
    } else if (!state.activeParsedLink || curVal !== state.activeParsedLink.canonicalQuery) {
      state.activeParsedLink = parsePastedGameLink(curVal);
    }
    syncSearchLinkVisualState();
    debouncedSearch();
  });

  dom.filterQ.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      debouncedSearch.cancel();
      const raw = dom.filterQ.value;
      const parsed = parsePastedGameLink(raw);
      applySearchInputValue(raw, {
        canonicalize: Boolean(parsed),
        showToast: Boolean(parsed),
        scrollToTable: false,
        shouldFetch: true,
      });
    }
  });

  dom.clearQBtn.addEventListener('click', () => {
    debouncedSearch.cancel();
    clearSearchQueryOnly();
    state.page = 1;
    fetchGames();
    dom.filterQ.focus();
  });

  // 高評價推薦按鈕、精選卡操作與統計卡快篩
  const toggleHighRated = () => {
    state.filters.highRated = !state.filters.highRated;
    syncHighRatedUi();
    updateModeHintUi();
    state.page = 1;
    fetchGames();
  };

  dom.filterHighRatedBtn.addEventListener('click', toggleHighRated);
  dom.statHighRatedCard.addEventListener('click', toggleHighRated);

  applyShowcaseOpenState(state.showcaseOpen);
  dom.showcaseToggleBtn?.addEventListener('click', () => {
    applyShowcaseOpenState(!state.showcaseOpen);
  });
  dom.showcaseViewAllBtn?.addEventListener('click', () => {
    state.filters.highRated = true;
    state.filters.onlyWatchLater = false;
    syncHighRatedUi();
    syncWatchLaterBadgeUi();
    updateModeHintUi();
    setSortAndFetch('value_score', 'desc');
    dom.priceTable?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });

  // 神價綜合推薦排序一鍵切換
  dom.sortValueScoreBtn.addEventListener('click', () => {
    if (state.sort === 'value_score') {
      setSortAndFetch('ratio', 'asc');
    } else {
      setSortAndFetch('value_score', 'desc');
    }
  });

  // 4 組原生雙頭拉桿節流查詢（靜態模式 40ms 秒出，API 模式 140ms）
  const debouncedSliderFetch = createDynamicDebounce(
    () => {
      state.page = 1;
      fetchGames();
    },
    () => (DATA_ENGINE.mode === 'static' ? 40 : 140)
  );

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
  refreshGlassSelect(dom.pageSizeSelect);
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

  // 全域鍵盤快捷鍵系統（/、Ctrl+K、Esc、A、W、L、R、C、T、P、←/→ 或 [/]、?）
  document.addEventListener('keydown', (event) => {
    handleGlobalShortcutKeydown(event);
  });

  // 全域任意處 Ctrl+V / Cmd+V 直接貼上受支援遊戲連結查價（輸入框內不攔截）
  document.addEventListener('paste', (event) => {
    handleGlobalLinkPaste(event);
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
   全域鍵盤快捷鍵系統 ＋ Apple 26 Liquid Glass 說明彈窗（#shortcuts-dialog）
   ========================================================================== */

function isEditableShortcutTarget(node) {
  if (!node || typeof node !== 'object') return false;
  const tag = String(node.tagName || '').toUpperCase();
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
  if (node.isContentEditable) return true;
  if (typeof node.getAttribute === 'function') {
    const ce = node.getAttribute('contenteditable');
    if (ce !== null && ce !== 'false') return true;
  }
  if (typeof node.closest === 'function') {
    if (node.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])')) {
      return true;
    }
  }
  return false;
}

function openShortcutsDialog() {
  if (!dom.shortcutsDialog) return;
  glassTooltip.hide();
  closeAllGlassSelects({ restoreFocus: false });
  if (!dom.shortcutsDialog.open) {
    dom.shortcutsDialog.showModal();
  }
  syncDialogCursorGuard();
}

function closeShortcutsDialog() {
  if (dom.shortcutsDialog?.open) {
    dom.shortcutsDialog.close();
  }
  syncDialogCursorGuard();
}

function toggleShortcutsDialog() {
  if (dom.shortcutsDialog?.open) {
    closeShortcutsDialog();
  } else {
    openShortcutsDialog();
  }
}

function bindShortcutsDialog() {
  if (!dom.shortcutsDialog) return;
  bindLightDismissDialog(dom.shortcutsDialog, [dom.shortcutsCloseBtn, dom.shortcutsCloseFooterBtn]);
  dom.btnShortcuts?.addEventListener('click', () => {
    toggleShortcutsDialog();
  });
}

function stepPaginationByDelta(delta) {
  const totalPages = Math.max(1, Number(state.lastResponse?.total_pages) || 1);
  const nextPage = Math.max(1, Math.min(totalPages, (Number(state.page) || 1) + delta));
  if (nextPage === state.page) return false;
  state.page = nextPage;
  fetchGames({ scrollToTable: true });
  return true;
}

function cycleThemeChoice() {
  const order = ['auto', 'light', 'dark'];
  const curIdx = order.indexOf(state.theme);
  const nextChoice = order[(curIdx + 1) % order.length];
  applyTheme(nextChoice);
  const labelKey =
    nextChoice === 'light'
      ? 'topbar.themeLight'
      : nextChoice === 'dark'
        ? 'topbar.themeDark'
        : 'topbar.themeAuto';
  const icon =
    nextChoice === 'light'
      ? 'ig-icon-theme-light'
      : nextChoice === 'dark'
        ? 'ig-icon-theme-dark'
        : 'ig-icon-theme-auto';
  glassToast.show(t('shortcuts.toastTheme', { theme: t(labelKey) }), {
    icon,
    tone: 'neutral',
    durationMs: 1800,
  });
  return nextChoice;
}

function toggleDisplayCurrencyShortcut() {
  const homeCurrency = getHomeCurrencyCode();
  if (homeCurrency === 'USD') {
    glassToast.show(t('shortcuts.toastCurrencyUsdOnly'), {
      icon: 'ig-icon-fx',
      tone: 'neutral',
      durationMs: 1800,
    });
    return 'USD';
  }
  const nextCurrency = state.displayCurrency === 'USD' ? 'LOCAL' : 'USD';
  applyDisplayCurrency(nextCurrency, { persist: true });
  const shownCode = nextCurrency === 'LOCAL' ? homeCurrency : 'USD';
  glassToast.show(t('shortcuts.toastCurrency', { currency: shownCode }), {
    icon: 'ig-icon-fx',
    tone: 'emerald',
    durationMs: 1800,
  });
  return shownCode;
}

function handleGlobalLinkPaste(event, hooks = null) {
  if (!event) return null;
  const h = hooks || {
    getActiveElement: () => (typeof document !== 'undefined' ? document.activeElement : null),
    closeOverlays: () => {
      glassTooltip.hide();
      closeAllGlassSelects({ restoreFocus: false });
      for (const dlg of [dom.shortcutsDialog, dom.watchLaterDialog, dom.luckyDialog, dom.detailDialog]) {
        if (dlg?.open) dlg.close();
      }
      syncDialogCursorGuard();
    },
    applyLink: (rawText) =>
      applySearchInputValue(rawText, {
        canonicalize: true,
        showToast: true,
        scrollToTable: true,
        shouldFetch: true,
      }),
  };

  const activeEl = h.getActiveElement ? h.getActiveElement() : null;
  if (isEditableShortcutTarget(event.target) || isEditableShortcutTarget(activeEl)) {
    return null;
  }

  const pasted =
    typeof event.clipboardData?.getData === 'function'
      ? event.clipboardData.getData('text/plain') || ''
      : '';
  const parsed = parsePastedGameLink(pasted);
  if (!parsed) return null;

  event.preventDefault?.();
  h.closeOverlays?.();
  h.applyLink?.(pasted, parsed);
  return parsed;
}

function handleGlobalShortcutKeydown(event, hooks = null) {
  if (!event || event.isComposing) return null;

  const h = hooks || {
    hasOpenDialog: hasAnyOpenDialog,
    isWatchLaterOpen: () => Boolean(dom.watchLaterDialog?.open),
    isShortcutsOpen: () => Boolean(dom.shortcutsDialog?.open),
    hasOpenGlassSelect: hasAnyOpenGlassSelect,
    getActiveElement: () => (typeof document !== 'undefined' ? document.activeElement : null),
    focusSearch: () => {
      if (dom.shortcutsDialog?.open) closeShortcutsDialog();
      if (dom.filterQ) {
        dom.filterQ.focus();
        if (typeof dom.filterQ.select === 'function') dom.filterQ.select();
      }
    },
    blurSearchIfFocused: () => {
      const ae = typeof document !== 'undefined' ? document.activeElement : null;
      if (ae && ae === dom.filterQ && typeof ae.blur === 'function') {
        ae.blur();
        return true;
      }
      return false;
    },
    closeGlassSelects: () => closeAllGlassSelects({ restoreFocus: true }),
    closeOpenDialogs: () => {
      for (const dlg of [dom.shortcutsDialog, dom.watchLaterDialog, dom.luckyDialog, dom.detailDialog]) {
        if (dlg?.open) dlg.close();
      }
    },
    toggleAdvanced: () => applyAdvancedDrawerState(!state.advancedOpen),
    toggleWatchLater: () => {
      if (dom.watchLaterDialog?.open) {
        dom.watchLaterDialog.close();
      } else {
        openWatchLaterDialog();
      }
    },
    openLucky: () => triggerLuckyPick(),
    resetFilters: () => {
      resetAllFilters();
      glassToast.show(t('shortcuts.toastReset'), {
        icon: 'ig-icon-reset',
        tone: 'neutral',
        durationMs: 2000,
      });
    },
    toggleCurrency: () => toggleDisplayCurrencyShortcut(),
    cycleTheme: () => cycleThemeChoice(),
    togglePerfMode: () => applyPerfMode(!state.perfMode, { persist: true, showToast: true }),
    prevPage: () => stepPaginationByDelta(-1),
    nextPage: () => stepPaginationByDelta(1),
    toggleShortcuts: () => toggleShortcutsDialog(),
  };

  const key = String(event.key || '');
  const lower = key.toLowerCase();
  const hasPrimaryMod = Boolean(event.ctrlKey || event.metaKey);

  // 1. Ctrl+K / Cmd+K：隨時聚焦搜尋框並選取內容（僅在非其他 modal 彈窗阻擋時生效）
  if (hasPrimaryMod && !event.altKey && lower === 'k') {
    if (h.hasOpenDialog() && !h.isShortcutsOpen()) return null;
    event.preventDefault?.();
    h.closeGlassSelects();
    h.focusSearch();
    return 'focus-search';
  }

  // 2. Escape：搜尋框失焦，或關閉開啟中的自訂下拉選單／彈窗
  if (key === 'Escape') {
    if (h.hasOpenGlassSelect()) {
      event.preventDefault?.();
      h.closeGlassSelects();
      return 'close-select';
    }
    if (h.blurSearchIfFocused()) {
      event.preventDefault?.();
      return 'blur-search';
    }
    if (h.hasOpenDialog()) {
      h.closeOpenDialogs();
      return 'close-dialog';
    }
    if (state.mobileTopbarOpen) {
      setMobileTopbarOpen(false);
      return 'close-mobile-topbar';
    }
    return null;
  }

  // 3. 按住 Ctrl / Meta / Alt 則不攔截瀏覽器系統快捷鍵
  if (hasPrimaryMod || event.altKey) return null;

  // 4. 在任何可編輯元素內打字（input / textarea / select / contenteditable）絕不誤觸單鍵快捷鍵
  const activeEl = h.getActiveElement();
  if (isEditableShortcutTarget(event.target) || isEditableShortcutTarget(activeEl)) {
    return null;
  }

  // 5. 自訂下拉選單開啟時交由選單鍵盤導覽處理
  if (h.hasOpenGlassSelect()) return null;

  // 6. ? 鍵：開啟／關閉快捷鍵一覽（允許在無其他彈窗或僅快捷鍵彈窗開啟時切換）
  if (key === '?' || (key === '/' && event.shiftKey)) {
    if (h.hasOpenDialog() && !h.isShortcutsOpen()) return null;
    event.preventDefault?.();
    h.toggleShortcuts();
    return 'toggle-shortcuts';
  }

  // 7. W 鍵：開啟／關閉稍後觀看彈窗（若正開啟稍後觀看彈窗，再按 W 可直接關閉）
  if (lower === 'w' && !event.shiftKey) {
    if (h.hasOpenDialog() && !h.isWatchLaterOpen()) return null;
    event.preventDefault?.();
    h.toggleWatchLater();
    return 'toggle-watch-later';
  }

  // 以下快捷鍵僅在無 modal dialog 開啟時觸發
  if (h.hasOpenDialog()) return null;

  if (key === '/' && !event.shiftKey) {
    event.preventDefault?.();
    h.focusSearch();
    return 'focus-search';
  }

  if (lower === 'a' && !event.shiftKey) {
    event.preventDefault?.();
    h.toggleAdvanced();
    return 'toggle-advanced';
  }

  if (lower === 'l' && !event.shiftKey) {
    event.preventDefault?.();
    h.openLucky();
    return 'open-lucky';
  }

  if (lower === 'r' && !event.shiftKey) {
    event.preventDefault?.();
    h.resetFilters();
    return 'reset-filters';
  }

  if (lower === 'c' && !event.shiftKey) {
    event.preventDefault?.();
    h.toggleCurrency();
    return 'toggle-currency';
  }

  if (lower === 't' && !event.shiftKey) {
    event.preventDefault?.();
    h.cycleTheme();
    return 'cycle-theme';
  }

  if (lower === 'p' && !event.shiftKey) {
    event.preventDefault?.();
    h.togglePerfMode?.();
    return 'toggle-perf-mode';
  }

  if (key === 'ArrowLeft' || key === '[') {
    event.preventDefault?.();
    h.prevPage();
    return 'prev-page';
  }

  if (key === 'ArrowRight' || key === ']') {
    event.preventDefault?.();
    h.nextPage();
    return 'next-page';
  }

  return null;
}

/* ==========================================================================
   啟動流程
   ========================================================================== */

async function bootstrap() {
  state.watchLater = loadWatchLaterStore();
  applyLang(state.lang, { persist: false, rerender: false });
  applyTheme(state.theme);
  glassTooltip.bind();
  fxEngine.bind();
  applyPerfMode(state.perfMode, { persist: false, showToast: false });
  bindSortableTable();
  bindDetailDialog();
  bindLuckyDialog();
  bindWatchLaterDialog();
  bindShortcutsDialog();
  bindControls();
  initAllGlassSelects();
  syncWatchLaterBadgeUi();

  // 解析網址列分享參數（?q=... / ?link=... / ?app=...），支援開頁直達查價
  const initialQuery = extractInitialQueryFromLocation(window.location?.search || '');
  let initialParsedLink = null;
  if (initialQuery) {
    initialParsedLink = applySearchInputValue(initialQuery, {
      canonicalize: Boolean(parsePastedGameLink(initialQuery)),
      showToast: false,
      scrollToTable: false,
      shouldFetch: false,
    });
  }

  try {
    await fetchMeta();
    await Promise.all([
      fetchGames({ scrollToTable: Boolean(initialParsedLink) }),
      refreshHighRatedShowcase(),
      refreshWatchLaterLivePrices(),
    ]);
    if (initialParsedLink) {
      glassToast.show(formatParsedLinkToastText(initialParsedLink), {
        icon: 'ig-icon-link',
        tone: 'emerald',
        durationMs: 2600,
      });
    }
  } catch (err) {
    showErrorBanner(err.message || t('err.initFailed'));
    renderEmptyTableState(
      isLocalHostEnvironment() ? t('err.initEmptyLocal') : t('err.initEmptyStatic')
    );
  }
}

if (typeof globalThis !== 'undefined' && globalThis.__IG_TEST_MODE__) {
  globalThis.__IG_STATIC_ENGINE__ = {
    DATA_ENGINE,
    CSV_COLUMNS,
    HIST_STATUS_CSV_LABELS,
    WATCH_LATER_STORAGE_KEY,
    WATCH_LATER_MAX_ITEMS,
    WATCH_LATER_NOTE_MAX_LEN,
    WATCH_LATER_CSV_COLUMNS,
    state,
    i18n: {
      SUPPORTED_LANGS,
      LANG_META,
      LANG_STORAGE_KEY,
      USER_REGION_STORAGE_KEY,
      MAJOR_REGIONS,
      TIMEZONE_TO_REGION,
      TAG_I18N,
      STEAM_REVIEW_I18N,
      MESSAGES,
      normalizeLang,
      detectLang,
      initLang,
      getLang,
      setLang,
      getIntlLocale,
      shouldPreferZhTitle,
      t,
      getRegionInfoByCountry,
      getRegionInfoByCurrency,
      getRegionName,
      getRegionShortName,
      getLocalizedCurrencyName,
      getLocalizedTagName,
      getLocalizedSteamReviewLabel,
      detectUserRegion,
      getSavedUserRegionSetting,
      saveUserRegionSetting,
      applyDomI18n,
    },
    initStaticEngineFromPayloads,
    staticQueryGames,
    staticGetGameDetail,
    staticPickLucky,
    buildStaticCsvString,
    expandCompactHistoryEntry,
    expandHistoryTimeline,
    buildPriceHistoryChartSpec,
    normalizeSearchText,
    computeValueScore,
    computePriceMetrics,
    staticQueryNeedsAllPrices,
    normalizeStaticQueryOptions,
    resolveHomePriceForGame,
    isCountryBannedForGame,
    formatDisplayTitle,
    hasDistinctZhTitle,
    formatHomeConverted,
    getHomeCurrencyCode,
    getHomeCountryCode,
    isLocalDisplayActive,
    applyLang,
    applyUserRegion,
    safeWatchLaterHttpUrl,
    sanitizeWatchLaterNote,
    sanitizeWatchLaterEntry,
    loadWatchLaterStore,
    saveWatchLaterStore,
    getWatchLaterIds,
    isInWatchLater,
    buildWatchLaterEntryFromGame,
    addWatchLaterItem,
    removeWatchLaterItem,
    updateWatchLaterNote,
    clearWatchLaterItems,
    computeWatchLaterDiff,
    computeWatchLaterSummary,
    exportWatchLaterJsonPayload,
    importWatchLaterJsonText,
    buildWatchLaterCsvString,
    GLASS_SELECT_IDS,
    GLASS_SELECT_SEARCH_THRESHOLD,
    buildGlassSelectEntriesFromSelect,
    filterGlassSelectEntries,
    buildGlassSelectTriggerModel,
    mountGlassSelect,
    refreshGlassSelect,
    refreshAllGlassSelects,
    initAllGlassSelects,
    closeAllGlassSelects,
    isEditableShortcutTarget,
    handleGlobalShortcutKeydown,
    handleGlobalLinkPaste,
    parsePastedGameLink,
    slugToKeywords,
    extractInitialQueryFromLocation,
    resolveStaticLinkQueryPlan,
    countStaticHiddenLinkMatches,
    hasOtherActiveFiltersBesidesQuery,
    formatParsedLinkChipLabel,
    applyPerfMode,
    PERF_MODE_STORAGE_KEY,
    getTableColumnLabels,
    syncTableCellColLabels,
    setMobileTopbarOpen,
    isTouchOnlyDevice,
  };
} else {
  bootstrap();
}
