"""Coin prices must carry the day they closed, or every link with other markets is wrong."""

import pandas as pd

from src.config import get_series_config
from src.data_sources import coinbase


class _Session:
    def __init__(self, listed: str):
        self.headers = {}
        self.listed = pd.Timestamp(listed)
        self.pages = 0

    def get(self, url, params, timeout):
        self.pages += 1
        days = pd.date_range(params["start"], params["end"])
        rows = [[int(day.timestamp()), 0, 0, 0, float(day.dayofyear), 1] for day in days if day >= self.listed]
        return type("Reply", (), {"raise_for_status": lambda _: None, "json": lambda _: rows[::-1]})()


def test_candles_keep_their_utc_date_and_skip_today(monkeypatch):
    session = _Session("2025-01-01")
    monkeypatch.setattr(coinbase, "retrying_session", lambda: session)
    frame = coinbase.CoinbaseClient().get_series("ETH-USD", "2016-05-18")
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    assert frame["date"].iloc[0] == pd.Timestamp("2025-01-01")
    assert frame["date"].iloc[-1] == today - pd.Timedelta(days=1)
    assert frame["date"].is_unique and frame["date"].is_monotonic_increasing
    assert (frame["value"] == frame["date"].dt.dayofyear).all()


def test_coins_do_not_use_the_misdated_feed():
    for series_id in ("bitcoin_price", "ethereum_price"):
        config = get_series_config(series_id)
        routes = [config["source"], *(route["source"] for route in config["fallbacks"])]
        assert "fred" not in routes
