"""One failing provider must not stop a publish or serve the wrong series."""

import pandas as pd
import pytest

from src.etl.fetcher import DataFetcher
from src.etl.source_cache import SourceCache


class _Client:
    def __init__(self, frame=None):
        self.frame = frame
        self.calls = 0

    def get_series(self, *_args, **_kwargs):
        self.calls += 1
        if self.frame is None:
            raise RuntimeError("provider down")
        return self.frame.copy()


def _frame(end, periods, start_value=100.0):
    dates = pd.bdate_range(end=end, periods=periods)
    return pd.DataFrame({"date": dates, "value": start_value + dates.dayofyear})


@pytest.fixture
def world(tmp_path, monkeypatch):
    config = {
        "source": "yfinance",
        "source_id": "^X",
        "frequency": "daily",
        "fallbacks": [{"source": "fred", "source_id": "X"}],
    }
    monkeypatch.setattr("src.etl.fetcher.get_series_config", lambda _id: config)
    monkeypatch.setattr("src.etl.fetcher.time.sleep", lambda _seconds: None)
    cache = SourceCache(tmp_path, ttl_minutes=0)
    today = pd.Timestamp.now().normalize()

    def fetch(primary, mirror):
        fetcher = DataFetcher(fred_api_key="offline", cache=cache)
        fetcher._clients = {"yfinance": _Client(primary), "fred": _Client(mirror)}
        return fetcher.fetch_series("x")

    return config, cache, today, fetch


def test_mirror_takes_over_and_keeps_older_history(world):
    _config, cache, today, fetch = world
    full = _frame(today, 300)
    fetch(full, None)
    result = fetch(None, full.tail(50))
    assert len(result) == 300
    assert cache.statuses()["x"]["route"] == "mirror"


def test_last_good_copy_is_used_until_the_next_release_is_late(world):
    _config, cache, today, fetch = world
    fetch(_frame(today, 30), None)
    assert len(fetch(None, None)) == 30
    assert cache.statuses()["x"]["route"] == "last_good"

    fetch(_frame(today - pd.Timedelta(days=40), 30), None)
    with pytest.raises(RuntimeError, match="Every route failed"):
        fetch(None, None)


def test_changing_the_source_discards_the_old_copy(world):
    config, cache, today, fetch = world
    fetch(_frame(today, 30), None)
    config.update(source_id="^Y", fallbacks=[])
    assert cache.load("x", config) is None
    with pytest.raises(RuntimeError):
        fetch(None, None)
