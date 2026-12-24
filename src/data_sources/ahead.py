"""Official plans, futures prices and positions behind the forward-looking sections."""

from __future__ import annotations

import html
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import pandas as pd

from ..config import FRED_API_KEY
from .http import retrying_session


YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
FOMC_CALENDAR = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FRED_RELEASE = "https://api.stlouisfed.org/fred/release/dates"
BEA_DATES = "https://apps.bea.gov/API/signup/release_dates.json"
CFTC = "https://publicreporting.cftc.gov/resource/{dataset}.json"
DAILY_STATEMENT = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/"
)
TREASURY_FEED = "https://public.govdelivery.com/topics/USTREAS_49/feed.rss"
HYPERLIQUID = "https://api.hyperliquid.xyz/info"

MONTH_CODES = "FGHJKMNQUVXZ"
MONTHS = {
    name: number
    for number, name in enumerate(
        "January February March April May June July August September October November December".split(),
        start=1,
    )
}


def _session():
    session = retrying_session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    return session


def _json(url: str, **params):
    response = _session().get(url, params=params or None, timeout=45)
    response.raise_for_status()
    return response.json()


def fed_funds_symbol(month: pd.Period) -> str:
    return f"ZQ{MONTH_CODES[month.month - 1]}{month.year % 100:02d}.CBT"


def fetch_fed_funds_futures(first: pd.Period, count: int = 16) -> dict[str, dict[str, float]]:
    """Average fed funds rate implied for each month, by trading day.

    Contracts are listed a little over a year out, so the far end stops at the first gap.
    """
    months: dict[str, dict[str, float]] = {}
    session = _session()
    for step in range(count):
        month = first + step
        response = session.get(
            YAHOO_CHART.format(symbol=fed_funds_symbol(month)),
            params={"range": "6mo", "interval": "1d"},
            timeout=30,
        )
        if response.status_code == 404:
            break
        response.raise_for_status()
        result = response.json()["chart"]["result"][0]
        closes = result["indicators"]["quote"][0].get("close") or []
        days = {
            datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%d"): round(100 - close, 4)
            for stamp, close in zip(result.get("timestamp") or [], closes)
            if close
        }
        if days:
            months[str(month)] = days
    if len(months) < 6:
        raise ValueError("Too few fed funds contracts were returned")
    return months


def parse_meetings(page: str) -> list[str]:
    """Last day of every scheduled meeting on the Fed's calendar page."""
    days = []
    sections = re.split(r"(20\d\d) FOMC Meetings", page)
    for year, section in zip(sections[1::2], sections[2::2]):
        rows = re.findall(
            r"fomc-meeting__month[^>]*>\s*<strong>([^<]+)</strong>.*?fomc-meeting__date[^>]*>([^<]+)<",
            section,
            flags=re.S,
        )
        for month, dates in rows:
            if "unscheduled" in dates or "notation" in dates:
                continue
            numbers = re.findall(r"\d+", dates)
            name = month.split("/")[-1].strip()
            number = MONTHS.get(name) or next(
                (value for full, value in MONTHS.items() if full.startswith(name[:3])), None
            )
            if numbers and number:
                days.append(f"{year}-{number:02d}-{int(numbers[-1]):02d}")
    if len(days) < 8:
        raise ValueError("The Fed calendar could not be read")
    return sorted(set(days))


def fetch_meetings() -> list[str]:
    response = _session().get(FOMC_CALENDAR, timeout=30)
    response.raise_for_status()
    return parse_meetings(response.text)


def fetch_release_dates(release_id: int) -> list[str]:
    """Past and scheduled dates of an economic release."""
    rows = _json(
        FRED_RELEASE,
        release_id=release_id,
        api_key=FRED_API_KEY,
        file_type="json",
        include_release_dates_with_no_data="true",
        sort_order="desc",
        limit=100,
    )["release_dates"]
    return sorted({row["date"] for row in rows})


def fetch_inflation_report_dates() -> list[str]:
    """Scheduled dates of the Fed's preferred inflation report."""
    dates = _json(BEA_DATES)["Personal Income and Outlays"]["release_dates"]
    return sorted({date[:10] for date in dates})


def fetch_positions(dataset: str, code: str, long: str, short: str) -> dict[str, float]:
    """Net position as a share of all open contracts, by report date."""
    rows = _json(
        CFTC.format(dataset=dataset),
        **{
            "$select": f"report_date_as_yyyy_mm_dd,open_interest_all,{long},{short}",
            "$order": "report_date_as_yyyy_mm_dd DESC",
            "$limit": 170,
            "cftc_contract_market_code": code,
        },
    )
    shares = {}
    for row in rows:
        total = float(row.get("open_interest_all") or 0)
        if total and row.get(long) and row.get(short):
            shares[row["report_date_as_yyyy_mm_dd"][:10]] = (float(row[long]) - float(row[short])) / total
    if len(shares) < 104:
        raise ValueError(f"CFTC history for {code} is too short")
    return dict(sorted(shares.items()))


