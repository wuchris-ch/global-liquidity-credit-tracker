"""Data fetcher that orchestrates pulling data from all sources."""
import time

import pandas as pd
from typing import Literal

from ..config import get_series_config, get_all_series, RAW_DATA_PATH
from ..data_sources import FredClient, BISClient, WorldBankClient, NYFedClient, YFinanceClient
from ..data_sources.base import BaseClient
from ..data_sources.coinbase import CoinbaseClient
from ..data_sources.defillama import DefiLlamaClient
from ..data_sources.world_money import WorldMoneyClient
from ..data_sources.zechub import ZecHubClient
from ..release_calendar import is_overdue
from .source_cache import SourceCache


class SourceContractError(ValueError):
    """Raised when configured source identity metadata does not match."""


class DataFetcher:
    """Orchestrates data fetching from all configured sources."""

    LIVE_RETRIES = 2

    def __init__(
        self,
        fred_api_key: str | None = None,
        cache: SourceCache | None = None,
    ) -> None:
        self.cache = cache if cache is not None else SourceCache.from_env()
        self._clients: dict[str, BaseClient] = {}
        self._fred_api_key = fred_api_key
        self._source_metadata_cache: dict[tuple[str, str], dict] = {}

    def _get_client(self, source: str) -> BaseClient:
        """Get or create a client for the given source."""
        if source not in self._clients:
            cache_path = RAW_DATA_PATH / source
            
            if source == "fred":
                self._clients[source] = FredClient(
                    api_key=self._fred_api_key,
                    cache_path=cache_path
                )
            elif source == "bis":
                self._clients[source] = BISClient(cache_path=cache_path)
            elif source == "worldbank":
                self._clients[source] = WorldBankClient(cache_path=cache_path)
            elif source == "nyfed":
                self._clients[source] = NYFedClient(cache_path=cache_path)
            elif source == "yfinance":
                self._clients[source] = YFinanceClient(cache_path=cache_path)
            elif source == "coinbase":
                self._clients[source] = CoinbaseClient(cache_path=cache_path)
            elif source == "defillama":
                self._clients[source] = DefiLlamaClient(cache_path=cache_path)
            elif source == "zechub":
                self._clients[source] = ZecHubClient(cache_path=cache_path)
            elif source == "world_money":
                self._clients[source] = WorldMoneyClient(cache_path=cache_path)
            else:
                raise ValueError(f"Unknown data source: {source}")
        
        return self._clients[source]
    
    def fetch_series(self, series_id: str, start_date: str | None = None,
                     end_date: str | None = None) -> pd.DataFrame:
        """Fetch a single series by its config ID.
        
        Args:
            series_id: The series ID from config/series.yml
            start_date: Optional start date
            end_date: Optional end date
            
        Returns:
            DataFrame with standardized columns
        """
        config = get_series_config(series_id)
        if not config:
            raise ValueError(f"Series '{series_id}' not found in configuration")
        
        if config["source"] == "derived":
            df = self._fetch_derived(series_id, config, start_date, end_date)
        elif self.cache is not None:
            df = self._fetch_with_cache(series_id, config, start_date, end_date)
        else:
            df, _route = self._fetch_routes(series_id, config, start_date, end_date)
        df = df.copy()
        
        # Add metadata from config
        df["config_id"] = series_id
        df["country"] = config.get("country", "")
        df["frequency"] = config.get("frequency", "")
        df["type"] = config.get("type", "")
        df["unit"] = config.get("unit", "")
        
        return df

    def _fetch_source(
        self,
        series_id: str,
        config: dict,
        start_date: str | None,
        end_date: str | None,
    ) -> pd.DataFrame:
        """Fetch one route directly from its provider."""
        source = config["source"]
        client = self._get_client(source)
        self._validate_source_contract(series_id, config, client)
        start_date = start_date or config.get("history_start")

        if source == "worldbank" and isinstance(client, WorldBankClient):
            return client.get_series(
                config["source_id"],
                start_date,
                end_date,
                country=config.get("country", "all"),
            )
        return client.get_series(config["source_id"], start_date, end_date)

    def _fetch_routes(
        self,
        series_id: str,
        config: dict,
        start_date: str | None,
        end_date: str | None,
        retries: int = 0,
    ) -> tuple[pd.DataFrame, dict]:
        """Try the primary source, then each configured mirror in order."""
        routes = [config, *({**config, **mirror} for mirror in config.get("fallbacks", []))]
        failures = []
        for position, route in enumerate(routes):
            for attempt in range(retries + 1):
                try:
                    df = self._fetch_source(series_id, route, start_date, end_date)
                    if df.empty:
                        raise RuntimeError("no observations returned")
                    return df, {
                        "route": "live" if position == 0 else "mirror",
                        "source": route["source"],
                        "source_id": route["source_id"],
                        "note": "; ".join(failures) or None,
                    }
                except SourceContractError:
                    raise
                except Exception as exc:
                    error = exc
                    if attempt < retries:
                        time.sleep(2 * (attempt + 1))
            if len(routes) == 1:
                raise error
            failures.append(f"{route['source']} {route['source_id']} failed")
        raise RuntimeError(f"Every route failed for {series_id}: " + "; ".join(failures))

    def _fetch_with_cache(
        self,
        series_id: str,
        config: dict,
        start_date: str | None,
        end_date: str | None,
    ) -> pd.DataFrame:
        """Fetch full history once per run, falling back to the last good copy."""
        df = self.cache.fresh(series_id, config)
        if df is None:
            previous = self.cache.load(series_id, config)
            try:
                df, route = self._fetch_routes(
                    series_id, config, None, None, retries=self.LIVE_RETRIES
                )
                if route["route"] == "mirror":
                    df = self._extend_with_older(df, previous)
                self.cache.save(series_id, df)
            except SourceContractError:
                raise
            except Exception as exc:
                if previous is None or is_overdue(
                    previous["date"].max(),
                    config.get("frequency"),
                    config.get("availability_lag_days"),
                ):
                    raise
                print(f"Warning: {series_id} is using its last good copy ({exc})")
                df = previous
                route = {
                    "route": "last_good",
                    "source": config["source"],
                    "source_id": config["source_id"],
                    "note": "Every live route failed",
                }
            self.cache.record(series_id, frame=df, **route)

        dates = pd.to_datetime(df["date"])
        keep = pd.Series(True, index=df.index)
        if start_date:
            keep &= dates >= pd.Timestamp(start_date)
        if end_date:
            keep &= dates <= pd.Timestamp(end_date)
        return df.loc[keep].reset_index(drop=True)

    @staticmethod
    def _extend_with_older(
        df: pd.DataFrame,
        previous: pd.DataFrame | None,
    ) -> pd.DataFrame:
        """Keep older history when a mirror is shorter but agrees where both exist."""
        if previous is None or previous["date"].min() >= df["date"].min():
            return df
        overlap = df[["date", "value"]].merge(
            previous[["date", "value"]], on="date", suffixes=("", "_previous")
        )
        if len(overlap) < 20:
            return df
        scale = overlap["value_previous"].abs().clip(lower=1e-9)
        gap = ((overlap["value"] - overlap["value_previous"]).abs() / scale).median()
        if gap > 0.002:
            return df
        older = previous.loc[previous["date"] < df["date"].min()]
        return pd.concat([older, df], ignore_index=True)

    def _fetch_derived(
        self,
        series_id: str,
        config: dict,
        start_date: str | None,
        end_date: str | None,
    ) -> pd.DataFrame:
        """Combine configured series on the dates of the first component."""
        total = None
        for component in config["components"]:
            frame = self.fetch_series(component["series"], start_date, end_date)
            values = pd.DataFrame(
                {
                    "date": pd.to_datetime(frame["date"]).astype("datetime64[ns]"),
                    "part": pd.to_numeric(frame["value"]) * float(component["weight"]),
                }
            ).sort_values("date")
            if total is None:
                total = values.rename(columns={"part": "value"})
                continue
            total = pd.merge_asof(
                total,
                values,
                on="date",
                direction="backward",
                tolerance=pd.Timedelta(days=config.get("max_component_age_days", 7)),
            )
            if "when_missing" in component:
                total["part"] = total["part"].fillna(float(component["when_missing"]))
            total["value"] = total["value"] + total.pop("part")
        total = total.dropna(subset=["value"]).reset_index(drop=True)
        if total.empty:
            raise RuntimeError(f"Derived series {series_id} has no complete dates")
        total["source"] = "derived"
        total["series_id"] = series_id
        return total

    def _validate_source_contract(
        self,
        series_id: str,
        config: dict,
        client: BaseClient,
    ) -> None:
        """Fail closed when a configured FRED series no longer matches its identity."""
        contract = config.get("source_contract")
        if contract is None:
            return
        if not isinstance(contract, dict) or not contract:
            raise SourceContractError(
                f"Series '{series_id}' has an invalid source_contract"
            )

        source = config.get("source")
        source_id = config.get("source_id")
        if source != "fred":
            raise SourceContractError(
                f"Series '{series_id}' declares a source_contract for unsupported "
                f"source '{source}'"
            )

        get_series_info = getattr(client, "get_series_info", None)
        if not callable(get_series_info):
            raise SourceContractError(
                f"FRED client cannot validate source_contract for '{series_id}'"
            )

        cache_key = (source, str(source_id))
        if cache_key not in self._source_metadata_cache:
            self._source_metadata_cache[cache_key] = get_series_info(source_id)
        metadata = self._source_metadata_cache[cache_key]
        if not isinstance(metadata, dict):
            raise SourceContractError(
                f"FRED returned invalid metadata for '{series_id}' ({source_id})"
            )

        mismatches = []
        for field, expected in contract.items():
            actual = metadata.get(field)
            expected_normalized = self._normalize_contract_value(expected)
            actual_normalized = self._normalize_contract_value(actual)
            if not expected_normalized or actual_normalized != expected_normalized:
                mismatches.append(
                    f"{field}: expected {expected!r}, received {actual!r}"
                )

        if mismatches:
            raise SourceContractError(
                f"FRED source_contract mismatch for '{series_id}' ({source_id}): "
                + "; ".join(mismatches)
            )

    @staticmethod
    def _normalize_contract_value(value: object) -> str:
        """Normalize source metadata without weakening exact semantic matching."""
        if value is None:
            return ""
        return " ".join(str(value).split()).casefold()
    
    def fetch_multiple(self, series_ids: list[str], start_date: str | None = None,
                       end_date: str | None = None,
                       retries: int = 2) -> dict[str, pd.DataFrame]:
        """Fetch multiple series.

        Failed fetches are retried with backoff; rate limits and transient
        network errors (Yahoo throttling, FRED hiccups) usually clear within
        seconds, and one missed asset otherwise drops it from the publish.

        Returns:
            Dict mapping series_id to DataFrame
        """
        results = {}
        errors = {}

        if self.cache is not None:
            # Cached fetches already retry each live route.
            retries = 0

        for series_id in series_ids:
            last_error: Exception | None = None
            for attempt in range(retries + 1):
                try:
                    results[series_id] = self.fetch_series(series_id, start_date, end_date)
                    last_error = None
                    break
                except Exception as e:
                    last_error = e
                    if isinstance(e, SourceContractError):
                        break
                    if attempt < retries:
                        delay = 2 * (attempt + 1)
                        print(f"Warning: fetch {series_id} failed ({e}), retrying in {delay}s")
                        time.sleep(delay)
            if last_error is not None:
                errors[series_id] = str(last_error)
                print(f"Warning: Failed to fetch {series_id}: {last_error}")
        
        if errors:
            print(f"\nFailed to fetch {len(errors)} series: {list(errors.keys())}")
        
        return results
    
    def fetch_all(self, start_date: str | None = None,
                  end_date: str | None = None) -> dict[str, pd.DataFrame]:
        """Fetch all configured series."""
        all_series = get_all_series()
        return self.fetch_multiple(list(all_series.keys()), start_date, end_date)
    
    def fetch_by_source(self, source: Literal["fred", "bis", "worldbank", "nyfed"],
                        start_date: str | None = None,
                        end_date: str | None = None) -> dict[str, pd.DataFrame]:
        """Fetch all series from a specific source."""
        all_series = get_all_series()
        series_ids = [
            sid for sid, cfg in all_series.items()
            if cfg.get("source") == source
        ]
        return self.fetch_multiple(series_ids, start_date, end_date)
    
    def fetch_by_country(self, country: str, start_date: str | None = None,
                         end_date: str | None = None) -> dict[str, pd.DataFrame]:
        """Fetch all series for a specific country."""
        all_series = get_all_series()
        series_ids = [
            sid for sid, cfg in all_series.items()
            if cfg.get("country") == country
        ]
        return self.fetch_multiple(series_ids, start_date, end_date)
