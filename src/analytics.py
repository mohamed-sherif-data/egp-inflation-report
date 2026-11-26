"""Turn the frozen snapshot into every figure the report shows.

Conventions that matter for reading the numbers:

* Everything is computed on **month-end** observations (60 months for the main
  window), because the EGX trades Sunday-Thursday while the benchmarks trade
  Monday-Friday; a monthly grid is the only honest common calendar.
* The equity basket is **equal-weighted and rebalanced monthly**.
* ``cagr`` is the annualised growth of the index; ``real_cagr`` deflates the
  same index by the official CPI index before annualising.
* The risk-free rate is taken as zero and said so; Egypt had no free,
  machine-readable T-bill series inside the window.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import config


class DataError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# Loading and alignment
# --------------------------------------------------------------------------
@dataclass
class Snapshot:
    adjclose: pd.DataFrame
    volume: pd.DataFrame
    cpi: pd.Series
    universe: pd.DataFrame
    meta: dict


def load_snapshot(base: Path | None = None) -> Snapshot:
    root = base or config.LATEST_DIR
    if not root.exists():
        raise DataError(f"no snapshot at {root} — run `python -m src.fetch` first")
    adj = pd.read_csv(root / "prices_adjclose.csv", index_col=0, parse_dates=True)
    vol = pd.read_csv(root / "volume.csv", index_col=0, parse_dates=True)
    cpi = pd.read_csv(root / "cpi.csv", index_col=0, parse_dates=True)["cpi"]
    universe = pd.read_csv(root / "universe.csv")
    meta = json.loads((root / "meta.json").read_text(encoding="utf-8"))
    return Snapshot(adjclose=adj, volume=vol, cpi=cpi, universe=universe, meta=meta)


def to_monthly(frame: pd.DataFrame | pd.Series) -> pd.DataFrame | pd.Series:
    return frame.resample("ME").last()


def window(series: pd.Series, start: str, end: str) -> pd.Series:
    return series.loc[start:end].dropna()


# --------------------------------------------------------------------------
# Metric primitives
# --------------------------------------------------------------------------
def total_return(index: pd.Series) -> float:
    return float(index.iloc[-1] / index.iloc[0] - 1.0)


def cagr(index: pd.Series, periods_per_year: int = 12) -> float:
    months = len(index) - 1
    if months <= 0:
        raise DataError("index needs at least two observations")
    return float((index.iloc[-1] / index.iloc[0]) ** (periods_per_year / months) - 1.0)


def annual_vol(returns: pd.Series, periods_per_year: int = 12) -> float:
    return float(returns.std(ddof=1) * np.sqrt(periods_per_year))


def max_drawdown(index: pd.Series) -> tuple[float, str | None]:
    peak = index.cummax()
    drawdown = index / peak - 1.0
    trough = drawdown.idxmin()
    return float(drawdown.min()), (trough.strftime("%Y-%m") if trough is not None else None)


def sharpe(index: pd.Series, risk_free: float = 0.0) -> float:
    returns = index.pct_change().dropna()
    vol = annual_vol(returns)
    if vol == 0:
        return float("nan")
    return float((cagr(index) - risk_free) / vol)


def deflate(index: pd.Series, cpi: pd.Series) -> pd.Series:
    """Real (purchasing-power) index, rebased to 100 at the first observation."""
    common = index.index.intersection(cpi.index)
    if len(common) < 2:
        raise DataError("index and CPI do not overlap")
    ratio = cpi.loc[common] / cpi.loc[common].iloc[0]
    real = index.loc[common] / ratio
    return real / real.iloc[0] * 100.0


# --------------------------------------------------------------------------
# Assets
# --------------------------------------------------------------------------
def monthly_returns(monthly: pd.DataFrame) -> pd.DataFrame:
    return monthly.pct_change(fill_method=None).dropna(how="all")


def equal_weight_basket(monthly: pd.DataFrame) -> pd.Series:
    returns = monthly_returns(monthly)
    if returns.isna().any().any():
        bad = returns.columns[returns.isna().any()].tolist()
        raise DataError(f"missing monthly returns for {bad}")
    return returns.mean(axis=1)


def to_index(returns: pd.Series, base: float = 100.0) -> pd.Series:
    """Build an index from monthly returns, anchored at the previous month-end."""
    if len(returns) == 0:
        raise DataError("cannot index an empty return series")
    growth = (1.0 + returns).cumprod() * base
    anchor_date = returns.index[0] - pd.offsets.MonthEnd(1)
    anchor = pd.Series([base], index=[anchor_date])
    return pd.concat([anchor, growth]).sort_index()


def index_from_prices(prices: pd.Series) -> pd.Series:
    """Month-end prices inside the window -> index rebased to 100 at the first month."""
    monthly = prices.resample("ME").last().loc[config.WINDOW_START:config.WINDOW_END].dropna()
    if len(monthly) != 61:
        raise DataError(f"expected 61 month-end prices, found {len(monthly)}")
    return to_index(monthly.pct_change(fill_method=None).dropna())


def build_assets(snapshot: Snapshot) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (monthly levels inside the window, monthly levels after it)."""
    adj = snapshot.adjclose.copy()
    missing = [t for t in config.UNIVERSE_TICKERS if t not in adj.columns]
    if missing:
        raise DataError(f"tickers missing from snapshot: {missing}")

    usd = adj["usd"]
    gold_egp = adj["gold"] * usd
    sp500_egp = adj["sp500"] * usd

    stock_prices = to_monthly(adj[config.UNIVERSE_TICKERS]).loc[
        config.WINDOW_START:config.WINDOW_END
    ]
    stocks = to_index(equal_weight_basket(stock_prices))

    levels = pd.DataFrame(
        {
            "stocks": stocks,
            "gold": index_from_prices(gold_egp),
            "usd": index_from_prices(usd),
            "sp500": index_from_prices(sp500_egp),
        }
    )
    cpi_monthly = snapshot.cpi.resample("ME").last().loc[config.WINDOW_START:config.WINDOW_END]
    levels["cpi"] = cpi_monthly / cpi_monthly.iloc[0] * 100.0
    levels["cash"] = 100.0

    levels = levels.loc[config.WINDOW_START:config.WINDOW_END]
    if len(levels) != 61:
        raise DataError(f"expected 61 month-end levels, found {len(levels)}")
    if levels.isna().any().any():
        raise DataError("NaNs inside the analysis window")
    if abs(float(levels.iloc[0].min()) - 100.0) > 1e-6:
        raise DataError("every asset must start at 100")

    post = pd.DataFrame(
        {
            "stocks": to_index(
                equal_weight_basket(
                    to_monthly(adj[config.UNIVERSE_TICKERS]).loc[config.WINDOW_START:config.POST_END]
                )
            ),
            "gold": to_index(gold_egp.resample("ME").last().loc[config.WINDOW_START:config.POST_END].pct_change(fill_method=None).dropna()),
            "usd": to_index(usd.resample("ME").last().loc[config.WINDOW_START:config.POST_END].pct_change(fill_method=None).dropna()),
            "sp500": to_index(sp500_egp.resample("ME").last().loc[config.WINDOW_START:config.POST_END].pct_change(fill_method=None).dropna()),
        }
    )
    post = post.loc[config.WINDOW_END:config.POST_END]
    return levels, post


