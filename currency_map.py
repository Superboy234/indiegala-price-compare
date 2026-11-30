"""IndieGala RSS 全部 109 種幣別元資料與地區可用性判斷模組。"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

# 主力 VPN 區（tier='major'），共 37 種；其中 RUB 依規則預設不勾選 (default_selected=False)
MAJOR_CURRENCIES: frozenset[str] = frozenset(
    {
        "USD",
        "EUR",
        "GBP",
        "TWD",
        "JPY",
        "KRW",
        "HKD",
        "CNY",
        "UAH",
        "TRY",
        "ARS",
        "BRL",
        "MXN",
        "CLP",
        "COP",
        "PEN",
        "UYU",
        "INR",
        "IDR",
        "VND",
        "THB",
        "PHP",
        "MYR",
        "SGD",
        "PLN",
        "KZT",
        "ZAR",
        "AUD",
        "CAD",
        "NZD",
        "NOK",
        "SEK",
        "CHF",
        "SAR",
        "AED",
        "ILS",
        "RUB",
    }
)

# 高風險／匯率失真／廢止幣別（is_anomaly_fx=True 且 default_selected=False）
ANOMALY_FX_CURRENCIES: frozenset[str] = frozenset(
    {
        "IRR",
        "LBP",
        "SDG",
        "YER",
        "AFN",
        "ZMK",
        "SYP",
        "IQD",
        "LYD",
        "MMK",
        "UZS",
    }
)

# 預設不勾選的主力幣別（使用者明確指定排除 RUB，仍保留於資料庫與選單可供手動勾選）
EXCLUDED_DEFAULT_MAJOR: frozenset[str] = frozenset({"RUB"})

# 歐元區 20 國 ISO 3166-1 alpha-2 大寫國碼
EUROZONE_COUNTRIES: list[str] = [
    "DE",
    "FR",
    "IT",
    "ES",
    "NL",
    "AT",
    "BE",
    "FI",
    "IE",
    "PT",
    "GR",
    "SK",
    "SI",
    "EE",
    "LV",
    "LT",
    "LU",
    "CY",
    "MT",
    "HR",
]

# 中非法郎區 6 國
XAF_COUNTRIES: list[str] = ["CM", "CF", "TD", "CG", "GQ", "GA"]

# 西非法郎區 8 國
XOF_COUNTRIES: list[str] = ["BJ", "BF", "CI", "GW", "ML", "NE", "SN", "TG"]

# IndieGala RSS 全部 109 種幣別完整定義
# 欄位：name_zh, country_codes, default_symbol, default_decimals
_RAW_CURRENCIES: dict[str, tuple[str, list[str], str, int]] = {
    "AED": ("阿聯酋迪拉姆", ["AE"], "AED", 2),
    "AFN": ("阿富汗尼", ["AF"], "Af", 0),
    "ALL": ("阿爾巴尼亞列克", ["AL"], "ALL", 0),
    "AMD": ("亞美尼亞德拉姆", ["AM"], "AMD", 0),
    "ARS": ("阿根廷披索", ["AR"], "AR$", 2),
    "AUD": ("澳幣", ["AU"], "AU$", 2),
    "AZN": ("亞塞拜然馬納特", ["AZ"], "man.", 2),
    "BAM": ("波士尼亞馬克", ["BA"], "KM", 2),
    "BDT": ("孟加拉塔卡", ["BD"], "Tk", 2),
    "BHD": ("巴林第納爾", ["BH"], "BD", 3),
    "BIF": ("蒲隆地法郎", ["BI"], "FBu", 0),
    "BND": ("汶萊元", ["BN"], "BN$", 2),
    "BOB": ("玻利維亞諾", ["BO"], "Bs", 2),
    "BRL": ("巴西雷亞爾", ["BR"], "R$", 2),
    "BWP": ("波札那普拉", ["BW"], "BWP", 2),
    "BZD": ("貝里斯元", ["BZ"], "BZ$", 2),
    "CAD": ("加拿大元", ["CA"], "C$", 2),
    "CDF": ("剛果法郎", ["CD"], "CDF", 2),
    "CHF": ("瑞士法郎", ["CH"], "CHF", 2),
    "CLP": ("智利披索", ["CL"], "CL$", 0),
    "CNY": ("人民幣", ["CN"], "CN¥", 2),
    "COP": ("哥倫比亞披索", ["CO"], "CO$", 0),
    "CRC": ("哥斯大黎加科朗", ["CR"], "₡", 0),
    "CVE": ("維德角埃斯庫多", ["CV"], "CV$", 2),
    "CZK": ("捷克克朗", ["CZ"], "Kč", 2),
    "DJF": ("吉布地法郎", ["DJ"], "Fdj", 0),
    "DKK": ("丹麥克朗", ["DK"], "Dkr", 2),
    "DOP": ("多明尼加披索", ["DO"], "RD$", 2),
    "DZD": ("阿爾及利亞第納爾", ["DZ"], "DA", 2),
    "EGP": ("埃及鎊", ["EG"], "EGP", 2),
    "ERN": ("厄利垂亞納克法", ["ER"], "Nfk", 2),
    "ETB": ("衣索比亞比爾", ["ET"], "Br", 2),
    "EUR": ("歐元", list(EUROZONE_COUNTRIES), "€", 2),
    "GBP": ("英鎊", ["GB"], "£", 2),
    "GEL": ("喬治亞拉里", ["GE"], "GEL", 2),
    "GHS": ("迦納塞地", ["GH"], "GH₵", 2),
    "GNF": ("幾內亞法郎", ["GN"], "FG", 0),
    "GTQ": ("瓜地馬拉格查爾", ["GT"], "GTQ", 2),
    "HKD": ("港幣", ["HK"], "HK$", 2),
    "HNL": ("宏都拉斯倫皮拉", ["HN"], "HNL", 2),
    "HUF": ("匈牙利福林", ["HU"], "Ft", 0),
    "IDR": ("印尼盾", ["ID"], "Rp", 0),
    "ILS": ("以色列新謝克爾", ["IL"], "₪", 2),
    "INR": ("印度盧比", ["IN"], "Rs", 2),
    "IQD": ("伊拉克第納爾", ["IQ"], "IQD", 0),
    "IRR": ("伊朗里亞爾", ["IR"], "IRR", 0),
    "ISK": ("冰島克朗", ["IS"], "Ikr", 0),
    "JMD": ("牙買加元", ["JM"], "J$", 2),
    "JOD": ("約旦第納爾", ["JO"], "JD", 3),
    "JPY": ("日圓", ["JP"], "¥", 0),
    "KES": ("肯亞先令", ["KE"], "Ksh", 2),
    "KHR": ("柬埔寨瑞爾", ["KH"], "KHR", 2),
    "KMF": ("葛摩法郎", ["KM"], "CF", 0),
    "KRW": ("韓元", ["KR"], "₩", 0),
    "KWD": ("科威特第納爾", ["KW"], "KD", 3),
    "KZT": ("哈薩克堅戈", ["KZ"], "KZT", 2),
    "LBP": ("黎巴嫩鎊", ["LB"], "LB£", 0),
    "LKR": ("斯里蘭卡盧比", ["LK"], "SLRs", 2),
    "LYD": ("利比亞第納爾", ["LY"], "LD", 3),
    "MAD": ("摩洛哥迪拉姆", ["MA"], "MAD", 2),
    "MDL": ("摩爾多瓦列伊", ["MD"], "MDL", 2),
    "MGA": ("馬達加斯加阿里亞里", ["MG"], "MGA", 0),
    "MKD": ("北馬其頓代納爾", ["MK"], "MKD", 2),
    "MMK": ("緬甸元", ["MM"], "MMK", 0),
    "MOP": ("澳門元", ["MO"], "MOP$", 2),
    "MUR": ("模里西斯盧比", ["MU"], "MURs", 0),
    "MXN": ("墨西哥披索", ["MX"], "MX$", 2),
    "MYR": ("馬來西亞令吉", ["MY"], "RM", 2),
    "MZN": ("莫三比克梅蒂卡爾", ["MZ"], "MTn", 2),
    "NAD": ("納米比亞元", ["NA"], "N$", 2),
    "NGN": ("奈及利亞奈拉", ["NG"], "₦", 2),
    "NIO": ("尼加拉瓜科多巴", ["NI"], "C$", 2),
    "NOK": ("挪威克朗", ["NO"], "Nkr", 2),
    "NPR": ("尼泊爾盧比", ["NP"], "NPRs", 2),
    "NZD": ("紐西蘭元", ["NZ"], "NZ$", 2),
    "OMR": ("阿曼里亞爾", ["OM"], "OMR", 3),
    "PAB": ("巴拿馬巴波亞", ["PA"], "B/.", 2),
    "PEN": ("秘魯索爾", ["PE"], "S/.", 2),
    "PHP": ("菲律賓披索", ["PH"], "₱", 2),
    "PKR": ("巴基斯坦盧比", ["PK"], "PKRs", 0),
    "PLN": ("波蘭茲羅提", ["PL"], "zł", 2),
    "PYG": ("巴拉圭瓜拉尼", ["PY"], "₲", 0),
    "QAR": ("卡達里亞爾", ["QA"], "QR", 2),
    "RON": ("羅馬尼亞列伊", ["RO"], "RON", 2),
    "RSD": ("塞爾維亞第納爾", ["RS"], "din.", 0),
    "RUB": ("俄羅斯盧布", ["RU"], "₽", 2),
    "RWF": ("盧安達法郎", ["RW"], "RWF", 0),
    "SAR": ("沙烏地里亞爾", ["SA"], "SR", 2),
    "SDG": ("蘇丹鎊", ["SD"], "SDG", 2),
    "SEK": ("瑞典克朗", ["SE"], "Skr", 2),
    "SGD": ("新加坡元", ["SG"], "S$", 2),
    "SOS": ("索馬利亞先令", ["SO"], "Ssh", 0),
    "THB": ("泰銖", ["TH"], "฿", 2),
    "TND": ("突尼西亞第納爾", ["TN"], "DT", 3),
    "TRY": ("土耳其里拉", ["TR"], "TL", 2),
    "TTD": ("千里達及托巴哥元", ["TT"], "TT$", 2),
    "TWD": ("新台幣", ["TW"], "NT$", 0),
    "TZS": ("坦尚尼亞先令", ["TZ"], "TSh", 2),
    "UAH": ("烏克蘭赫里夫納", ["UA"], "₴", 2),
    "UGX": ("烏干達先令", ["UG"], "USh", 0),
    "USD": ("美元", ["US"], "$", 2),
    "UYU": ("烏拉圭披索", ["UY"], "$U", 2),
    "UZS": ("烏茲別克索姆", ["UZ"], "UZS", 0),
    "VND": ("越南盾", ["VN"], "₫", 0),
    "XAF": ("中非法郎", list(XAF_COUNTRIES), "FCFA", 0),
    "XOF": ("西非法郎", list(XOF_COUNTRIES), "CFA", 0),
    "YER": ("葉門里亞爾", ["YE"], "YR", 0),
    "ZAR": ("南非蘭特", ["ZA"], "R", 2),
    "ZMK": ("尚比亞克瓦查（已廢止）", ["ZM"], "ZK", 0),
}


def _build_currency_map() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for code, (name_zh, country_codes, symbol, decimals) in _RAW_CURRENCIES.items():
        tier = "major" if code in MAJOR_CURRENCIES else "other"
        is_anomaly = code in ANOMALY_FX_CURRENCIES
        default_selected = (
            tier == "major"
            and not is_anomaly
            and code not in EXCLUDED_DEFAULT_MAJOR
        )
        result[code] = {
            "currency": code,
            "name_zh": name_zh,
            "country_codes": list(country_codes),
            "tier": tier,
            "default_selected": default_selected,
            "is_anomaly_fx": is_anomaly,
            "symbol": symbol,
            "decimals": decimals,
        }
    return result


CURRENCY_MAP: dict[str, dict[str, Any]] = _build_currency_map()

DEFAULT_SELECTED_CURRENCIES: frozenset[str] = frozenset(
    code for code, info in CURRENCY_MAP.items() if info["default_selected"]
)


def get_currency_info(currency: str) -> dict[str, Any]:
    """取得幣別元資料；若遇未收錄幣別則回傳安全預設值。"""
    code = (currency or "").strip().upper()
    info = CURRENCY_MAP.get(code)
    if info is not None:
        return {
            **info,
            "country_codes": list(info["country_codes"]),
        }
    is_anomaly = code in ANOMALY_FX_CURRENCIES
    return {
        "currency": code,
        "name_zh": code,
        "country_codes": [],
        "tier": "other",
        "default_selected": False,
        "is_anomaly_fx": is_anomaly,
        "symbol": code,
        "decimals": 2,
    }


def is_currency_available(
    currency: str,
    stock_regions: Iterable[str],
    banned_regions: Iterable[str],
) -> bool:
    """判斷該幣別對應的國家中，是否至少有一國在 stock_regions 且不在 banned_regions。"""
    code = (currency or "").strip().upper()
    info = CURRENCY_MAP.get(code)
    if info is None:
        return False
    country_codes = info["country_codes"]
    if not country_codes:
        return False

    stock_set = (
        stock_regions
        if isinstance(stock_regions, (set, frozenset))
        else {r.strip().upper() for r in stock_regions if r and r.strip()}
    )
    if not stock_set:
        return False

    banned_set = (
        banned_regions
        if isinstance(banned_regions, (set, frozenset))
        else {r.strip().upper() for r in banned_regions if r and r.strip()}
    )

    for cc in country_codes:
        if cc in stock_set and cc not in banned_set:
            return True
    return False
