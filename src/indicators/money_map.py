"""Where new money has been going, in dollars, and whether AI is taking crypto's.

Buying a share only moves cash from buyer to seller. These rows count what does
absorb money: new debt, new spending, and new fund shares or stablecoins.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..data_sources import money_map as sources
from ..etl.fetcher import DataFetcher
from .fed_watch import _series


LINK_T = 2.0
YEAR = pd.Timedelta(weeks=52)
FUNDS = {
    "chip_fund": ("Chip stocks fund (SOXX)", lambda since: sources.fetch_ishares_fund(239705, since)),
    "gold_fund": ("Gold fund (GLD)", lambda since: sources.fetch_state_street_fund("GLD", since)),
    "bitcoin_fund": ("Bitcoin fund (IBIT)", lambda since: sources.fetch_ishares_fund(333011, since)),
    "ether_fund": ("Ether fund (ETHA)", lambda since: sources.fetch_ishares_fund(337614, since)),
}
CRYPTO_ROWS = ("bitcoin_fund", "ether_fund", "stablecoins")
PRICES = {
    "chips": ("Chip stocks (SMH)", "semis_price"),
    "gold": ("Gold (GLD)", "gold_price"),
    "bitcoin": ("Bitcoin", "bitcoin_price"),
}


def fund_flows(rows: list[dict]) -> pd.Series:
    """Daily dollars, in billions, from shares created less shares redeemed."""
    frame = pd.DataFrame(rows)
    frame.index = pd.to_datetime(frame["date"])
    ratio = frame["shares"] / frame["shares"].shift()
    value = ratio * frame["nav"] / frame["nav"].shift()
    # A split multiplies shares and divides NAV, leaving assets about unchanged.
    split = ((ratio > 1.4) | (ratio < 0.7)) & value.between(0.85, 1.15)
    factor = ratio.where(split, 1.0)
    return ((frame["shares"] - factor * frame["shares"].shift()) * frame["nav"] / 1e9).dropna()


def periods(today: pd.Timestamp) -> list[dict]:
    """The last two full calendar years. The past year is measured per series."""
    return [
        {"key": str(year), "start": pd.Timestamp(year - 1, 12, 31), "end": pd.Timestamp(year, 12, 31)}
        for year in (today.year - 2, today.year - 1)
    ]


def _at(series: pd.Series, date: pd.Timestamp) -> float | None:
    known = series[:date]
    if not len(known) or (date - known.index[-1]).days > 100:
        return None
    return float(known.iloc[-1])


def level_changes(series: pd.Series, years: list[dict]) -> dict:
    series = series.dropna()
    last = series.index[-1]
    spans = [(year["key"], year["start"], year["end"]) for year in years] + [("past", last - YEAR, last)]
    values = {}
    for key, start, end in spans:
        before, after = _at(series, start), _at(series, end)
        values[key] = None if before is None or after is None else round(after - before, 1)
    return {"values": values, "as_of": last.strftime("%Y-%m-%d")}


def flow_totals(flows: pd.Series, years: list[dict]) -> dict:
    last = flows.index[-1]
    spans = [(year["key"], year["start"], year["end"]) for year in years] + [("past", last - YEAR, last)]
    return {
        "values": {
            key: round(float(flows[(flows.index > start) & (flows.index <= end)].sum()), 1)
            for key, start, end in spans
        },
        "as_of": last.strftime("%Y-%m-%d"),
    }


def spending_totals(companies: dict, field: str, years: list[dict]) -> dict:
    """Sum fiscal years by the calendar year they end in, and the latest 12 months."""
    values = {}
    for year in years:
        found = [
            amount
            for company in companies.values()
            for date, amount in company[f"annual_{field}"].items()
            if date.startswith(year["key"])
        ]
        values[year["key"]] = found if len(found) == len(companies) else None
    latest = [max(company[f"trailing_{field}"].items(), default=None) for company in companies.values()]
    values["past"] = [amount for _, amount in latest] if all(latest) else None
    sign = -1 if field == "spending" else 1  # spending is reported as a cash outflow
    return {
        "values": {
            key: None if amounts is None else round(sign * sum(amounts), 1) for key, amounts in values.items()
        },
        "as_of": max(date for date, _ in latest) if all(latest) else None,
    }


def ai_link(bitcoin: pd.Series, chips: pd.Series, nasdaq: pd.Series) -> dict | None:
    """Bitcoin's weekly move when chips beat the Nasdaq 100, with the Nasdaq's own move removed."""
    weekly = pd.DataFrame({"btc": bitcoin, "chips": chips, "nasdaq": nasdaq})
    moves = np.log(weekly.resample("W-FRI").last()).diff().dropna()
    if len(moves) < 40:
        return None
    x = np.column_stack([np.ones(len(moves)), moves["nasdaq"], moves["chips"] - moves["nasdaq"]])
    y = moves["btc"].to_numpy()
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    residual = y - x @ beta
    error = np.sqrt(residual @ residual / (len(y) - 3) * np.linalg.inv(x.T @ x)[2, 2])
    return {"beta": round(float(beta[2]), 2), "t": round(float(beta[2] / error), 1), "weeks": len(moves)}


def _money(value: float) -> str:
    size = abs(value)
    return f"${size / 1000:.1f} trillion" if size >= 1000 else f"${size:.0f} billion"


def _signed(value: float) -> str:
    return f"{'+' if value >= 0 else '−'}${abs(value):,.0f}B"


def signs(rows: dict[str, dict], links: dict, years: list[dict]) -> list[dict]:
    """Four things that would all be true if AI were taking crypto's money."""
    earlier, previous = years[0]["key"], years[1]["key"]
    value = lambda row, key: (rows.get(row) or {}).get("values", {}).get(key)  # noqa: E731
    crypto = {key: [value(row, key) for row in CRYPTO_ROWS] for key in (previous, "past")}
    crypto = {key: None if None in found else sum(found) for key, found in crypto.items()}

    def cell(amount: float | None, match) -> dict:
        if amount is None:
            return {"text": "No data", "match": None}
        return {"text": _signed(amount), "match": bool(match(amount))}

    def spending(now: str, before: str) -> dict:
        new, old = value("ai_spending", now), value("ai_spending", before)
        if new is None or old is None:
            return {"text": "No data", "match": None}
        return {"text": f"${new:,.0f}B, from ${old:,.0f}B", "match": bool(new > old)}

    def link(key: str) -> dict:
        found = links.get(key)
        if found is None:
            return {"text": "No data", "match": None}
        text = "It falls" if found["t"] <= -LINK_T else "It rises too" if found["t"] >= LINK_T else "No clear link"
        return {"text": text, "match": found["t"] <= -LINK_T}

    return [
        {"id": "spending", "label": "AI companies spend more",
         "previous": spending(previous, earlier), "past": spending("past", previous)},
        {"id": "chips", "label": "Money enters the chip fund",
         "previous": cell(value("chip_fund", previous), lambda v: v > 0),
         "past": cell(value("chip_fund", "past"), lambda v: v > 0)},
        {"id": "crypto", "label": "Money leaves crypto",
         "previous": cell(crypto[previous], lambda v: v < 0), "past": cell(crypto["past"], lambda v: v < 0)},
        {"id": "price", "label": "Bitcoin falls in weeks AI stocks lead",
         "previous": link(previous), "past": link("past")},
    ]


