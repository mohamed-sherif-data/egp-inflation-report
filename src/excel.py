"""Excel companion to the report: the same numbers, in a file a client can filter."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from . import config

GREEN = "0F4438"
PAPER = "F5F1E7"
RULE = "D6CFBE"
COPPER = "A9762F"

HEADER_FILL = PatternFill("solid", fgColor=GREEN)
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color=GREEN)
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Calibri", size=11, color="111C1A")
NOTE_FONT = Font(name="Calibri", size=10, italic=True, color="7A7768")
THIN = Side(style="thin", color=RULE)
BORDER = Border(bottom=THIN)


def _pct(value: float) -> str:
    return f"{value * 100:+.1f}%"


def _sheet(wb, name: str, title: str, subtitle: str) -> Worksheet:
    ws = wb.create_sheet(name)
    ws.sheet_view.rightToLeft = True
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A2"] = subtitle
    ws["A2"].font = NOTE_FONT
    ws.sheet_view.showGridLines = False
    return ws


def _table(ws: Worksheet, frame: pd.DataFrame, start_row: int = 4, *, pct_cols=(), money_cols=(), widths=None):
    for j, column in enumerate(frame.columns, start=1):
        cell = ws.cell(row=start_row, column=j, value=str(column))
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    for i, (_, row) in enumerate(frame.iterrows(), start=start_row + 1):
        for j, column in enumerate(frame.columns, start=1):
            value = row[column]
            cell = ws.cell(row=i, column=j)
            if isinstance(value, float):
                if column in pct_cols:
                    cell.value = value
                    cell.number_format = "+0.0%;-0.0%"
                elif column in money_cols:
                    cell.value = value
                    cell.number_format = "#,##0"
                else:
                    cell.value = round(value, 4)
                    cell.number_format = "#,##0.00"
            else:
                cell.value = value
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="right", vertical="center")
    for j, column in enumerate(frame.columns, start=1):
        letter = get_column_letter(j)
        if widths and column in widths:
            ws.column_dimensions[letter].width = widths[column]
        else:
            sample = frame[column].astype(str).str.len().max() if len(frame) else 10
            ws.column_dimensions[letter].width = min(max(12, int(sample) + 4), 44)
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    return start_row + len(frame) + 2


def build(results: dict, target: Path) -> Path:
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    summary = results["summary"]
    meta = results["snapshot"].meta

    # --- Summary -----------------------------------------------------------
    ws = _sheet(
        wb,
        "الملخص",
        "أين تذهب الفلوس؟ — ملخص تنفيذي",
        f"نافذة التحليل: {summary['window'][0]} إلى {summary['window'][1]} · "
        f"{summary['months']} شهرًا · رأس المال الافتراضي {summary['initial_amount']:,} جنيه",
    )
    rows = [
        ("التضخم التراكمي", _pct(summary["inflation_total"])),
        ("ما تبقّى من القوة الشرائية للجنيه", f"{summary['pound_buying_power_left'] * 100:.1f}%"),
        ("تراجع الجنيه مقابل الدولار", _pct(summary["egp_vs_usd_drop"])),
        ("100 ألف في أسهم البورصة (اسمي)", f"{results['metrics'].loc['stocks', 'nominal_value']:,.0f}"),
        ("100 ألف في أسهم البورصة (بعد التضخم)", f"{summary['stocks_real_value']:,.0f}"),
        ("100 ألف في الذهب (بعد التضخم)", f"{summary['gold_real_value']:,.0f}"),
        ("عدد الأشهر التي تفوّقت فيها الأسهم على التضخم",
         f"{summary['months_stocks_beat_inflation']} من {summary['months']}"),
        ("أفضل شركة", f"{summary['best_stock']}"),
        ("أضعف شركة", f"{summary['worst_stock']}"),
        ("أقوى قطاع (متوسط)", summary["best_sector"]),
        ("أضعف قطاع (متوسط)", summary["worst_sector"]),
        ("ارتباط الأسهم بالذهب", f"{summary['corr_stocks_gold']:+.2f}"),
        ("ارتباط الأسهم بالدولار", f"{summary['corr_stocks_usd']:+.2f}"),
    ]
    ws["A4"] = "المؤشر"
    ws["B4"] = "القيمة"
    for cell in (ws["A4"], ws["B4"]):
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    for i, (label, value) in enumerate(rows, start=5):
        ws.cell(row=i, column=1, value=label).font = BODY_FONT
        ws.cell(row=i, column=2, value=value).font = BODY_FONT
        ws.cell(row=i, column=1).border = BORDER
        ws.cell(row=i, column=2).border = BORDER
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 30

    # --- Assets ------------------------------------------------------------
    metrics = results["metrics"].copy()
    metrics = metrics[["label", "nominal_value", "real_index", "cagr", "real_cagr", "vol", "max_dd", "sharpe"]]
    metrics["real_value"] = metrics["real_index"] / 100 * config.INITIAL_AMOUNT
    metrics = metrics[["label", "nominal_value", "real_value", "cagr", "real_cagr", "vol", "max_dd", "sharpe"]]
    metrics.columns = ["الأصل", "قيمة 100 ألف (اسمي)", "بعد التضخم", "عائد سنوي اسمي",
                       "عائد سنوي حقيقي", "تقلّب سنوي", "أسوأ هبوط", "شارب"]
    ws = _sheet(wb, "الأصول", "مقارنة الأصول", "كل الأرقام شهرية ومحسوبة من لقطة البيانات المحفوظة")
    _table(ws, metrics.reset_index(drop=True), pct_cols={"عائد سنوي اسمي", "عائد سنوي حقيقي", "تقلّب سنوي", "أسوأ هبوط"},
           money_cols={"قيمة 100 ألف (اسمي)", "بعد التضخم"})

    # --- Stocks ------------------------------------------------------------
    stocks = results["stocks"].sort_values("total_return", ascending=False).copy()
    stocks = stocks[["name_ar", "name_en", "sector_ar", "market_cap", "total_return", "real_cagr", "vol", "max_dd", "end_value"]]
    stocks.columns = ["الشركة", "الاسم بالإنجليزية", "القطاع", "القيمة السوقية", "العائد الكلي",
                      "عائد حقيقي سنوي", "تقلّب", "أسوأ هبوط", "قيمة 100 ألف"]
    ws = _sheet(wb, "الأسهم", "الأسهم الثلاثون", "مرتّبة بالعائد الكلي داخل النافذة")
    _table(ws, stocks.reset_index(drop=True),
           pct_cols={"العائد الكلي", "عائد حقيقي سنوي", "تقلّب", "أسوأ هبوط"},
           money_cols={"قيمة 100 ألف"}, widths={"الشركة": 32, "الاسم بالإنجليزية": 38})

    # --- Sectors -----------------------------------------------------------
    sectors = results["sectors"].reset_index()
    sectors.columns = ["القطاع", "عدد الشركات", "القيمة السوقية", "وسيط العائد", "متوسط العائد",
                       "متوسط العائد الحقيقي", "متوسط التقلّب", "أفضل شركة", "أضعف شركة", "الوزن"]
    ws = _sheet(wb, "القطاعات", "القطاعات", "متوسطات داخل كل قطاع، مرتّبة بالقيمة السوقية")
    _table(ws, sectors, pct_cols={"وسيط العائد", "متوسط العائد", "متوسط العائد الحقيقي", "متوسط التقلّب", "الوزن"},
           money_cols={"القيمة السوقية"}, widths={"القطاع": 26})

    # --- Portfolios --------------------------------------------------------
    portfolios = results["portfolios"].copy()
    portfolios.columns = ["المحفظة", "الأوزان", "العائد الكلي", "عائد سنوي", "عائد حقيقي", "تقلّب", "أسوأ هبوط", "تاريخه", "القيمة الاسمية", "القيمة الحقيقية"]
    ws = _sheet(wb, "المحافظ", "المحافظ النموذجية", "إعادة توازن شهرية، بلا عمولات")
    _table(ws, portfolios, pct_cols={"العائد الكلي", "عائد سنوي", "عائد حقيقي", "تقلّب", "أسوأ هبوط"},
           money_cols={"القيمة الاسمية", "القيمة الحقيقية"}, widths={"المحفظة": 24, "الأوزان": 52})

    # --- Correlation -------------------------------------------------------
    corr = results["corr"].copy()
    corr.index = [config.ASSET_LABELS[k] for k in corr.index]
    corr.columns = [config.ASSET_LABELS[k] for k in corr.columns]
    ws = _sheet(wb, "الارتباط", "مصفوفة الارتباط", "عوائد شهرية داخل النافذة")
    _table(ws, corr.reset_index().rename(columns={"index": "الأصل"}), widths={"الأصل": 26})

    # --- Monthly data ------------------------------------------------------
    levels = results["levels"].copy()
    levels.columns = [config.ASSET_LABELS.get(c, c) for c in levels.columns]
    levels.index.name = "الشهر"
    ws = _sheet(wb, "البيانات الشهرية", "المستويات الشهرية (أساس 100)", "المصدر الخام لكل رسم في التقرير")
    frame = levels.reset_index()
    frame["الشهر"] = frame["الشهر"].dt.strftime("%Y-%m")
    _table(ws, frame, money_cols=set(levels.columns))

    # --- Sources -----------------------------------------------------------
    ws = _sheet(wb, "المصادر", "المصادر والحدود", "ما يجب أن يعرفه من يقرأ الملف")
    notes = [
        ("الأسعار", "Yahoo Finance — واجهة غير رسمية مجانية"),
        ("القيمة السوقية", "TradingView Scanner — لقطة ثابتة"),
        ("التضخم", f"DBnomics / IMF-CPI — آخر قراءة {meta['cpi_range'][1]}"),
        ("تاريخ اللقطة", meta["fetched_at"]),
        ("الحدود", "لا عمولات ولا ضرائب · انحياز البقاء في اختيار الشركات · الذهب بالسعر العالمي"),
        ("الاستخدام", "تحليل تعليمي — ليس توصية استثمارية"),
    ]
    for i, (key, value) in enumerate(notes, start=4):
        ws.cell(row=i, column=1, value=key).font = Font(name="Calibri", size=11, bold=True, color=COPPER)
        ws.cell(row=i, column=2, value=value).font = BODY_FONT
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 96

    target.parent.mkdir(parents=True, exist_ok=True)
    wb.save(target)
    return target
