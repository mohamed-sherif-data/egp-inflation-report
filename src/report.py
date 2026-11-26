"""Build the single-file Arabic report.

The output is one self-contained ``report.html``: fonts are embedded as base64,
charts are inline SVG, and there is no external request of any kind. That makes
it safe to attach on a freelance platform and identical when opened offline.
"""

from __future__ import annotations

import re

import base64
import html
import json
import math
from pathlib import Path

import pandas as pd

from . import charts, config
from .analytics import PORTFOLIOS, portfolio_levels

ASSET_ORDER = ["stocks", "gold", "sp500", "usd", "cash", "cpi"]

FONT_FACES = [
    ("Alexandria", 600, "alexandria-600"),
    ("Alexandria", 700, "alexandria-700"),
    ("IBM Plex Sans Arabic", 400, "ibm-plex-sans-arabic-400"),
    ("IBM Plex Sans Arabic", 600, "ibm-plex-sans-arabic-600"),
    ("IBM Plex Mono", 400, "ibm-plex-mono-400"),
    ("IBM Plex Mono", 600, "ibm-plex-mono-600"),
]

ARABIC_RANGE = "U+0600-06FF, U+0750-077F, U+08A0-08FF, U+FB50-FDFF, U+FE70-FEFF, U+200C-200E"
LATIN_RANGE = "U+0000-00FF, U+0131, U+0152-0153, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215"


def _b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def font_css() -> str:
    blocks = []
    for family, weight, slug in FONT_FACES:
        for subset, rng in (("arabic", ARABIC_RANGE), ("latin", LATIN_RANGE)):
            file = config.FONTS_DIR / f"{slug}-{subset}.woff2"
            if not file.exists():
                continue
            blocks.append(
                "@font-face{font-family:'%s';font-style:normal;font-weight:%d;"
                "font-display:swap;src:url(data:font/woff2;base64,%s) format('woff2');"
                "unicode-range:%s;}" % (family, weight, _b64(file), rng)
            )
    return "".join(blocks)



DEEP_LINK_JS = """
<script>
  // Deep links (#risk, #method) must land exactly after the fonts settle.
  window.addEventListener("load", function () {
    if (!location.hash) return;
    var el = document.querySelector(location.hash);
    if (el) window.scrollTo({ top: el.offsetTop - 10, behavior: "instant" });
  });
</script>
"""

# --------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------
def pct(value: float, digits: int = 1, signed: bool = True) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    pattern = f"{{:+.{digits}f}}%" if signed else f"{{:.{digits}f}}%"
    # bdi keeps "+49.6%" and "-0.18" in reading order inside Arabic prose.
    return f'<bdi dir="ltr">{pattern.format(value * 100)}</bdi>' 


def money(value: float) -> str:
    return f"{value:,.0f}"


def num(value: float, digits: int = 2) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    return f"{value:,.{digits}f}"


def ltr(text: str) -> str:
    """Keep a number in reading order inside an Arabic sentence."""
    return f'<bdi dir="ltr">{text}</bdi>'


def e(text: str) -> str:
    return html.escape(str(text), quote=True)


def _json_safe(obj):
    """numpy/pandas scalars and NaN are not valid JSON."""
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, float) and math.isnan(obj):
        return None
    if hasattr(obj, "item"):
        return _json_safe(obj.item())
    return obj


def section(number: str, title: str, body: str, lead: str = "", anchor: str = "") -> str:
    lead_html = f'<p class="section-lead">{lead}</p>' if lead else ""
    ident = f' id="{anchor}"' if anchor else ""
    return (
        f'<section class="section"{ident}><div class="section-head">'
        f'<span class="section-num">{number}</span><h2>{title}</h2></div>'
        f"{lead_html}{body}</section>"
    )


