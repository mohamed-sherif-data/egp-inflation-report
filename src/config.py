"""Single source of truth for the report: window, universe, sectors, design tokens.

Every number that reaches the report is computed from the snapshot written by
``src.fetch``; nothing here is a result, only configuration.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
LATEST_DIR = RAW_DIR / "latest"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUT_DIR = ROOT / "output"
ASSETS_DIR = ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"

# --- Analysis window -------------------------------------------------------
# The window ends at the last month with an official monthly CPI reading
# (IMF/CPI, Egypt, 2025-06). Prices are cut to the same month so that nominal
# and real figures describe exactly the same period.
WINDOW_START = "2020-06-30"
WINDOW_END = "2025-06-30"
FETCH_START = "2020-05-01"
FETCH_END = "2026-11-27"

# A second, clearly separated window: what happened after the CPI cut-off.
POST_START = "2025-07-01"
POST_END = "2026-11-26"

INITIAL_AMOUNT = 100_000  # EGP

# --- Universe --------------------------------------------------------------
# Top 30 EGX companies by market capitalisation (TradingView scanner snapshot)
# that also have a complete daily price history on Yahoo Finance for the whole
# window. Selection rules live in ``src.fetch.select_universe``.
SECTORS: dict[str, str] = {
    "banks": "البنوك",
    "finance": "الخدمات المالية",
    "realestate": "العقارات",
    "food": "الأغذية والمشروبات",
    "chem": "الأسمدة والكيماويات",
    "cement": "الأسمنت ومواد البناء",
    "industry": "الصناعة",
    "telecom": "الاتصالات",
    "logistics": "النقل واللوجستيات",
    "tech": "التكنولوجيا",
    "pharma": "الأدوية",
}

# ticker, Arabic name, English name (as listed), sector key
UNIVERSE: list[tuple[str, str, str, str]] = [
    ("COMI", "البنك التجاري الدولي - مصر", "Commercial International Bank (CIB)", "banks"),
    ("SWDY", "السويدي إليكتريك", "El Sewedy Electric", "industry"),
    ("ETEL", "المصرية للاتصالات", "Telecom Egypt", "telecom"),
    ("TMGH", "مجموعة طلعت مصطفى القابضة", "Talaat Moustafa Group", "realestate"),
    ("EGAL", "مصر للألومنيوم", "Egypt Aluminum", "industry"),
    ("HDBK", "بنك الإسكان والتعمير", "Housing & Development Bank", "banks"),
    ("MFPC", "موبكو", "MOPCO", "chem"),
    ("EAST", "إيسترن كومباني", "Eastern Company", "food"),
    ("ALCN", "الإسكندرية للحاويات", "Alexandria Containers & Goods", "logistics"),
    ("ABUK", "أبو قير للأسمدة", "Abou Kir Fertilizers", "chem"),
    ("ADIB", "مصرف أبو ظبي الإسلامي - مصر", "ADIB Egypt", "banks"),
    ("EMFD", "إعمار مصر", "Emaar Misr", "realestate"),
    ("FWRY", "فوري", "Fawry", "tech"),
    ("CANA", "بنك قناة السويس", "Suez Canal Bank", "banks"),
    ("EFID", "إيديتا", "Edita Food Industries", "food"),
    ("ORHD", "أوراسكوم للتنمية مصر", "Orascom Development Egypt", "realestate"),
    ("HRHO", "إي إف جي القابضة", "EFG Holding", "finance"),
    ("PHDC", "بالم هيلز", "Palm Hills Development", "realestate"),
    ("FAIT", "بنك فيصل الإسلامي", "Faisal Islamic Bank", "banks"),
    ("JUFO", "جهينة", "Juhayna Food Industries", "food"),
    ("BIOC", "جلاكسو سميث كلاين", "GlaxoSmithKline", "pharma"),
    ("OCDI", "سوديك", "SODIC", "realestate"),
    ("CIEB", "كريدي أجريكول مصر", "Credit Agricole Egypt", "banks"),
    ("EXPA", "بنك التنمية الصادرات", "Export Development Bank", "banks"),
    ("RAYA", "راية القابضة", "Raya Holding", "tech"),
    ("HELI", "هليوبوليس للإسكان", "Heliopolis Housing", "realestate"),
    ("ARCC", "الأسمنت العربية", "Arabian Cement", "cement"),
    ("GBCO", "جي بي كوربوريشن", "GB Corp", "industry"),
    ("IRON", "الحديد والصلب المصرية", "Egyptian Iron & Steel", "industry"),
    ("BTFH", "بلتون القابضة", "Beltone Holding", "finance"),
]

UNIVERSE_TICKERS: list[str] = [ticker for ticker, *_ in UNIVERSE]

# Documented exclusions: large caps that failed a hard data rule.
EXCLUSIONS: list[tuple[str, str, str]] = [
    ("QNBE", "قطر الوطني", "لا تتوفر سلسلة أسعار على Yahoo"),
    ("BQDC", "بنك القاهرة", "لا تتوفر سلسلة أسعار على Yahoo"),
    ("ORAS", "أوراسكوم للإنشاء", "الإدراج يبدأ في أغسطس 2021 — لا تغطية كاملة"),
    ("EFIH", "إي فاينانس", "الإدراج يبدأ في أكتوبر 2021 — لا تغطية كاملة"),
    ("GPPL", "جولدن بيراميدز بلازا", "السعر مثبّت عند القيمة الاسمية — بيانات غير صالحة"),
    ("SCTS", "سيوستس", "سيولة شبه معدومة (أقل من 500 سهم يوميًا)"),
    ("FAITA", "بنك فيصل الإسلامي (شريحة أخرى)", "سعر مثبّت عند القيمة الاسمية — تكرار للسهم"),
    ("FERC", "فيرتشِم", "سيولة شبه معدومة (أقل من 100 سهم يوميًا)"),
    ("SCEM", "أسمنت سيناء", "سيولة منخفضة (أقل من 20 ألف سهم يوميًا)"),
]

# --- Benchmarks ------------------------------------------------------------
BENCHMARKS: list[tuple[str, str, str]] = [
    ("gold", "الذهب", "GC=F"),
    ("usd", "الدولار", "EGP=X"),
    ("sp500", "S&P 500", "SPY"),
]

# --- Design tokens ---------------------------------------------------------
COLORS = {
    "paper": "#F5F1E7",
    "paper_deep": "#EDE7D9",
    "ink": "#111C1A",
    "ink_soft": "#3C4A46",
    "muted": "#7A7768",
    "rule": "#D6CFBE",
    "green": "#0F4438",
    "green_soft": "#3F6E5E",
    "copper": "#A9762F",
    "copper_soft": "#C9A66B",
    "red": "#8E2B2B",
    "gold": "#B8860B",
}

ASSET_COLORS = {
    "stocks": COLORS["green"],
    "gold": COLORS["copper"],
    "usd": COLORS["ink_soft"],
    "sp500": COLORS["green_soft"],
    "cpi": COLORS["red"],
    "cash": COLORS["muted"],
}

ASSET_SHORT = {
    "stocks": "الأسهم",
    "gold": "الذهب",
    "usd": "الدولار",
    "sp500": "S&P 500",
    "cpi": "التضخم",
    "cash": "النقد",
}

ASSET_LABELS = {
    "stocks": "سلة أسهم البورصة",
    "gold": "الذهب",
    "usd": "الدولار",
    "sp500": "S&P 500",
    "cpi": "التضخم",
    "cash": "الجنيه في الدرج",
}
