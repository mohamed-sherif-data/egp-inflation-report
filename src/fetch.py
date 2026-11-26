"""Download every input the report needs and freeze it as a dated snapshot.

Three sources, all free and key-less:

* Yahoo Finance chart endpoint  -> daily prices for EGX stocks and benchmarks
* TradingView scanner endpoint  -> market cap + sector, used for selection only
* DBnomics (IMF/CPI)            -> monthly Egypt CPI, the deflator

The snapshot is written to ``data/raw/<date>/`` and mirrored to
``data/raw/latest/`` so the analysis step can run offline forever after.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from . import config

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

TV_URL = "https://scanner.tradingview.com/egypt/scan"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
CPI_URL = "https://api.db.nomics.world/v22/series/IMF/CPI/M.EG.PCPI_IX?observations=1"

RETRIES = 3
PAUSE = 0.6  # seconds between calls


class FetchError(RuntimeError):
    pass


def _get(url: str, *, data: bytes | None = None, headers: dict | None = None) -> bytes:
    merged = {"User-Agent": UA}
    if headers:
        merged.update(headers)
    last: Exception | None = None
    for attempt in range(RETRIES):
        try:
            request = urllib.request.Request(url, data=data, headers=merged)
            with urllib.request.urlopen(request, timeout=45) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError) as exc:  # noqa: PERF203
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise FetchError(f"{url} failed after {RETRIES} attempts: {last}")


def _epoch(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


# --------------------------------------------------------------------------
# TradingView: market cap snapshot, used only to justify the universe choice
# --------------------------------------------------------------------------
def fetch_market_caps(limit: int = 45) -> pd.DataFrame:
    body = {
        "filter": [{"left": "exchange", "operation": "equal", "right": "EGX"}],
        "options": {"lang": "en"},
        "columns": ["name", "description", "market_cap_basic", "sector", "close"],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, limit],
    }
    raw = _get(TV_URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    payload = json.loads(raw)
    rows = [
        {
            "ticker": item["d"][0],
            "name_en": item["d"][1],
            "market_cap": item["d"][2],
            "tv_sector": item["d"][3],
            "last_close": item["d"][4],
        }
        for item in payload["data"]
    ]
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Yahoo Finance: daily OHLC + adjusted close
# --------------------------------------------------------------------------
def fetch_prices(symbol: str, start: str, end: str) -> pd.DataFrame:
    query = urllib.parse.urlencode(
        {
            "period1": _epoch(start),
            "period2": _epoch(end),
            "interval": "1d",
            "events": "div,splits",
        }
    )
    url = YAHOO_URL.format(symbol=urllib.parse.quote(symbol)) + "?" + query
    payload = json.loads(_get(url))
    result = payload["chart"]["result"]
    if not result:
        raise FetchError(f"no chart result for {symbol}")
    node = result[0]
    stamps = node.get("timestamp") or []
    if not stamps:
        raise FetchError(f"empty series for {symbol}")
    quote = node["indicators"]["quote"][0]
    frame = pd.DataFrame(
        {
            "date": [datetime.fromtimestamp(ts, tz=timezone.utc).date() for ts in stamps],
            "close": quote["close"],
            "volume": quote["volume"],
        }
    )
    adj = node["indicators"].get("adjclose")
    frame["adjclose"] = adj[0]["adjclose"] if adj else frame["close"]
    frame = frame.dropna(subset=["adjclose"]).set_index("date")
    frame.index = pd.to_datetime(frame.index)
    return frame


# --------------------------------------------------------------------------
# DBnomics: monthly CPI (IMF), the only source with a stable free API
# --------------------------------------------------------------------------
def fetch_cpi() -> pd.Series:
    payload = json.loads(_get(CPI_URL))
    doc = payload["series"]["docs"][0]
    periods = doc["period"]
    values = doc["value"]
    index = pd.to_datetime([p + "-01" for p in periods]) + pd.offsets.MonthEnd(0)
    series = pd.Series(values, index=index, name="cpi", dtype="float64")
    return series.dropna().sort_index()


# --------------------------------------------------------------------------
# Snapshot assembly
# --------------------------------------------------------------------------
def build_snapshot(target: Path) -> dict:
    target.mkdir(parents=True, exist_ok=True)
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    print("• TradingView market caps ...")
    caps = fetch_market_caps()
    caps.to_csv(target / "market_caps.csv", index=False, encoding="utf-8-sig")

    symbols: dict[str, str] = {ticker: f"{ticker}.CA" for ticker, *_ in config.UNIVERSE}
    symbols.update({key: sym for key, _, sym in config.BENCHMARKS})

    adj: dict[str, pd.Series] = {}
    close: dict[str, pd.Series] = {}
    volume: dict[str, pd.Series] = {}
    for key, symbol in symbols.items():
        print(f"  · {key:<6} {symbol}")
        frame = fetch_prices(symbol, config.FETCH_START, config.FETCH_END)
        adj[key] = frame["adjclose"]
        close[key] = frame["close"]
        volume[key] = frame["volume"]
        time.sleep(PAUSE)

    adj_df = pd.DataFrame(adj).sort_index()
    close_df = pd.DataFrame(close).sort_index()
    volume_df = pd.DataFrame(volume).sort_index()

    print("• Egypt CPI (DBnomics/IMF) ...")
    cpi = fetch_cpi()

    adj_df.to_csv(target / "prices_adjclose.csv", encoding="utf-8-sig")
    close_df.to_csv(target / "prices_close.csv", encoding="utf-8-sig")
    volume_df.to_csv(target / "volume.csv", encoding="utf-8-sig")
    cpi.to_frame().to_csv(target / "cpi.csv", encoding="utf-8-sig")

    universe = pd.DataFrame(
        [
            {
                "ticker": ticker,
                "name_ar": name_ar,
                "name_en": name_en,
                "sector": sector,
                "sector_ar": config.SECTORS[sector],
            }
            for ticker, name_ar, name_en, sector in config.UNIVERSE
        ]
    )
    cap_map = caps.set_index("ticker")["market_cap"]
    universe["market_cap"] = universe["ticker"].map(cap_map)
    universe["median_volume"] = universe["ticker"].map(volume_df.median())
    universe.to_csv(target / "universe.csv", index=False, encoding="utf-8-sig")

    meta = {
        "fetched_at": fetched_at,
        "snapshot": target.name,
        "window": [config.WINDOW_START, config.WINDOW_END],
        "rows": {"adjclose": int(len(adj_df)), "cpi": int(len(cpi))},
        "cpi_range": [str(cpi.index[0].date()), str(cpi.index[-1].date())],
        "sources": {
            "prices": "Yahoo Finance chart API (unofficial, free)",
            "market_cap": "TradingView scanner endpoint (public)",
            "cpi": "DBnomics — IMF/CPI, monthly, Egypt",
        },
        "missing": sorted(set(universe["ticker"]) - set(adj_df.columns)),
    }
    (target / "meta.json").write_text(
        json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    return meta


def mirror_latest(source: Path) -> None:
    """Copy the snapshot to ``data/raw/latest`` so the analysis runs offline."""
    config.LATEST_DIR.mkdir(parents=True, exist_ok=True)
    for item in source.glob("*"):
        if item.is_file():
            (config.LATEST_DIR / item.name).write_bytes(item.read_bytes())
    stamp = {"mirrored_from": source.name, "mirrored_at": date.today().isoformat()}
    (config.LATEST_DIR / "mirror.json").write_text(json.dumps(stamp, indent=1), encoding="utf-8")


def main() -> None:
    stamp = date.today().isoformat()
    target = config.RAW_DIR / stamp
    if target.exists() and any(target.glob("*.csv")):
        raise SystemExit(f"{target} already exists — refusing to overwrite a snapshot")
    meta = build_snapshot(target)
    mirror_latest(target)
    print(json.dumps(meta, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
