"""Forward-looking blocks must price meetings correctly, add up, and expire by date."""

import numpy as np
import pandas as pd
import pytest

from src.data_sources import ahead as sources
from src.indicators import ahead


def _curve(rates: dict[str, float]) -> pd.Series:
    return pd.Series({pd.Period(month, "M"): rate for month, rate in rates.items()})


def test_month_after_a_meeting_gives_the_new_rate():
    meetings = [pd.Timestamp("2027-01-27"), pd.Timestamp("2027-03-17")]
    curve = _curve({"2027-01": 4.17, "2027-02": 4.39, "2027-03": 4.50, "2027-04": 4.64})
    path = ahead.rates_after_meetings(curve, meetings, 4.14)
    assert [row["rate"] for row in path] == [4.39, 4.64]


def test_back_to_back_meetings_split_the_meeting_month():
    # The second meeting falls early in the next month, so that contract is already mixed.
    meetings = [pd.Timestamp("2027-06-10"), pd.Timestamp("2027-07-08")]
    june = (10 * 4.0 + 20 * 4.25) / 30
    path = ahead.rates_after_meetings(_curve({"2027-06": june, "2027-07": 4.4}), meetings, 4.0)
    assert path[0]["rate"] == pytest.approx(4.25, abs=1e-3)


def test_chance_and_step_wording():
    assert ahead._chance(0.215, "2027-01-27").endswith("at 86%.")
    assert "fully expected" in ahead._chance(-0.25, "2027-01-27")
    assert ahead._chance(0.0, "2027-01-27") == "No change is expected on Jan 27."
    assert ahead._steps(0.61) == "two or three"
    assert ahead._steps(0.74) == "about three"


def _priced(rates, core_growth=1.0025):
    months = pd.period_range("2026-12", periods=len(rates), freq="M")
    futures = {str(month): {"2026-12-23": rate} for month, rate in zip(months, rates)}
    index = pd.date_range("2025-11-01", periods=13, freq="MS")
    return ahead.price_the_fed(
        futures,
        ["2026-12-09", "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09"],
        4.14,
        pd.Series([4.1, 4.6], index=pd.to_datetime(["2026-01-01", "2027-01-01"])),
        pd.Series(100 * core_growth ** np.arange(13), index=index),
        pd.Series(4.0, index=index),
        pd.Timestamp("2026-12-24"),
    )


def test_headline_names_the_first_meeting_that_reaches_the_peak():
    view = _priced([4.1, 4.2, 4.4, 4.5, 4.75, 4.75, 4.76, 4.75])
    assert view["headline"] == "Markets expect rates to peak near 4.76% by mid-March."
    assert view["next"]["date"] == "2027-01-27"
    assert view["chart"][0]["fed"] == 4.1


def test_cuts_are_described_as_cuts():
    view = _priced([4.1, 4.1, 3.9, 3.8, 3.6, 3.4, 3.3, 3.2])
    assert "cut to about 3.20%" in view["headline"]
    assert view["extreme"]["kind"] == "low"


def test_old_futures_prices_are_refused():
    with pytest.raises(ValueError, match="out of date"):
        ahead.price_the_fed(
            {"2027-01": {"2026-12-01": 4.0}}, ["2027-01-27"], 4.0, pd.Series(dtype=float),
            pd.Series(dtype=float), pd.Series(dtype=float), pd.Timestamp("2026-12-24"),
        )


def _liquidity(today="2026-12-24", debt=None, reverse_repo=None):
    table = pd.DataFrame(
        {"net_liquidity": [5800.0, 5820.0], "treasury_account": [900.0, 924.0], "reverse_repo": [5.0, 11.0]},
        index=pd.to_datetime(["2026-12-09", "2026-12-16"]),
    )
    cash = pd.Series([984.0, 924.0, 906.0], index=pd.to_datetime(["2026-09-30", "2026-12-16", "2026-12-22"]))
    plan = {
        "announced": "2026-11-02", "url": "u", "peak": None,
        "targets": {"2026-12-31": 850, "2027-03-31": 1000},
        "record": [["2026-09-30", 950, False], ["2020-01-01", 1, True]],
    }
    return ahead.project_liquidity(table, cash, plan, 0.0, debt, pd.Timestamp(today), reverse_repo)


def test_liquidity_moves_one_for_one_against_treasury_cash():
    view = _liquidity()
    assert view["net_liquidity"] == 5838
    assert [step["change"] for step in view["steps"]] == [56, -150]
    assert view["headline"] == (
        "Treasury plans point to $56 billion more liquidity by Dec 31, then $150 billion less by Mar 31."
    )
    assert view["record"] == [
        {"quarter": "2026-09-30", "target": 950.0, "actual": 984, "miss": 34, "standoff": False}
    ]


def test_latest_reverse_repo_replaces_the_weekly_reading():
    base = _liquidity()
    fresher = _liquidity(reverse_repo=1.0)
    assert fresher["net_liquidity"] - base["net_liquidity"] == 10
    assert [step["change"] for step in fresher["steps"]] == [step["change"] for step in base["steps"]]


def test_passed_targets_drop_out():
    assert [step["date"] for step in _liquidity("2027-01-15")["steps"]] == ["2027-03-31"]
    with pytest.raises(LookupError):
        _liquidity("2027-04-01")


def test_debt_limit_date_follows_the_borrowing_pace():
    view = _liquidity(debt={"date": "2026-12-22", "limit": 41100.0, "debt": 40735.0, "added_in_a_year": 3650.0})
    assert view["debt_limit"]["billions"] == 365
    assert view["debt_limit"]["reached"] in {"2027-01-29", "2027-01-30"}


