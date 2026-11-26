"""The deliverable must be one file that works with the network off.

These tests build the real report and the real workbook from the frozen
snapshot, then check the promises the project makes about them.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from openpyxl import load_workbook

from src import analytics, excel, report


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict:
    results = analytics.analyse()
    target = tmp_path_factory.mktemp("build")
    html_path = report.build(results, target / "report.html")
    xlsx_path = excel.build(results, target / "analysis.xlsx")
    return {"results": results, "html": html_path, "xlsx": xlsx_path,
            "text": html_path.read_text(encoding="utf-8")}


def test_report_is_written_and_not_trivial(built: dict) -> None:
    path = built["html"]
    assert path.exists()
    assert path.stat().st_size > 300_000


def test_report_is_self_contained(built: dict) -> None:
    text = built["text"]
    # No CDN, no external stylesheet, no remote image, no webfont URL.
    assert not re.search(r'(src|href)\s*=\s*"https?://', text)
    assert "url(http" not in text
    assert "@import" not in text
    assert "<iframe" not in text


def test_fonts_are_embedded(built: dict) -> None:
    text = built["text"]
    faces = re.findall(r"@font-face", text)
    assert len(faces) >= 4
    assert text.count("data:font/woff2;base64,") >= 4


def test_report_declares_arabic_rtl(built: dict) -> None:
    text = built["text"]
    assert '<html lang="ar" dir="rtl">' in text
    assert 'name="viewport"' in text


def test_headline_numbers_are_present(built: dict) -> None:
    text = built["text"]
    assert "136%" in text
    assert "42.4%" in text
    assert "317,500" in text
    assert "749,339" in text
    assert "239,330" in text


def test_every_section_anchor_exists(built: dict) -> None:
    text = built["text"]
    for anchor in ("result", "real", "risk", "corr", "market", "portfolios", "post", "method"):
        assert f'id="{anchor}"' in text
    for anchor in ("result", "risk", "method"):
        assert f'href="#{anchor}"' in text


def test_payload_is_valid_json_without_nan(built: dict) -> None:
    match = re.search(r'<script type="application/json" id="data">(.*?)</script>', built["text"], re.S)
    assert match
    payload = json.loads(match.group(1))
    assert payload["window"] == ["2020-06-30", "2025-06-30"]
    assert "NaN" not in match.group(1) and "Infinity" not in match.group(1)
    assert len(payload["metrics"]) == 6


def test_svg_charts_are_inline(built: dict) -> None:
    text = built["text"]
    assert text.count("<svg") >= 4
    assert "<canvas" not in text


def test_workbook_has_every_sheet(built: dict) -> None:
    wb = load_workbook(built["xlsx"])
    expected = ["الملخص", "الأصول", "الأسهم", "القطاعات", "المحافظ", "الارتباط", "البيانات الشهرية", "المصادر"]
    assert wb.sheetnames == expected
    for name in expected:
        assert wb[name].sheet_view.rightToLeft is True


def test_workbook_numbers_match_the_report(built: dict) -> None:
    wb = load_workbook(built["xlsx"])
    ws = wb["الأصول"]
    labels = [ws.cell(row=r, column=1).value for r in range(5, 11)]
    assert "سلة أسهم البورصة" in labels
    row = 5 + labels.index("سلة أسهم البورصة")
    nominal = ws.cell(row=row, column=2).value
    assert nominal == pytest.approx(749_338, abs=2)


def test_workbook_has_no_empty_required_cells(built: dict) -> None:
    wb = load_workbook(built["xlsx"])
    ws = wb["الأسهم"]
    assert ws.max_row == 34  # title, subtitle, blank, header + 30 rows
    for r in range(5, 35):
        assert ws.cell(row=r, column=1).value