# --------------------------------------------------------------------------
# CSS
# --------------------------------------------------------------------------
CSS = """
:root{
  --paper:#F5F1E7; --paper-deep:#EDE7D9; --ink:#111C1A; --ink-soft:#3C4A46;
  --muted:#7A7768; --rule:#D6CFBE; --green:#0F4438; --green-soft:#3F6E5E;
  --copper:#A9762F; --copper-soft:#C9A66B; --red:#8E2B2B; --gold:#B8860B;
  --mono:'IBM Plex Mono',ui-monospace,monospace;
  --sans:'IBM Plex Sans Arabic','Segoe UI',Tahoma,sans-serif;
  --display:'Alexandria','IBM Plex Sans Arabic','Segoe UI',sans-serif;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0;background:var(--paper);color:var(--ink);font-family:var(--sans);
  font-size:17px;line-height:1.95;-webkit-font-smoothing:antialiased;
  background-image:radial-gradient(circle at 88% -10%,rgba(169,118,47,.10),transparent 46%);
}
.wrap{max-width:1120px;margin:0 auto;padding:0 30px}
a{color:var(--green);text-decoration:none;border-bottom:1px solid var(--copper-soft)}
h1,h2,h3{font-family:var(--display);font-weight:700;line-height:1.18;margin:0;letter-spacing:-.01em}
p{margin:0 0 1.05em}
.mono{font-family:var(--mono);font-variant-numeric:tabular-nums}

.topbar{border-bottom:1px solid var(--rule);background:rgba(245,241,231,.86);backdrop-filter:blur(6px)}
.topbar .wrap{display:flex;align-items:center;justify-content:space-between;gap:18px;padding-block:14px}
.brand{font-family:var(--display);font-weight:700;font-size:18px}
.brand span{color:var(--copper)}
.tag{font-family:var(--mono);font-size:11.5px;letter-spacing:.06em;color:var(--muted);
  border:1px solid var(--rule);border-radius:999px;padding:4px 12px}
.topbar nav{display:flex;gap:18px;font-size:14px;color:var(--ink-soft)}
.topbar nav a{border:0}

.hero{padding-block:52px 6px}
.kicker{font-family:var(--mono);font-size:12.5px;letter-spacing:.12em;color:var(--copper);
  text-transform:uppercase;margin-bottom:20px}
.hero h1{font-size:clamp(2.1rem,4.9vw,3.5rem);max-width:22ch;line-height:1.24}
.hero h1 em{font-style:normal;color:var(--green);position:relative;white-space:nowrap}
.hero h1 em::after{content:"";position:absolute;inset-inline:0;bottom:.02em;height:.14em;
  background:var(--copper-soft);opacity:.6;z-index:-1}
.lead{font-size:18.5px;color:var(--ink-soft);max-width:64ch;margin-top:18px}
.power{display:grid;grid-template-columns:190px 1fr;gap:34px;align-items:center;
  border-top:1px solid var(--ink);border-bottom:1px solid var(--rule);padding:22px 0;margin-top:28px}
.power-num{font-family:var(--mono);font-weight:600;font-size:46px;line-height:1;color:var(--red);
  direction:ltr;text-align:right}
.power-num small{display:block;font-family:var(--sans);font-size:13px;color:var(--muted);
  margin-top:9px;direction:rtl;font-weight:400}

.erosion{display:flex;height:52px;border:1px solid var(--ink);overflow:hidden;margin:26px 0 10px}
.erosion-kept{background:var(--green);color:var(--paper);display:flex;align-items:center;
  justify-content:center;font-family:var(--mono);font-weight:600;font-size:15px;min-width:64px}
.erosion-lost{flex:1;background:repeating-linear-gradient(135deg,var(--paper-deep) 0 6px,
  rgba(142,43,43,.22) 6px 7px)}
.erosion-legend{display:flex;justify-content:space-between;font-size:13px;color:var(--muted)}

.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:0;border-top:1px solid var(--ink);
  border-bottom:1px solid var(--rule);margin:36px 0 0}
.stat{padding:22px 20px 24px;border-inline-start:1px solid var(--rule)}
.stat:first-child{border:0;padding-inline-start:0}
.stat .k{font-size:13px;color:var(--muted);margin-bottom:6px}
.stat .v{font-family:var(--mono);font-weight:600;font-size:30px;line-height:1.1;direction:ltr;text-align:right}
.stat .s{font-size:13px;color:var(--ink-soft);margin-top:6px}
.stat.good .v{color:var(--green)} .stat.bad .v{color:var(--red)}

.section{border-top:1px solid var(--rule);padding:56px 0 16px;margin-top:52px}
.section-head{display:flex;align-items:baseline;gap:18px;margin-bottom:12px}
.section-num{font-family:var(--mono);font-size:13px;color:var(--copper);letter-spacing:.1em}
.section h2{font-size:clamp(1.6rem,3.2vw,2.35rem)}
.section-lead{max-width:66ch;color:var(--ink-soft);font-size:17.5px;margin:8px 0 30px}

.card{border:1px solid var(--rule);background:rgba(255,255,255,.42);padding:26px 26px 20px}
.card h3{font-size:17px;margin-bottom:14px}
.grid-2{display:grid;grid-template-columns:1fr 1fr;gap:26px}
.grid-3{display:grid;grid-template-columns:repeat(3,1fr);gap:22px}
.grid-2.risk{grid-template-columns:.82fr 1.18fr}
.grid-2>*,.grid-3>*{min-width:0}

.chart{width:100%;height:auto;display:block;overflow:visible}
.grid{stroke:var(--rule);stroke-width:1;stroke-dasharray:2 4}
.axis{fill:var(--muted);font-size:12px;font-family:var(--mono)}
.axis-line{stroke:var(--ink);stroke-width:1.2}
.endlabel{font-family:var(--mono);font-size:12.5px;font-weight:600}
.point-label{font-size:12px;fill:var(--ink);font-family:var(--sans)}

.legend{display:flex;flex-wrap:wrap;gap:8px 22px;margin:6px 0 18px;font-size:14px;color:var(--ink-soft)}
.legend i{display:inline-block;width:22px;height:3px;border-radius:2px;margin-inline-end:8px;vertical-align:middle}

.tbl-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%}
.tbl{width:100%;border-collapse:collapse;font-size:15px}
.tbl th,.tbl td{padding:11px 10px;border-bottom:1px solid var(--rule);text-align:right}
.tbl th{font-weight:600;font-size:13px;color:var(--muted);border-bottom:1px solid var(--ink)}
.tbl td.n{font-family:var(--mono);font-variant-numeric:tabular-nums;direction:ltr;text-align:left}
.tbl tr:last-child td{border-bottom:0}
.tbl .pos{color:var(--green)} .tbl .neg{color:var(--red)}
.tbl .rowname{display:flex;align-items:center;gap:9px}
.dot{width:9px;height:9px;border-radius:50%;display:inline-block}

.bar-row{display:grid;grid-template-columns:212px 1fr 92px;align-items:center;gap:16px;margin-bottom:16px}
.bar-label{font-size:14.5px;color:var(--ink)}
.bar-label em{display:block;font-style:normal;font-size:11.5px;color:var(--muted);line-height:1.6}
.bar-track{height:22px;background:var(--paper-deep);position:relative;border:1px solid rgba(17,28,26,.08)}
.bar-fill{height:100%;background:var(--green)}
.bar-fill.is-negative{background:var(--red)}
.bar-value{font-family:var(--mono);font-size:13.5px;font-weight:600;text-align:left}
.axis-caption{font-size:12.5px;color:var(--muted);margin:-6px 0 18px}

.heatmap{display:grid;grid-template-columns:132px repeat(5,1fr);gap:2px;font-size:13px}
.hm-corner{background:transparent}
.hm-head{font-size:12.5px;color:var(--muted);display:flex;align-items:center;justify-content:center;
  text-align:center;padding:6px 2px}
.hm-side{justify-content:flex-start}
.hm-cell{font-family:var(--mono);font-size:13px;display:flex;align-items:center;
  justify-content:center;padding:12px 2px;font-weight:600}

.note{border-inline-start:3px solid var(--copper);padding:6px 18px;color:var(--ink-soft);
  font-size:15.5px;background:rgba(201,166,107,.10);margin:22px 0}
.warn{border-inline-start:3px solid var(--red);padding:6px 18px;color:var(--ink-soft);
  font-size:15.5px;background:rgba(142,43,43,.06);margin:22px 0}

ol.steps{list-style:none;counter-reset:s;padding:0;margin:0}
ol.steps li{counter-increment:s;position:relative;padding-inline-start:42px;margin-bottom:14px;color:var(--ink-soft)}
ol.steps li::before{content:counter(s,decimal-leading-zero);position:absolute;inset-inline-start:0;
  font-family:var(--mono);font-size:12px;color:var(--copper);top:.45em}

.cta{background:var(--ink);color:var(--paper);padding:56px 44px;margin-top:70px;position:relative}
.cta h2{color:var(--paper);font-size:clamp(1.7rem,3.4vw,2.5rem);max-width:22ch}
.cta p{color:#CFC9BA;max-width:60ch;margin-top:16px}
.cta .kicker{color:var(--copper-soft)}
.cta ul{margin:22px 0 0;padding:0;list-style:none;display:grid;gap:9px;color:#E6E0D2;font-size:15px}
.cta li::before{content:"—";color:var(--copper-soft);margin-inline-end:10px}

footer{border-top:1px solid var(--rule);margin-top:56px;padding:26px 0 46px;font-size:13.5px;color:var(--muted)}
footer .wrap{display:flex;justify-content:space-between;gap:24px;flex-wrap:wrap}

@media (max-width:900px){
  .hero-grid{grid-template-columns:1fr;gap:30px}
  .hero-side{border:0;padding:0}
  .stats{grid-template-columns:repeat(2,1fr)}
  .stat:nth-child(3){border-inline-start:0;padding-inline-start:0}
  .grid-2,.grid-3,.grid-2.risk{grid-template-columns:1fr}
  .bar-row{grid-template-columns:120px 1fr 78px}
  .heatmap{grid-template-columns:96px repeat(5,1fr);font-size:11px}
  .hm-cell{font-size:11px;padding:9px 0}
  .cta{padding:40px 24px}
  .tbl{font-size:13px}
  .tbl th,.tbl td{white-space:nowrap}
}
@media (max-width:560px){
  .topbar .tag{display:none}
  .topbar nav{gap:16px;font-size:13.5px}
}
@media print{
  body{background:#fff}
  .section{page-break-inside:avoid}
}
"""


