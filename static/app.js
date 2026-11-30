/**
 * IndieGala 跨區比價儀表板 — 前端主模組（純原生 ES Module，零外部依賴）
 * 嚴格遵守：
 * - 無 innerHTML 拼接動態資料，全部以 createElement + textContent 建構 DOM
 * - 支援 Invoker Commands API (command="--sort") 並附 click fallback
 * - 支援 <dialog closedby="any"> 並附外圍 backdrop 點擊關閉 fallback
 * - 支援 color-scheme: light dark 與手動切換主題
 */

const STORAGE_KEYS = Object.freeze({
  theme: 'ig_price_theme',
  displayCurrency: 'ig_price_display_currency',
  mode: 'ig_price_mode',
  singleCurrency: 'ig_price_single_currency',
  selectedCurrencies: 'ig_price_selected_currencies',
  pageSize: 'ig_price_page_size',
});

const SORT_LABELS = Object.freeze({
  title: '遊戲資訊',
  usd_final: '美區實價',
  usd_discount_pct: '美區折扣',
  target_usd: '折合基準價',
  ratio: '佔美區 %',
  save_usd: '省下金額',
  twd_final: '台區實價',
});

const DEFAULT_DESC_SORTS = new Set(['save_usd', 'usd_discount_pct']);

const supportsInvokerCommands =
  typeof HTMLButtonElement !== 'undefined' &&
  'commandForElement' in HTMLButtonElement.prototype;

const supportsClosedBy =
  typeof HTMLDialogElement !== 'undefined' &&
  'closedBy' in HTMLDialogElement.prototype;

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
  const safeDecimals = Number.isInteger(decimals) && decimals >= 0 && decimals <= 6 ? decimals : 2;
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
   安全 DOM 建構與格式化工具（零 innerHTML）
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

function toFiniteNumber(val) {
  if (val === null || val === undefined || val === '') return null;
  const num = Number(val);
  return Number.isFinite(num) ? num : null;
}

function formatInt(val) {
  const num = toFiniteNumber(val);
  return num === null ? '—' : intFormatter.format(Math.round(num));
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
  if (num < 0.60) return 'badge-ratio badge-ratio-cyan';
  if (num < 0.85) return 'badge-ratio badge-ratio-amber';
  if (num <= 1.00) return 'badge-ratio badge-ratio-neutral';
  return 'badge-ratio badge-ratio-red';
}

function formatRatioPercent(ratio) {
  const num = toFiniteNumber(ratio);
  if (num === null) return '—';
  return `${(num * 100).toFixed(1)}%`;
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
        // 退回逗號切分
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
      detailText: '此商品有部分國家／地區禁售（RESTRICTED），請展開下方「禁售國家／地區代碼清單」確認可啟用地區。',
    };
  }
  const readable = SKU_LOCK_LABELS[code] || (code.endsWith('_SKU') ? `${code.replace(/_SKU$/, '')} 鎖區 SKU` : `鎖區提示（${code}）`);
  return {
    level: 'sku',
    badgeText: readable,
    detailText: `疑似特定區域鎖定版本（${readable}，代碼：${code}），購買與啟用前請務必確認帳號所在地區是否支援。`,
  };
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
    // 忽略隱私模式或配額限制
  }
}

/* ==========================================================================
   應用程式狀態與 DOM 參照
   ========================================================================== */

