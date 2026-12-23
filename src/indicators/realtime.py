"""Real-time reconstruction of the index inputs and history.

For every past Friday this module rebuilds what the model could have known that
evening. Inputs enter on the day they were published, with the values published
by then, and the model is refitted on that history alone. The resulting series
is never revised by hindsight, so it can be tested against later returns.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

from ..config import get_index_config, get_series_config
from ..etl.fetcher import DataFetcher
from ..etl.vintages import VintageStore
from ..release_calendar import period_ends
from .factors import FeatureMatrixBuilder, FeatureMetadata


HISTORICAL_MODE = "real_time_reconstruction"
HISTORY_START = "2003-01-03"
MIN_TRAINING_WEEKS = 104
ZSCORE_WINDOW = 104
ZSCORE_MIN_PERIODS = 20
GROWTH_WEEKS = 52
PATH_WEEKS = ZSCORE_WINDOW + GROWTH_WEEKS + 1
# FRED began archiving some series years after their first observation, so their
# early values all appear on one late date. A first release this far behind
# schedule is an archive gap, and the usual publication delay is assumed.
ARCHIVE_GAP_DAYS = 60


def last_completed_friday(as_of=None) -> pd.Timestamp:
    """Return the latest Friday strictly before the as-of date."""
    today = pd.Timestamp(as_of) if as_of is not None else pd.Timestamp.now()
    return pd.offsets.Week(weekday=4).rollback(
        today.normalize() - pd.Timedelta(days=1)
    )


def release_events(
    rows: pd.DataFrame,
    frequency: str,
    lag_days: int,
) -> tuple[pd.DataFrame, float]:
    """Put published values on their release dates.

    Returns the events and the share of observations whose release date had to
    be assumed because the archive starts later than the observation.
    """
    events = rows[["date", "published", "value"]].copy()
    events["date"] = pd.to_datetime(events["date"]).astype("datetime64[ns]")
    events["published"] = pd.to_datetime(events["published"]).astype("datetime64[ns]")
    events = events.sort_values(["published", "date"], kind="stable")
    first = ~events["date"].duplicated()
    scheduled = pd.Series(
        period_ends(events["date"], frequency) + pd.Timedelta(days=lag_days),
        index=events.index,
    )
    gap = first & (
        events["published"] > scheduled + pd.Timedelta(days=ARCHIVE_GAP_DAYS)
    )
    events.loc[gap, "published"] = scheduled[gap]
    assumed = float(gap[first].mean()) if first.any() else 0.0
    return (
        events.sort_values(["published", "date"], kind="stable").reset_index(drop=True),
        assumed,
    )


def as_of_features(
    events: pd.DataFrame,
    weeks: pd.DatetimeIndex,
    max_age_days: int,
) -> pd.DataFrame:
    """Compute each week's transforms from the values published by that week."""
    observations = np.sort(events["date"].unique())
    position = pd.Series(np.arange(len(observations)), index=observations)
    slots = position.loc[events["date"]].to_numpy()
    published = events["published"].to_numpy()
    values = events["value"].to_numpy(dtype=float)

    # An observation occupies the weekly grid from its first release onward.
    available = np.full(len(observations), np.datetime64("NaT"), dtype="datetime64[ns]")
    first = ~events["date"].duplicated().to_numpy()
    available[slots[first]] = published[first]
    available = np.maximum.accumulate(available)

    grid = pd.date_range(
        weeks[0] - pd.Timedelta(weeks=PATH_WEEKS - 1), weeks[-1], freq="W-FRI"
    ).to_numpy()
    latest = np.searchsorted(available, grid, side="right") - 1
    age = np.full(len(grid), np.inf)
    seen = latest >= 0
    age[seen] = (grid[seen] - available[latest[seen]]) / np.timedelta64(1, "D")
    usable = seen & (age <= max_age_days)

    known = np.full(len(observations), np.nan)
    output = np.full((len(weeks), 2), np.nan)
    cursor = 0
    for row, week in enumerate(weeks.to_numpy()):
        while cursor < len(published) and published[cursor] <= week:
            known[slots[cursor]] = values[cursor]
            cursor += 1
        window = slice(row, row + PATH_WEEKS)
        path = np.where(usable[window], known[np.clip(latest[window], 0, None)], np.nan)
        current = path[-1]
        if not np.isfinite(current):
            continue
        recent = path[-ZSCORE_WINDOW:]
        recent = recent[np.isfinite(recent)]
        if len(recent) >= ZSCORE_MIN_PERIODS:
            spread = recent.std(ddof=1)
            if spread > 1e-12:
                output[row, 0] = (current - recent.mean()) / spread
        base = path[-1 - GROWTH_WEEKS]
        if np.isfinite(base) and abs(base) > 1e-12:
            output[row, 1] = current / base - 1
    return pd.DataFrame(output, index=weeks, columns=["zscore", "growth"])


# Longest a published value may stand in for a missing release, by frequency.
MAX_AGE_DAYS = {"daily": 14, "weekly": 21, "monthly": 62, "quarterly": 130}