# --------------------------------------------------------------------------
# Section builders
# --------------------------------------------------------------------------
def hero(results: dict) -> str:
    s = results["summary"]
    kept = s["pound_buying_power_left"]
    return f"""
<header class="hero wrap">
  <div class="kicker">تحليل بيانات · عيّنة عمل · بايثون</div>
  <h1>الجنيه خسر.<br>مين <em>حفظ</em> القيمة؟</h1>
  <p class="lead">خمس سنوات من أسعار البورصة المصرية والذهب والدولار، مقارنةً بالتضخم
  الرسمي. ليس رأيًا ولا توقعًا: {s['months']} شهرًا من البيانات، وكل رقم هنا محسوب من
  ملفات المشروع.</p>

  <div class="power">
    <div class="power-num">{kept * 100:.1f}%<small>قوة شرائية متبقية بعد خمس سنوات</small></div>
    <div>
      <div class="erosion" role="img" aria-label="القوة الشرائية المتبقية من الجنيه">
        <div class="erosion-kept" style="width:{kept * 100:.1f}%"><span dir="ltr">{kept * 100:.1f}%</span></div>
        <div class="erosion-lost"></div>
      </div>
      <div class="erosion-legend">
        <span>متبقٍ</span>
        <span>ما أكله التضخم</span>
      </div>
    </div>
  </div>

  <div class="stats">
    <div class="stat bad"><div class="k">التضخم التراكمي</div>
      <div class="v">{pct(s['inflation_total'], 0, signed=False)}</div>
      <div class="s">من يوليو 2020 إلى يونيو 2025 (60 عائدًا شهريًا)</div></div>
    <div class="stat bad"><div class="k">الجنيه مقابل الدولار</div>
      <div class="v">{pct(s['egp_vs_usd_drop'], 0)}</div>
      <div class="s">تراجع قيمة الجنيه بالدولار</div></div>
    <div class="stat good"><div class="k">أسهم البورصة بعد التضخم</div>
      <div class="v">{money(s['stocks_real_value'] / 1000)}<span style="font-size:15px"> ألف</span></div>
      <div class="s">من أصل 100 ألف</div></div>
    <div class="stat"><div class="k">الذهب بعد التضخم</div>
      <div class="v">{money(s['gold_real_value'] / 1000)}<span style="font-size:15px"> ألف</span></div>
      <div class="s">من أصل 100 ألف</div></div>
  </div>
</header>
"""


