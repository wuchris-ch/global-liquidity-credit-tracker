"""Fed accounting must balance and reinvestment must not count as new money."""

import numpy as np
import pandas as pd
import pytest

from src.config import get_series_config
from src.data_sources import zechub
from src.data_sources.fed_policy import (
    compare_statements,
    parse_purchase_schedule,
    statement_sentences,
)
from src.indicators import crypto, fed_watch, printing


PAGE = """
<td>12/14/2026 - <br>1/14/2027</td><td>The Desk plans to conduct approximately $12.4
billion in reinvestment purchases and an additional approximately $10 billion in reserve
management purchases over the noted monthly period.</td>
<td>11/16/2026 - <br>12/11/2026</td><td>The Desk plans to conduct approximately $14.0
billion in reinvestment purchases and no reserve management purchases over the period.</td>
<td>10/15/2024 - <br>11/14/2024</td><td>The Desk plans to conduct small value operations.</td>
"""


def _table(weeks=60):
    rng = np.random.default_rng(1)
    index = pd.date_range("2025-01-01", periods=weeks, freq="W-WED")
    walk = lambda start: start + rng.normal(0, 10, weeks).cumsum()  # noqa: E731
    table = pd.DataFrame(
        {
            "bills": walk(500), "mortgage_securities": walk(2000), "repo": 1.0,
            "loans": walk(10), "swaps": 0.5, "treasury_account": walk(800),
            "reserves": walk(3000), "reverse_repo": walk(50),
        },
        index=index,
    )
    table["treasuries"] = table["bills"] + walk(4000)
    table["total_assets"] = table["treasuries"] + table["mortgage_securities"] + walk(200)
    table["net_liquidity"] = (
        table["total_assets"] - table["treasury_account"] - table["reverse_repo"]
    )
    return table


def test_flows_add_up_to_the_change_in_net_liquidity():
    table = _table()
    for weeks, window in fed_watch.summarize_flows(table).items():
        change = table["net_liquidity"].iloc[-1] - table["net_liquidity"].iloc[-1 - int(weeks)]
        assert window["net_liquidity_change"] == pytest.approx(change, abs=0.06)
        assert sum(f["change"] for f in window["flows"]) == pytest.approx(change, abs=0.5)
        assert window["fed_created"] + window["cash_moved"] == pytest.approx(change, abs=0.11)


def test_treasury_account_matches_the_wednesday_balance_sheet():
    # WTREGEN is a weekly average and misstated net liquidity by up to $216B.
    assert get_series_config("fed_treasury_general_account")["source_id"] == "WDTGAL"


def test_schedule_separates_new_money_from_reinvestment():
    schedule = parse_purchase_schedule(PAGE)
    assert [p["reserve_management_bn"] for p in schedule] == [0.0, 10.0]
    assert [p["reinvestment_bn"] for p in schedule] == [14.0, 12.4]

    status = fed_watch.purchase_status(
        schedule,
        [{"date": "2026-12-10", "accepted_bn": 9.0}, {"date": "2026-12-15", "accepted_bn": 4.2}],
        now=pd.Timestamp("2026-12-23"),
    )
    assert status["state"] == "restarted"
    assert status["current"]["bought_bn"] == 4.2
    assert fed_watch.purchase_news(status)[0]["title"] == (
        "Reserve management purchases restart at $10 billion a month"
    )


def test_unknown_schedule_wording_fails_instead_of_reading_as_zero():
    page = PAGE.replace("an additional approximately $10 billion in", "further")
    with pytest.raises(ValueError, match="Unrecognized purchase plan"):
        parse_purchase_schedule(page)


def test_statement_comparison_pairs_edits_and_ignores_navigation():
    page = lambda rate: (  # noqa: E731
        "<p>Menu item that is long enough to look like a paragraph of text.</p>"
        f'<div id="article"><p>The Committee decided to {rate} the target range for the '
        "federal funds rate. Inflation in the U.S. remains elevated.</p>"
        "<p>Implementation Note issued today with more words here</p></div>"
    )
    before, after = (statement_sentences(page(word)) for word in ("maintain", "raise"))
    result = compare_statements(before, after)
    assert len(after) == 2
    assert result["unchanged"] == 1
    assert len(result["changes"]) == 1
    assert "maintain" in result["changes"][0]["before"]
    assert "raise" in result["changes"][0]["after"]


def test_bitcoin_split_recovers_beta_and_the_coins_own_move():
    index = pd.date_range("2024-01-05", periods=90, freq="W-FRI")
    btc = pd.Series(np.random.default_rng(3).normal(0, 0.05, 90), index=index)
    coin = 1.5 * btc
    coin.iloc[-1] += np.log(1.2)
    split = crypto.bitcoin_split(coin, btc)
    assert split["beta"] == pytest.approx(1.5, abs=0.01)
    assert split["own_move_13w"] == pytest.approx(0.2, abs=0.001)


