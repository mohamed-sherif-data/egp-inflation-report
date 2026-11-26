"""Hand-built SVG charts.

No chart library and no canvas: the report is a single static file that must
render identically offline and in screenshots. Everything is computed here and
written as plain SVG paths, so the numbers on screen are the numbers in the
dataframe.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

from . import config


def fmt_int(value: float) -> str:
    return f"{value:,.0f}"


def fmt_pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


@dataclass
class Frame:
    width: int = 1000
    height: int = 400
    pad_left: int = 58
    pad_right: int = 86
    pad_top: int = 26
    pad_bottom: int = 36

    @property
    def plot_w(self) -> float:
        return self.width - self.pad_left - self.pad_right

    @property
    def plot_h(self) -> float:
        return self.height - self.pad_top - self.pad_bottom


def _x_positions(n: int, frame: Frame) -> list[float]:
    if n == 1:
        return [frame.pad_left + frame.plot_w / 2]
    step = frame.plot_w / (n - 1)
    return [frame.pad_left + i * step for i in range(n)]


def _nice_ticks(low: float, high: float, count: int = 5) -> list[float]:
    span = high - low
    if span <= 0:
        return [low]
    raw = span / count
    exponent = math.floor(math.log10(raw))
    step = raw
    for factor in (1, 2, 2.5, 5, 10):
        step = factor * 10**exponent
        if span / step <= count + 0.5:
            break
    start = math.floor(low / step) * step
    ticks = []
    value = start
    while value <= high + step * 0.5:
        ticks.append(round(value, 10))
        value += step
    return ticks


def line_chart(
    series: dict[str, pd.Series],
    colors: dict[str, str],
    *,
    frame: Frame | None = None,
    y_suffix: str = "",
    y_zero: bool = False,
    emphasize: str | None = None,
) -> str:
    frame = frame or Frame()
    frame.width = 1000
    values = pd.concat(series.values())
    low = min(0.0, values.min()) if y_zero else values.min()
    high = values.max()
    ticks = _nice_ticks(low, high * 1.02, 5)
    y_low, y_high = ticks[0], ticks[-1]

    def y(value: float) -> float:
        span = y_high - y_low or 1.0
        return frame.pad_top + frame.plot_h * (1 - (value - y_low) / span)

    first = next(iter(series.values()))
    xs = _x_positions(len(first), frame)

    parts: list[str] = [f'<svg class="chart" viewBox="0 0 {frame.width} {frame.height}" role="img">']

    for tick in ticks:
        yy = y(tick)
        parts.append(
            f'<line x1="{frame.pad_left}" x2="{frame.width - frame.pad_right}" '
            f'y1="{yy:.1f}" y2="{yy:.1f}" class="grid"/>'
        )
        parts.append(
            f'<text x="{frame.pad_left - 10}" y="{yy + 4:.1f}" class="axis" '
            f'text-anchor="end" direction="ltr">{fmt_int(tick)}{y_suffix}</text>'
        )

    # x labels: first month of every year present
    seen_years: set[int] = set()
    for index, date in enumerate(first.index):
        if date.month == 6 and date.year not in seen_years:
            seen_years.add(date.year)
            parts.append(
                f'<text x="{xs[index]:.1f}" y="{frame.height - 12}" class="axis" '
                f'text-anchor="middle" direction="ltr">{date.year}</text>'
            )

    for key, s in series.items():
        color = colors[key]
        points = " ".join(f"{x:.1f},{y(v):.1f}" for x, v in zip(xs, s.values))
        width = 2.6 if key == emphasize else 1.9
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"/>'
        )
        parts.append(f'<circle cx="{xs[-1]:.1f}" cy="{y(s.values[-1]):.1f}" r="3.4" fill="{color}"/>')
        parts.append(
            f'<text x="{xs[-1] + 10:.1f}" y="{y(s.values[-1]) + 4:.1f}" class="endlabel" '
            f'direction="ltr" fill="{color}">{fmt_int(s.values[-1])}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)


def area_chart(
    series: pd.Series,
    color: str,
    *,
    frame: Frame | None = None,
    y_suffix: str = "%",
) -> str:
    # Sized for a half-width card: the viewBox is close to the CSS pixel box so
    # the axis labels stay readable instead of being scaled down.
    frame = frame or Frame(width=460, height=280, pad_left=46, pad_right=16, pad_top=16, pad_bottom=30)
    low = min(series.min(), 0.0)
    high = 0.0
    ticks = _nice_ticks(low, high, 4)
    y_low, y_high = ticks[0], ticks[-1]

    def y(value: float) -> float:
        span = y_high - y_low or 1.0
        return frame.pad_top + frame.plot_h * (1 - (value - y_low) / span)

    xs = _x_positions(len(series), frame)
    baseline = y(0.0)
    parts = [f'<svg class="chart" viewBox="0 0 {frame.width} {frame.height}" role="img">']

    for tick in ticks:
        parts.append(
            f'<line x1="{frame.pad_left}" x2="{frame.width - frame.pad_right}" y1="{y(tick):.1f}" '
            f'y2="{y(tick):.1f}" class="grid"/>'
        )
        parts.append(
            f'<text x="{frame.pad_left - 10}" y="{y(tick) + 4:.1f}" class="axis" '
            f'text-anchor="end" direction="ltr">'
            f'{(0.0 if abs(tick) < 1e-9 else tick * 100):.0f}{y_suffix}</text>'
        )

    upper = " ".join(f"{x:.1f},{y(v):.1f}" for x, v in zip(xs, series.values))
    parts.append(
        f'<path d="M {xs[0]:.1f},{baseline:.1f} L {upper.replace(" ", " L ")} '
        f'L {xs[-1]:.1f},{baseline:.1f} Z" fill="{color}" opacity="0.16"/>'
    )
    parts.append(
        f'<polyline points="{upper}" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linejoin="round"/>'
    )

    seen: set[int] = set()
    for index, date in enumerate(series.index):
        if date.month == 6 and date.year not in seen:
            seen.add(date.year)
            parts.append(
                f'<text x="{xs[index]:.1f}" y="{frame.height - 10}" class="axis" '
                f'text-anchor="middle" direction="ltr">{date.year}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


def bar_row(
    label: str,
    value: float,
    max_value: float,
    *,
    color: str,
    text: str,
    sub: str = "",
    negative: bool = False,
) -> str:
    width = abs(value) / max_value * 100 if max_value else 0
    width = min(width, 100)
    klass = "bar-fill is-negative" if negative else "bar-fill"
    return (
        '<div class="bar-row">'
        f'<div class="bar-label"><span>{label}</span>{f"<em>{sub}</em>" if sub else ""}</div>'
        f'<div class="bar-track"><div class="{klass}" style="width:{width:.2f}%;background:{color}"></div></div>'
        f'<div class="bar-value" dir="ltr">{text}</div>'
        "</div>"
    )


def sparkline(series: pd.Series, color: str, width: int = 120, height: int = 34) -> str:
    values = list(series.values)
    low, high = min(values), max(values)
    span = high - low or 1.0
    step = width / (len(values) - 1)
    points = " ".join(
        f"{i * step:.1f},{height - 3 - (v - low) / span * (height - 6):.1f}"
        for i, v in enumerate(values)
    )
    return (
        f'<svg class="spark" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.6" '
        f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )


def erosion_bar(left_fraction: float) -> str:
    """The signature element: how much purchasing power survives."""
    kept = max(0.0, min(1.0, left_fraction))
    return (
        '<div class="erosion" role="img" aria-label="القوة الشرائية المتبقية">'
        f'<div class="erosion-kept" style="width:{kept * 100:.1f}%">'
        f'<span dir="ltr">{kept * 100:.1f}%</span></div>'
        '<div class="erosion-lost"></div>'
        "</div>"
    )


def scatter(
    points: list[dict],
    *,
    width: int = 900,
    height: int = 380,
) -> str:
    pad_l, pad_r, pad_t, pad_b = 62, 30, 24, 46
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    xs = [p["x"] for p in points]
    ys = [p["y"] for p in points]
    x_ticks = _nice_ticks(min(xs), max(xs) * 1.1, 5)
    y_ticks = _nice_ticks(min(0.0, min(ys)), max(ys) * 1.15, 5)
    x_low, x_high = x_ticks[0], x_ticks[-1]
    y_low, y_high = y_ticks[0], y_ticks[-1]

    def px(value: float) -> float:
        return pad_l + plot_w * (value - x_low) / (x_high - x_low or 1)

    def py(value: float) -> float:
        return pad_t + plot_h * (1 - (value - y_low) / (y_high - y_low or 1))

    parts = [f'<svg class="chart" viewBox="0 0 {width} {height}" role="img">']
    for tick in y_ticks:
        parts.append(
            f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" class="grid"/>'
        )
        parts.append(
            f'<text x="{pad_l - 10}" y="{py(tick) + 4:.1f}" class="axis" text-anchor="end" '
            f'direction="ltr">{tick * 100:.0f}%</text>'
        )
    for tick in x_ticks:
        parts.append(
            f'<text x="{px(tick):.1f}" y="{height - 16}" class="axis" text-anchor="middle" '
            f'direction="ltr">{tick * 100:.0f}%</text>'
        )

    zero_y = py(0.0)
    parts.append(
        f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{zero_y:.1f}" y2="{zero_y:.1f}" class="axis-line"/>'
    )

    for point in points:
        cx, cy = px(point["x"]), py(point["y"])
        r = 7 if point.get("highlight") else 5.2
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{point["color"]}" '
            f'opacity="{0.95 if point.get("highlight") else 0.8}"/>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{cy - 12:.1f}" class="point-label" text-anchor="middle">{point["label"]}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)


def heatmap(matrix: pd.DataFrame, labels: dict[str, str]) -> str:
    keys = list(matrix.columns)
    cells = []
    for row in keys:
        for col in keys:
            value = float(matrix.loc[row, col])
            if row == col:
                style = "background:var(--ink);color:var(--paper)"
            elif value >= 0:
                style = f"background:rgba(15,68,56,{0.10 + value * 0.72:.2f});color:{'#fff' if value > 0.45 else 'var(--ink)'}"
            else:
                style = f"background:rgba(142,43,43,{0.10 + abs(value) * 0.72:.2f});color:{'#fff' if abs(value) > 0.45 else 'var(--ink)'}"
            cells.append(
                f'<div class="hm-cell" style="{style}" dir="ltr">{value:+.2f}</div>'
            )
    header = "".join(f'<div class="hm-head">{labels[k]}</div>' for k in keys)
    rows = []
    for i, row in enumerate(keys):
        rows.append(f'<div class="hm-head hm-side">{labels[row]}</div>')
        rows.append("".join(cells[i * len(keys):(i + 1) * len(keys)]))
    return (
        '<div class="heatmap">'
        f'<div class="hm-corner"></div>{header}'
        + "".join(rows)
        + "</div>"
    )