def section_result(results: dict) -> str:
    metrics = results["metrics"]
    levels = results["levels"]
    colors = config.ASSET_COLORS
    labels = config.ASSET_LABELS

    rows = []
    for key in ASSET_ORDER:
        row = metrics.loc[key]
        cls = "pos" if row["total_return"] >= 0 else "neg"
        rows.append(
            "<tr>"
            f'<td><span class="rowname"><i class="dot" style="background:{colors[key]}"></i>'
            f'{e(labels[key])}</span></td>'
            f'<td class="n">{money(row["nominal_value"])}</td>'
            f'<td class="n">{money(row["real_index"] / 100 * config.INITIAL_AMOUNT)}</td>'
            f'<td class="n {cls}">{pct(row["cagr"])}</td>'
            f'<td class="n {cls}">{pct(row["real_cagr"])}</td>'
            f'<td class="n">{pct(row["vol"], 1, signed=False)}</td>'
            f'<td class="n neg">{pct(row["max_dd"], 1)}</td>'
            "</tr>"
        )

    series = {k: levels[k] for k in ["stocks", "gold", "sp500", "usd", "cpi", "cash"]}
    legend = "".join(
        f'<span><i style="background:{colors[k]}"></i>{e(labels[k])}</span>' for k in series
    )
    chart = charts.line_chart(series, colors, emphasize="stocks")

    table = f"""
<table class="tbl">
  <thead><tr><th>الأصل</th><th>قيمة 100 ألف (اسمي)</th><th>بعد التضخم</th>
  <th>عائد سنوي اسمي</th><th>عائد سنوي حقيقي</th><th>تقلّب سنوي</th><th>أسوأ هبوط</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>"""

    return section(
        "01",
        "أين ذهبت الـ100 ألف؟",
        f"""
        <div class="legend">{legend}</div>
        {chart}
        <p class="section-lead" style="margin-top:22px">
        الخط الأخضر هو سلة متساوية الأوزان من أكبر 30 شركة في البورصة المصرية، تُعاد
        موازنتها كل شهر. الخط الأحمر ليس أصلًا؛ هو التضخم الرسمي — أي أن أي خط تحته
        يعني أن صاحبه فقد قدرة شرائية فعلية.</p>
        {table}
        <div class="note">«بعد التضخم» = قيمة المحفظة مقسومة على مؤشر أسعار المستهلك
        الرسمي. الرقم الاسمي يخبرك كم جنيهًا معك، والرقم الحقيقي يخبرك كم تشتري به.</div>
        """,
        anchor="result",
    )


