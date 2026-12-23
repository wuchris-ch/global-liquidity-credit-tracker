"""ZecHub client for Zcash on-chain supply (no key, updated about daily)."""

from pathlib import Path

import pandas as pd
import requests

from .base import BaseClient


BASE_URL = "https://raw.githubusercontent.com/ZecHub/zechub-wiki/main/public/data/zcash"


class ZecHubClient(BaseClient):
    """Read one supply file, addressed by name, in ZEC."""

    source_name = "zechub"

    def __init__(self, cache_path: Path | None = None) -> None:
        super().__init__(cache_path)

    def get_series(
        self,
        series_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> pd.DataFrame:
        response = requests.get(f"{BASE_URL}/{series_id}.json", timeout=60)
        response.raise_for_status()
        df = pd.DataFrame(response.json()).rename(
            columns={"close": "date", "supply": "value"}
        )
        df["date"] = pd.to_datetime(df["date"], format="%m/%d/%Y")
        df["value"] = pd.to_numeric(df["value"])
        # Several readings can share a day. The file lists them in order.
        df = df[df["value"] > 0].groupby("date", as_index=False)["value"].last()
        if start_date:
            df = df[df["date"] >= pd.Timestamp(start_date)]
        if end_date:
            df = df[df["date"] <= pd.Timestamp(end_date)]
        return self._standardize_output(df, series_id)