def fetch_treasury_cash(since: str) -> dict[str, float]:
    """Closing balance of the Treasury's account at the Fed, in billions."""
    rows = _json(
        DAILY_STATEMENT + "operating_cash_balance",
        **{
            "fields": "record_date,open_today_bal",
            "filter": (
                f"record_date:gte:{since},"
                "account_type:in:(Treasury General Account (TGA) Closing Balance)"
            ),
            "sort": "record_date",
            "page[size]": 5000,
        },
    )["data"]
    balance = {
        row["record_date"]: float(row["open_today_bal"]) / 1000
        for row in rows
        if row["open_today_bal"] not in (None, "null")
    }
    if not balance:
        raise ValueError("No Treasury cash balances were returned")
    return balance


def debt_room(rows: list[dict]) -> dict[str, dict[str, float]]:
    """Debt counted against the legal limit and the limit itself, in billions."""
    days: dict[str, dict[str, float]] = {}
    for row in rows:
        value = float(row["close_today_bal"] or 0) / 1000
        day = days.setdefault(row["record_date"], {"debt": 0.0, "limit": 0.0})
        kind = row["debt_catg"]
        if kind == "Statutory Debt Limit":
            day["limit"] = value
        elif kind == "Debt Not Subject to Limit":
            day["debt"] -= value
        else:
            day["debt"] += value
    return {day: values for day, values in days.items() if values["limit"] and values["debt"] > 0}


def fetch_debt_room(today: pd.Timestamp) -> dict:
    """Room under the debt limit now, and how much debt grew over the past year."""

    def window(end: pd.Timestamp) -> dict:
        start = end - pd.Timedelta(days=10)
        rows = _json(
            DAILY_STATEMENT + "debt_subject_to_limit",
            **{
                "fields": "record_date,debt_catg,close_today_bal",
                "filter": f"record_date:gte:{start:%Y-%m-%d},record_date:lte:{end:%Y-%m-%d}",
                "page[size]": 200,
            },
        )["data"]
        days = debt_room([row for row in rows if row["close_today_bal"] not in (None, "null")])
        date = max(days)
        return {"date": date, **days[date]}

    now, before = window(today), window(today - pd.Timedelta(days=365))
    return {
        "date": now["date"],
        "limit": round(now["limit"], 1),
        "debt": round(now["debt"], 1),
        "added_in_a_year": round(now["debt"] - before["debt"], 1),
    }


_TARGET = re.compile(
    r"(\w+) (20\d\d) quarter, Treasury expects to (?:borrow|pay down).{0,240}?"
    r"end-of-\s*(\w+) cash balance of \$([\d.,]+) (billion|trillion)",
    flags=re.S,
)


def parse_cash_targets(text: str) -> dict[str, float]:
    """Quarter-end cash balances from a borrowing announcement, in billions."""
    plain = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
    targets = {}
    for _, year, month, amount, unit in _TARGET.findall(plain):
        if month not in MONTHS:
            continue
        end = pd.Period(f"{year}-{MONTHS[month]:02d}", "M").end_time
        value = float(amount.replace(",", "")) * (1000 if unit == "trillion" else 1)
        targets[end.strftime("%Y-%m-%d")] = value
    return targets


def fetch_cash_plan() -> dict:
    """The newest borrowing announcement still in the Treasury's press feed."""
    session = _session()
    feed = session.get(TREASURY_FEED, timeout=30)
    feed.raise_for_status()
    for item in ElementTree.fromstring(feed.content).iter("item"):
        if "Marketable Borrowing Estimates" not in (item.findtext("title") or ""):
            continue
        link = (item.findtext("link") or "").strip()
        targets = parse_cash_targets(item.findtext("description") or "")
        if not targets:
            targets = parse_cash_targets(session.get(link, timeout=30).text)
        if targets:
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
            return {"announced": published.strftime("%Y-%m-%d"), "url": link, "targets": targets}
    raise LookupError("No borrowing announcement in the current feed")


def fetch_funding(coin: str, days: int = 120) -> dict[str, float]:
    """Average daily funding on a Hyperliquid perpetual, as a yearly rate."""
    session = _session()
    start = int((time.time() - days * 86400) * 1000)
    hours: dict[int, float] = {}
    for _ in range(days * 24 // 500 + 2):
        response = session.post(
            HYPERLIQUID,
            json={"type": "fundingHistory", "coin": coin, "startTime": start},
            timeout=30,
        )
        response.raise_for_status()
        rows = response.json()
        if not rows:
            break
        hours.update({row["time"]: float(row["fundingRate"]) for row in rows})
        if len(rows) < 500:
            break
        start = rows[-1]["time"] + 1
        time.sleep(0.5)
    if len(hours) < 30 * 24:
        raise ValueError(f"Funding history for {coin} is too short")
    series = pd.Series(hours)
    series.index = pd.to_datetime(series.index, unit="ms").normalize()
    daily = series.groupby(level=0).mean() * 24 * 365
    return {day.strftime("%Y-%m-%d"): round(float(value), 5) for day, value in daily.items()}