def section_real(results: dict) -> str:
    metrics = results["metrics"]
    rows = []
    values = [
        (k, float(metrics.loc[k, "real_index"] / 100 * config.INITIAL_AMOUNT))
        for k in ["stocks", "sp500", "gold", "usd", "cash"]
    ]
    top = max(v for _, v in values)
    for key, value in values:
        rows.append(
            charts.bar_row(
                config.ASSET_LABELS[key],
                value,
                top,
                color=config.ASSET_COLORS[key],
                text=money(value),
                sub=f"عائد حقيقي سنويًا {pct(metrics.loc[key, 'real_cagr'])}",
            )
        )
    return section(
        "02",
        "العائد الحقيقي، لا الاسمي",
        f"""
        <p class="section-lead">لو استثمرت 100,000 جنيه في 30 يونيو 2020، هذا ما تساويه
        المحفظة اليوم بعد خصم التضخم. الفرق بين الرقم الاسمي والحقيقي هو الفرق بين
        «معايا فلوس أكتر» و«أقدر أشتري أكتر».</p>
        {''.join(rows)}
        <div class="warn">الجنيه في الدرج ليس أصلًا آمنًا: قيمته الحقيقية
        {pct(metrics.loc['cash', 'real_cagr'])} سنويًا. الأمان الاسمي تآكل حقيقي.</div>
        """,
        anchor="real",
    )


def section_risk(results: dict) -> str:
    metrics = results["metrics"]
    levels = results["levels"]
    points = []
    for key in ["stocks", "sp500", "gold", "usd", "cpi"]:
        points.append(
            {
                "x": float(metrics.loc[key, "vol"]),
                "y": float(metrics.loc[key, "real_cagr"]),
                "label": config.ASSET_LABELS[key],
                "color": config.ASSET_COLORS[key],
                "highlight": key == "stocks",
            }
        )
    chart = charts.scatter(points)

    dd_stocks = levels["stocks"] / levels["stocks"].cummax() - 1.0
    dd_chart = charts.area_chart(dd_stocks, config.COLORS["red"])

    rows = []
    for key in ["stocks", "sp500", "gold", "usd", "cash"]:
        row = metrics.loc[key]
        rows.append(
            "<tr>"
            f'<td>{e(config.ASSET_LABELS[key])}</td>'
            f'<td class="n">{pct(row["vol"], 1, signed=False)}</td>'
            f'<td class="n neg">{pct(row["max_dd"], 1)}</td>'
            f'<td class="n"><bdi dir="ltr" style="white-space:nowrap">{e(row["max_dd_date"] or "—")}</bdi></td>'
            f'<td class="n">{pct(row["worst_month"])}</td>'
            f'<td class="n">{int(row["up_months"])} / {int(row["months"])}</td>'
            "</tr>"
        )

    return section(
        "03",
        "المخاطرة التي دفعت مقابلها",
        f"""
        <p class="section-lead">العائد بلا مخاطرة ليس عائدًا. هنا كل أصل بموقعه:
        أفقيًا مقدار التذبذب، ورأسيًا العائد الحقيقي. الأسهم أعلى عائد وأعلى تقلّب،
        والذهب أعلى من الدولار في العائد وأعلى منه في التقلّب أيضًا.</p>
        {chart}
        <p class="axis-caption">المحور الأفقي: التقلّب السنوي · المحور الرأسي: العائد الحقيقي السنوي</p>
        <div class="grid-2 risk" style="margin-top:26px">
          <div class="card"><h3>أسوأ هبوط في سلة الأسهم</h3>{dd_chart}
            <p style="font-size:14px;color:var(--muted);margin:10px 0 0">
            الانخفاض من أعلى قمة إلى أدنى قاع، محسوبًا شهريًا.</p></div>
          <div class="card"><h3>الأرقام</h3>
            <table class="tbl" style="font-size:14px">
              <thead><tr><th>الأصل</th><th>تقلّب</th><th>أسوأ هبوط</th><th>تاريخه</th>
              <th>أسوأ شهر</th><th>أشهر رابحة</th></tr></thead>
              <tbody>{''.join(rows)}</tbody>
            </table>
          </div>
        </div>
        """,
        anchor="risk",
    )


