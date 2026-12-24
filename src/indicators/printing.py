"""Has Fed money creation lifted markets, and is today's buying that kind?

Each phase is measured from the first close after it was announced, so the
returns are ones a reader could still have earned after hearing the news.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .backtest import RNG_SEED


# kind: "large" programs were announced as stimulus, "small" ones keep reserves
# steady, "shrink" phases let holdings run off. The phase in force has no end.
PROGRAMS = (
    {"id": "qe1", "name": "QE1", "kind": "large", "start": "2008-11-25", "end": "2010-03-31"},
    {"id": "qe2", "name": "QE2", "kind": "large", "start": "2010-11-03", "end": "2011-06-30"},
    {"id": "qe3", "name": "QE3", "kind": "large", "start": "2012-09-13", "end": "2014-10-29"},
    {"id": "qt1", "name": "Runoff", "kind": "shrink", "start": "2017-10-02", "end": "2019-07-31"},
    {"id": "bills", "name": "Bill buying", "kind": "small", "start": "2019-10-11", "end": "2020-03-13"},
    {"id": "covid", "name": "Covid QE", "kind": "large", "start": "2020-03-15", "end": "2022-03-09"},
    {"id": "qt2", "name": "Runoff", "kind": "shrink", "start": "2022-06-01", "end": "2025-12-01"},
    {"id": "rmp", "name": "RMP", "kind": "small", "start": "2025-12-10", "end": None},
)
CRASH_LAUNCHES = ("qe1", "covid")  # announced during a market crash
REBOUND_DAYS = 182
QUARTER_DAYS = 365.25 / 4
LARGE_SHARE = 1.0  # percent of GDP a quarter, below every large program
LOW_RATE = 0.5
SPLIT = "2022-06-01"
LINK_WEEKS = 13


def _before(series: pd.Series, date: pd.Timestamp) -> float | None:
    known = series[:date]
    return float(known.iloc[-1]) if len(known) else None


def _span(prices: pd.Series, start: pd.Timestamp, end: pd.Timestamp | None) -> pd.Series:
    """Closes from the first one on or after the start to the last by the end."""
    return prices[start:end] if end is not None else prices[start:]


def _bought(notes: float, mortgages: float, bills: float) -> str | None:
    total = notes + mortgages + bills
    if total <= 0:
        return None
    parts = [
        name
        for name, value in (("bonds", notes), ("mortgages", mortgages), ("bills", bills))
        if value >= 0.2 * total
    ]
    text = " and ".join(parts) if len(parts) < 3 else "bonds, mortgages and bills"
    return text.capitalize()


def measure_programs(
    table: pd.DataFrame,
    gdp: pd.Series,
    ten_year: pd.Series,
    stocks: pd.Series,
    bitcoin: pd.Series,
) -> list[dict]:
    held = table["treasuries"] + table["mortgage_securities"]
    parts = {
        "notes": table["treasuries"] - table["bills"],
        "mortgages": table["mortgage_securities"],
        "bills": table["bills"],
    }
    rows = []
    for program in PROGRAMS:
        start = pd.Timestamp(program["start"])
        end = pd.Timestamp(program["end"]) if program["end"] else None
        closes = _span(stocks, start, end)
        output = _before(gdp, start)
        if len(closes) < 2 or output is None or _before(held, start) is None:
            continue
        last = end if end is not None else held.index[-1]
        change = lambda s: _before(s, last) - _before(s, start)  # noqa: E731
        added = change(held)
        share = added / output * 100
        years = (closes.index[-1] - closes.index[0]).days / 365.25
        growth = float(closes.iloc[-1] / closes.iloc[0])
        coins = _span(bitcoin, start, end)
        covered = len(coins) > 1 and (coins.index[0] - start).days <= 7
        yields = _span(ten_year, start, end)
        rows.append(
            {
                **program,
                "securities_bn": round(added, 1),
                "gdp_pct": round(share, 2),
                "gdp_pct_quarter": round(share / ((last - start).days / QUARTER_DAYS), 2),
                "bought": _bought(*(change(parts[key]) for key in ("notes", "mortgages", "bills"))),
                "sp500": round(growth - 1, 4),
                "sp500_year": round(growth ** (1 / years) - 1, 4) if years >= 0.5 else None,
                "bitcoin": round(float(coins.iloc[-1] / coins.iloc[0]) - 1, 4) if covered else None,
                "ten_year_start": round(float(yields.iloc[0]), 2),
                "ten_year_end": round(float(yields.iloc[-1]), 2),
            }
        )
    return rows


def large_program_returns(
    stocks: pd.Series, skip_rebounds: bool = False, n_iter: int = 10000
) -> dict:
    """Stock growth inside large programs, outside them, and in random periods.

    ``skip_rebounds`` leaves out the first six months of programs launched in a
    crash, when prices were recovering from a low whatever the Fed did.
    """
    large = [program for program in PROGRAMS if program["kind"] == "large"]
    closes = stocks[large[0]["start"]:]
    returns = np.log(closes).diff().dropna()
    inside = np.zeros(len(returns), dtype=bool)
    skipped = np.zeros(len(returns), dtype=bool)
    lengths = []
    for program in large:
        span = _span(closes, pd.Timestamp(program["start"]), pd.Timestamp(program["end"]))
        held = (returns.index > span.index[0]) & (returns.index <= span.index[-1])
        if skip_rebounds and program["id"] in CRASH_LAUNCHES:
            early = held & (returns.index <= span.index[0] + pd.Timedelta(days=REBOUND_DAYS))
            skipped |= early
            held &= ~early
        inside |= held
        lengths.append(int(held.sum()))

    values, inside = returns.to_numpy()[~skipped], inside[~skipped]
    total, n = values.sum(), len(values)
    k = sum(lengths)
    gap = lambda s: s / k - (total - s) / (n - k)  # noqa: E731
    actual = gap(values[inside].sum())
    running = np.concatenate([[0.0], values.cumsum()])
    rng = np.random.default_rng(RNG_SEED)
    hits = 0
    for _ in range(n_iter):
        # Drop periods of the same lengths at random, without overlap.
        order = rng.permutation(lengths)
        starts = np.sort(rng.integers(0, n - k + 1, len(order)))
        starts = starts + np.concatenate([[0], order.cumsum()[:-1]])
        hits += gap((running[starts + order] - running[starts]).sum()) >= actual
    yearly = lambda s, days: round(float(np.exp(s / days * 252) - 1), 4)  # noqa: E731
    return {
        "since": closes.index[0].strftime("%Y-%m-%d"),
        "programs": len(large),
        "sp500_year": yearly(values[inside].sum(), k),
        "other_sp500_year": yearly(values[~inside].sum(), n - k),
        "chance_share": round(float((hits + 1) / (n_iter + 1)), 4),
    }


def fed_and_stocks(table: pd.DataFrame, stocks: pd.Series) -> dict:
    """How closely Fed assets and stocks move, as levels and as changes."""
    prices = stocks.reindex(table.index, method="ffill", tolerance=pd.Timedelta(days=7))
    logs = np.log(pd.DataFrame({"fed": table["total_assets"], "stocks": prices})).dropna()
    logs = logs["2009":]
    before, after = logs[logs.index < SPLIT], logs[logs.index >= SPLIT]
    moves = logs.diff(LINK_WEEKS)
    level = lambda frame: round(float(frame["fed"].corr(frame["stocks"])), 2)  # noqa: E731
    return {
        "split": SPLIT,
        "levels_before": level(before),
        "levels_after": level(after),
        "same_quarter": round(float(moves["fed"].corr(moves["stocks"])), 2),
        "next_quarter": round(float(moves["fed"].corr(moves["stocks"].shift(-LINK_WEEKS))), 2),
    }


def current_check(table: pd.DataFrame, gdp: pd.Series, policy: dict, rows: list[dict]) -> dict:
    """Compare the last quarter of buying with the marks every large program shared."""
    now, then = table.iloc[-1], table.iloc[-1 - LINK_WEEKS]
    move = now - then
    share = (move["treasuries"] + move["mortgage_securities"]) / float(gdp.iloc[-1]) * 100
    long_term = move["treasuries"] - move["bills"] + move["mortgage_securities"]
    paces = [row["gdp_pct_quarter"] for row in rows if row["kind"] == "large"]
    if long_term > 0 and long_term >= move["bills"]:
        buying = "Bonds and mortgages"
    elif move["bills"] > 0:
        buying = "Treasury bills"
    else:
        buying = "Nothing on balance"
    stance = {"raising": ", rising", "cutting": ", falling"}.get(policy["stance"], "")
    items = [
        {
            "id": "size",
            "label": "Added each quarter, share of GDP",
            "large": f"{min(paces):.1f}% to {max(paces):.1f}%",
            "now": f"{share + 0.0:.1f}%".replace("-0.0", "0.0"),
            "match": bool(share >= LARGE_SHARE),
        },
        {
            "id": "type",
            "label": "What the Fed buys",
            "large": "Bonds and mortgages",
            "now": buying,
            "match": buying == "Bonds and mortgages",
        },
        {
            "id": "rate",
            "label": "Fed interest rate",
            "large": "Near zero",
            "now": f"{policy['lower']:.2f}% to {policy['upper']:.2f}%{stance}",
            "match": bool(policy["upper"] <= LOW_RATE),
        },
    ]
    return {
        "as_of": table.index[-1].strftime("%Y-%m-%d"),
        "gdp_pct_quarter": round(float(share), 2),
        "items": items,
        "matches": sum(item["match"] for item in items),
    }


def _move(value: float) -> str:
    return f"{'up' if value >= 0 else 'down'} {abs(value) * 100:.0f}%"


def write_printing_brief(rows: list[dict], large: dict, later: dict, check: dict) -> dict:
    ahead = large["sp500_year"] > large["other_sp500_year"]
    count = {4: "four", 5: "five", 6: "six"}.get(large["programs"], str(large["programs"]))
    chance = large["chance_share"] * 100
    sentences = [
        f"In the {count} large programs since 2008, the S&P 500 rose "
        f"{large['sp500_year'] * 100:.0f}% a year, against {large['other_sp500_year'] * 100:.0f}% "
        "a year the rest of the time. Random periods of the same length did as well "
        f"{'less than 1' if chance < 1 else f'{chance:.0f}'}% of the time.",
        "Part of that is the rebound from two crashes. Without the first six months of QE1 and "
        f"Covid QE, the pace is {later['sp500_year'] * 100:.0f}% a year against "
        f"{later['other_sp500_year'] * 100:.0f}%.",
    ]
    current = rows[-1]
    if current["end"] is None:
        verb = "added" if current["securities_bn"] >= 0 else "withdrawn"
        coins = f" and Bitcoin is {_move(current['bitcoin'])}" if current["bitcoin"] is not None else ""
        sentences.append(
            f"Since {pd.Timestamp(current['start']):%B %Y} the Fed has {verb} "
            f"{abs(current['gdp_pct']):.1f}% of GDP. Over that time the S&P 500 is "
            f"{_move(current['sp500'])}{coins}."
        )
    matches = check["matches"]
    if matches == 0:
        headline = "Large programs came with strong stocks. Today's buying shares none of their marks."
        answer = "Large programs did. Today's buying is far smaller."
    elif matches == len(check["items"]):
        headline = "The Fed is running a large program, the kind that came with strong stocks."
        answer = "A large program is running, and past ones came with strong stocks."
    else:
        headline = f"Today's buying shares {matches} of {len(check['items'])} marks with the large programs."
        answer = f"Large programs did. Today's buying shares {matches} of their {len(check['items'])} marks."
    if not ahead:
        headline = "Fed programs have not come with stronger stocks."
        answer = headline
    return {"headline": headline, "answer": answer, "sentences": sentences}


def compute_printing(
    table: pd.DataFrame,
    policy: dict,
    gdp: pd.Series,
    ten_year: pd.Series,
    stocks: pd.Series,
    bitcoin: pd.Series,
) -> dict:
    rows = measure_programs(table, gdp, ten_year, stocks, bitcoin)
    large = large_program_returns(stocks)
    later = large_program_returns(stocks, skip_rebounds=True)
    check = current_check(table, gdp, policy, rows)
    closes = stocks.reindex(table.index, method="ffill", tolerance=pd.Timedelta(days=7))
    chart = pd.DataFrame({"fed": table["total_assets"], "sp500": closes}).dropna()
    chart = chart[PROGRAMS[0]["start"]:]
    chart = chart / chart.iloc[0]
    monthly = chart.groupby(chart.index.to_period("M")).tail(1)
    return {
        "brief": write_printing_brief(rows, large, later, check),
        "programs": rows,
        "large": large,
        "large_after_rebounds": later,
        "check": check,
        "link": fed_and_stocks(table, stocks),
        "history": [
            {
                "date": date.strftime("%Y-%m-%d"),
                "fed": round(float(row.fed), 3),
                "sp500": round(float(row.sp500), 3),
            }
            for date, row in monthly.iterrows()
        ],
    }
