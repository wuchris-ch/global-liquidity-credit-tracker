"""Archived release history from ALFRED, FRED's vintage database.

Each row is one published value: the observation it describes, the day it was
published, and what it said. Replaying these rows in publication order gives the
data as it stood on any past date.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pandas as pd
import requests

from ..config import FRED_API_KEY
from ..parquet import read_frame


OBSERVATIONS_URL = "https://api.stlouisfed.org/fred/series/observations"
PAGE_SIZE = 100_000
OBSERVATION_START = "2000-01-01"


def drop_unchanged(rows: pd.DataFrame) -> pd.DataFrame:
    """Keep only rows that changed an observation's published value."""
    ordered = rows.sort_values(["date", "published"], kind="stable")
    previous = ordered.groupby("date")["value"].shift()
    return (
        ordered.loc[previous.isna() | (ordered["value"] != previous)]
        .sort_values(["published", "date"], kind="stable")
        .reset_index(drop=True)
    )


class VintageStore:
    """Download and cache ALFRED histories, extending them incrementally."""

    def __init__(self, path: Path | None = None, api_key: str | None = None) -> None:
        if path is None and os.getenv("SOURCE_CACHE_DIR"):
            path = Path(os.environ["SOURCE_CACHE_DIR"]) / "vintages"
        self.path = path
        self.api_key = api_key or FRED_API_KEY
        self._memory: dict[str, pd.DataFrame] = {}
        if self.path is not None:
            self.path.mkdir(parents=True, exist_ok=True)

    def get(self, fred_id: str) -> pd.DataFrame:
        """Return every published value as date, published, value rows."""
        if fred_id in self._memory:
            return self._memory[fred_id].copy()

        file = self.path / f"{fred_id}.parquet" if self.path is not None else None
        cached = read_frame(file) if file is not None and file.exists() else None
        since = "1776-07-04"
        if cached is not None and not cached.empty:
            since = cached["published"].max().strftime("%Y-%m-%d")

        incoming = self._download(fred_id, since)
        rows = incoming if cached is None else pd.concat([cached, incoming])
        # A request that starts mid-history relabels still-current values with
        # the request date. They repeat a known value, so they drop out here.
        rows = drop_unchanged(rows)
        if rows.empty:
            raise RuntimeError(f"ALFRED returned no history for {fred_id}")
        if file is not None:
            temporary = file.with_suffix(".tmp")
            rows.to_parquet(temporary, index=False)
            temporary.replace(file)
        self._memory[fred_id] = rows
        return rows.copy()

    def _download(self, fred_id: str, since: str) -> pd.DataFrame:
        pages = []
        offset = 0
        while True:
            response = self._request(fred_id, since, offset)
            payload = response.json()
            pages.extend(payload["observations"])
            offset += PAGE_SIZE
            if offset >= int(payload["count"]):
                break
        frame = pd.DataFrame(pages, columns=["realtime_start", "date", "value"])
        return pd.DataFrame(
            {
                "date": pd.to_datetime(frame["date"]),
                "published": pd.to_datetime(frame["realtime_start"]),
                "value": pd.to_numeric(frame["value"], errors="coerce"),
            }
        ).dropna()

    def _request(self, fred_id: str, since: str, offset: int) -> requests.Response:
        """Request one page. Errors omit the URL because it carries the API key."""
        problem = "no response"
        for attempt in range(3):
            if attempt:
                time.sleep(3 * attempt)
            try:
                response = requests.get(
                    OBSERVATIONS_URL,
                    params={
                        "series_id": fred_id,
                        "api_key": self.api_key,
                        "file_type": "json",
                        "realtime_start": since,
                        "realtime_end": "9999-12-31",
                        "observation_start": OBSERVATION_START,
                        "output_type": 1,
                        "limit": PAGE_SIZE,
                        "offset": offset,
                    },
                    timeout=90,
                )
            except requests.RequestException as exc:
                problem = type(exc).__name__
                continue
            if response.status_code == 200:
                return response
            problem = f"HTTP {response.status_code}"
        raise RuntimeError(f"ALFRED request for {fred_id} failed: {problem}")