def section_corr(results: dict) -> str:
    corr = results["corr"]
    labels = config.ASSET_LABELS
    grid = charts.heatmap(corr, config.ASSET_SHORT)
    s = results["summary"]
    return section(
        "04",
        "لماذا الذهب والدولار معًا؟",
        f"""
        <p class="section-lead">الارتباط يقيس هل يتحركان في نفس الاتجاه. ارتباط سالب
        يعني أن أحدهما يخفّف صدمة الآخر. الأسهم مع الذهب
        <span class="mono" dir="ltr">{s['corr_stocks_gold']:+.2f}</span>، ومع الدولار
        <span class="mono" dir="ltr">{s['corr_stocks_usd']:+.2f}</span> — أي أن التنويع لم يكن
        ترفًا في هذه الفترة، بل كان يعمل فعليًا.</p>
        {grid}
        <div class="note">قيمة قريبة من <bdi dir="ltr">+1</bdi> تعني حركة متطابقة،
        وقريبة من <bdi dir="ltr">−1</bdi> تعني حركة
        معاكسة، والصفر يعني لا علاقة. الارتباط لا يعني السببية، ويتغيّر بين الفترات.</div>
        """,
        anchor="corr",
    )


def section_market(results: dict) -> str:
    sectors = results["sectors"].sort_values("mean_return", ascending=False)
    stocks = results["stocks"].sort_values("total_return", ascending=False)

    top = max(abs(sectors["mean_return"].max()), abs(sectors["mean_return"].min()))
    bars = []
    for name, row in sectors.iterrows():
        bars.append(
            charts.bar_row(
                name,
                float(row["mean_return"]),
                top,
                color=config.COLORS["green"] if row["mean_return"] >= 0 else config.COLORS["red"],
                text=pct(row["mean_return"]),
                sub=f"{ltr(str(int(row['companies'])))} شركات · وزن {ltr(pct(row['weight'], 0, signed=False))}",
                negative=row["mean_return"] < 0,
            )
        )

    def stock_rows(frame: pd.DataFrame) -> str:
        out = []
        for ticker, row in frame.iterrows():
            out.append(
                "<tr>"
                f'<td>{e(row["name_ar"])}</td>'
                f'<td style="color:var(--muted);font-size:13px">{e(row["sector_ar"])}</td>'
                f'<td class="n {"pos" if row["total_return"] >= 0 else "neg"}">{pct(row["total_return"])}</td>'
                f'<td class="n">{money(row["end_value"])}</td>'
                "</tr>"
            )
        return "".join(out)

    return section(
        "05",
        "البورصة من الداخل: من كسب فعلًا؟",
        f"""
        <p class="section-lead">السلة كلها ربحت، لكن ليس بالتساوي. القطاعات هنا مرتّبة
        بمتوسط عائد أسهمها — والفارق بين أعلى قطاع وأدنى قطاع هو سبب أن «البورصة كسبت»
        ليست إجابة كافية.</p>
        {''.join(bars)}
        <div class="grid-2" style="margin-top:34px">
          <div class="card"><h3>أفضل خمس شركات</h3>
            <table class="tbl" style="font-size:14px"><thead><tr><th>الشركة</th><th>القطاع</th>
            <th>العائد</th><th>قيمة 100 ألف</th></tr></thead>
            <tbody>{stock_rows(stocks.head(5))}</tbody></table></div>
          <div class="card"><h3>أضعف خمس شركات</h3>
            <table class="tbl" style="font-size:14px"><thead><tr><th>الشركة</th><th>القطاع</th>
            <th>العائد</th><th>قيمة 100 ألف</th></tr></thead>
            <tbody>{stock_rows(stocks.tail(5).iloc[::-1])}</tbody></table></div>
        </div>
        """,
        anchor="market",
    )


