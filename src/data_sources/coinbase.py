"""Coinbase Exchange daily closes, dated by the UTC day they end."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .base import BaseClient
from .http import retrying_session


CANDLES_URL = "https://api.exchange.coinbase.com/products/{product}/candles"
PAGE_DAYS = 299  # the endpoint returns at most 300 candles
FIRST_DAY = "2015-07-20"


class CoinbaseClient(BaseClient):
    """Read daily candles for one product, for example ETH-USD."""

    source_name = "coinbase"

    def __init__(self, cache_path: Path | None = None) -> None:
        super().__init__(cache_path)

    def get_series(
        self,
        series_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> pd.DataFrame:
        session = retrying_session()
        session.headers["User-Agent"] = "global-liquidity-tracker"
        first = max(pd.Timestamp(start_date or FIRST_DAY), pd.Timestamp(FIRST_DAY))
        today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
        # Today's candle is still open.
        end = min(pd.Timestamp(end_date) if end_date else today, today - pd.Timedelta(days=1))
        closes: dict[pd.Timestamp, float] = {}
        while end >= first:
            start = max(first, end - pd.Timedelta(days=PAGE_DAYS))
            response = session.get(
                CANDLES_URL.format(product=series_id),
                params={
                    "granularity": 86400,
                    "start": start.strftime("%Y-%m-%d"),
                    "end": end.strftime("%Y-%m-%d"),
                },
                timeout=30,
            )
            response.raise_for_status()
            candles = response.json()
            if not candles:
                break  # before the product was listed
            closes.update({pd.Timestamp(row[0], unit="s"): float(row[4]) for row in candles})
            end = start - pd.Timedelta(days=1)
        frame = pd.DataFrame(sorted(closes.items()), columns=["date", "value"])
        return self._standardize_output(frame, series_id)