const state = {
  theme: readStorage(STORAGE_KEYS.theme, 'auto'),
  displayCurrency: readStorage(STORAGE_KEYS.displayCurrency, 'USD') === 'TWD' ? 'TWD' : 'USD',
  mode: readStorage(STORAGE_KEYS.mode, 'multi') === 'single' ? 'single' : 'multi',
  singleCurrency: (readStorage(STORAGE_KEYS.singleCurrency, 'UAH') || 'UAH').toUpperCase(),

  meta: null,
  currencies: [],
  currencyMap: new Map(),
  defaultSelectedSet: new Set(),
  selectedCurrencies: new Set(),
  vpnFilterText: '',

  filters: {
    q: '',
    maxRatio: '',
    minUsd: '',
    maxUsd: '',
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

  currentDetail: null,
  matrixFilter: 'major-stock',
  matrixSearch: '',
};

const dom = {
  metaTimestamps: document.getElementById('meta-timestamps'),
  fxRateValue: document.getElementById('fx-rate-value'),
  footerBuildInfo: document.getElementById('footer-build-info'),

  statTotalGames: document.getElementById('stat-total-games'),
  statTotalPrices: document.getElementById('stat-total-prices'),
  statMultiGames: document.getElementById('stat-multi-games'),
  statMultiRatio: document.getElementById('stat-multi-ratio'),
  statOnSale: document.getElementById('stat-on-sale'),
  statMatched: document.getElementById('stat-matched'),
  statModeHint: document.getElementById('stat-mode-hint'),

  displayCurrencyButtons: Array.from(document.querySelectorAll('[data-display-currency]')),
  themeButtons: Array.from(document.querySelectorAll('[data-theme-choice]')),

  tabMulti: document.getElementById('tab-multi'),
  tabSingle: document.getElementById('tab-single'),
  panelMulti: document.getElementById('panel-multi'),
  panelSingle: document.getElementById('panel-single'),
  multiSummaryBar: document.getElementById('multi-summary-bar'),
  currencySelectionSummary: document.getElementById('currency-selection-summary'),
  toggleVpnPanelBtn: document.getElementById('toggle-vpn-panel'),
  vpnDrawer: document.getElementById('vpn-drawer'),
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

  singleCurrencySelect: document.getElementById('single-currency-select'),
  singleQuickChips: Array.from(document.querySelectorAll('[data-single-currency]')),

  filterQ: document.getElementById('filter-q'),
  clearQBtn: document.getElementById('clear-q-btn'),
  ratioChips: Array.from(document.querySelectorAll('[data-max-ratio]')),
  filterMaxRatioPct: document.getElementById('filter-max-ratio-pct'),
  filterMinUsd: document.getElementById('filter-min-usd'),
  filterMaxUsd: document.getElementById('filter-max-usd'),
  usdChips: Array.from(document.querySelectorAll('[data-min-usd]')),

  filterOnSale: document.getElementById('filter-on-sale'),
  filterSteamOnly: document.getElementById('filter-steam-only'),
  filterTwOnly: document.getElementById('filter-tw-only'),
  filterExcludeLocked: document.getElementById('filter-exclude-locked'),
  filterExcludeThree: document.getElementById('filter-exclude-three'),

  resetFiltersBtn: document.getElementById('reset-filters-btn'),
  exportCsvBtn: document.getElementById('export-csv-btn'),

  resultRangeText: document.getElementById('result-range-text'),
  resultRangeTextBottom: document.getElementById('result-range-text-bottom'),
  tableLoadingPill: document.getElementById('table-loading-pill'),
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
  detailCloseBtn: document.getElementById('detail-close-btn'),
  detailCloseFooterBtn: document.getElementById('detail-close-footer-btn'),
  detailLoading: document.getElementById('detail-loading'),
  detailContent: document.getElementById('detail-content'),
  detailAlerts: document.getElementById('detail-alerts'),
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
};

/* ==========================================================================
   主題切換與顯示幣別切換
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
    dom.currencySelectionSummary.textContent = '未選擇任何幣別（請展開面板勾選）';
  } else if (isDefault) {
    dom.currencySelectionSummary.textContent = `預設主力區（${count} 區，不含 RUB）`;
  } else {
    dom.currencySelectionSummary.textContent = `自訂已選 ${count} 種幣別（${hasRub ? '含 RUB' : '不含 RUB'}）`;
  }

  dom.vpnEmptyWarning.hidden = count > 0;
  dom.presetAddRub.classList.toggle('is-active', hasRub);
  dom.presetAddRub.textContent = hasRub ? '已加入 RUB ✓' : '加入 RUB';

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
        title: tooltipParts.join('｜'),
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
    const suffix = cur.is_anomaly_fx ? ' [異常匯率]' : cur.currency === 'RUB' ? ' [預設排除]' : '';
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
  if (state.mode === 'multi') {
    dom.targetColLabel.textContent = '最低價區（當地價）';
    dom.statModeHint.textContent = isUsingDefaultSelection()
      ? '多區模式：預設主力區（不含 RUB）'
      : `多區模式：已選 ${state.selectedCurrencies.size} 種幣別`;
  } else {
    const info = state.currencyMap.get(state.singleCurrency);
    const label = info ? `${info.currency} ${info.name_zh || ''}`.trim() : state.singleCurrency;
    dom.targetColLabel.textContent = `${state.singleCurrency} 區（當地價）`;
    dom.statModeHint.textContent = `單區模式：${label}`;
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

  dom.panelMulti.hidden = !isMulti;
  dom.multiSummaryBar.hidden = !isMulti;
  dom.panelSingle.hidden = isMulti;

  dom.exportCsvBtn.disabled = isMulti && state.selectedCurrencies.size === 0;
  updateModeHintUi();

  if (shouldFetch) {
    state.page = 1;
    fetchGames();
  }
}

/* ==========================================================================
   查詢參數組裝與 API 請求
   ========================================================================== */

function buildFilterQueryParams({ includePagination = true } = {}) {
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
  if (state.filters.maxRatio !== '') {
    params.set('max_ratio', state.filters.maxRatio);
  }
  if (state.filters.minUsd !== '') {
    params.set('min_usd', state.filters.minUsd);
  }
  if (state.filters.maxUsd !== '') {
    params.set('max_usd', state.filters.maxUsd);
  }

  params.set('on_sale', state.filters.onSale ? '1' : '0');
  params.set('steam_only', state.filters.steamOnly ? '1' : '0');
  params.set('tw_only', state.filters.twOnly ? '1' : '0');
  params.set('exclude_locked_sku', state.filters.excludeLockedSku ? '1' : '0');
  params.set('exclude_three_currency', state.filters.excludeThreeCurrency ? '1' : '0');

  params.set('sort', state.sort);
  params.set('order', state.order);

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
    // 保持 HTTP 狀態文字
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
  const twdRate = toFiniteNumber(m.twd_rate);

  dom.statTotalGames.textContent = formatInt(totalGames);
  dom.statTotalPrices.textContent = `價格紀錄 ${formatInt(totalPrices)} 筆`;
  dom.statMultiGames.textContent = formatInt(multiGames);
  if (totalGames && totalGames > 0 && multiGames !== null) {
    dom.statMultiRatio.textContent = `佔全站 ${((multiGames / totalGames) * 100).toFixed(1)}%`;
  } else {
    dom.statMultiRatio.textContent = '佔全站 —%';
  }
  dom.statOnSale.textContent = formatInt(onSaleGames);

  dom.fxRateValue.textContent =
    twdRate && twdRate > 0 ? `1 USD ≈ ${twdRate.toFixed(2)} TWD` : '1 USD ≈ — TWD';

  const parts = [];
  if (m.fetched_at) parts.push(`抓庫：${formatTimestamp(m.fetched_at)}`);
  if (m.fx_updated_at) parts.push(`匯率：${formatTimestamp(m.fx_updated_at)}`);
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
    renderEmptyTableState('尚未勾選任何目標幣別，請於上方「自訂 VPN 國家面板」至少勾選 1 個幣別。');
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

  const params = buildFilterQueryParams({ includePagination: true });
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
   主比價表格渲染（零 innerHTML）
   ========================================================================== */

function renderEmptyTableState(message) {
  const row = el('tr', { className: 'state-row' }, el('td', { colspan: '9', text: message }));
  dom.priceTbody.replaceChildren(row);
}

function populateThumbnail(wrap, imageUrl, title) {
  const safeImg = safeHttpUrl(imageUrl);
  const fallbackText = (title || 'IG').trim().slice(0, 2).toUpperCase();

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
      wrap.replaceChildren(el('span', { className: 'game-thumb-fallback', text: fallbackText }));
    });
    wrap.replaceChildren(img);
  } else {
    wrap.replaceChildren(el('span', { className: 'game-thumb-fallback', text: fallbackText }));
  }
}