def write_money_brief(rows: dict[str, dict], checks: list[dict], links: dict, years: list[dict]) -> dict:
    previous = years[1]["key"]
    value = lambda row, key: (rows.get(row) or {}).get("values", {}).get(key)  # noqa: E731
    total = lambda key: (  # noqa: E731
        None if any(value(row, key) is None for row in CRYPTO_ROWS) else sum(value(row, key) for row in CRYPTO_ROWS)
    )
    crypto, crypto_before, chips = total("past"), total(previous), value("chip_fund", "past")
    headline, short = "Here is where new money has gone.", None
    if crypto is not None and chips is not None:
        headline = {
            (False, True): "Over the past year, crypto lost money while AI took in more.",
            (True, True): "Over the past year, money went into both AI and crypto.",
            (True, False): "Over the past year, money went into crypto and left chip stocks.",
            (False, False): "Over the past year, money left both crypto and chip stocks.",
        }[(crypto > 0, chips > 0)]
        short = (
            f"Over the past year crypto {'took in' if crypto > 0 else 'lost'} {_money(crypto)} and the "
            f"iShares chip fund {'took in' if chips > 0 else 'lost'} {_money(chips)}."
        )
    sentences = []
    spent, borrowed = value("ai_spending", "past"), value("ai_borrowing", "past")
    if spent is not None:
        text = f"Five AI companies spent {_money(spent)} on buildings and equipment in their latest 12 months."
        if borrowed is not None and borrowed > 0:
            text += f" They borrowed {_money(borrowed)} more than they repaid."
        sentences.append(text)
    if crypto is not None and crypto_before is not None:
        text = (
            f"Crypto {'took in' if crypto_before > 0 else 'lost'} {_money(crypto_before)} in {previous} through "
            f"stablecoins and its two largest funds, and {'took in' if crypto > 0 else 'lost'} "
            f"{_money(crypto)} over the past year."
        )
        price = value("bitcoin", previous)
        if price is not None and (price < 0) != (crypto_before < 0):
            text += f" Bitcoin still {'fell' if price < 0 else 'rose'} {abs(price) * 100:.0f}% in {previous}."
        sentences.append(text)
    found = links.get("past")
    if found is not None:
        sentences.append(
            "Week to week, Bitcoin tends to fall when AI stocks lead."
            if found["t"] <= -LINK_T
            else "Week to week, Bitcoin tends to rise when AI stocks lead."
            if found["t"] >= LINK_T
            else "The shift is slow. Week to week, Bitcoin shows no clear link with AI stocks taking the lead."
        )
    return {
        "headline": headline,
        "short": short,
        "sentences": sentences,
        "matches": {key: sum(bool(check[key]["match"]) for check in checks) for key in ("previous", "past")},
    }


