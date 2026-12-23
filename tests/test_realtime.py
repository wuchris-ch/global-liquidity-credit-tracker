"""The real-time history must never see a value before it was published."""

import numpy as np
import pandas as pd
import pytest

from src.etl.vintages import drop_unchanged
from src.indicators.realtime import as_of_features, release_events, walk_forward
from src.indicators.transforms import classify_regimes
from src.release_calendar import is_overdue, next_release_due


def _weekly_events(count=220, lag=2):
    dates = pd.date_range("2019-01-02", periods=count, freq="W-WED")
    values = 100 + np.arange(count, dtype=float)
    return pd.DataFrame(
        {"date": dates, "published": dates + pd.Timedelta(days=lag), "value": values}
    )


class TestAsOfFeatures:
    def test_later_revisions_and_releases_do_not_change_earlier_weeks(self):
        events = _weekly_events()
        weeks = pd.date_range("2021-06-04", "2022-12-30", freq="W-FRI")
        cutoff = pd.Timestamp("2022-06-03")
        before = as_of_features(events, weeks, 21)

        revised = events.copy()
        late = revised.iloc[[60]].assign(
            published=cutoff + pd.Timedelta(days=3), value=9_999.0
        )
        revised.loc[revised["published"] > cutoff, "value"] *= 5
        revised = pd.concat([revised, late]).sort_values("published", kind="stable")
        after = as_of_features(revised.reset_index(drop=True), weeks, 21)

        pd.testing.assert_frame_equal(before.loc[:cutoff], after.loc[:cutoff])
        assert not np.allclose(before.loc[cutoff:].iloc[5:], after.loc[cutoff:].iloc[5:])

    def test_growth_uses_the_latest_published_value(self):
        events = _weekly_events()
        week = pd.DatetimeIndex(["2022-06-03"], freq="W-FRI")
        growth = as_of_features(events, week, 21)["growth"].iloc[0]
        known = events[events["published"] <= week[0]]["value"]
        assert growth == pytest.approx(known.iloc[-1] / known.iloc[-53] - 1)

    def test_a_stopped_series_goes_missing(self):
        events = _weekly_events(count=180)
        end = events["published"].iloc[-1]
        weeks = pd.date_range(end - pd.Timedelta(weeks=2), periods=12, freq="W-FRI")
        features = as_of_features(events, weeks, 21)
        assert features["zscore"].iloc[0] == pytest.approx(features["zscore"].iloc[0])
        assert np.isnan(features["zscore"].iloc[-1])


def test_archive_gaps_use_the_usual_delay_and_are_counted():
    rows = pd.DataFrame(
        {
            "date": pd.to_datetime(["2010-01-01", "2020-01-01"]),
            "published": pd.to_datetime(["2019-06-01", "2020-02-26"]),
            "value": [1.0, 2.0],
        }
    )
    events, assumed = release_events(rows, "monthly", 26)
    assert list(events["published"]) == [
        pd.Timestamp("2010-02-26"), pd.Timestamp("2020-02-26")
    ]
    assert assumed == 0.5


def test_repeated_vintages_are_dropped_but_revisions_kept():
    rows = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-01"] * 4),
            "published": pd.to_datetime(
                ["2020-02-01", "2020-03-01", "2020-04-01", "2020-05-01"]
            ),
            "value": [1.0, 1.0, 2.0, 1.0],
        }
    )
    assert list(drop_unchanged(rows)["value"]) == [1.0, 2.0, 1.0]


def test_walk_forward_only_passes_history_to_the_fit():
    index = pd.date_range("2020-01-03", periods=30, freq="W-FRI")
    seen = []

    def fit(matrix):
        seen.append(matrix.index[-1])
        return matrix.iloc[:, 0]

    history = walk_forward(
        {"a": pd.DataFrame({"x": np.arange(30.0)}, index=index)},
        fit,
        lambda factors: (factors, factors["a"]),
        min_training_weeks=10,
    )
    assert list(history.index) == seen == list(index[9:])
    assert history["value"].iloc[-1] == 29.0


def test_regimes_hold_until_the_reading_clearly_fades():
    zscore = pd.Series([np.nan, 0.9, 1.1, 0.7, 1.2, 0.6, 0.4, 0.9, -1.1, -0.6, -0.4])
    labels = classify_regimes(zscore)
    assert np.isnan(labels.iloc[0])
    assert list(labels.iloc[1:]) == [0, 1, 1, 1, 1, 0, 0, -1, -1, 0]


class TestReleaseCalendar:
    def test_on_time_monthly_data_is_not_late(self):
        # August M2 is the newest release available on October 21.
        assert not is_overdue("2026-08-01", "monthly", 26, now="2026-10-21")
        assert is_overdue("2026-08-01", "monthly", 26, now="2026-11-20")

    def test_quarterly_credit_is_due_months_after_quarter_end(self):
        assert next_release_due("2026-04-01", "quarterly", 165) == pd.Timestamp("2027-03-14")
        assert not is_overdue("2026-04-01", "quarterly", 165, now="2026-12-23")
