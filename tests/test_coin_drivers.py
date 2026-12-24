"""Trend, shared moves and buyback distance must use only what was known, and add up."""

import numpy as np
import pandas as pd
import pytest

from src.indicators import coin_drivers as drivers


def _daily(values, start="2025-01-01"):
    return pd.Series(np.asarray(values, dtype=float), index=pd.date_range(start, periods=len(values)))


def test_trend_reads_the_last_full_day_and_dates_the_turn():
    prices = _daily([100.0] * 250 + [90.0] * 10 + [500.0])
    check = drivers.trend_check(prices, today=prices.index[-1])
    assert check["price"] == 90.0 and check["earlier_price"] == 100.0
    assert not check["up"]
    # Flat is not up, so the downtrend starts with the first reading.
    assert check["since"] == prices.index[28].strftime("%Y-%m-%d")


def test_trend_rule_trades_a_day_after_the_signal():
    prices = _daily([100.0] * 249 + [200.0, 400.0, 800.0])
    check = drivers.trend_check(prices, today=prices.index[-1] + pd.Timedelta(days=1))
    # Up is first known at 200 and bought at 400, so only the last doubling counts.
    assert check["rule"]["multiple"] == pytest.approx(2 - drivers.TRADE_COST, abs=0.01)
    assert check["hold"]["multiple"] == 8.0


def test_trend_avoids_a_long_slide():
    prices = _daily(np.r_[np.linspace(100, 300, 300), np.linspace(300, 30, 300)])
    check = drivers.trend_check(prices, today=prices.index[-1] + pd.Timedelta(days=1))
    assert check["hold"]["worst_fall"] < -0.85 < -0.3 < check["rule"]["worst_fall"]


def test_live_record_waits_a_week():
    prices = _daily(np.linspace(100, 200, 400), start="2025-12-01")
    launch = pd.Timestamp(drivers.LIVE_START)
    assert drivers.trend_check(prices, launch + pd.Timedelta(days=5))["live"] is None
    live = drivers.trend_check(prices, launch + pd.Timedelta(days=10))["live"]
    assert live["rule"] == pytest.approx(live["hold"]) and live["hold"] > 0


def test_short_history_has_no_trend_record():
    assert drivers.trend_check(_daily(range(1, 100)), pd.Timestamp("2027-01-01")) is None


def test_move_shares_add_to_one_and_find_the_driver():
    weeks = pd.date_range("2024-01-05", periods=104, freq="W-FRI")
    rng = np.random.default_rng(1)
    shared, noise, other = (pd.Series(rng.normal(0, 0.1, 104), index=weeks) for _ in range(3))
    layers = [("Bitcoin", shared.to_frame("btc")), ("Other", other.to_frame("other"))]
    result = drivers.move_shares(shared + noise, layers)
    shares = [layer["share"] for layer in result["layers"]]
    assert sum(shares) + result["own"] == pytest.approx(1, abs=0.01)
    assert shares[0] == pytest.approx(0.5, abs=0.15)
    assert shares[1] < 0.05
    assert drivers.move_shares((shared + noise).iloc[:40], layers) is None


def _path(level, paid):
    days = 400
    index = pd.date_range("2025-06-01", periods=days)
    supply = pd.Series(level * 1e9, index=index)
    return drivers.buyback_path(supply, pd.Series(paid, index=index), pd.Series(4.0, index=index))


def test_buybacks_measure_the_distance_to_the_first_step():
    path = _path(5.0, 6.0)
    assert (path["share_now"], path["next_billions"], path["next_share"]) == (0, 7.5, 5)
    assert path["growth_needed"] == pytest.approx(0.5)
    assert path["gap"] == 2.0
    assert [band["now"] for band in path["bands"]] == [True]


def test_buybacks_report_the_step_in_force():
    path = _path(12.0, 3.0)
    assert (path["share_now"], path["next_billions"], path["next_share"]) == (10, 15.0, 15)
    assert path["bands"][0]["high"] == 0.0
    top = _path(25.0, 3.0)
    assert top["share_now"] == 20 and top["next_billions"] is None and top["growth_needed"] is None