def test_shielded_share_uses_the_supply_known_that_day():
    days = pd.date_range(end=pd.Timestamp.now().normalize(), periods=385, freq="D")
    shielded = pd.Series(np.linspace(4e6, 5e6, len(days)), index=days)
    total = pd.Series([16e6, 20e6], index=[days[0], days[-1]])
    result = crypto.describe_shielded(shielded, total)
    assert result["share"] == pytest.approx(0.25)
    assert result["change_52w"] == pytest.approx(5e6 / shielded.iloc[-365] - 1, abs=1e-3)
    assert result["data"][-1] == {"date": days[-1].strftime("%Y-%m-%d"), "value": 25.0}


def test_zechub_keeps_the_last_reading_of_each_day(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return [
                {"supply": 0, "close": "12/17/2026"},
                {"supply": 4916144, "close": "12/18/2026"},
                {"supply": 4915941, "close": "12/18/2026"},
            ]

    monkeypatch.setattr(zechub.requests, "get", lambda *args, **kwargs: Response())
    df = zechub.ZecHubClient().get_series("shielded_supply")
    assert df["value"].tolist() == [4915941]


def test_signals_are_tested_only_on_the_assets_listed(monkeypatch):
    weeks = pd.date_range("2015-01-02", periods=520, freq="W-FRI")
    walk = pd.Series(np.random.default_rng(5).normal(0, 1, 520).cumsum(), index=weeks)
    prices = np.exp(walk / 50)
    monkeypatch.setattr(fed_watch, "_series", lambda fetcher, series_id: prices)
    rows = fed_watch.signal_tests(
        None, {"a": walk, "b": -walk}, {"a": ("bitcoin_price", "zcash_price"), "b": ("zcash_price",)}
    )
    assert {(r["signal"], r["asset_id"]) for r in rows} == {
        ("a", "bitcoin_price"), ("a", "zcash_price"), ("b", "zcash_price"),
    }
    assert all("q_value" in r for r in rows if r["p_value"] is not None)


def _programs_input(inside=0.001, outside=0.0):
    days = pd.bdate_range("2008-10-01", "2026-12-18")
    moves = np.full(len(days), outside)
    for program in printing.PROGRAMS:
        if program["kind"] == "large":
            moves[(days > program["start"]) & (days <= program["end"])] = inside
    noise = np.random.default_rng(0).normal(0, 0.002, len(days))
    return pd.Series(np.exp(np.cumsum(moves + noise)) * 1000, index=days)


def test_large_programs_are_compared_with_random_periods():
    strong = printing.large_program_returns(_programs_input(), n_iter=500)
    assert strong["programs"] == 4
    assert strong["sp500_year"] == pytest.approx(np.exp(0.252) - 1, abs=0.05)
    assert strong["other_sp500_year"] == pytest.approx(0, abs=0.05)
    assert strong["chance_share"] < 0.01
    flat = printing.large_program_returns(_programs_input(inside=0.0), n_iter=500)
    assert flat["chance_share"] > 0.05


def test_skipping_rebounds_removes_gains_made_only_after_a_crash():
    prices = _programs_input(inside=0.0)
    moves = np.log(prices).diff().fillna(0)
    for start in ("2008-11-25", "2020-03-16"):
        first = pd.Timestamp(start)
        moves[(moves.index > first) & (moves.index <= first + pd.Timedelta(days=182))] += 0.004
    prices = np.exp(moves.cumsum()) * 1000
    full = printing.large_program_returns(prices, n_iter=200)
    later = printing.large_program_returns(prices, skip_rebounds=True, n_iter=200)
    assert full["sp500_year"] > 0.1
    assert abs(later["sp500_year"]) < 0.05


@pytest.mark.parametrize(
    ("bills", "bonds", "upper", "matches"),
    [(20.0, 0.0, 4.25, 0), (5.0, 60.0, 4.25, 2), (0.0, 80.0, 0.25, 3)],
)
def test_check_recognizes_a_large_program(bills, bonds, upper, matches):
    index = pd.date_range("2026-01-07", periods=20, freq="W-WED")
    step = np.arange(20)
    table = pd.DataFrame(
        {"bills": 500 + bills * step, "treasuries": 4500 + (bills + bonds) * step,
         "mortgage_securities": 2000.0}, index=index,
    )
    policy = {"lower": upper - 0.25, "upper": upper, "stance": "holding"}
    rows = [{"kind": "large", "gdp_pct_quarter": pace} for pace in (1.2, 2.6)]
    gdp = pd.Series([33000.0], index=[pd.Timestamp("2026-01-01")])
    check = printing.current_check(table, gdp, policy, rows)
    assert check["matches"] == matches


def test_program_prices_start_after_the_announcement():
    closes = pd.Series([1.0, 2.0, 3.0], index=pd.to_datetime(["2020-03-13", "2020-03-16", "2020-03-17"]))
    span = printing._span(closes, pd.Timestamp("2020-03-15"), pd.Timestamp("2020-03-17"))
    assert span.iloc[0] == 2.0
