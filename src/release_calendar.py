"""Release timing for configured series.

FRED labels a monthly or quarterly observation with the first day of its period
and publishes it weeks or months after the period ends. Judging staleness by the
age of that label flags on-time data as late, so lateness here is measured from
the date the next observation should have been published.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


_PERIOD_CODES = {"monthly": "M", "quarterly": "Q", "annual": "Y"}

# Days from period end to publication, used when a series does not declare its
# own ``availability_lag_days``.
DEFAULT_LAG_DAYS = {
    "daily": 1,
    "weekly": 7,
    "monthly": 45,
    "quarterly": 120,
    "annual": 400,
}

# Holidays, long weekends and ordinary schedule drift.
GRACE_DAYS = {
    "daily": 5,
    "weekly": 5,
    "monthly": 12,
    "quarterly": 30,
    "annual": 120,
}


def _naive_day(value: Any) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is not None:
        timestamp = timestamp.tz_convert("UTC").tz_localize(None)
    return timestamp.normalize()


def period_end(date: Any, frequency: str | None) -> pd.Timestamp:
    """Return the last day of the period an observation describes."""
    day = _naive_day(date)
    code = _PERIOD_CODES.get(str(frequency or "").lower())
    return day if code is None else day.to_period(code).end_time.normalize()


def period_ends(dates: Any, frequency: str | None) -> pd.DatetimeIndex:
    """Vectorized ``period_end``."""
    index = pd.DatetimeIndex(dates)
    code = _PERIOD_CODES.get(str(frequency or "").lower())
    return index if code is None else index.to_period(code).end_time.normalize()


def next_release_due(
    last_date: Any,
    frequency: str | None,
    lag_days: int | None = None,
) -> pd.Timestamp:
    """Return when the observation after ``last_date`` should be published."""
    frequency = str(frequency or "").lower()
    if lag_days is None:
        lag_days = DEFAULT_LAG_DAYS.get(frequency, 7)
    code = _PERIOD_CODES.get(frequency)
    if code is not None:
        following = _naive_day(last_date).to_period(code) + 1
        end = following.end_time.normalize()
    elif frequency == "daily":
        end = _naive_day(last_date) + pd.offsets.BDay(1)
    else:
        end = _naive_day(last_date) + pd.Timedelta(days=7)
    return end + pd.Timedelta(days=int(lag_days))


def is_overdue(
    last_date: Any,
    frequency: str | None,
    lag_days: int | None = None,
    *,
    now: Any | None = None,
) -> bool:
    """Return whether the next observation is late beyond normal drift."""
    today = _naive_day(now if now is not None else pd.Timestamp.now(tz="UTC"))
    grace = GRACE_DAYS.get(str(frequency or "").lower(), 14)
    due = next_release_due(last_date, frequency, lag_days)
    return bool(today > due + pd.Timedelta(days=grace))