def metrics_table(levels: pd.DataFrame, cpi: pd.Series) -> pd.DataFrame:
    rows = []
    for key in levels.columns:
        series = levels[key].dropna()
        real = deflate(series, cpi)
        dd, dd_date = max_drawdown(series)
        rets = series.pct_change().dropna()
        rows.append(
            {
                "asset": key,
                "label": config.ASSET_LABELS[key],
                "start": series.iloc[0],
                "end": series.iloc[-1],
                "total_return": total_return(series),
                "cagr": cagr(series),
                "real_cagr": cagr(real),
                "vol": annual_vol(rets),
                "max_dd": dd,
                "max_dd_date": dd_date,
                "sharpe": sharpe(series),
                "best_month": float(rets.max()),
                "worst_month": float(rets.min()),
                "up_months": int((rets > 0).sum()),
                "months": int(len(rets)),
                "real_index": float(real.iloc[-1]),
                "nominal_value": float(series.iloc[-1] / 100.0 * config.INITIAL_AMOUNT),
            }
        )
    return pd.DataFrame(rows).set_index("asset")


# --------------------------------------------------------------------------
# Portfolios
# --------------------------------------------------------------------------
PORTFOLIOS: list[tuple[str, dict[str, float]]] = [
    ("كل المبلغ في الأسهم", {"stocks": 1.0}),
    ("متوازن 50/30/20", {"stocks": 0.5, "gold": 0.3, "usd": 0.2}),
    ("ذهب ودولار فقط", {"gold": 0.5, "usd": 0.5}),
    ("ذهب فقط", {"gold": 1.0}),
]


