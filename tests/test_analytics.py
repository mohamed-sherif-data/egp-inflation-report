"""Known-value checks on the frozen snapshot.

These are not "does it run" tests: each one pins a number that a reader of the
report can verify by hand from the CSV files in ``data/raw/latest``.
"""

from __future__ import annotations

import math

import pandas as pd
import pytest

from src import analytics, config


@pytest.fixture(scope="module")
def results() -> dict:
    return analytics.analyse()


def test_window_has_61_month_ends(results: dict) -> None:
    levels = results["levels"]
    assert len(levels) == 61
    assert levels.index[0] == pd.Timestamp(config.WINDOW_START)
    assert levels.index[-1] == pd.Timestamp(config.WINDOW_END)
    assert (levels.index == levels.index + pd.offsets.MonthEnd(0)).all()


def test_every_asset_starts_at_100(results: dict) -> None:
    first = results["levels"].iloc[0]
    assert all(abs(first - 100.0) < 1e-6), first.to_dict()


def test_no_missing_values_inside_window(results: dict) -> None:
    assert not results["levels"].isna().any().any()
    # Sharpe is undefined for cash: zero volatility, so one NaN is expected.
    missing = results["metrics"].drop(columns=["sharpe"]).isna().sum().sum()
    assert missing == 0
    assert results["metrics"]["sharpe"].isna().sum() == 1


def test_inflation_matches_cpi_ratio(results: dict) -> None:
    levels = results["levels"]
    expected = levels["cpi"].iloc[-1] / levels["cpi"].iloc[0] - 1.0
    assert results["metrics"].loc["cpi", "total_return"] == pytest.approx(expected, abs=1e-9)
    # The published figure: +136.0% over the five years.
    assert results["summary"]["inflation_total"] == pytest.approx(1.360, abs=0.002)


def test_buying_power_is_one_over_inflation(results: dict) -> None:
    s = results["summary"]
    assert s["pound_buying_power_left"] == pytest.approx(1 / (1 + s["inflation_total"]), rel=1e-9)
    assert s["pound_buying_power_left"] * 100 == pytest.approx(42.4, abs=0.15)


def test_stocks_beat_inflation_in_real_terms(results: dict) -> None:
    m = results["metrics"]
    assert m.loc["stocks", "real_index"] > m.loc["gold", "real_index"] > m.loc["usd", "real_index"]
    assert m.loc["cash", "real_index"] < 100.0
    assert results["summary"]["stocks_real_value"] == pytest.approx(317_500, abs=500)


def test_cash_loses_exactly_the_inflation_rate(results: dict) -> None:
    m = results["metrics"]
    assert m.loc["cash", "total_return"] == pytest.approx(0.0, abs=1e-12)
    assert m.loc["cash", "real_cagr"] == pytest.approx(-0.158, abs=0.002)


def test_returns_and_index_agree(results: dict) -> None:
    for key, row in results["metrics"].iterrows():
        assert (1 + row["total_return"]) == pytest.approx(row["nominal_value"] / config.INITIAL_AMOUNT, rel=1e-9)


def test_cagr_is_consistent_with_total_return(results: dict) -> None:
    years = 60 / 12
    for _, row in results["metrics"].iterrows():
        assert (1 + row["total_return"]) ** (1 / years) - 1 == pytest.approx(row["cagr"], abs=1e-9)


def test_max_drawdown_is_never_positive(results: dict) -> None:
    assert (results["metrics"]["max_dd"] <= 0).all()


def test_volatility_is_positive_and_finite(results: dict) -> None:
    vol = results["metrics"]["vol"]
    assert (vol >= 0).all()
    assert all(math.isfinite(v) for v in vol)


def test_correlation_matrix_is_symmetric_with_unit_diagonal(results: dict) -> None:
    corr = results["corr"]
    assert list(corr.index) == list(corr.columns)
    assert corr.values.diagonal() == pytest.approx([1.0] * len(corr))
    assert (corr.values == corr.values.T).all()


def test_stocks_and_gold_diversify(results: dict) -> None:
    corr = results["corr"]
    assert corr.loc["stocks", "gold"] < 0
    assert corr.loc["stocks", "usd"] < 0


def test_universe_has_thirty_unique_tickers(results: dict) -> None:
    stocks = results["stocks"]
    assert len(stocks) == 30
    assert stocks.index.is_unique
    assert set(stocks.index) == set(config.UNIVERSE_TICKERS)


def test_equal_weight_basket_is_the_row_mean() -> None:
    frame = pd.DataFrame({"a": [100.0, 110.0, 121.0], "b": [100.0, 90.0, 99.0]})
    returns = analytics.equal_weight_basket(frame)
    assert returns.tolist() == pytest.approx([0.0, 0.10])


def test_index_starts_one_hundred_and_matches_compounding() -> None:
    returns = pd.Series([0.10, -0.05, 0.02], index=pd.to_datetime(["2020-07-31", "2020-08-31", "2020-09-30"]))
    index = analytics.to_index(returns)
    assert index.iloc[0] == pytest.approx(100.0)
    assert index.iloc[0] == pytest.approx(100.0)
    assert index.iloc[-1] == pytest.approx(100.0 * 1.10 * 0.95 * 1.02)


def test_balanced_portfolio_trades_return_for_less_pain(results: dict) -> None:
    p = results["portfolios"].set_index("name")
    balanced = p.loc["متوازن 50/30/20"]
    stocks = p.loc["كل المبلغ في الأسهم"]
    assert balanced["vol"] < stocks["vol"]
    assert balanced["max_dd"] > stocks["max_dd"]  # smaller loss, closer to zero
    assert 0 < balanced["real_value"] < stocks["end_value"]
    assert 0 < balanced["real_value"] < stocks["real_value"]


def test_sectors_cover_every_stock(results: dict) -> None:
    sectors = results["sectors"]
    assert sectors["companies"].sum() == 30
    assert sectors["weight"].sum() == pytest.approx(1.0, abs=1e-6)


def test_post_window_starts_where_the_main_window_ends(results: dict) -> None:
    post = results["post"]
    assert not post.empty
    assert post.index[0] == pd.Timestamp(config.WINDOW_END)
    assert post.index[-1] > pd.Timestamp(config.WINDOW_END)
    assert (post > 0).all().all()


def test_post_window_continues_the_same_index(results: dict) -> None:
    levels, post = results["levels"], results["post"]
    for key in post.columns:
        assert post[key].iloc[0] == pytest.approx(levels[key].iloc[-1], rel=1e-9)


def test_snapshot_is_frozen_and_complete(results: dict) -> None:
    snapshot = results["snapshot"]
    meta = snapshot.meta
    assert meta["missing"] == []
    assert meta["rows"]["adjclose"] == len(snapshot.adjclose)
    assert meta["rows"]["cpi"] == len(snapshot.cpi)
    assert len(snapshot.adjclose) > 2000
    assert snapshot.cpi.index.max() >= pd.Timestamp("2025-06-30")
    assert snapshot.adjclose.index.max() >= pd.Timestamp("2026-10-31")
