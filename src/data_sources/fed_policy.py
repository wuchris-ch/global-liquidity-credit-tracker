"""Official Federal Reserve announcements, operations and policy statements."""

from __future__ import annotations

import difflib
import html
import re
import time
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import pandas as pd
import requests


BOARD_FEEDS = {
    "policy": "https://www.federalreserve.gov/feeds/press_monetary.xml",
    "speech": "https://www.federalreserve.gov/feeds/speeches.xml",
}
SCHEDULE_URL = (
    "https://www.newyorkfed.org/markets/domestic-market-operations/"
    "monetary-policy-implementation/treasury-securities/"
    "treasury-securities-operational-details"
)
OPERATIONS_URL = (
    "https://markets.newyorkfed.org/api/tsy/all/results/summary/last/{count}.json"
)
STATEMENT_TITLE = "Federal Reserve issues FOMC statement"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; global-liquidity-tracker)"}

_PERIOD = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})[\s|]*-[\s|]*(\d{1,2}/\d{1,2}/\d{4})")
_REINVESTMENT = re.compile(r"\$([\d.]+) billion in reinvestment purchases")
_RESERVE = re.compile(r"\$([\d.]+) billion in reserve management purchases")


def _get(url: str) -> requests.Response:
    for attempt in range(3):
        try:
            response = requests.get(url, headers=HEADERS, timeout=30)
            response.raise_for_status()
            return response
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("unreachable")


def _plain(markup: str) -> str:
    markup = re.sub(r"<(script|style)\b.*?</\1>", "", markup, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "|", markup)))


def parse_purchase_schedule(page: str) -> list[dict]:
    """Split each monthly plan into reinvestment and reserve management amounts.

    Both kinds of purchase settle as identical bill operations. Only the plan
    says how much replaces maturing securities and how much is new money.
    """
    periods = []
    text = _plain(page)
    for match in re.finditer(r"The Desk plans to [^|]*", text):
        plan = match.group(0)
        if "reserve management purchases" not in plan:
            continue
        dates = _PERIOD.findall(text[max(0, match.start() - 80) : match.start()])
        reinvestment = _REINVESTMENT.search(plan)
        reserve = _RESERVE.search(plan)
        if not dates or reinvestment is None:
            continue
        if reserve is None and "no reserve management purchases" not in plan:
            raise ValueError(f"Unrecognized purchase plan wording: {plan[:160]}")
        start, end = (pd.to_datetime(day, format="%m/%d/%Y") for day in dates[-1])
        periods.append(
            {
                "start": start.strftime("%Y-%m-%d"),
                "end": end.strftime("%Y-%m-%d"),
                "reinvestment_bn": float(reinvestment.group(1)),
                "reserve_management_bn": float(reserve.group(1)) if reserve else 0.0,
            }
        )
    if not periods:
        raise ValueError("No purchase plans found on the New York Fed schedule page")
    return sorted(periods, key=lambda period: period["start"])


def fetch_purchase_schedule() -> list[dict]:
    return parse_purchase_schedule(_get(SCHEDULE_URL).text)


def parse_bill_purchases(payload: dict) -> list[dict]:
    purchases = [
        {
            "date": row["operationDate"],
            "accepted_bn": float(row["totalParAmtAccepted"]) / 1e9,
        }
        for row in payload["treasury"]["auctions"]
        if row.get("operationDirection") == "P"
        and "Bill" in row.get("operationType", "")
        and row.get("totalParAmtAccepted")
    ]
    return sorted(purchases, key=lambda purchase: purchase["date"])


def fetch_bill_purchases(count: int = 60) -> list[dict]:
    return parse_bill_purchases(_get(OPERATIONS_URL.format(count=count)).json())


def parse_feed(document: bytes, kind: str) -> list[dict]:
    items = []
    for item in ElementTree.fromstring(document).iter("item"):
        title = " ".join((item.findtext("title") or "").split())
        link = (item.findtext("link") or "").strip()
        published = (item.findtext("pubDate") or "").strip()
        if not (title and link.startswith("https://") and published):
            continue
        items.append(
            {
                "kind": kind,
                "title": html.unescape(title),
                "summary": html.unescape(
                    " ".join((item.findtext("description") or "").split())
                ),
                "url": link,
                "date": parsedate_to_datetime(published).strftime("%Y-%m-%d"),
            }
        )
    return items


def fetch_news() -> list[dict]:
    items = []
    for kind, url in BOARD_FEEDS.items():
        items.extend(parse_feed(_get(url).content, kind))
    return sorted(items, key=lambda item: item["date"], reverse=True)


def statement_sentences(page: str) -> list[str]:
    """Return the policy sentences of an FOMC statement page."""
    # Site navigation sits above the article and contains paragraph tags too.
    _, marker, article = page.partition('id="article"')
    page = article if marker else page
    paragraphs = [
        _plain(block).replace("|", "").strip()
        for block in re.findall(r"<p\b[^>]*>(.*?)</p>", page, flags=re.S | re.I)
    ]
    body = []
    for paragraph in paragraphs:
        if paragraph.startswith(("For media inquiries", "Implementation Note", "Voting ")):
            break
        if len(paragraph) < 40 or paragraph.startswith("For release"):
            continue
        body.append(paragraph)
    text = re.sub(r"\bU\.S\.", "US", " ".join(body))
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if part.strip()]


def compare_statements(previous: list[str], current: list[str]) -> dict:
    """List sentences that entered or left the statement, ignoring reordering."""
    before = {re.sub(r"\W+", " ", item).lower().strip(): item for item in previous}
    after = {re.sub(r"\W+", " ", item).lower().strip(): item for item in current}
    added = [text for key, text in after.items() if key not in before]
    removed = [text for key, text in before.items() if key not in after]
    changes = []
    for text in added:
        closest = max(
            removed,
            key=lambda old: difflib.SequenceMatcher(None, old, text).ratio(),
            default=None,
        )
        if closest and difflib.SequenceMatcher(None, closest, text).ratio() >= 0.6:
            removed.remove(closest)
            changes.append({"before": closest, "after": text})
        else:
            changes.append({"before": None, "after": text})
    changes.extend({"before": text, "after": None} for text in removed)
    return {"changes": changes, "unchanged": len(set(before) & set(after))}


def fetch_statement_change(news: list[dict]) -> dict | None:
    """Compare the two most recent FOMC statements in the policy feed."""
    statements = [item for item in news if item["title"] == STATEMENT_TITLE][:2]
    if len(statements) < 2:
        return None
    current, previous = statements
    comparison = compare_statements(
        statement_sentences(_get(previous["url"]).content.decode("utf-8")),
        statement_sentences(_get(current["url"]).content.decode("utf-8")),
    )
    return {
        "date": current["date"],
        "url": current["url"],
        "previous_date": previous["date"],
        "previous_url": previous["url"],
        **comparison,
    }
