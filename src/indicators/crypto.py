"""Zcash and Ethena against Bitcoin, dollar liquidity and their own on-chain data."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..config import CURATED_DATA_PATH
from ..etl.fetcher import DataFetcher
from ..parquet import read_frame
from .coin_drivers import buyback_path, move_shares, trend_check
from .fed_watch import _series, balance_sheet, describe_tests, signal_tests


FOCUS = {
    "zcash_price": {"name": "Zcash", "symbol": "ZEC"},
    "ena_price": {"name": "Ethena", "symbol": "ENA"},
}
TREND_COINS = {"bitcoin_price": "Bitcoin", "ethereum_price": "Ether", "zcash_price": "Zcash", "ena_price": "Ethena"}
# Coins that do a similar job, and so tend to share news.
PEERS = {
    "zcash_price": ("Monero and Dash", ("monero_price", "dash_price")),
    "ena_price": ("Aave and Lido", ("aave_price", "lido_price")),
}
MACRO_INPUTS = {
    "dollar_index": True, "oil_price": True, "real_yield_10y": False, "breakeven_10y": False,
    "corporate_baa_spread": False,
}
RETURN_WEEKS = (1, 4, 13, 52)
BETA_WEEKS = 52
CORRELATION_WEEKS = 104
MIN_WEEKS = 40
TEST_READY_WEEKS = 260
SIGNAL_WEEKS = 13
SIGNAL_LABELS = {
    "stablecoins": "Stablecoin supply growth",
    "shielded": "Shielded Zcash growth",
}
SIGNAL_ASSETS = {
    "stablecoins": ("bitcoin_price", "ethereum_price", "zcash_price"),
    "shielded": ("zcash_price",),
}


def _weekly(series: pd.Series) -> pd.Series:
    return series.resample("W-FRI").last().ffill(limit=1)


def _completed(series: pd.Series) -> pd.Series:
    """Drop the week still in progress."""
    today = pd.Timestamp.now().normalize()
    weekly = _weekly(series)
    return weekly[weekly.index < today]


def _optional(fetcher: DataFetcher, series_id: str) -> pd.Series | None:
    """Coin-specific sources are small projects, so losing one drops one section."""
    try:
        return _series(fetcher, series_id)
    except Exception as exc:
        print(f"  Crypto page: {series_id} unavailable ({exc})")
        return None


def _with_latest(weekly: pd.Series, series: pd.Series) -> pd.Series:
    """End a weekly chart on the newest reading, so it matches the quoted price."""
    if series.index[-1] <= weekly.index[-1]:
        return weekly
    return pd.concat([weekly, series.iloc[-1:]])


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
    shielded: pd.Series | None = None,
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
            "shielded": _correlation(
                quarter, _completed(shielded).pct_change(13), CORRELATION_WEEKS
            )
            if shielded is not None
            else None,
        },
        "data": [
            {"date": date.strftime("%Y-%m-%d"), "value": round(float(value), 6)}
            for date, value in _with_latest(weekly.dropna(), prices).iloc[-261:].items()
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
            for date, value in _with_latest(_completed(supply).dropna(), supply)
            .iloc[-261:]
            .items()
        ],
    }


def describe_shielded(shielded: pd.Series, total: pd.Series) -> dict:
    """Zcash held in private addresses, as coins and as a share of all coins."""
    share = (shielded / total.reindex(shielded.index, method="ffill")).dropna()
    latest = float(shielded.iloc[-1])

    def change(weeks: int) -> float:
        earlier = shielded.asof(shielded.index[-1] - pd.Timedelta(weeks=weeks))
        return round(latest / float(earlier) - 1, 4)

    return {
        "date": shielded.index[-1].strftime("%Y-%m-%d"),
        "coins": round(latest),
        "share": round(float(share.iloc[-1]), 4),
        "share_year_ago": round(
            float(share.asof(share.index[-1] - pd.Timedelta(weeks=52))), 4
        ),
        "change_4w": change(4),
        "change_13w": change(13),
        "change_52w": change(52),
        "peak_coins": round(float(shielded.max())),
        "peak_date": shielded.idxmax().strftime("%Y-%m-%d"),
        "data": [
            {"date": date.strftime("%Y-%m-%d"), "value": round(float(value) * 100, 2)}
            for date, value in _with_latest(_completed(share).dropna(), share)
            .iloc[-261:]
            .items()
        ],
    }


def describe_revenue(fees: pd.Series, revenue: pd.Series) -> dict:
    """What Ethena collects, and the part it keeps after paying sUSDe holders."""
    today = pd.Timestamp.now().normalize()
    fees, revenue = fees[fees.index < today], revenue[revenue.index < today]
    return {
        "date": revenue.index[-1].strftime("%Y-%m-%d"),
        "fees_30d": round(float(fees.iloc[-30:].sum())),
        "fees_previous_30d": round(float(fees.iloc[-60:-30].sum())),
        "kept_30d": round(float(revenue.iloc[-30:].sum())),
        "kept_previous_30d": round(float(revenue.iloc[-60:-30].sum())),
        "kept_1y": round(float(revenue.iloc[-365:].sum())),
    }


def evaluate_crypto_signals(
    fetcher: DataFetcher, stablecoins: pd.Series, shielded: pd.Series | None
) -> dict:
    """Ask whether growth in crypto's own money has come before returns."""
    levels = {"stablecoins": stablecoins, "shielded": shielded}
    signals = {
        name: _completed(level).pct_change(SIGNAL_WEEKS).dropna()
        for name, level in levels.items()
        if level is not None
    }
    rows = signal_tests(fetcher, signals, {name: SIGNAL_ASSETS[name] for name in signals})
    return describe_tests(signals, SIGNAL_LABELS, rows)