function buildThumbnailNode(imageUrl, title, wrapClass) {
  const wrap = el('div', { className: wrapClass });
  populateThumbnail(wrap, imageUrl, title);
  return wrap;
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
    const subUsd = isPositive ? `(${formatUsd(num)})` : isNegative ? `(+${formatUsd(Math.abs(num))})` : '($0.00)';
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
  if (!items || items.length === 0) {
    renderEmptyTableState('找不到符合目前篩選條件的遊戲，建議放寬比例上限或清除部分篩選條件。');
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

    // 1. 遊戲資訊欄
    const badges = [];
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
          title: lockInfo.detailText,
          text: lockInfo.badgeText,
        })
      );
    } else if (lockInfo.level === 'restricted') {
      badges.push(
        el('span', {
          className: 'badge badge-neutral',
          title: lockInfo.detailText,
          text: lockInfo.badgeText,
        })
      );
    }
    if (currencyCount !== null && currencyCount <= 3) {
      badges.push(
        el('span', {
          className: 'badge badge-neutral',
          title: '此商品僅收錄 3 種以下幣別，無獨立區域定價',
          text: '3 幣別',
        })
      );
    }

    const titleBtn = el('button', {
      type: 'button',
      className: 'game-title-btn',
      text: item.title || `(ID: ${item.id})`,
      title: item.title || '',
      onClick: () => openGameDetail(item.id),
    });

    const sublineItems = [];
    if (item.publisher) {
      sublineItems.push(
        el('span', { className: 'game-publisher', title: item.publisher, text: item.publisher })
      );
    }
    sublineItems.push(el('span', { className: 'num', text: `#${item.id}` }));

    const gameCell = el(
      'td',
      { className: 'col-game' },
      el(
        'div',
        { className: 'game-cell' },
        buildThumbnailNode(item.image_url, item.title, 'game-thumb-wrap'),
        el(
          'div',
          { className: 'game-meta' },
          titleBtn,
          el('div', { className: 'game-subline' }, ...sublineItems, ...badges)
        )
      )
    );

    // 2. 美區實價
    const usdChildren = [el('span', { className: 'price-main', text: formatUsd(usdFinal) })];
    if (usdBase !== null && usdFinal !== null && usdBase > usdFinal + 0.005) {
      usdChildren.push(el('span', { className: 'price-strike', text: formatUsd(usdBase) }));
    }
    const usdCell = el('td', { className: 'col-num' }, el('div', { className: 'price-stack num' }, ...usdChildren));

    // 3. 美區折扣
    const discountCell = el(
      'td',
      { className: 'col-num num' },
      discountPct > 0
        ? el('span', { className: 'badge badge-sale num', text: `-${Math.round(discountPct)}%` })
        : el('span', { className: 'price-sub', text: '—' })
    );

    // 4. 目標／最低價區（當地原價／折後價）
    const targetCode = item.target_currency || '—';
    const targetInfo = state.currencyMap.get(targetCode);
    const targetTitle = targetInfo ? `${targetCode} ${targetInfo.name_zh || ''}`.trim() : targetCode;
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
        el('span', { className: 'badge badge-currency', title: targetTitle, text: targetCode }),
        el('div', { className: 'price-stack price-stack-left' }, ...localPriceChildren)
      )
    );

    // 5. 折合基準價
    const baseCell = el('td', { className: 'col-num' }, buildBasePriceStack(item.target_usd));

    // 6. 佔美區 %
    const ratioCell = el(
      'td',
      { className: 'col-num' },
      el('span', {
        className: getRatioBadgeClass(item.ratio),
        text: formatRatioPercent(item.ratio),
      })
    );

    // 7. 省下金額
    const saveCell = el('td', { className: 'col-num' }, buildSavePriceStack(item.save_usd));

    // 8. 台區實價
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

    // 9. 操作按鈕
    const actionNodes = [
      el('button', {
        type: 'button',
        className: 'btn btn-secondary btn-xs',
        text: '詳情',
        onClick: () => openGameDetail(item.id),
      }),
    ];

    const storeHref = safeHttpUrl(item.link);
    if (storeHref) {
      actionNodes.push(
        el('a', {
          className: 'btn btn-ghost btn-xs',
          href: storeHref,
          target: '_blank',
          rel: 'noopener noreferrer',
          title: `前往 IndieGala 檢視 ${item.title || item.id}`,
          text: '商店 ↗',
        })
      );
    }

    const actionCell = el('td', { className: 'col-actions' }, el('div', { className: 'row-actions' }, ...actionNodes));

    fragment.append(
      el('tr', {}, gameCell, usdCell, discountCell, targetCell, baseCell, ratioCell, saveCell, twdCell, actionCell)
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
}

