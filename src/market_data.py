"""Market Data Layer: real OHLCV via yfinance with reliable fallback, ATR, 52w percentile, US trading calendar."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd
import requests
import yfinance as yf

from config.assets import ASSETS, AssetSpec


class DataAcquisitionError(RuntimeError):
    """Structured error raised when real market data cannot be obtained from any reliable source."""

    def __init__(self, symbol: str, errors: List[str]):
        self.symbol = symbol
        self.errors = errors
        super().__init__(f"Failed to acquire real market data for {symbol}: {'; '.join(errors)}")


# ---------------------------------------------------------------------------
# Exact NYSE Trading Calendar (deterministic for any Gregorian year)
# ---------------------------------------------------------------------------

def _observed_holiday(d: date) -> date:
    if d.weekday() == 5:  # Saturday -> Friday
        return d - timedelta(days=1)
    if d.weekday() == 6:  # Sunday -> Monday
        return d + timedelta(days=1)
    return d


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + (n - 1) * 7)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    if month == 12:
        nxt = date(year + 1, 1, 1)
    else:
        nxt = date(year, month + 1, 1)
    last = nxt - timedelta(days=1)
    offset = (last.weekday() - weekday) % 7
    return last - timedelta(days=offset)


def _easter_sunday(year: int) -> date:
    """Meeus/Jones/Butcher Gregorian Easter algorithm."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def nyse_holidays(year: int) -> Set[date]:
    hols: Set[date] = set()
    # New Year's Day (and check next year's Jan 1 if it falls on Saturday -> Dec 31 observed)
    hols.add(_observed_holiday(date(year, 1, 1)))
    if date(year + 1, 1, 1).weekday() == 5:
        hols.add(date(year, 12, 31))
    hols.add(_nth_weekday(year, 1, 0, 3))         # MLK Day
    hols.add(_nth_weekday(year, 2, 0, 3))         # Presidents' Day
    hols.add(_easter_sunday(year) - timedelta(days=2))  # Good Friday
    hols.add(_last_weekday(year, 5, 0))           # Memorial Day
    if year >= 2022:
        hols.add(_observed_holiday(date(year, 6, 19)))  # Juneteenth
    hols.add(_observed_holiday(date(year, 7, 4)))       # Independence Day
    hols.add(_nth_weekday(year, 9, 0, 1))         # Labor Day
    hols.add(_nth_weekday(year, 11, 3, 4))        # Thanksgiving
    hols.add(_observed_holiday(date(year, 12, 25)))     # Christmas
    return hols


def is_us_trading_day(d: date) -> bool:
    if d.weekday() >= 5:
        return False
    return d not in nyse_holidays(d.year)


def next_us_trading_day(d: date) -> date:
    cur = d + timedelta(days=1)
    while not is_us_trading_day(cur):
        cur += timedelta(days=1)
    return cur


def is_last_us_trading_day_of_week(d: date) -> bool:
    if not is_us_trading_day(d):
        return False
    nxt = next_us_trading_day(d)
    return nxt.isocalendar()[:2] != d.isocalendar()[:2]


def is_last_us_trading_day_of_month(d: date) -> bool:
    if not is_us_trading_day(d):
        return False
    nxt = next_us_trading_day(d)
    return nxt.month != d.month


def is_last_us_trading_day_of_year(d: date) -> bool:
    if not is_us_trading_day(d):
        return False
    nxt = next_us_trading_day(d)
    return nxt.year != d.year


# ---------------------------------------------------------------------------
# Real OHLCV Acquisition (yfinance primary + Binance/Stooq fallback)
# ---------------------------------------------------------------------------