class RealTimeFeatureBuilder(FeatureMatrixBuilder):
    """Feature matrix whose rows are frozen at what was known each week."""

    TRANSFORMS = ("zscore", "growth")

    def __init__(
        self,
        fetcher: DataFetcher | None = None,
        vintages: VintageStore | None = None,
        history_start: str = HISTORY_START,
    ) -> None:
        super().__init__(fetcher)
        self.vintages = vintages or VintageStore()
        self.history_start = history_start
        self.assumed_release_share: dict[str, float] = {}
        self._matrices: dict[tuple, tuple[pd.DataFrame, list[FeatureMetadata]]] = {}

    def build_feature_matrix(
        self,
        index_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
        target_freq: str = "W",
        transforms: list[str] | None = None,
    ) -> tuple[pd.DataFrame, list[FeatureMetadata]]:
        if target_freq != "W":
            raise ValueError("The real-time reconstruction is weekly only")
        key = (index_id, start_date, end_date)
        if key not in self._matrices:
            self._matrices[key] = self._build(index_id, start_date, end_date, transforms)
        matrix, metadata = self._matrices[key]
        return matrix.copy(), list(metadata)

    def _build(
        self,
        index_id: str,
        start_date: str | None,
        end_date: str | None,
        transforms: list[str] | None,
    ) -> tuple[pd.DataFrame, list[FeatureMetadata]]:
        config = get_index_config(index_id)
        if not config:
            raise ValueError(f"Index '{index_id}' not found in configuration")
        weeks = pd.date_range(
            start_date or self.history_start,
            last_completed_friday(end_date),
            freq="W-FRI",
        )
        columns: dict[str, pd.Series] = {}
        metadata: list[FeatureMetadata] = []
        failures = []

        for pillar_name, pillar in config.get("pillars", {}).items():
            for component in pillar.get("components", []):
                series_id = component["series"]
                names = component.get(
                    "transform", pillar.get("transforms", transforms or ["zscore"])
                )
                names = [names] if isinstance(names, str) else names
                unsupported = sorted(set(names) - set(self.TRANSFORMS))
                if unsupported:
                    raise ValueError(
                        f"Unsupported real-time transforms for {series_id}: "
                        + ", ".join(unsupported)
                    )
                series_config = get_series_config(series_id)
                frequency = series_config.get("frequency", "monthly")
                lag_days = int(series_config.get("availability_lag_days", 0))
                try:
                    current = self._fetch_series_cached(series_id, None, None)
                    events = self._events(series_id, series_config, current)
                except Exception as exc:
                    failures.append(f"{series_id} ({exc})")
                    continue

                features = as_of_features(
                    events, weeks, MAX_AGE_DAYS.get(frequency, 21)
                )
                for name in names:
                    column = features[name] * component.get("sign", 1)
                    coverage = float(column.notna().mean())
                    if coverage == 0:
                        failures.append(f"{series_id} (no usable {name})")
                        continue
                    columns[f"{series_id}_{name}"] = column
                    metadata.append(
                        FeatureMetadata(
                            series_id=series_id,
                            pillar=pillar_name,
                            country=component.get(
                                "country", series_config.get("country", "")
                            ),
                            transform=name,
                            unit=series_config.get("unit", "unknown"),
                            sign=1,
                            source_frequency=frequency,
                            data_quality=coverage,
                            last_updated=str(pd.Timestamp(current["date"].max()))[:10],
                            availability_lag_days=lag_days,
                        )
                    )

        # A different set of inputs is a different index. Stop instead of
        # publishing a number that silently dropped part of its definition.
        if failures:
            raise RuntimeError("Index inputs unavailable: " + "; ".join(failures))

        matrix = pd.DataFrame(columns)
        matrix.index.name = "date"
        return matrix.reset_index(), metadata

    def _events(
        self,
        series_id: str,
        config: dict,
        current: pd.DataFrame,
    ) -> pd.DataFrame:
        frequency = config.get("frequency", "monthly")
        lag_days = int(config.get("availability_lag_days", 0))
        if config.get("vintages"):
            rows = self.vintages.get(config["source_id"])
        else:
            rows = current[["date", "value"]].dropna().copy()
            rows["published"] = period_ends(rows["date"], frequency) + pd.Timedelta(
                days=lag_days
            )
        events, assumed = release_events(rows, frequency, lag_days)
        if config.get("vintages"):
            self.assumed_release_share[series_id] = assumed
        return events


def walk_forward(
    matrices: dict[str, pd.DataFrame],
    fit: Callable[[pd.DataFrame], pd.Series],
    compose: Callable[[dict[str, pd.Series]], tuple[dict[str, pd.Series], pd.Series]],
    min_training_weeks: int = MIN_TRAINING_WEEKS,
) -> pd.DataFrame:
    """Refit the whole model each week on data through that week only."""
    starts = [matrix.dropna().index[0] for matrix in matrices.values()]
    weeks = next(iter(matrices.values())).index
    first = max(starts) + pd.Timedelta(weeks=min_training_weeks - 1)
    rows = []
    for week in weeks[weeks >= first]:
        factors = {name: fit(matrix.loc[:week]) for name, matrix in matrices.items()}
        pillars, composite = compose(factors)
        rows.append(
            {
                "date": week,
                "value": float(composite.iloc[-1]),
                **{name: float(series.iloc[-1]) for name, series in pillars.items()},
            }
        )
    if not rows:
        raise ValueError("Not enough history for a real-time reconstruction")
    return pd.DataFrame(rows).set_index("date")
