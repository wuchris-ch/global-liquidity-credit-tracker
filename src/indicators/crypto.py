"""Zcash and Ethena against Bitcoin, dollar liquidity and stablecoin supply."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..config import CURATED_DATA_PATH
from ..etl.fetcher import DataFetcher
from .fed_watch import balance_sheet, _series


FOCUS = {
    "zcash_price": {"name": "Zcash", "symbol": "ZEC"},
    "ena_price": {"name": "Ethena", "symbol": "ENA"},
}
RETURN_WEEKS = (1, 4, 13, 52)
BETA_WEEKS = 52
CORRELATION_WEEKS = 104
MIN_WEEKS = 40
TEST_READY_WEEKS = 260


def _weekly(series: pd.Series) -> pd.Series:
    return series.resample("W-FRI").last().ffill(limit=1)


def _completed(series: pd.Series) -> pd.Series:
    """Drop the week still in progress."""
    today = pd.Timestamp.now().normalize()
    weekly = _weekly(series)
    return weekly[weekly.index < today]


def _correlation(left: pd.Series, right: pd.Series, weeks: int) -> dict | None:
    pair = pd.concat([left, right], axis=1).dropna().iloc[-weeks:]
    if len(pair) < MIN_WEEKS:
        return None
    return {"value": round(float(pair.corr().iloc[0, 1]), 2), "weeks": len(pair)}


def bitcoin_split(returns: pd.Series, bitcoin: pd.Series) -> dict | None:
    """Split a coin's recent move into its Bitcoin share and its own share."""
    pair = pd.concat([returns, bitcoin], axis=1, keys=["coin", "btc"]).dropna()
    if len(pair) < BETA_WEEKS + 13:
        return None
    # Estimate on the year before the move, so the move cannot explain itself.
    sample, recent = pair.iloc[-BETA_WEEKS - 13 : -13], pair.iloc[-13:]
    beta = float(sample.cov().iloc[0, 1] / sample["btc"].var())
    shared = float(sample.corr().iloc[0, 1] ** 2)
    total = float(recent["coin"].sum())
    from_bitcoin = beta * float(recent["btc"].sum())
    return {
        "beta": round(beta, 2),
        "variance_explained": round(shared, 2),
        "move_13w": round(float(np.expm1(total)), 4),
        "bitcoin_implied_13w": round(float(np.expm1(from_bitcoin)), 4),
        "own_move_13w": round(float(np.expm1(total - from_bitcoin)), 4),
    }


def describe_asset(
    prices: pd.Series,
    bitcoin: pd.Series,
    net_liquidity: pd.Series,
    glci: pd.Series | None,
    stablecoins: pd.Series,
) -> dict:
    weekly = _completed(prices)
    returns = np.log(weekly).diff()
    quarter = np.log(weekly).diff(13)
    daily = np.log(prices).diff().iloc[-90:]
    peak = prices.cummax()
    return {
        "price": round(float(prices.iloc[-1]), 6),
        "date": prices.index[-1].strftime("%Y-%m-%d"),
        "history_start": prices.index[0].strftime("%Y-%m-%d"),
        "weeks": int(weekly.notna().sum()),
        "enough_history_to_test": bool(weekly.notna().sum() >= TEST_READY_WEEKS),
        "returns": {
            str(weeks): round(float(prices.iloc[-1] / prices.iloc[-1 - 7 * weeks] - 1), 4)
            for weeks in RETURN_WEEKS
            if len(prices) > 7 * weeks
        },
        "drawdown": round(float(prices.iloc[-1] / peak.iloc[-1] - 1), 4),
        "peak_date": prices.idxmax().strftime("%Y-%m-%d"),
        "volatility_90d": round(float(daily.std() * np.sqrt(365)), 3),
        "bitcoin": bitcoin_split(returns, np.log(_completed(bitcoin)).diff()),
        "correlation_13w": {
            "net_liquidity": _correlation(
                quarter, _weekly(net_liquidity).pct_change(13), CORRELATION_WEEKS
            ),
            "stablecoins": _correlation(
                quarter, _completed(stablecoins).pct_change(13), CORRELATION_WEEKS
            ),
            "glci": _correlation(quarter, glci.diff(13), CORRELATION_WEEKS)
            if glci is not None
            else None,
        },
        "data": [
            {"date": date.strftime("%Y-%m-%d"), "value": round(float(value), 6)}
            for date, value in weekly.dropna().iloc[-260:].items()
        ],
    }


def describe_supply(supply: pd.Series) -> dict:
    latest = float(supply.iloc[-1])
    return {
        "date": supply.index[-1].strftime("%Y-%m-%d"),
        "billions": round(latest / 1e9, 2),
        "change_4w": round(latest / float(supply.iloc[-29]) - 1, 4),
        "change_13w": round(latest / float(supply.iloc[-92]) - 1, 4),
        "from_peak": round(latest / float(supply.max()) - 1, 4),
        "peak_billions": round(float(supply.max()) / 1e9, 2),
        "peak_date": supply.idxmax().strftime("%Y-%m-%d"),
        "data": [
            {"date": date.strftime("%Y-%m-%d"), "value": round(float(value) / 1e9, 3)}
            for date, value in _completed(supply).dropna().iloc[-260:].items()
        ],
    }


def compute_crypto(
    save: bool = False,
    fetcher: DataFetcher | None = None,
) -> dict:
    fetcher = fetcher or DataFetcher()
    bitcoin = _series(fetcher, "bitcoin_price")
    stablecoins = _series(fetcher, "stablecoin_supply")
    usde = _series(fetcher, "usde_supply")
    staking_yield = _series(fetcher, "susde_yield")
    bill_rate = _series(fetcher, "treasury_3m")
    net_liquidity = balance_sheet(fetcher)["net_liquidity"]

    glci = None
    glci_path = CURATED_DATA_PATH / "indices" / "glci.parquet"
    if glci_path.exists():
        frame = pd.read_parquet(glci_path)
        glci = pd.Series(frame["value"].to_numpy(), index=pd.to_datetime(frame["date"]))

    assets = []
    for series_id, identity in FOCUS.items():
        prices = _series(fetcher, series_id)
        assets.append(
            {
                "id": series_id,
                **identity,
                **describe_asset(prices, bitcoin, net_liquidity, glci, stablecoins),
            }
        )

    ena = np.log(_completed(_series(fetcher, "ena_price"))).diff(4)
    recent_yield = float(staking_yield.iloc[-30:].mean())
    payload = {
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "assets": assets,
        "stablecoins": describe_supply(stablecoins),
        "ethena": {
            "usde": describe_supply(usde),
            "yield_30d": round(recent_yield, 2),
            "bill_rate": round(float(bill_rate.iloc[-1]), 2),
            "yield_over_bills": round(recent_yield - float(bill_rate.iloc[-1]), 2),
            "price_supply_correlation": _correlation(
                ena, _completed(usde).pct_change(4), CORRELATION_WEEKS
            ),
        },
    }
    if save:
        path = CURATED_DATA_PATH / "crypto" / "crypto.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, allow_nan=False))
    return payload