def _fetch_yfinance(symbol: str, lookback_days: int = 420) -> pd.DataFrame:
    end_dt = datetime.now(timezone.utc) + timedelta(days=2)
    start_dt = end_dt - timedelta(days=lookback_days)
    ticker = yf.Ticker(symbol)
    df = ticker.history(
        start=start_dt.strftime("%Y-%m-%d"),
        end=end_dt.strftime("%Y-%m-%d"),
        interval="1d",
        auto_adjust=False,
    )
    if df is None or df.empty:
        # Retry via yf.download
        df = yf.download(
            symbol,
            start=start_dt.strftime("%Y-%m-%d"),
            end=end_dt.strftime("%Y-%m-%d"),
            interval="1d",
            progress=False,
            auto_adjust=False,
        )
    if df is None or df.empty:
        raise ValueError("Empty dataframe from yfinance")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] for c in df.columns]
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Open", "High", "Low", "Close"])
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    if len(df) < 20:
        raise ValueError(f"Insufficient bars ({len(df)}) from yfinance")
    return df


def _fetch_binance_btc(lookback_days: int = 420) -> pd.DataFrame:
    """Reliable public Binance REST fallback for BTC-USD."""
    limit = min(max(lookback_days, 100), 1000)
    resp = requests.get(
        "https://api.binance.com/api/v3/klines",
        params={"symbol": "BTCUSDT", "interval": "1d", "limit": limit},
        timeout=15,
    )
    resp.raise_for_status()
    rows = resp.json()
    records = []
    for r in rows:
        dt = datetime.fromtimestamp(r[0] / 1000.0, tz=timezone.utc).replace(tzinfo=None)
        records.append({
            "Date": dt,
            "Open": float(r[1]),
            "High": float(r[2]),
            "Low": float(r[3]),
            "Close": float(r[4]),
            "Volume": float(r[5]),
        })
    df = pd.DataFrame(records).set_index("Date").sort_index()
    if len(df) < 20:
        raise ValueError("Insufficient bars from Binance fallback")
    return df


def _fetch_stooq_fallback(symbol: str) -> pd.DataFrame:
    """Fallback daily CSV from Stooq for major indices/commodities."""
    stooq_map = {
        "^GSPC": "^spx",
        "^NDX": "^ndx",
        "GC=F": "gc.f",
        "CL=F": "cl.f",
    }
    stq = stooq_map.get(symbol)
    if not stq:
        raise ValueError(f"No Stooq mapping for {symbol}")
    url = f"https://stooq.com/q/d/l/?s={stq}&i=d"
    df = pd.read_csv(url)
    if df is None or df.empty or "Close" not in df.columns:
        raise ValueError("Empty CSV from Stooq")
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()
    if "Volume" not in df.columns:
        df["Volume"] = 0.0
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Open", "High", "Low", "Close"])
    df = df.tail(420)
    if len(df) < 20:
        raise ValueError("Insufficient bars from Stooq")
    return df


def fetch_asset_ohlcv(asset: AssetSpec, lookback_days: int = 420) -> Tuple[pd.DataFrame, str]:
    """Fetch real OHLCV dataframe with automatic fallback. Never fabricates data."""
    errors: List[str] = []
    try:
        return _fetch_yfinance(asset.symbol, lookback_days=lookback_days), "yfinance"
    except Exception as exc:
        errors.append(f"yfinance: {exc}")

    if asset.symbol == "BTC-USD":
        try:
            return _fetch_binance_btc(lookback_days=lookback_days), "binance"
        except Exception as exc:
            errors.append(f"binance: {exc}")
    else:
        try:
            return _fetch_stooq_fallback(asset.symbol), "stooq"
        except Exception as exc:
            errors.append(f"stooq: {exc}")

    raise DataAcquisitionError(asset.symbol, errors)