def test_newer_announcement_replaces_the_filed_plan():
    plans = {"treasury_cash": {"announced": "2026-11-02", "record": [1], "peak": {"date": "x"}}}
    assert ahead.newest_plan(plans, None)["announced"] == "2026-11-02"
    assert ahead.newest_plan(plans, {"announced": "2026-08-03"})["announced"] == "2026-11-02"
    fresh = ahead.newest_plan(plans, {"announced": "2027-02-01", "targets": {}})
    assert fresh["announced"] == "2027-02-01" and fresh["record"] == [1] and fresh["peak"] is None


def test_borrowing_announcement_is_read():
    text = (
        "<li>During the October–December 2026 quarter, Treasury expects to borrow $618 billion in "
        "privately-held net marketable debt, assuming an end-of-December cash balance of $850 billion.</li>"
        "<li>During the January – March 2027 quarter, Treasury expects to borrow $800 billion, "
        "assuming an end-of-March cash balance of $1.000 trillion.</li>"
        "<li>During the July–September 2026 quarter, Treasury borrowed $742 billion and ended the quarter "
        "with a cash balance of $984 billion.</li>"
    )
    assert sources.parse_cash_targets(text) == {"2026-12-31": 850.0, "2027-03-31": 1000.0}


def test_debt_against_the_limit_leaves_out_what_does_not_count():
    rows = [
        {"record_date": "2026-12-22", "debt_catg": kind, "close_today_bal": value}
        for kind, value in (
            ("Debt Held by the Public", "33000000"), ("Intragovernmental Holdings", "7800000"),
            ("Debt Not Subject to Limit", "200000"), ("Statutory Debt Limit", "41100000"),
        )
    ]
    assert sources.debt_room(rows) == {"2026-12-22": {"debt": 40600.0, "limit": 41100.0}}


def test_meeting_dates_are_read_from_the_calendar():
    row = '<div class="fomc-meeting__month x"><strong>{}</strong></div><div class="fomc-meeting__date y">{}</div>'
    months = [("January", "26-27"), ("March", "16-17*"), ("Apr/May", "30-1"), ("August", "22 (notation vote)")]
    page = "2027 FOMC Meetings" + "".join(row.format(*item) for item in months) + "2026 FOMC Meetings" + "".join(
        row.format(month, "8-9") for month in ("January", "March", "June", "July", "September")
    )
    days = sources.parse_meetings(page)
    assert "2027-03-17" in days and "2027-05-01" in days and "2027-08-22" not in days


def test_calendar_shows_only_the_window_and_uses_odds_once():
    days = pd.date_range("2021-01-01", "2026-12-23", freq="B")
    rng = np.random.default_rng(0)
    meetings = pd.DatetimeIndex(days[::30]).append(pd.to_datetime(["2027-01-06", "2027-01-27", "2027-06-09"]))
    size = np.where(days.isin(meetings), 0.03, 0.01) * rng.choice([-1, 1], len(days))
    prices = pd.Series((1 + size).cumprod(), index=days)
    view = ahead.build_calendar(
        {"fed": {"name": "Fed", "dates": list(meetings), "url": "u"}},
        [{"date": "2027-01-05", "name": "Vote", "url": "v"}, {"date": "2026-12-01", "name": "Old", "url": "v"}],
        {"sp500": prices}, pd.Timestamp("2026-12-24"), "odds",
    )
    assert [(row["date"], row["note"]) for row in view["events"]] == [
        ("2027-01-05", None), ("2027-01-06", "odds"), ("2027-01-27", None)
    ]
    assert view["events"][1]["typical"]["sp500"]["ratio"] == pytest.approx(3, abs=0.05)


def test_position_rank_uses_only_three_years():
    weeks = pd.date_range("2020-01-07", periods=200, freq="W-TUE")
    values = pd.Series(np.r_[np.full(44, 9.0), np.linspace(0, 1, 156)], index=weeks)
    assert ahead.rank_position(values)["rank"] == 100


def test_crowding_headline_names_both_ends():
    rows = [
        {"name": name, "group": group, "rank": rank, "date": "2026-12-21"}
        for name, group, rank in (("Gold", "Commodities", 95), ("The yen", "Currencies", 4), ("S&P 500", "Stocks", 50))
    ]
    assert ahead.crowding_view(rows, [])["headline"] == (
        "Funds are unusually heavy in gold and unusually light in the yen."
    )


def test_monthly_range_holds_about_eight_times_in_ten():
    rng = np.random.default_rng(2)
    days = pd.date_range("2012-01-02", "2026-12-23", freq="B")
    prices = pd.Series(100 * np.exp(rng.normal(0, 0.01, len(days)).cumsum()), index=days)
    view = ahead.monthly_range(prices, around_the_clock=False)
    assert 0.7 < view["inside"] < 0.9
    assert view["bad"] < view["low"] < 0 < view["high"]


def test_missing_shock_history_is_estimated_and_marked():
    days = pd.date_range("2019-01-01", "2026-12-23")
    bitcoin = pd.Series(np.linspace(100, 50, len(days)), index=days)
    young = pd.Series(1.0, index=pd.date_range("2024-04-02", "2026-12-23"))
    rows = ahead.shock_table({"bitcoin_price": bitcoin, "ena_price": young}, {"ena_price": 2.0})
    covid = rows[0]["moves"]
    assert covid["ena_price"]["estimated"] and not covid["bitcoin_price"]["estimated"]
    assert covid["ena_price"]["move"] == pytest.approx((1 + covid["bitcoin_price"]["move"]) ** 2 - 1, abs=2e-3)


def test_filed_dates_are_complete():
    plans = ahead.load_plans()
    assert len(plans["releases"]["cpi"]) == len(plans["releases"]["jobs"]) == 12
    assert all(event["url"].startswith("https://") for event in plans["events"])
