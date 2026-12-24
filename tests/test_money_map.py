"""Dollar flows must count new money only, and survive a missing source."""

import numpy as np
import pandas as pd
import pytest

from src.data_sources import money_map as sources
from src.indicators import money_map


YEARS = money_map.periods(pd.Timestamp("2026-12-24"))


def _fund(shares, nav, start="2026-01-01"):
    days = pd.date_range(start, periods=len(shares))
    return [
        {"date": day.strftime("%Y-%m-%d"), "nav": float(price), "shares": float(count)}
        for day, price, count in zip(days, nav, shares)
    ]


def test_fund_flows_ignore_price_moves_and_splits():
    flows = money_map.fund_flows(_fund([1e9, 1e9, 1.1e9, 3.3e9], [50, 60, 60, 20]))
    assert flows.tolist() == pytest.approx([0.0, 6.0, 0.0])


def test_periods_are_the_last_two_full_years():
    assert [year["key"] for year in YEARS] == ["2024", "2025"]


def test_level_changes_leave_missing_history_blank():
    days = pd.date_range("2024-12-31", "2026-12-24")
    changes = money_map.level_changes(pd.Series(np.arange(len(days), dtype=float), index=days), YEARS)
    assert changes["values"]["2024"] is None
    assert changes["values"]["2025"] == 365
    assert changes["values"]["past"] == 364


def test_spending_needs_every_company():
    full = {"annual_spending": {"2025-12-31": -90.0, "2024-06-30": -40.0}, "trailing_spending": {"2026-09-30": -150.0}}
    part = {"annual_spending": {"2025-06-30": -60.0}, "trailing_spending": {"2026-09-30": -100.0}}
    totals = money_map.spending_totals({"A": full, "B": part}, "spending", YEARS)
    assert totals["values"] == {"2024": None, "2025": 150.0, "past": 250.0}


def test_link_finds_bitcoin_falling_when_chips_lead():
    rng = np.random.default_rng(2)
    days = pd.date_range("2025-01-03", periods=60, freq="W-FRI")
    nasdaq, lead, noise = (rng.normal(0, 0.02, 60) for _ in range(3))
    path = lambda moves: pd.Series(np.exp(np.cumsum(moves)), index=days)  # noqa: E731
    falls = money_map.ai_link(path(nasdaq - lead + noise / 4), path(nasdaq + lead), path(nasdaq))
    assert falls["beta"] == pytest.approx(-1, abs=0.2)
    assert falls["t"] < -money_map.LINK_T


def test_signs_and_brief_follow_the_dollars():
    row = lambda y1, y2, past: {"values": {"2024": y1, "2025": y2, "past": past}}  # noqa: E731
    rows = {
        "ai_spending": row(224, 379, 691), "ai_borrowing": row(0, 67, 299), "chip_fund": row(2, -1, 16),
        "bitcoin_fund": row(37, 25, -3), "ether_fund": row(3, 9, -2), "stablecoins": row(72, 100, -25),
        "bitcoin": row(1.2, -0.07, -0.46),
    }
    links = {"2025": {"beta": 0.6, "t": 1.7, "weeks": 52}, "past": {"beta": 0.1, "t": 0.1, "weeks": 52}}
    checks = money_map.signs(rows, links, YEARS)
    brief = money_map.write_money_brief(rows, checks, links, YEARS)
    assert brief["matches"] == {"previous": 1, "past": 3}
    assert "crypto lost money while AI took in more" in brief["headline"]
    assert "Bitcoin still fell 7% in 2025." in brief["sentences"][1]
    rows.pop("stablecoins")
    assert money_map.signs(rows, links, YEARS)[2]["past"]["match"] is None


def test_ishares_download_is_read_by_column_name():
    row = lambda *cells: "<ss:Row>" + "".join(f"<ss:Cell><ss:Data>{c}</ss:Data></ss:Cell>" for c in cells) + "</ss:Row>"  # noqa: E731
    days = pd.bdate_range("2025-01-02", periods=210)
    body = "".join(row(day.strftime("%b %d, %Y"), "10.5", "--", "1,000") for day in days[::-1])
    xml = (
        '<?xml version="1.0"?><ss:Workbook xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
        '<ss:Worksheet ss:Name="Holdings"><ss:Table>' + row("S&P") + "</ss:Table></ss:Worksheet>"
        '<ss:Worksheet ss:Name="Historical"><ss:Table>'
        + row("As Of", "NAV per Share", "Ex-Dividends", "Shares Outstanding") + body
        + "</ss:Table></ss:Worksheet></ss:Workbook>"
    )
    frame = sources.parse_ishares(xml.encode())
    assert len(frame) == 210
    assert frame.index.is_monotonic_increasing
    assert frame.iloc[0].tolist() == [10.5, 1000.0]
