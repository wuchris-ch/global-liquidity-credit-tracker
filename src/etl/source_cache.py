"""Last-good copies of fetched series and a record of where each came from.

The scheduled pipeline persists this directory between runs. When every live
route for a series fails, the last good copy keeps the publish going, but only
until the next observation is overdue. Within one run it also means each series
is downloaded once and every step computes from the same numbers.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..parquet import read_frame


DEFAULT_TTL_MINUTES = 180


class SourceCache:
    """Parquet copies of fetched series with per-series provenance."""

    def __init__(self, path: Path, ttl_minutes: float = DEFAULT_TTL_MINUTES) -> None:
        self.path = Path(path)
        self.ttl_minutes = float(ttl_minutes)
        self.series_path = self.path / "series"
        self.status_path = self.path / "status.json"
        self.series_path.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "SourceCache | None":
        """Build the cache when SOURCE_CACHE_DIR is set, otherwise disable it."""
        path = os.getenv("SOURCE_CACHE_DIR")
        if not path:
            return None
        return cls(
            Path(path),
            float(os.getenv("SOURCE_CACHE_TTL_MINUTES", DEFAULT_TTL_MINUTES)),
        )

    def _file(self, series_id: str) -> Path:
        return self.series_path / f"{series_id}.parquet"

    def load(self, series_id: str, config: dict | None = None) -> pd.DataFrame | None:
        """Return the last good copy regardless of age.

        A copy only counts if it came from a source the series still uses.
        Otherwise repointing a series would keep serving its old data.
        """
        path = self._file(series_id)
        if not path.exists():
            return None
        if config is not None:
            routes = {
                (route.get("source"), route.get("source_id"))
                for route in (config, *config.get("fallbacks", []))
            }
            status = self.statuses().get(series_id, {})
            if (status.get("source"), status.get("source_id")) not in routes:
                return None
        frame = read_frame(path)
        return None if frame.empty else frame

    def fresh(self, series_id: str, config: dict | None = None) -> pd.DataFrame | None:
        """Return a copy fetched recently enough to reuse within this run."""
        fetched_at = self.statuses().get(series_id, {}).get("fetched_at")
        if fetched_at is None:
            return None
        age = pd.Timestamp.now(tz="UTC") - pd.Timestamp(fetched_at)
        if age > pd.Timedelta(minutes=self.ttl_minutes):
            return None
        return self.load(series_id, config)

    def save(self, series_id: str, frame: pd.DataFrame) -> None:
        path = self._file(series_id)
        temporary = path.with_suffix(".tmp")
        frame.to_parquet(temporary, index=False)
        temporary.replace(path)

    def statuses(self) -> dict[str, dict]:
        if not self.status_path.exists():
            return {}
        with open(self.status_path) as handle:
            return json.load(handle)

    def record(
        self,
        series_id: str,
        *,
        route: str,
        source: str,
        source_id: str,
        frame: pd.DataFrame,
        note: str | None = None,
    ) -> None:
        """Record which route served a series: live, mirror, or last_good."""
        statuses = self.statuses()
        statuses[series_id] = {
            "route": route,
            "source": source,
            "source_id": source_id,
            "last_observation": pd.Timestamp(frame["date"].max()).strftime("%Y-%m-%d"),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "note": note,
        }
        temporary = self.status_path.with_suffix(".tmp")
        with open(temporary, "w") as handle:
            json.dump(statuses, handle, indent=2, sort_keys=True)
        temporary.replace(self.status_path)

    def document(self, name: str, fetch) -> tuple[object, str]:
        """Fetch a JSON document, or return the last good copy if that fails."""
        path = self.path / "documents" / f"{name}.json"
        try:
            value = fetch()
        except Exception:
            if not path.exists():
                raise
            return json.loads(path.read_text()), "last_good"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))
        return value, "live"