function handleSortByButton(buttonEl) {
  const sortKey = buttonEl.dataset.sortKey;
  if (!sortKey || !Object.prototype.hasOwnProperty.call(SORT_LABELS, sortKey)) return;

  if (state.sort === sortKey) {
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
  // 現代標準：監聽 Invoker Commands API 的 command 事件
  dom.priceTable.addEventListener('command', (event) => {
    if (event.command === '--sort' && event.source instanceof HTMLElement) {
      handleSortByButton(event.source);
    }
  });

  // Fallback：為不支援 commandForElement 的瀏覽器掛載 click 處理器
  if (!supportsInvokerCommands) {
    dom.priceTable.addEventListener('click', (event) => {
      const target = event.target instanceof Element ? event.target : null;
      const btn = target?.closest('button[command="--sort"][commandfor="price-table"]');
      if (btn instanceof HTMLElement) {
        handleSortByButton(btn);
      }
    });
  }

  updateTableAriaSort();
}

/* ==========================================================================
   原生詳情彈窗 (<dialog closedby="any"> + backdrop click fallback)
   ========================================================================== */

function bindDetailDialog() {
  // 不支援 Invoker Commands API 時為關閉按鈕補上 click fallback
  if (!supportsInvokerCommands) {
    const closeHandler = () => {
      if (dom.detailDialog.open) dom.detailDialog.close();
    };
    dom.detailCloseBtn.addEventListener('click', closeHandler);
    dom.detailCloseFooterBtn.addEventListener('click', closeHandler);
  }

  // 不支援 HTMLDialogElement.prototype.closedBy 時實作外圍 backdrop 點擊關閉 fallback
  if (!supportsClosedBy) {
    let pointerDownOnBackdrop = false;
    dom.detailDialog.addEventListener('pointerdown', (event) => {
      pointerDownOnBackdrop = event.target === dom.detailDialog;
    });
    dom.detailDialog.addEventListener('click', (event) => {
      if (pointerDownOnBackdrop && event.target === dom.detailDialog) {
        dom.detailDialog.close();
      }
      pointerDownOnBackdrop = false;
    });
  }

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
  dom.detailLoading.textContent = '正在讀取跨區完整報價…';
  dom.detailLoading.hidden = false;
  dom.detailContent.hidden = true;
  dom.detailStoreLink.hidden = true;

  if (!dom.detailDialog.open) {
    dom.detailDialog.showModal();
  }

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

  dom.detailTitle.textContent = detail.title || `遊戲 #${detail.id}`;

  const subtitleParts = [];
  if (detail.publisher) subtitleParts.push(`發行商：${detail.publisher}`);
  subtitleParts.push(`ID：${detail.id}`);
  if (detail.sku) subtitleParts.push(`SKU：${detail.sku}`);
  dom.detailSubtitle.textContent = subtitleParts.join(' ｜ ');

  populateThumbnail(dom.detailThumbWrap, detail.image_url, detail.title);

  // 頭部徽章
  const badgeNodes = [];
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
  dom.detailBadges.replaceChildren(...badgeNodes);

  // 商店連結
  const storeHref = safeHttpUrl(detail.link);
  if (storeHref) {
    dom.detailStoreLink.href = storeHref;
    dom.detailStoreLink.hidden = false;
  } else {
    dom.detailStoreLink.hidden = true;
  }

  // 提示警示區（3 幣別商品說明、鎖區提示、台灣禁售提醒）
  const alertNodes = [];
  const currencyCount = toFiniteNumber(detail.currency_count) ?? (detail.prices?.length || 0);
  if (currencyCount <= 3) {
    alertNodes.push(
      el('div', {
        className: 'alert-box alert-box-info',
        text: `此商品無獨立區域定價：僅收錄 ${currencyCount} 種基準幣別，跨區 VPN 通常無顯著價差。`,
      })
    );
  }
  const lockInfo = parseRegionLockHint(detail.region_lock_hint);
  if (lockInfo.level === 'sku') {
    alertNodes.push(
      el('div', {
        className: 'alert-box alert-box-danger',
        text: lockInfo.detailText,
      })
    );
  } else if (lockInfo.level === 'restricted') {
    alertNodes.push(
      el('div', {
        className: 'alert-box alert-box-warn',
        text: lockInfo.detailText,
      })
    );
  }
  if (!detail.tw_available) {
    alertNodes.push(
      el('div', {
        className: 'alert-box alert-box-danger',
        text: '台灣地區（TW）目前列於無庫存或禁售名單，請留意 Key 啟用限制。',
      })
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
  const inStockPrices = prices.filter((p) => Boolean(p.stock_available) && toFiniteNumber(p.final_usd) !== null);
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
  const stockRegions = Array.isArray(detail.region_stock_available) ? detail.region_stock_available : [];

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

  // 依折合 USD 由低到高排序（有效 USD 優先，再排缺漏匯率）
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
        el('td', { colspan: '6', text: '目前篩選條件下無符合的區域報價，可切換「全部有庫存幣別」或「含無庫存禁售區」。' })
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
   篩選互動與 CSV 匯出
   ========================================================================== */

function syncRatioChipActive(ratioStr) {
  let matchedChip = false;
  for (const chip of dom.ratioChips) {
    const active = chip.dataset.maxRatio === ratioStr;
    chip.classList.toggle('is-active', active);
    if (active) matchedChip = true;
  }
  return matchedChip;
}

function syncUsdChipActive(minUsdStr, maxUsdStr) {
  for (const chip of dom.usdChips) {
    const active = maxUsdStr === '' && chip.dataset.minUsd === minUsdStr;
    chip.classList.toggle('is-active', active);
  }
}

function resetAllFilters() {
  state.filters.q = '';
  state.filters.maxRatio = '';
  state.filters.minUsd = '';
  state.filters.maxUsd = '';
  state.filters.onSale = false;
  state.filters.steamOnly = false;
  state.filters.twOnly = false;
  state.filters.excludeLockedSku = false;
  state.filters.excludeThreeCurrency = false;

  dom.filterQ.value = '';
  dom.clearQBtn.hidden = true;
  dom.filterMaxRatioPct.value = '';
  syncRatioChipActive('');
  dom.filterMinUsd.value = '';
  dom.filterMaxUsd.value = '';
  syncUsdChipActive('', '');

  dom.filterOnSale.checked = false;
  dom.filterSteamOnly.checked = false;
  dom.filterTwOnly.checked = false;
  dom.filterExcludeLocked.checked = false;
  dom.filterExcludeThree.checked = false;

  state.page = 1;
  fetchGames();
}

function triggerCsvExport() {
  if (state.mode === 'multi' && state.selectedCurrencies.size === 0) return;
  const params = buildFilterQueryParams({ includePagination: false });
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
  // 主題與基準幣別切換
  for (const btn of dom.themeButtons) {
    btn.addEventListener('click', () => applyTheme(btn.dataset.themeChoice));
  }
  for (const btn of dom.displayCurrencyButtons) {
    btn.addEventListener('click', () => applyDisplayCurrency(btn.dataset.displayCurrency));
  }

  // 模式切換
  dom.tabMulti.addEventListener('click', () => applyMode('multi', true));
  dom.tabSingle.addEventListener('click', () => applyMode('single', true));

  // 自訂 VPN 面板折疊
  dom.toggleVpnPanelBtn.addEventListener('click', () => {
    const willOpen = dom.vpnDrawer.hidden;
    dom.vpnDrawer.hidden = !willOpen;
    dom.toggleVpnPanelBtn.setAttribute('aria-expanded', String(willOpen));
    dom.toggleVpnPanelBtn.textContent = willOpen ? '收合 VPN 國家面板' : '自訂 VPN 國家面板';
  });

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

  // 關鍵字搜尋（300ms debounce）
  const debouncedSearch = debounce(() => {
    state.filters.q = dom.filterQ.value;
    state.page = 1;
    fetchGames();
  }, 300);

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

  // 佔美區比例上限快捷與自訂百分比
  for (const chip of dom.ratioChips) {
    chip.addEventListener('click', () => {
      const ratioVal = chip.dataset.maxRatio ?? '';
      state.filters.maxRatio = ratioVal;
      dom.filterMaxRatioPct.value = '';
      syncRatioChipActive(ratioVal);
      state.page = 1;
      fetchGames();
    });
  }

  const debouncedRatioInput = debounce(() => {
    const raw = dom.filterMaxRatioPct.value.trim();
    if (raw === '') {
      state.filters.maxRatio = '';
      syncRatioChipActive('');
    } else {
      const pct = Number(raw);
      if (Number.isFinite(pct) && pct > 0) {
        const ratio = (pct / 100).toFixed(4).replace(/0+$/, '').replace(/\.$/, '');
        const twoDec = (pct / 100).toFixed(2);
        state.filters.maxRatio = ratio;
        syncRatioChipActive(twoDec);
      }
    }
    state.page = 1;
    fetchGames();
  }, 300);

  dom.filterMaxRatioPct.addEventListener('input', debouncedRatioInput);

  // 美區實價下限／上限與快捷晶片
  const debouncedUsdRange = debounce(() => {
    const minVal = dom.filterMinUsd.value.trim();
    const maxVal = dom.filterMaxUsd.value.trim();
    state.filters.minUsd = minVal !== '' && Number(minVal) >= 0 ? minVal : '';
    state.filters.maxUsd = maxVal !== '' && Number(maxVal) >= 0 ? maxVal : '';
    syncUsdChipActive(state.filters.minUsd, state.filters.maxUsd);
    state.page = 1;
    fetchGames();
  }, 300);

  dom.filterMinUsd.addEventListener('input', debouncedUsdRange);
  dom.filterMaxUsd.addEventListener('input', debouncedUsdRange);

  for (const chip of dom.usdChips) {
    chip.addEventListener('click', () => {
      const minVal = chip.dataset.minUsd ?? '';
      state.filters.minUsd = minVal;
      state.filters.maxUsd = '';
      dom.filterMinUsd.value = minVal;
      dom.filterMaxUsd.value = '';
      syncUsdChipActive(minVal, '');
      state.page = 1;
      fetchGames();
    });
  }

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
      state.page = 1;
      fetchGames();
    });
  }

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
    if (dom.detailDialog.open) return;
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    event.preventDefault();
    dom.filterQ.focus();
  });
}

/* ==========================================================================
   啟動流程
   ========================================================================== */

async function bootstrap() {
  applyTheme(state.theme);
  bindSortableTable();
  bindDetailDialog();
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
