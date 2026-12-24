"""What drives a single coin: its trend, whose moves it shares, and when Ethena buys ENA back."""

from __future__ import annotations

import numpy as np
import pandas as pd


TREND_DAYS = 28
TRADE_COST = 0.0013
RECORD_START = "2020-01-01"
LIVE_START = "2026-12-24"  # the day this rule went on the site, so later results are a fair test
LIVE_MIN_DAYS = 7
SHARE_WEEKS = 104
MIN_SHARE_WEEKS = 52

# Share of protocol revenue spent on ENA once USDe supply averages this many billions
# over 14 days. Passed by Ethena governance in September 2026.
# https://gov.ethenafoundation.com/t/ethena-s-july-september-2026-governance-update/857
BUYBACK_STEPS = ((7.5, 5), (10.0, 10), (15.0, 15), (20.0, 20))
SUPPLY_DAYS = 14
GROWTH_DAYS = 28
GAP_BANDS = ((None, 0.0), (0.0, 5.0), (5.0, 10.0), (10.0, None))


def _performance(returns: pd.Series) -> dict:
    path = (1 + returns).cumprod()
    return {
        "multiple": round(float(path.iloc[-1]), 2),
        "worst_fall": round(float((path / path.cummax()).clip(upper=1).min() - 1), 3),
    }


def trend_check(prices: pd.Series, today: pd.Timestamp) -> dict | None:
    """Is the price above its level 28 days ago, and what following that has done.

    The rule reads one day's close and trades at the next, so nothing is known early.
    """
    daily = prices[prices.index < today].resample("D").last().ffill(limit=3).dropna()
    earlier = daily.shift(TREND_DAYS).dropna()
    if len(earlier) < 180:
        return None
    up = daily.reindex(earlier.index) > earlier
    held = up.astype(float).shift(2).fillna(0.0)
    returns = daily.pct_change().reindex(earlier.index).fillna(0.0)
    rule = held * returns - held.diff().abs().fillna(0.0) * TRADE_COST
    rule, returns, held = rule[RECORD_START:], returns[RECORD_START:], held[RECORD_START:]
    runs = (up != up.shift()).cumsum()
    live_rule, live_hold = rule[LIVE_START:], returns[LIVE_START:]
    return {
        "date": daily.index[-1].strftime("%Y-%m-%d"),
        "price": round(float(daily.iloc[-1]), 6),
        "earlier_price": round(float(earlier.iloc[-1]), 6),
        "up": bool(up.iloc[-1]),
        "since": up.index[runs == runs.iloc[-1]][0].strftime("%Y-%m-%d"),
        "start": rule.index[0].strftime("%Y-%m-%d"),
        "rule": _performance(rule),
        "hold": _performance(returns),
        "held": round(float(held.mean()), 2),
        "live": {
            "start": LIVE_START,
            "rule": round(float((1 + live_rule).prod() - 1), 4),
            "hold": round(float((1 + live_hold).prod() - 1), 4),
        }
        if len(live_rule) >= LIVE_MIN_DAYS
        else None,
    }


def move_shares(coin: pd.Series, layers: list[tuple[str, pd.DataFrame]]) -> dict | None:
    """Split a coin's weekly swings between layers, in order, and leave the rest as its own.

    Each layer gets only what it explains beyond the layers before it.
    """
    frame = pd.concat([coin.rename("coin"), *(data for _, data in layers)], axis=1).dropna().iloc[-SHARE_WEEKS:]
    if len(frame) < MIN_SHARE_WEEKS:
        return None
    y = frame["coin"].to_numpy()
    spread = ((y - y.mean()) ** 2).sum() / (len(y) - 1)
    rows, columns, explained = [], [], 0.0
    for label, data in layers:
        columns += list(data.columns)
        x = np.column_stack([np.ones(len(frame)), frame[columns]])
        beta, *_ = np.linalg.lstsq(x, y, rcond=None)
        left = y - x @ beta
        share = max(explained, 1 - (left @ left / (len(y) - x.shape[1])) / spread)
        rows.append({"label": label, "share": round(share - explained, 3)})
        explained = share
    return {"weeks": len(frame), "layers": rows, "own": round(1 - explained, 3)}


def _in_band(gap, band: tuple[float | None, float | None]):
    low, high = band
    return (True if low is None else gap >= low) & (True if high is None else gap < high)


def buyback_path(supply: pd.Series, staking_yield: pd.Series, bills: pd.Series) -> dict:
    """How far USDe is from the supply that starts ENA buybacks, and how it has grown before.

    USDe grows when staking it pays clearly more than Treasury bills.
    """
    supply = supply.resample("D").last().ffill(limit=3).dropna()
    average = supply.rolling(SUPPLY_DAYS).mean().dropna() / 1e9
    paid = staking_yield.resample("D").last().ffill(limit=3).rolling(7).mean()
    gap = (paid - bills.reindex(paid.index, method="ffill")).dropna()
    growth = (supply.shift(-GROWTH_DAYS) / supply - 1).dropna()
    past = pd.DataFrame({"gap": gap, "growth": growth}).dropna()
    current, now = float(average.iloc[-1]), float(gap.iloc[-1])
    bands = []
    for band in GAP_BANDS:
        found = past["growth"][_in_band(past["gap"], band)]
        if len(found) >= 2 * GROWTH_DAYS:
            bands.append({
                "low": band[0],
                "high": band[1],
                "median": round(float(found.median()), 3),
                "grew": round(float((found > 0).mean()), 2),
                "days": len(found),
                "now": bool(_in_band(now, band)),
            })
    active = [share for level, share in BUYBACK_STEPS if current >= level]
    upcoming = next((step for step in BUYBACK_STEPS if current < step[0]), None)
    return {
        "date": average.index[-1].strftime("%Y-%m-%d"),
        "average_billions": round(current, 2),
        "share_now": active[-1] if active else 0,
        "next_billions": upcoming[0] if upcoming else None,
        "next_share": upcoming[1] if upcoming else None,
        "growth_needed": round(upcoming[0] / current - 1, 3) if upcoming else None,
        "gap": round(now, 1),
        "since": past.index[0].strftime("%Y-%m-%d"),
        "bands": bands,
    }
