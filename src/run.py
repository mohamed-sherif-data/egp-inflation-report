"""CLI entry point.

    py -3.11 -m src.run              # build into output/<today>/
    py -3.11 -m src.run --force      # rebuild the same folder
    py -3.11 -m src.run --no-excel   # HTML only

The build never touches ``data/raw``; it only reads the frozen snapshot.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import analytics, config, excel, report


def _print_summary(results: dict) -> None:
    s = results["summary"]
    print("\nنافذة التحليل:", " ← ".join(s["window"]), f"({s['months']} شهرًا)")
    print(f"التضخم التراكمي: {s['inflation_total'] * 100:.1f}%")
    print(f"القوة الشرائية المتبقية من الجنيه: {s['pound_buying_power_left'] * 100:.1f}%")
    print(f"تراجع الجنيه مقابل الدولار: {s['egp_vs_usd_drop'] * 100:.1f}%")
    print(f"100 ألف في الأسهم بعد التضخم: {s['stocks_real_value']:,.0f}")
    print(f"100 ألف في الذهب بعد التضخم: {s['gold_real_value']:,.0f}")
    print(f"أسهم تفوّقت على التضخم في {s['months_stocks_beat_inflation']} شهرًا من {s['months']}")
    print(f"أفضل شركة: {s['best_stock']} · أضعف شركة: {s['worst_stock']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Egypt asset report")
    parser.add_argument("--force", action="store_true", help="overwrite an existing output folder")
    parser.add_argument("--no-excel", action="store_true", help="skip the workbook")
    parser.add_argument("--out", type=Path, default=None, help="custom output directory")
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    args = parser.parse_args(argv)

    target = args.out or (config.OUTPUT_DIR / date.today().isoformat())
    if target.exists() and any(target.iterdir()) and not args.force:
        print(f"✗ {target} already has files — pass --force to rebuild", file=sys.stderr)
        return 2

    results = analytics.analyse()
    analytics.save_processed(results, target / "data")
    report_path = report.build(results, target / "report.html")
    excel_path = None
    if not args.no_excel:
        excel_path = excel.build(results, target / "analysis.xlsx")

    _print_summary(results)
    print(f"\n✓ {report_path}  ({report_path.stat().st_size / 1024:.0f} KB)")
    if excel_path:
        print(f"✓ {excel_path}  ({excel_path.stat().st_size / 1024:.0f} KB)")
    print(f"✓ {target / 'data'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