def compute_market_metrics(df: pd.DataFrame, source: str, kline_bars: int = 60) -> Dict[str, Any]:
    """Compute latest price, returns, ATR(14), realized vol, 52w percentile, and K-line series."""
    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    op = df["Open"].astype(float)
    vol = df["Volume"].astype(float).fillna(0.0)

    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low).abs(),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr_14 = float(tr.rolling(14, min_periods=5).mean().iloc[-1])
    latest_close = float(close.iloc[-1])
    atr_pct = (atr_14 / latest_close) * 100.0 if latest_close > 0 else 0.0

    rets = close.pct_change().dropna()
    ret_1d = float(rets.iloc[-1] * 100.0) if len(rets) >= 1 else 0.0
    ret_5d = float(((close.iloc[-1] / close.iloc[-6]) - 1.0) * 100.0) if len(close) >= 6 else 0.0
    ret_20d = float(((close.iloc[-1] / close.iloc[-21]) - 1.0) * 100.0) if len(close) >= 21 else 0.0

    rv_daily_pct = float(rets.tail(20).std() * 100.0) if len(rets) >= 5 else 0.0
    rv_ann_pct = rv_daily_pct * math.sqrt(252.0)

    # 52-week window (approx 252 trading days or 365 calendar days)
    cutoff_52w = df.index[-1] - pd.Timedelta(days=365)
    df_52w = df[df.index >= cutoff_52w]
    high_52w = float(df_52w["High"].max())
    low_52w = float(df_52w["Low"].min())
    if high_52w > low_52w:
        pct_52w = (latest_close - low_52w) / (high_52w - low_52w)
    else:
        pct_52w = 0.5
    pct_52w = max(0.0, min(1.0, float(pct_52w)))

    if pct_52w >= 0.85:
        regime = "高位区"
    elif pct_52w <= 0.15:
        regime = "低位区"
    elif pct_52w >= 0.65:
        regime = "偏高区"
    elif pct_52w <= 0.35:
        regime = "偏低区"
    else:
        regime = "中轴区"

    # Export recent bars for interactive candlestick K-line chart
    tail_df = df.tail(kline_bars)
    klines = []
    for idx, row in tail_df.iterrows():
        klines.append({
            "date": idx.strftime("%Y-%m-%d"),
            "open": round(float(row["Open"]), 4),
            "high": round(float(row["High"]), 4),
            "low": round(float(row["Low"]), 4),
            "close": round(float(row["Close"]), 4),
            "volume": round(float(row["Volume"]), 2) if not math.isnan(float(row["Volume"])) else 0.0,
        })

    # Full close/high/low lookup table for backtesting
    history_rows = {}
    for idx, row in df.iterrows():
        d_str = idx.strftime("%Y-%m-%d")
        history_rows[d_str] = {
            "open": round(float(row["Open"]), 4),
            "high": round(float(row["High"]), 4),
            "low": round(float(row["Low"]), 4),
            "close": round(float(row["Close"]), 4),
        }

    return {
        "source": source,
        "last_date": df.index[-1].strftime("%Y-%m-%d"),
        "close": round(latest_close, 4),
        "ret_1d_pct": round(ret_1d, 2),
        "ret_5d_pct": round(ret_5d, 2),
        "ret_20d_pct": round(ret_20d, 2),
        "atr_14": round(atr_14, 4),
        "atr_pct": round(atr_pct, 2),
        "rv_daily_pct": round(rv_daily_pct, 2),
        "rv_ann_pct": round(rv_ann_pct, 2),
        "high_52w": round(high_52w, 4),
        "low_52w": round(low_52w, 4),
        "percentile_52w": round(pct_52w, 4),
        "regime_52w": regime,
        "klines": klines,
        "history": history_rows,
    }


def collect_market_data(lookback_days: int = 420) -> Dict[str, Any]:
    """Fetch real OHLCV & metrics for all 5 configured assets. Fails fast on missing data."""
    assets_data: Dict[str, Any] = {}
    for asset in ASSETS:
        df, src = fetch_asset_ohlcv(asset, lookback_days=lookback_days)
        assets_data[asset.symbol] = compute_market_metrics(df, src)
    return {
        "fetched_utc": datetime.now(timezone.utc).isoformat(),
        "assets": assets_data,
    }