def section_portfolios(results: dict) -> str:
    levels = results["levels"]
    table = results["portfolios"]
    palette = [
        config.COLORS["ink"],
        config.COLORS["green"],
        config.COLORS["copper"],
        config.COLORS["gold"],
    ]
    series = {}
    colors = {}
    for i, (name, weights) in enumerate(PORTFOLIOS):
        key = f"p{i}"
        series[key] = portfolio_levels(levels, weights)
        colors[key] = palette[i % len(palette)]
    chart = charts.line_chart(series, colors, emphasize="p1")

    legend = "".join(
        f'<span><i style="background:{colors[f"p{i}"]}"></i>{e(name)}</span>'
        for i, (name, _) in enumerate(PORTFOLIOS)
    )

    rows = []
    for _, row in table.iterrows():
        rows.append(
            "<tr>"
            f'<td><strong>{e(row["name"])}</strong><br>'
            f'<span style="font-size:12.5px;color:var(--muted)">{e(row["weights"])}</span></td>'
            f'<td class="n">{money(row["end_value"])}</td>'
            f'<td class="n">{money(row["real_value"])}</td>'
            f'<td class="n">{pct(row["cagr"])}</td>'
            f'<td class="n">{pct(row["real_cagr"])}</td>'
            f'<td class="n">{pct(row["vol"], 1, signed=False)}</td>'
            f'<td class="n neg">{pct(row["max_dd"], 1)}</td>'
            "</tr>"
        )

    return section(
        "06",
        "التنويع: نفس العائد تقريبًا بنصف الألم",
        f"""
        <p class="section-lead">المحفظة المتوازنة (50% أسهم، 30% ذهب، 20% دولار) لم
        تتجاوز عائد الأسهم الخام، لكنها حققت أغلب العائد الحقيقي بتقلّب أقل وأسوأ هبوط
        أصغر بكثير. هذا هو الفرق بين أن تكسب وأن تصمد.</p>
        <div class="legend">{legend}</div>
        {chart}
        <table class="tbl" style="margin-top:24px">
          <thead><tr><th>المحفظة</th><th>القيمة الاسمية</th><th>بعد التضخم</th>
          <th>عائد سنوي</th><th>عائد حقيقي</th><th>تقلّب</th><th>أسوأ هبوط</th></tr></thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
        <div class="note">الأسعار لا تتضمن عمولات السمسرة ولا الضرائب ولا فروق أسعار
        الشراء والبيع. أي تطبيق حقيقي يخصم هذه التكاليف.</div>
        """,
        anchor="portfolios",
    )


def section_post(results: dict) -> str:
    later = results["later"]
    rows = []
    for key, row in later.iterrows():
        rows.append(
            "<tr>"
            f'<td>{e(row["label"])}</td>'
            f'<td class="n {"pos" if row["total_return"] >= 0 else "neg"}">{pct(row["total_return"])}</td>'
            f'<td class="n">{pct(row["cagr"])}</td>'
            f'<td class="n">{e(row["start"])}</td>'
            f'<td class="n">{e(row["end"])}</td>'
            "</tr>"
        )
    return section(
        "07",
        "ماذا حدث بعد نافذة التحليل؟",
        f"""
        <p class="section-lead">التحليل الرئيسي يتوقف عند يونيو 2025 لأن آخر قراءة
        تضخم شهرية رسمية متاحة هي لهذا الشهر. هذه الحركة الاسمية بعدها، بلا تعديل
        تضخمي، لأن الشهور اللاحقة لم تُنشر بعد.</p>
        <table class="tbl">
          <thead><tr><th>الأصل</th><th>العائد الكلي</th><th>سنويًا</th><th>من</th><th>إلى</th></tr></thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
        """,
        anchor="post",
    )


def section_method(results: dict) -> str:
    snapshot = results["snapshot"]
    meta = snapshot.meta
    excluded = "".join(
        f"<tr><td>{e(t)}</td><td>{e(name)}</td><td style='font-size:13.5px'>{e(reason)}</td></tr>"
        for t, name, reason in config.EXCLUSIONS
    )
    return section(
        "08",
        "المنهجية والحدود",
        f"""
        <div class="grid-2">
          <div>
            <h3 style="margin-bottom:12px">كيف حُسبت الأرقام</h3>
            <ol class="steps">
              <li>الأسعار اليومية من Yahoo Finance، ثم تحويلها إلى نقاط نهاية الشهر:
              {meta['rows']['adjclose']:,} صفًا يوميًا و{results['summary']['months']} عائدًا شهريًا.</li>
              <li>سلة الأسهم: 30 شركة، أوزان متساوية، إعادة توازن شهرية. العائد يستخدم
              السعر المعدّل (يشمل التوزيعات).</li>
              <li>الذهب بالجنيه = سعر الأونصة عالميًا × سعر الدولار، والدولار من سعر
              الصرف الرسمي. لا يشمل علاوة السوق المحلي على الذهب.</li>
              <li>التضخم: مؤشر أسعار المستهلك الشهري لمصر من IMF عبر DBnomics.</li>
              <li>العائد الحقيقي = قيمة الأصل ÷ مؤشر التضخم، ثم يُحوَّل إلى معدل سنوي.</li>
            </ol>
          </div>
          <div>
            <h3 style="margin-bottom:12px">ما لا تقوله هذه الأرقام</h3>
            <ul style="padding-inline-start:20px;color:var(--ink-soft);font-size:15.5px">
              <li>الكون مبني على أكبر 30 شركة <em>اليوم</em>: الشركات التي اختفت أو
              اندمجت غير ممثلة (survivorship bias).</li>
              <li>لا عمولات ولا ضرائب ولا فروق Bid/Ask.</li>
              <li>التضخم مؤشر عام؛ تضخمك الشخصي يعتمد على سلة إنفاقك.</li>
              <li>الذهب محسوب بالسعر العالمي، لا بسعر السوق المصري.</li>
              <li>البيانات المجانية قد تحتوي أخطاء تصحيح أو تجزئات؛ النتائج ليست نصيحة
              استثمارية.</li>
            </ul>
          </div>
        </div>
        <h3 style="margin:34px 0 12px">المصادر</h3>
        <table class="tbl">
          <thead><tr><th>المصدر</th><th>ما استُخدم منه</th><th>ملاحظة</th></tr></thead>
          <tbody>
            <tr><td>Yahoo Finance</td><td>أسعار يومية معدّلة للأسهم والمؤشرات</td>
              <td>واجهة غير رسمية مجانية — للتحليل لا لإعادة النشر التجاري</td></tr>
            <tr><td>TradingView Scanner</td><td>القيمة السوقية والقطاع (اختيار الكون)</td>
              <td>لقطة ثابتة محفوظة داخل المشروع</td></tr>
            <tr><td>DBnomics · IMF/CPI</td><td>مؤشر أسعار المستهلك الشهري لمصر</td>
              <td>آخر قراءة: {meta['cpi_range'][1]}</td></tr>
          </tbody>
        </table>
        <h3 style="margin:34px 0 12px">شركات كبيرة استُبعدت ولماذا</h3>
        <table class="tbl">
          <thead><tr><th style="width:12%">الرمز</th><th style="width:30%">الشركة</th>
          <th style="width:58%">السبب</th></tr></thead>
          <tbody>{excluded}</tbody>
        </table>
        """,
        anchor="method",
    )


