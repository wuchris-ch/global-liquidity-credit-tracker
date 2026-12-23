"""DefiLlama client for stablecoin supply and Ethena yield and fees (no key)."""

from pathlib import Path

import pandas as pd
import requests

from .base import BaseClient


class DefiLlamaClient(BaseClient):
    """Read daily series addressed as supply:all, supply:<id>, yield:<pool>,
    fees:<protocol> or revenue:<protocol>."""

    source_name = "defillama"

    def __init__(self, cache_path: Path | None = None) -> None:
        super().__init__(cache_path)

    def get_series(
        self,
        series_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> pd.DataFrame:
        kind, _, key = series_id.partition(":")
        if kind == "supply" and key == "all":
            rows = self._get("https://stablecoins.llama.fi/stablecoincharts/all")
            pairs = [
                (int(row["date"]), row.get("totalCirculatingUSD", {}).get("peggedUSD"))
                for row in rows
            ]
        elif kind == "supply":
            rows = self._get(f"https://stablecoins.llama.fi/stablecoin/{key}")["tokens"]
            pairs = [
                (int(row["date"]), row.get("circulating", {}).get("peggedUSD"))
                for row in rows
            ]
        elif kind == "yield":
            rows = self._get(f"https://yields.llama.fi/chart/{key}")["data"]
            pairs = [(row["timestamp"], row.get("apy")) for row in rows]
        elif kind in ("fees", "revenue"):
            data_type = {"fees": "dailyFees", "revenue": "dailyRevenue"}[kind]
            pairs = self._get(
                f"https://api.llama.fi/summary/fees/{key}?dataType={data_type}"
            )["totalDataChart"]
        else:
            raise ValueError(f"Unknown DefiLlama series: {series_id}")

        unit = None if kind == "yield" else "s"
        df = pd.DataFrame(pairs, columns=["date", "value"]).dropna()
        df["date"] = (
            pd.to_datetime(df["date"], unit=unit, utc=True)
            .dt.tz_localize(None)
            .dt.normalize()
        )
        df = df.groupby("date", as_index=False)["value"].last()
        if start_date:
            df = df[df["date"] >= pd.Timestamp(start_date)]
        if end_date:
            df = df[df["date"] <= pd.Timestamp(end_date)]
        return self._standardize_output(df, series_id)

    @staticmethod
    def _get(url: str):
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        return response.json()
