"""Dollar amounts behind the "Where is the money going?" section.

Every function returns plain JSON so the last good copy can be kept.
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ElementTree

import pandas as pd

from .http import retrying_session
from .state_street import StateStreetETFClient


ISHARES_URL = (
    "https://www.blackrock.com/varnish-api/blk-one01-product-data/"
    "product-data/api/v1/get-fund-document"
)
YAHOO_URL = "https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
DEBT_URL = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
    "v2/accounting/od/debt_to_penny"
)
SPREADSHEET = "{urn:schemas-microsoft-com:office:spreadsheet}"
AI_COMPANIES = ("MSFT", "GOOGL", "AMZN", "META", "ORCL")
SPENDING_FIELDS = {"CapitalExpenditure": "spending", "NetIssuancePaymentsOfDebt": "borrowing"}


def _session():
    session = retrying_session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    return session


def _records(frame: pd.DataFrame, since: str) -> list[dict]:
    frame = frame[frame.index >= since]
    return [
        {"date": date.strftime("%Y-%m-%d"), "nav": float(row.nav), "shares": float(row.shares)}
        for date, row in frame.iterrows()
    ]


def parse_ishares(content: bytes) -> pd.DataFrame:
    """Read daily NAV and shares outstanding from a fund's data download."""
    text = re.sub(rb"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", b"&amp;", content)
    root = ElementTree.fromstring(text.decode("utf-8-sig"))
    for sheet in root.iter(f"{SPREADSHEET}Worksheet"):
        if sheet.get(f"{SPREADSHEET}Name") != "Historical":
            continue
        rows = [
            ["".join(cell.itertext()).strip() for cell in row.iter(f"{SPREADSHEET}Cell")]
            for row in sheet.iter(f"{SPREADSHEET}Row")
        ]
        table = pd.DataFrame(rows[1:], columns=rows[0])
        number = lambda name: pd.to_numeric(  # noqa: E731
            table[name].str.replace(",", ""), errors="coerce"
        ).to_numpy()
        frame = pd.DataFrame(
            {"nav": number("NAV per Share"), "shares": number("Shares Outstanding")},
            index=pd.to_datetime(table["As Of"], format="%b %d, %Y", errors="coerce"),
        )
        frame = frame[frame.index.notna()].dropna().sort_index()
        if len(frame) < 200:
            raise ValueError("iShares history is too short")
        return frame
    raise ValueError("iShares download has no Historical sheet")


def fetch_ishares_fund(portfolio_id: int, since: str) -> list[dict]:
    response = _session().get(
        ISHARES_URL,
        params={
            "appType": "PRODUCT_PAGE",
            "appSubType": "ISHARES",
            "targetSite": "us-ishares",
            "locale": "en_US",
            "portfolioId": portfolio_id,
            "component": "fundDownload",
            "userType": "individual",
        },
        timeout=90,
    )
    response.raise_for_status()
    return _records(parse_ishares(response.content), since)


def fetch_state_street_fund(ticker: str, since: str) -> list[dict]:
    history = StateStreetETFClient().get_nav_history(ticker).set_index("date")
    return _records(history.rename(columns={"shares_outstanding": "shares"}), since)


def parse_spending(results: list[dict]) -> dict:
    """Billions by period end, for each full fiscal year and the latest 12 months."""
    output = {f"{period}_{name}": {} for period in ("annual", "trailing") for name in SPENDING_FIELDS.values()}
    for result in results:
        kind = result["meta"]["type"][0]
        for period in ("annual", "trailing"):
            field = SPENDING_FIELDS.get(kind.removeprefix(period))
            if kind.startswith(period) and field:
                for point in result.get(kind) or []:
                    if point:
                        output[f"{period}_{field}"][point["asOfDate"]] = point["reportedValue"]["raw"] / 1e9
    return output


def fetch_ai_spending() -> dict:
    """Capital spending and net borrowing of the five largest AI spenders."""
    session = _session()
    kinds = ",".join(f"{period}{field}" for period in ("annual", "trailing") for field in SPENDING_FIELDS)
    companies = {}
    for ticker in AI_COMPANIES:
        response = session.get(
            YAHOO_URL + ticker,
            params={"symbol": ticker, "type": kinds, "period1": 1609459200, "period2": int(time.time())},
            timeout=30,
        )
        response.raise_for_status()
        parsed = parse_spending(response.json()["timeseries"]["result"])
        if not parsed["trailing_spending"] or not parsed["annual_spending"]:
            raise ValueError(f"{ticker} has no reported spending")
        companies[ticker] = parsed
    return companies


def fetch_public_debt(since: str) -> list[dict]:
    """Federal debt held by the public, in billions, each business day."""
    response = _session().get(
        DEBT_URL,
        params={
            "fields": "record_date,debt_held_public_amt",
            "filter": f"record_date:gte:{since}",
            "sort": "record_date",
            "page[size]": 5000,
        },
        timeout=60,
    )
    response.raise_for_status()
    rows = response.json()["data"]
    if len(rows) < 200:
        raise ValueError("Treasury debt history is too short")
    return [
        {"date": row["record_date"], "value": float(row["debt_held_public_amt"]) / 1e9} for row in rows
    ]