def _weekly_moves(fetcher: DataFetcher, inputs: dict[str, bool]) -> pd.DataFrame:
    """Weekly changes, in logs for prices and in points for yields."""
    columns = {}
    for series_id, relative in inputs.items():
        weekly = _completed(_series(fetcher, series_id))
        columns[series_id] = (np.log(weekly) if relative else weekly).diff()
    return pd.DataFrame(columns).ffill(limit=1)


def share_of_moves(fetcher: DataFetcher, series_id: str) -> dict | None:
    """Whose moves a coin shares: Bitcoin, Ether, similar coins, then the economy."""
    try:
        peer_label, peers = PEERS[series_id]
        similar = _weekly_moves(fetcher, dict.fromkeys(peers, True)).mean(axis=1).to_frame("similar")
        layers = [
            ("Bitcoin", _weekly_moves(fetcher, {"bitcoin_price": True})),
            ("Ether", _weekly_moves(fetcher, {"ethereum_price": True})),
            (peer_label, similar),
            ("Rates, dollar, credit and oil", _weekly_moves(fetcher, MACRO_INPUTS)),
        ]
        return move_shares(_weekly_moves(fetcher, {series_id: True})[series_id], layers)
    except Exception as exc:
        print(f"  Crypto page: share of moves for {series_id} unavailable ({exc})")
        return None


def trend_table(fetcher: DataFetcher) -> list[dict]:
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    rows = []
    for series_id, name in TREND_COINS.items():
        prices = _optional(fetcher, series_id)
        check = trend_check(prices, today) if prices is not None else None
        if check is not None:
            rows.append({"id": series_id, "name": name, **check})
    return rows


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
    shielded = _optional(fetcher, "zcash_shielded_supply")
    zcash_supply = _optional(fetcher, "zcash_total_supply")
    fees = _optional(fetcher, "ethena_fees")
    revenue = _optional(fetcher, "ethena_revenue")

    glci = None
    glci_path = CURATED_DATA_PATH / "indices" / "glci.parquet"
    if glci_path.exists():
        frame = read_frame(glci_path)
        glci = pd.Series(frame["value"].to_numpy(), index=pd.to_datetime(frame["date"]))

    assets = []
    for series_id, identity in FOCUS.items():
        prices = _series(fetcher, series_id)
        assets.append(
            {
                "id": series_id,
                **identity,
                **describe_asset(
                    prices,
                    bitcoin,
                    net_liquidity,
                    glci,
                    stablecoins,
                    shielded if series_id == "zcash_price" else None,
                ),
                "moves": share_of_moves(fetcher, series_id),
            }
        )

    ena = np.log(_completed(_series(fetcher, "ena_price"))).diff(4)
    recent_yield = float(staking_yield.iloc[-30:].mean())
    payload = {
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "trend": trend_table(fetcher),
        "assets": assets,
        "stablecoins": describe_supply(stablecoins),
        "signals": evaluate_crypto_signals(fetcher, stablecoins, shielded),
        "zcash": {
            "shielded": describe_shielded(shielded, zcash_supply)
            if shielded is not None and zcash_supply is not None
            else None,
        },
        "ethena": {
            "usde": describe_supply(usde),
            "buybacks": buyback_path(usde, staking_yield, bill_rate),
            "yield_30d": round(recent_yield, 2),
            "bill_rate": round(float(bill_rate.iloc[-1]), 2),
            "yield_over_bills": round(recent_yield - float(bill_rate.iloc[-1]), 2),
            "price_supply_correlation": _correlation(
                ena, _completed(usde).pct_change(4), CORRELATION_WEEKS
            ),
            "revenue": describe_revenue(fees, revenue)
            if fees is not None and revenue is not None
            else None,
        },
    }
    if save:
        path = CURATED_DATA_PATH / "crypto" / "crypto.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, allow_nan=False))
    return payload