def cta_block() -> str:
    return """
<div class="wrap"><div class="cta">
  <div class="kicker">الخدمة</div>
  <h2>تحليل زي ده على بياناتك، خلال 72 ساعة.</h2>
  <p>أبني لك نفس النوع من التحليل على أرقامك: مبيعات، مخزون، عملاء، أو محفظة —
  مع ملف Excel ورسوم وتقرير قابل للعرض على الإدارة.</p>
  <ul>
    <li>تنظيف البيانات ومعالجة القيم الناقصة والتكرار</li>
    <li>مؤشرات واضحة: النمو، الاتجاه، الموسمية، الارتباط، التوقعات</li>
    <li>تقرير HTML/PDF + ملف Excel + كود بايثون قابل لإعادة التشغيل</li>
  </ul>
</div></div>
"""


def build(results: dict, target: Path) -> Path:
    payload = {
        "window": results["summary"]["window"],
        "metrics": results["metrics"].reset_index().to_dict(orient="records"),
        "summary": results["summary"],
    }
    html_doc = f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>أين تذهب الفلوس؟ — تحليل عائد الأصول في مصر بعد التضخم</title>
<meta name="description" content="تحليل خمس سنوات لأسعار البورصة المصرية والذهب والدولار مقابل التضخم، ببيانات مفتوحة وبايثون.">
<style>{font_css()}{CSS}</style>
</head>
<body>
<div class="topbar"><div class="wrap">
  <div class="brand">أين تذهب <span>الفلوس؟</span></div>
  <nav><a href="#result">النتيجة</a><a href="#risk">المخاطرة</a><a href="#method">المنهجية</a></nav>
  <div class="tag">تحليل بيانات · بايثون</div>
</div></div>
{hero(results)}
<main class="wrap">
{section_result(results)}
{section_real(results)}
{section_risk(results)}
{section_corr(results)}
{section_market(results)}
{section_portfolios(results)}
{section_post(results)}
{section_method(results)}
</main>
{cta_block()}
<footer><div class="wrap">
  <div>بيانات حتى {results['summary']['window'][1]} · لقطة محفوظة بتاريخ
  {results['summary']['snapshot_fetched_at'][:10]} · كل الأرقام محسوبة من الملفات داخل المشروع.</div>
  <div>هذا تحليل تعليمي، وليس توصية استثمارية.</div>
</div></footer>
{DEEP_LINK_JS}<script type="application/json" id="data">{json.dumps(_json_safe(payload), ensure_ascii=False)}</script>
</body>
</html>
"""
    # Wide tables scroll inside their own box on narrow screens instead of
    # pushing the whole page sideways.
    html_doc = re.sub(
        r'(<table class="tbl[^"]*"[^>]*>.*?</table>)',
        lambda m: '<div class="tbl-wrap">' + m.group(1) + "</div>",
        html_doc,
        flags=re.S,
    )

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html_doc, encoding="utf-8")
    return target