def compute_money_map(fetcher: DataFetcher | None = None, now: pd.Timestamp | None = None) -> dict | None:
    fetcher = fetcher or DataFetcher()
    years = periods((now or pd.Timestamp.now()).normalize())
    since = (years[0]["start"] - pd.Timedelta(days=10)).strftime("%Y-%m-%d")
    rows: dict[str, dict] = {}

    def add(row_id: str, label: str, group: str, build) -> None:
        """One failed source drops its row and leaves the rest of the page intact."""
        try:
            rows[row_id] = {"id": row_id, "label": label, "group": group, **build()}
        except Exception as exc:
            print(f"Warning: money map row {row_id} unavailable ({type(exc).__name__}: {exc})")

    def document(name: str, fetch):
        return fetcher.cache.document(name, fetch)[0] if fetcher.cache is not None else fetch()

    def levels(series_id: str, scale: float = 1.0, quarterly: bool = False) -> pd.Series:
        series = _series(fetcher, series_id) * scale
        if quarterly:
            series.index = series.index + pd.offsets.QuarterEnd(0)
        return series

    add("fed", "Fed bond and bill holdings", "source", lambda: level_changes(
        (levels("fed_treasury_holdings", 1e-3) + levels("fed_mbs_holdings", 1e-3)).dropna(), years))
    add("m2", "Cash and bank deposits (M2)", "source", lambda: level_changes(
        levels("us_m2").rename(index=lambda date: date + pd.offsets.MonthEnd(0)), years))

    def debt() -> dict:
        frame = pd.DataFrame(document("public_debt", lambda: sources.fetch_public_debt(since)))
        return level_changes(pd.Series(frame["value"].to_numpy(), index=pd.to_datetime(frame["date"])), years)

    add("government", "US government borrowing", "use", debt)
    spending: dict = {}

    def ai(field: str) -> dict:
        if not spending:
            spending.update(document("ai_spending", sources.fetch_ai_spending))
        return spending_totals(spending, field, years)

    add("ai_spending", "Five AI companies' spending", "use", lambda: ai("spending"))
    add("ai_borrowing", "Five AI companies' net borrowing", "use", lambda: ai("borrowing"))
    add("money_funds", "Money market funds", "use", lambda: level_changes(
        levels("us_money_market_funds", 1e-3, quarterly=True), years))
    for row_id, (label, fetch) in FUNDS.items():
        add(row_id, label, "fund", lambda row_id=row_id, fetch=fetch: flow_totals(
            fund_flows(document(f"fund_{row_id}", lambda: fetch(since))), years))
    add("stablecoins", "Dollar stablecoins", "fund", lambda: level_changes(levels("stablecoin_supply", 1e-9), years))

    prices = {}
    for row_id, (label, series_id) in PRICES.items():
        def change(series_id=series_id, row_id=row_id) -> dict:
            prices[row_id] = _series(fetcher, series_id)
            logs = level_changes(np.log(prices[row_id]) * 1000, years)
            logs["values"] = {
                key: None if move is None else round(float(np.exp(move / 1000) - 1), 4)
                for key, move in logs["values"].items()
            }
            return logs

        add(row_id, label, "price", change)

    links: dict = {}
    if "bitcoin" in prices and "chips" in prices:
        try:
            nasdaq = _series(fetcher, "nasdaq100")
            last = prices["bitcoin"].index[-1]
            for key, start, end in (
                (years[1]["key"], years[1]["start"], years[1]["end"]), ("past", last - YEAR, last)
            ):
                links[key] = ai_link(*(s[start:end] for s in (prices["bitcoin"], prices["chips"], nasdaq)))
        except Exception as exc:
            print(f"Warning: Bitcoin and AI link unavailable ({type(exc).__name__})")
    if len(rows) < 5:
        return None
    checks = signs(rows, links, years)
    return {
        "years": [year["key"] for year in years],
        "brief": write_money_brief(rows, checks, links, years),
        "checks": checks,
        "links": links,
        "rows": list(rows.values()),
    }