def portfolio_levels(levels: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    total = sum(weights.values())
    if abs(total - 1.0) > 1e-9:
        raise DataError(f"weights must sum to 1, got {total}")
    rets = levels[list(weights)].pct_change().dropna()
    blended = (rets * pd.Series(weights)).sum(axis=1)
    return to_index(blended)


def portfolio_table(levels: pd.DataFrame, cpi: pd.Series) -> pd.DataFrame:
    rows = []
    for name, weights in PORTFOLIOS:
        series = portfolio_levels(levels, weights)
        real = deflate(series, cpi)
        dd, dd_date = max_drawdown(series)
        rows.append(
            {
                "name": name,
                "weights": " · ".join(
                    f"{int(w * 100)}% {config.ASSET_LABELS[k]}" for k, w in weights.items()
                ),
                "total_return": total_return(series),
                "cagr": cagr(series),
                "real_cagr": cagr(real),
                "vol": annual_vol(series.pct_change().dropna()),
                "max_dd": dd,
                "max_dd_date": dd_date,
                "end_value": float(series.iloc[-1] / 100.0 * config.INITIAL_AMOUNT),
                "real_value": float(real.iloc[-1] / 100.0 * config.INITIAL_AMOUNT),
            }
        )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Cross-sections
# --------------------------------------------------------------------------
def stock_table(snapshot: Snapshot, cpi: pd.Series) -> pd.DataFrame:
    monthly = to_monthly(snapshot.adjclose[config.UNIVERSE_TICKERS]).loc[
        config.WINDOW_START:config.WINDOW_END
    ]
    rows = []
    for ticker in config.UNIVERSE_TICKERS:
        series = monthly[ticker].dropna()
        if len(series) != 61:
            raise DataError(f"{ticker}: {len(series)} months instead of 61")
        real = deflate(series, cpi)
        dd, dd_date = max_drawdown(series)
        rows.append(
            {
                "ticker": ticker,
                "total_return": total_return(series),
                "cagr": cagr(series),
                "real_cagr": cagr(real),
                "vol": annual_vol(series.pct_change().dropna()),
                "max_dd": dd,
                "max_dd_date": dd_date,
                "end_value": float(series.iloc[-1] / series.iloc[0] * config.INITIAL_AMOUNT),
            }
        )
    table = pd.DataFrame(rows).set_index("ticker")
    return table.join(snapshot.universe.set_index("ticker")[["name_ar", "name_en", "sector", "sector_ar", "market_cap"]])


def sector_table(stocks: pd.DataFrame) -> pd.DataFrame:
    grouped = stocks.groupby("sector_ar").agg(
        companies=("name_ar", "count"),
        market_cap=("market_cap", "sum"),
        median_return=("total_return", "median"),
        mean_return=("total_return", "mean"),
        mean_real=("real_cagr", "mean"),
        mean_vol=("vol", "mean"),
        best=("total_return", "max"),
        worst=("total_return", "min"),
    )
    grouped["weight"] = grouped["market_cap"] / grouped["market_cap"].sum()
    return grouped.sort_values("market_cap", ascending=False)


def correlation_table(levels: pd.DataFrame) -> pd.DataFrame:
    keys = ["stocks", "gold", "usd", "sp500", "cpi"]
    return levels[keys].pct_change().dropna().corr()


def rolling_12m(levels: pd.DataFrame) -> pd.DataFrame:
    return levels.pct_change(12).dropna()


def post_window(post: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for key in ["stocks", "gold", "usd", "sp500"]:
        series = post[key].dropna()
        rows.append(
            {
                "asset": key,
                "label": config.ASSET_LABELS[key],
                "total_return": total_return(series),
                "cagr": cagr(series),
                "start": series.index[0].strftime("%Y-%m"),
                "end": series.index[-1].strftime("%Y-%m"),
            }
        )
    return pd.DataFrame(rows).set_index("asset")


# --------------------------------------------------------------------------
# One call that produces everything
# --------------------------------------------------------------------------
def analyse(base: Path | None = None) -> dict:
    snapshot = load_snapshot(base)
    levels, post = build_assets(snapshot)
    cpi = snapshot.cpi.resample("ME").last().loc[config.WINDOW_START:config.WINDOW_END]

    metrics = metrics_table(levels, cpi)
    stocks = stock_table(snapshot, cpi)
    sectors = sector_table(stocks)
    portfolios = portfolio_table(levels, cpi)
    corr = correlation_table(levels)
    rolling = rolling_12m(levels)
    later = post_window(post)

    stocks_index = to_index(
        equal_weight_basket(
            to_monthly(snapshot.adjclose[config.UNIVERSE_TICKERS]).loc[
                config.WINDOW_START:config.WINDOW_END
            ]
        )
    )

    inflation = total_return(levels["cpi"])
    devaluation = 1 / (levels["usd"].iloc[-1] / levels["usd"].iloc[0]) - 1

    summary = {
        "window": [levels.index[0].strftime("%Y-%m-%d"), levels.index[-1].strftime("%Y-%m-%d")],
        "months": int(len(levels) - 1),
        "initial_amount": config.INITIAL_AMOUNT,
        "inflation_total": inflation,
        "egp_vs_usd_drop": devaluation,
        "pound_buying_power_left": 1 / (1 + inflation),
        "stocks_total": float(metrics.loc["stocks", "total_return"]),
        "stocks_real_value": float(metrics.loc["stocks", "real_index"] / 100 * config.INITIAL_AMOUNT),
        "gold_total": float(metrics.loc["gold", "total_return"]),
        "gold_real_value": float(metrics.loc["gold", "real_index"] / 100 * config.INITIAL_AMOUNT),
        "usd_total": float(metrics.loc["usd", "total_return"]),
        "best_stock": stocks["total_return"].idxmax(),
        "worst_stock": stocks["total_return"].idxmin(),
        "best_sector": sectors["mean_return"].idxmax(),
        "worst_sector": sectors["mean_return"].idxmin(),
        "months_stocks_beat_inflation": int(
            (
                levels["stocks"].pct_change().dropna()
                > levels["cpi"].pct_change().dropna()
            ).sum()
        ),
        "corr_stocks_gold": float(corr.loc["stocks", "gold"]),
        "corr_stocks_usd": float(corr.loc["stocks", "usd"]),
        "snapshot_fetched_at": snapshot.meta.get("fetched_at"),
        "post_window": [post.index[0].strftime("%Y-%m"), post.index[-1].strftime("%Y-%m")],
    }

    return {
        "snapshot": snapshot,
        "levels": levels,
        "post": post,
        "cpi": cpi,
        "metrics": metrics,
        "stocks": stocks,
        "sectors": sectors,
        "portfolios": portfolios,
        "corr": corr,
        "rolling": rolling,
        "later": later,
        "stocks_index": stocks_index,
        "summary": summary,
    }


def save_processed(results: dict, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    results["levels"].to_csv(target / "assets_monthly.csv", encoding="utf-8-sig")
    results["metrics"].to_csv(target / "metrics.csv", encoding="utf-8-sig")
    results["stocks"].to_csv(target / "stocks.csv", encoding="utf-8-sig")
    results["sectors"].to_csv(target / "sectors.csv", encoding="utf-8-sig")
    results["portfolios"].to_csv(target / "portfolios.csv", index=False, encoding="utf-8-sig")
    results["corr"].to_csv(target / "correlation.csv", encoding="utf-8-sig")
    (target / "summary.json").write_text(
        json.dumps(results["summary"], indent=1, ensure_ascii=False), encoding="utf-8"
    )
