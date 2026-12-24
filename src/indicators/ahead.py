"""What markets expect, where liquidity is heading, who is crowded and how far prices can move.

The rest of the site explains what has happened. Each block here looks forward, and each
one is optional: if its source fails, the page drops that block and keeps the others.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yaml

from ..config import CONFIG_PATH, CURATED_DATA_PATH
from ..data_sources import ahead as sources
from ..data_sources import fed_policy
from ..etl.fetcher import DataFetcher
from .fed_watch import _series, balance_sheet


STEP = 0.25
OUTLOOK_MISS = 0.4  # average miss of the one-year Treasury against the funds rate since 2000
CALENDAR_DAYS = 45
EVENT_HISTORY = "2021-01-01"
POSITION_WEEKS = 156
RANGE_START = "2020-01-01"
HALF_LIFE = 40
CORRELATION_WEEKS = 104


def load_plans() -> dict:
    with open(CONFIG_PATH.parent / "ahead.yml") as handle:
        return yaml.safe_load(handle)


def _iso(day) -> str:
    return pd.Timestamp(day).strftime("%Y-%m-%d")


def _day(day) -> str:
    date = pd.Timestamp(day)
    return f"{date:%b} {date.day}"


def _part_of_month(day) -> str:
    date = pd.Timestamp(day)
    part = "early" if date.day <= 10 else "mid" if date.day <= 20 else "late"
    return f"{part}-{date:%B}" if part == "mid" else f"{part} {date:%B}"


def _money(billions: float) -> str:
    return f"${abs(billions):,.0f} billion"


# ---------------------------------------------------------------------------
# What is priced in
# ---------------------------------------------------------------------------


def curve_on(futures: dict[str, dict[str, float]], day: pd.Timestamp) -> pd.Series:
    """Implied average rate for each contract month, using closes up to a day."""
    curve = {}
    for month, closes in futures.items():
        known = [date for date in closes if date <= _iso(day)]
        if known:
            curve[pd.Period(month, "M")] = closes[max(known)]
    return pd.Series(curve).sort_index()


def rates_after_meetings(curve: pd.Series, meetings: list[pd.Timestamp], current: float) -> list[dict]:
    """Rate implied after each meeting.

    A contract settles on the month's average rate. The month after a meeting is a clean
    read unless another meeting falls early in it. Then the meeting month itself is split
    into the days before and after the decision.
    """
    path, before = [], current
    for meeting in meetings:
        month = meeting.to_period("M")
        following = month + 1
        crowded = any(other.to_period("M") == following and other.day < 20 for other in meetings)
        left = month.days_in_month - meeting.day
        if following in curve.index and not crowded:
            after = float(curve[following])
        elif month in curve.index and left >= 5:
            after = (month.days_in_month * float(curve[month]) - meeting.day * before) / left
        else:
            break
        path.append({"date": _iso(meeting), "rate": round(after, 3)})
        before = after
    return path


def _chance(move: float, day: str) -> str:
    direction = "rise" if move > 0 else "cut"
    share = abs(move) / STEP
    if share >= 1.1:
        return f"Markets expect more than a quarter-point {direction} on {_day(day)}."
    if share >= 0.95:
        return f"A quarter-point {direction} on {_day(day)} is fully expected."
    if share < 0.05:
        return f"No change is expected on {_day(day)}."
    return f"Markets put the chance of a quarter-point {direction} on {_day(day)} at {share * 100:.0f}%."


def _steps(distance: float) -> str:
    count = abs(distance) / STEP
    words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight"]
    low, high = int(np.floor(count)), int(np.ceil(count))
    name = lambda value: words[value] if value < len(words) else str(value)  # noqa: E731
    if count - low < 0.25:
        return f"about {name(low)}"
    if high - count < 0.25:
        return f"about {name(high)}"
    return f"{name(low)} or {name(high)}" if low else "at most one"


def inflation_pace(core: pd.Series) -> dict:
    core = core.dropna()
    fast = (core.iloc[-1] / core.iloc[-4]) ** 4 - 1
    slow = core.iloc[-1] / core.iloc[-13] - 1
    return {
        "month": core.index[-1].strftime("%Y-%m"),
        "three_month": round(float(fast) * 100, 1),
        "year": round(float(slow) * 100, 1),
    }


def price_the_fed(
    futures: dict,
    meetings: list[str],
    current: float,
    projections: pd.Series,
    core: pd.Series,
    unemployment: pd.Series,
    today: pd.Timestamp,
) -> dict:
    last = max(max(closes) for closes in futures.values())
    if today - pd.Timestamp(last) > pd.Timedelta(days=7):
        raise ValueError("Fed funds futures are out of date")
    now = curve_on(futures, today)
    now = now[now.index >= today.to_period("M")]
    upcoming = [pd.Timestamp(day) for day in meetings if pd.Timestamp(day) >= today]
    path = rates_after_meetings(now, upcoming, current)
    if not path:
        raise ValueError("No upcoming meeting could be priced")

    def extreme(curve: pd.Series) -> tuple[pd.Period, float, str]:
        curve = curve[curve.index >= now.index[0]]
        high, low = curve.max(), curve.min()
        if high - current >= current - low:
            return curve.idxmax(), float(high), "peak"
        return curve.idxmin(), float(low), "low"

    month, level, kind = extreme(now)
    # The first meeting that gets there, since the curve is often flat around its peak.
    turning = next(
        (row for row in path if abs(row["rate"] - level) <= 0.03),
        min(path, key=lambda row: abs(row["rate"] - level)),
    )
    earlier = {}
    for weeks in (4, 13):
        past = curve_on(futures, today - pd.Timedelta(weeks=weeks))
        past = past[past.index.isin(now.index)]
        if len(past) >= len(now) - 2:
            earlier[weeks] = past
    before = {
        str(weeks): round(float(curve.max() if kind == "peak" else curve.min()), 3)
        for weeks, curve in earlier.items()
    }

    fed = {
        pd.Period(f"{date.year}-12", "M"): float(value)
        for date, value in projections.items()
        if date.year in {today.year, today.year + 1}
    }
    chart = []
    comparison = earlier.get(13, earlier.get(4))
    for period, rate in now.items():
        chart.append(
            {
                "date": f"{period}-15",
                "now": round(float(rate), 3),
                "before": (
                    round(float(comparison[period]), 3)
                    if comparison is not None and period in comparison.index
                    else None
                ),
                "fed": fed.get(period),
            }
        )

    pace = inflation_pace(core)
    jobs = unemployment.dropna()
    first = path[0]
    distance = level - current
    when = _part_of_month(turning["date"])
    if turning["date"][:4] != str(today.year) and today.month < 11:
        when += f" {turning['date'][:4]}"
    if abs(distance) < 0.1:
        headline = f"Markets expect the Fed to keep rates near {current:.2f}% for the next year."
    elif kind == "peak":
        headline = f"Markets expect rates to peak near {level:.2f}% by {when}."
    else:
        headline = f"Markets expect the Fed to cut to about {level:.2f}% by {when}."
    sentences = [_chance(first["rate"] - current, first["date"])]
    if abs(distance) >= 0.1:
        verb = "rises" if distance > 0 else "cuts"
        sentences.append(
            f"From {current:.2f}% today, that path means {_steps(distance)} quarter-point {verb}."
        )
    if "4" in before:
        name = "peak" if kind == "peak" else "low point"
        if "13" in before:
            sentences.append(
                f"The expected {name} was {before['4']:.2f}% four weeks ago and "
                f"{before['13']:.2f}% three months ago."
            )
        else:
            sentences.append(f"The expected {name} was {before['4']:.2f}% four weeks ago.")
    gap = pace["three_month"] - pace["year"]
    trend = "picking up" if gap >= 0.3 else "slowing" if gap <= -0.3 else "steady"
    sentences.append(
        f"Core inflation ran at {pace['three_month']:.1f}% a year over the last three months, "
        f"against {pace['year']:.1f}% over twelve, so it is {trend}."
    )
    return {
        "as_of": last,
        "headline": headline,
        "sentences": sentences,
        "current": round(current, 2),
        "next": {
            "date": first["date"],
            "move": round(first["rate"] - current, 3),
            "text": _chance(first["rate"] - current, first["date"]),
        },
        "extreme": {
            "kind": kind, "rate": round(level, 2), "month": str(month), "meeting": turning["date"],
            "before": before,
        },
        "meetings": path,
        "chart": chart,
        "comparison_weeks": 13 if 13 in earlier else 4 if 4 in earlier else None,
        "inflation": pace,
        "unemployment": {
            "month": jobs.index[-1].strftime("%Y-%m"),
            "now": round(float(jobs.iloc[-1]), 1),
            "low": round(float(jobs.iloc[-12:].min()), 1),
        },
        "typical_miss": OUTLOOK_MISS,
    }


# ---------------------------------------------------------------------------
# Where liquidity is heading
# ---------------------------------------------------------------------------


def target_record(record: list, cash: pd.Series) -> list[dict]:
    rows = []
    for quarter, target, standoff in record:
        end = pd.Timestamp(quarter)
        actual = cash[:end]
        if actual.empty or end - actual.index[-1] > pd.Timedelta(days=7):
            continue
        value = float(actual.iloc[-1])
        rows.append(
            {
                "quarter": _iso(end), "target": float(target), "actual": round(value),
                "miss": round(value - target), "standoff": bool(standoff),
            }
        )
    return rows


def project_liquidity(
    table: pd.DataFrame, cash: pd.Series, plan: dict, monthly_buying: float,
    debt: dict | None, today: pd.Timestamp, reverse_repo: float | None = None,
) -> dict:
    """Net liquidity if the Treasury reaches its cash targets and bill buying continues.

    The balance sheet is weekly. Treasury cash and reverse repo are daily, so the starting point uses
    their latest values.
    """
    base = table.iloc[-1]
    base_date = table.index[-1]
    now = float(cash.iloc[-1])
    parked = float(base["reverse_repo"]) if reverse_repo is None else reverse_repo
    start = float(base["net_liquidity"] + base["treasury_account"] + base["reverse_repo"]) - parked

    def level(day: pd.Timestamp, balance: float) -> float:
        months = max((day - base_date).days, 0) / 30.4
        return start - balance + monthly_buying * months

    points = [(pd.Timestamp(day), float(value), "target") for day, value in plan["targets"].items()]
    peak = plan.get("peak")
    if peak:
        points.append((pd.Timestamp(peak["date"]), float(peak["billions"]), "peak"))
    points = sorted(point for point in points if point[0] >= today)
    if not points:
        raise LookupError("Every Treasury cash target has passed")
    current = level(cash.index[-1], now)
    steps, before = [], (cash.index[-1], now, current)
    for day, balance, kind in points:
        value = level(day, balance)
        steps.append(
            {
                "date": _iso(day), "kind": kind, "treasury_cash": balance, "net_liquidity": round(value),
                "change": round(value - before[2]), "from_now": round(value - current),
            }
        )
        before = (day, balance, value)

    record = target_record(plan["record"], cash)
    normal = [abs(row["miss"]) for row in record if not row["standoff"]]
    standoffs = [row["miss"] for row in record if row["standoff"]]
    history = table.loc[table.index >= base_date - pd.Timedelta(weeks=52), "net_liquidity"]
    chart = [{"date": _iso(day), "actual": round(float(value)), "path": None} for day, value in history.items()]
    chart[-1]["path"] = chart[-1]["actual"]
    chart.append({"date": _iso(cash.index[-1]), "actual": None, "path": round(current)})
    chart.extend({"date": step["date"], "actual": None, "path": step["net_liquidity"]} for step in steps)

    first = steps[0]
    headline = (
        f"Treasury plans point to {_money(first['change'])} "
        f"{'more' if first['change'] >= 0 else 'less'} liquidity by {_day(first['date'])}"
    )
    turn = next((step for step in steps[1:] if step["change"] * first["change"] < 0), None)
    if turn:
        headline += (
            f", then {_money(turn['change'])} {'more' if turn['change'] >= 0 else 'less'} "
            f"by {_day(turn['date'])}"
        )
    sentences = [
        f"The Treasury held {_money(now)} on {_day(cash.index[-1])}. When that balance falls, cash "
        "moves into markets. When it is rebuilt, cash comes out."
    ]
    if parked < 50:
        sentences.append(
            "Reverse repo is nearly empty, so any cash the Treasury adds now comes straight out of "
            "bank reserves."
        )
    if normal:
        sentences.append(
            f"In {len(normal)} quarters without a debt limit standoff, the balance ended within "
            f"{_money(max(normal))} of its target every time."
        )
    room = None
    if debt:
        space = debt["limit"] - debt["debt"]
        pace = debt["added_in_a_year"] / 365
        reached = today + pd.Timedelta(days=space / pace) if pace > 0 else None
        room = {
            "date": debt["date"], "billions": round(space), "limit": debt["limit"],
            "reached": _iso(reached) if reached is not None and space / pace < 730 else None,
        }
        if room["reached"]:
            text = (
                f"Only {_money(space)} of borrowing room is left under the debt limit. At the past "
                f"year's pace that runs out around {_part_of_month(room['reached'])}"
                if space < 1000
                else f"The debt limit leaves {_money(space)} of borrowing room, enough until about "
                f"{pd.Timestamp(room['reached']):%B %Y} at the past year's pace"
            )
            sentences.append(f"{text}.")
            if standoffs and space < 1000:
                sentences.append(
                    f"In the last {len(standoffs)} standoff quarters the balance ended "
                    f"{_money(min(abs(miss) for miss in standoffs))} to "
                    f"{_money(max(abs(miss) for miss in standoffs))} below target, which put that "
                    "cash into markets."
                )
    return {
        "as_of": _iso(cash.index[-1]),
        "headline": f"{headline}.",
        "sentences": sentences,
        "treasury_cash": round(now),
        "net_liquidity": round(current),
        "monthly_buying": monthly_buying,
        "steps": steps,
        "chart": chart,
        "plan": {"announced": _iso(plan["announced"]), "url": plan["url"]},
        "record": record,
        "debt_limit": room,
    }


def newest_plan(plans: dict, live: dict | None) -> dict:
    """Use the live announcement when it is newer than the one on file."""
    filed = plans["treasury_cash"]
    if not live or pd.Timestamp(live["announced"]) <= pd.Timestamp(filed["announced"]):
        return filed
    return {**live, "record": filed["record"], "peak": None}


# ---------------------------------------------------------------------------
# What is coming up
# ---------------------------------------------------------------------------


def event_moves(prices: pd.Series, dates: pd.DatetimeIndex, quiet: pd.Series) -> dict | None:
    """Average size of the move on event days, and against ordinary weekdays."""
    moves = prices.pct_change()[EVENT_HISTORY:].dropna().abs()
    chosen = moves[moves.index.isin(dates)]
    if len(chosen) < 20 or quiet.empty:
        return None
    return {
        "move": round(float(chosen.mean()), 4),
        "ratio": round(float(chosen.mean() / quiet.mean()), 2),
    }


def build_calendar(
    kinds: dict[str, dict], events: list[dict], markets: dict[str, pd.Series], today: pd.Timestamp,
    fed_text: str | None = None,
) -> dict:
    every = pd.DatetimeIndex(sorted({day for kind in kinds.values() for day in kind["dates"]}))
    quiet = {}
    for name, prices in markets.items():
        moves = prices.pct_change()[EVENT_HISTORY:].dropna().abs()
        quiet[name] = moves[(moves.index.weekday < 5) & ~moves.index.isin(every)]
    rows = []
    last = today + pd.Timedelta(days=CALENDAR_DAYS)
    for key, kind in kinds.items():
        dates = pd.DatetimeIndex(kind["dates"])
        typical = {
            name: event_moves(prices, dates[dates < today], quiet[name])
            for name, prices in markets.items()
        }
        for day in dates[(dates >= today) & (dates <= last)]:
            rows.append(
                {
                    "date": _iso(day), "kind": key, "name": kind["name"], "url": kind["url"],
                    "note": fed_text if key == "fed" else None, "typical": typical,
                }
            )
            if key == "fed":
                fed_text = None  # odds describe the next meeting only
    for event in events:
        day = pd.Timestamp(event["date"])
        if today <= day <= last:
            rows.append(
                {
                    "date": _iso(day), "kind": "other", "name": event["name"], "url": event["url"],
                    "note": None, "typical": None,
                }
            )
    rows.sort(key=lambda row: row["date"])
    return {
        "events": rows,
        "quiet": {name: round(float(moves.mean()), 4) for name, moves in quiet.items()},
    }


# ---------------------------------------------------------------------------
# Who is crowded
# ---------------------------------------------------------------------------

FINANCIAL, PHYSICAL = "gpe5-46if", "72hh-3qpy"
MANAGERS = ("asset_mgr_positions_long", "asset_mgr_positions_short")
HEDGE = ("lev_money_positions_long", "lev_money_positions_short")
COMMODITY = ("m_money_positions_long_all", "m_money_positions_short_all")
MARKETS = (
    ("S&P 500", "Stocks", "13874A", FINANCIAL, MANAGERS),
    ("Nasdaq 100", "Stocks", "209742", FINANCIAL, MANAGERS),
    ("2-year Treasuries", "Bonds", "042601", FINANCIAL, MANAGERS),
    ("10-year Treasuries", "Bonds", "043602", FINANCIAL, MANAGERS),
    ("The dollar", "Currencies", "098662", FINANCIAL, HEDGE),
    ("The yen", "Currencies", "097741", FINANCIAL, HEDGE),
    ("Gold", "Commodities", "088691", PHYSICAL, COMMODITY),
    ("Oil", "Commodities", "067651", PHYSICAL, COMMODITY),
    ("Copper", "Commodities", "085692", PHYSICAL, COMMODITY),
    ("Bitcoin", "Crypto", "133741", FINANCIAL, MANAGERS),
    ("Ether", "Crypto", "146021", FINANCIAL, MANAGERS),
)
HOLDERS = {MANAGERS: "Asset managers", HEDGE: "Hedge funds", COMMODITY: "Commodity funds"}
FUNDING_COINS = (("BTC", "Bitcoin"), ("ZEC", "Zcash"), ("ENA", "Ethena"))


def rank_position(values: pd.Series) -> dict:
    """Where the latest net position sits among the past three years."""
    recent = values.iloc[-POSITION_WEEKS:]
    latest = float(recent.iloc[-1])
    earlier = recent.iloc[:-1]
    place = float(((earlier < latest).sum() + 0.5 * (earlier == latest).sum()) / len(earlier))
    before = recent.iloc[:-4]
    month_ago = float(recent.iloc[-5]) if len(recent) > 5 else None
    return {
        "date": _iso(recent.index[-1]),
        "net": round(latest, 3),
        "rank": round(place * 100),
        "rank_4w_ago": (
            round(float((before.iloc[:-1] < month_ago).mean()) * 100) if month_ago is not None else None
        ),
        "weeks": len(recent),
    }


def _names(rows: list[dict]) -> str:
    items = [
        row["name"][0].lower() + row["name"][1:]
        if row["name"].startswith("The ") or row["group"] == "Commodities"
        else row["name"]
        for row in rows
    ]
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def crowding_view(rows: list[dict], funding: list[dict]) -> dict:
    heavy = [row for row in sorted(rows, key=lambda row: -row["rank"]) if row["rank"] >= 90]
    light = [row for row in sorted(rows, key=lambda row: row["rank"]) if row["rank"] <= 10]
    if heavy and light:
        headline = f"Funds are unusually heavy in {_names(heavy[:3])} and unusually light in {_names(light[:3])}."
    elif heavy:
        headline = f"Funds are unusually heavy in {_names(heavy[:3])}."
    elif light:
        headline = f"Funds are unusually light in {_names(light[:3])}."
    else:
        headline = "No market looks unusually crowded."
    return {
        "as_of": max(row["date"] for row in rows),
        "headline": headline,
        "markets": rows,
        "funding": funding,
    }


def funding_view(name: str, daily: pd.Series) -> dict:
    week = daily.rolling(7).mean().dropna()
    latest = float(week.iloc[-1])
    return {
        "name": name,
        "date": _iso(week.index[-1]),
        "rate": round(latest, 4),
        "rank": round(float((week.iloc[:-1] < latest).mean()) * 100),
        "days": len(daily),
    }


# ---------------------------------------------------------------------------
# How far prices can move
# ---------------------------------------------------------------------------

ASSETS = (
    ("sp500_price", "S&P 500", False),
    ("nasdaq100", "Nasdaq 100", False),
    ("semis_price", "Chip stocks", False),
    ("long_bond_price", "Long Treasuries", False),
    ("gold_price", "Gold", False),
    ("bitcoin_price", "Bitcoin", True),
    ("ethereum_price", "Ether", True),
    ("zcash_price", "Zcash", True),
    ("ena_price", "Ethena", True),
)
SHOCKS = (
    ("2020-02-19", "2020-03-23", "Covid crash", "The economy shut down and everything was sold for cash."),
    ("2022-01-03", "2022-06-16", "2022 rate rises", "The Fed raised rates fast and stocks and bonds fell together."),
    ("2022-11-05", "2022-11-21", "FTX collapse", "A large crypto exchange failed. Stocks were fine."),
    ("2024-07-31", "2024-08-05", "Yen unwind", "Japan raised rates and trades funded in yen were closed."),
    ("2025-04-02", "2025-04-08", "Tariff shock", "The US announced broad tariffs."),
    ("2026-09-25", "2026-11-20", "Fall 2026 selloff", "AI stocks and crypto fell together."),
    ("2026-12-02", "2026-12-05", "Encryption scare", "A US warning about encryption hit Bitcoin. Stocks held."),
)


def monthly_range(prices: pd.Series, around_the_clock: bool) -> dict | None:
    """Range that held eight months in ten, scaled to how much the price moves now."""
    days = 28 if around_the_clock else 20
    logs = np.log(prices.dropna())
    daily = logs.diff().dropna()
    volatility = (daily**2).ewm(halflife=HALF_LIFE, min_periods=60).mean() ** 0.5 * days**0.5
    scaled = ((logs.shift(-days) - logs) / volatility).dropna()
    if len(scaled) < 250:
        return None
    now = float(volatility.iloc[-1])
    low, high, bad = (float(scaled.quantile(q)) for q in (0.1, 0.9, 0.05))

    # Check each year with ranges built only from earlier results.
    inside = []
    for year in range(pd.Timestamp(RANGE_START).year, scaled.index[-1].year + 1):
        cutoff = pd.Timestamp(f"{year}-01-01") - pd.Timedelta(days=45)
        known, later = scaled[:cutoff], scaled[scaled.index.year == year]
        if len(known) >= 500 and len(later):
            inside.append((later >= known.quantile(0.1)) & (later <= known.quantile(0.9)))
    return {
        "price": round(float(prices.dropna().iloc[-1]), 6),
        "low": round(float(np.expm1(low * now)), 3),
        "high": round(float(np.expm1(high * now)), 3),
        "bad": round(float(np.expm1(bad * now)), 3),
        "volatility": round(now, 4),
        "inside": round(float(pd.concat(inside).mean()), 2) if inside else None,
    }


def shock_table(prices: dict[str, pd.Series], betas: dict[str, float]) -> list[dict]:
    """What each asset did in each shock. Coins that did not exist yet use their Bitcoin link."""

    def change(series: pd.Series, start: str, end: str) -> float | None:
        if series.index[0] > pd.Timestamp(start):
            return None
        return float(series.asof(pd.Timestamp(end)) / series.asof(pd.Timestamp(start)) - 1)

    rows = []
    for start, end, name, why in SHOCKS:
        moves = {}
        bitcoin = change(prices["bitcoin_price"], start, end)
        for asset in prices:
            value, estimated = change(prices[asset], start, end), False
            if value is None and bitcoin is not None and asset in betas:
                value, estimated = float((1 + bitcoin) ** betas[asset] - 1), True
            moves[asset] = None if value is None else {"move": round(value, 3), "estimated": estimated}
        rows.append({"name": name, "why": why, "start": start, "end": end, "moves": moves})
    return rows


def stress_view(prices: dict[str, pd.Series]) -> dict:
    weekly = pd.DataFrame(
        {asset: np.log(series).resample("W-FRI").last().diff() for asset, series in prices.items()}
    ).iloc[:-1]
    recent = weekly.iloc[-CORRELATION_WEEKS:]
    matrix = recent.corr(min_periods=52)
    if matrix.isna().any().any():
        raise ValueError("Too little shared history for correlations")
    betas = {}
    for asset, _, crypto in ASSETS:
        if crypto and asset != "bitcoin_price":
            pair = recent[["bitcoin_price", asset]].dropna()
            betas[asset] = float(np.polyfit(pair["bitcoin_price"], pair[asset], 1)[0])
    assets = []
    for asset, name, crypto in ASSETS:
        view = monthly_range(prices[asset], crypto)
        if view is None:
            raise ValueError(f"Too little history for {name}")
        assets.append({"id": asset, "name": name, "crypto": crypto, **view})
    return {
        "as_of": _iso(max(series.index[-1] for series in prices.values())),
        "assets": assets,
        "correlation": [[round(float(value), 2) for value in row] for row in matrix.to_numpy()],
        "shocks": shock_table(prices, betas),
    }


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------


def compute_ahead(
    save: bool = False, fetcher: DataFetcher | None = None, now: pd.Timestamp | None = None
) -> dict:
    fetcher = fetcher or DataFetcher()
    clock = now if now is not None else pd.Timestamp.now(tz="America/New_York")
    today = pd.Timestamp(clock).tz_localize(None).normalize()
    plans = load_plans()

    def fetch(name, call):
        if fetcher.cache is not None:
            return fetcher.cache.document(name, call)[0]
        return call()

    def optional(name, build):
        try:
            return build()
        except Exception as exc:
            print(f"::warning::Looking ahead: {name} unavailable ({type(exc).__name__}: {exc})")
            return None

    prices = {
        asset: series[series.index < today]
        for asset, _, _ in ASSETS
        if (series := optional(asset, lambda asset=asset: _series(fetcher, asset))) is not None
    }
    meetings = optional("meeting dates", lambda: fetch("fomc_meetings", sources.fetch_meetings)) or []

    def rates():
        return price_the_fed(
            fetch(
                "fed_funds_futures",
                lambda: sources.fetch_fed_funds_futures(today.to_period("M")),
            ),
            meetings,
            float(_series(fetcher, "fed_funds_rate").iloc[-1]),
            _series(fetcher, "fed_rate_projection"),
            _series(fetcher, "core_cpi"),
            _series(fetcher, "unemployment_rate"),
            today,
        )

    def announced_plan():
        try:
            return fetch("treasury_cash_plan", sources.fetch_cash_plan)
        except LookupError:
            return None  # the usual case, since the Treasury announces a plan once a quarter

    def liquidity():
        schedule = fetch("purchase_schedule", fed_policy.fetch_purchase_schedule)
        current = [row for row in schedule if row["start"] <= _iso(today)]
        buying = current[-1]["reserve_management_bn"] if current else 0.0
        cash = pd.Series(
            fetch("treasury_cash", lambda: sources.fetch_treasury_cash("2022-04-01"))
        )
        cash.index = pd.to_datetime(cash.index)
        live = optional("new cash plan", announced_plan)
        debt = optional("debt limit", lambda: fetch("debt_limit", lambda: sources.fetch_debt_room(today)))
        return project_liquidity(
            balance_sheet(fetcher), cash.sort_index(), newest_plan(plans, live), buying, debt, today,
            float(_series(fetcher, "fed_reverse_repo").iloc[-1]),
        )

    priced = optional("rate expectations", rates)

    def calendar():
        filed = plans["releases"]
        listed = lambda name: [_iso(day) for day in filed[name]]  # noqa: E731
        dates = lambda name, number: fetch(  # noqa: E731
            f"release_dates_{name}", lambda: sources.fetch_release_dates(number)
        )
        kinds = {
            "fed": {"name": "Fed rate decision", "dates": meetings, "url": sources.FOMC_CALENDAR},
            "cpi": {
                "name": "Inflation report (CPI)",
                "dates": sorted({*dates("cpi", 10), *listed("cpi")}),
                "url": "https://www.bls.gov/schedule/news_release/cpi.htm",
            },
            "jobs": {
                "name": "Jobs report",
                "dates": sorted({*dates("jobs", 50), *listed("jobs")}),
                "url": "https://www.bls.gov/schedule/news_release/empsit.htm",
            },
            "pce": {
                "name": "The Fed's preferred inflation report (PCE)",
                "dates": sorted(
                    {*dates("pce", 54), *fetch("bea_dates", sources.fetch_inflation_report_dates)}
                ),
                "url": "https://www.bea.gov/news/schedule",
            },
        }
        for kind in kinds.values():
            kind["dates"] = [pd.Timestamp(day) for day in kind["dates"]]
        return build_calendar(
            kinds,
            plans["events"],
            {"sp500": prices["sp500_price"], "bitcoin": prices["bitcoin_price"]},
            today,
            priced["next"]["text"] if priced else None,
        )

    def crowding():
        rows = []
        for name, group, code, dataset, fields in MARKETS:
            values = optional(
                f"positions in {name}",
                lambda: fetch(f"positions_{code}", lambda: sources.fetch_positions(dataset, code, *fields)),
            )
            if values is None:
                continue
            series = pd.Series(values)
            series.index = pd.to_datetime(series.index)
            if today - series.index[-1] <= pd.Timedelta(days=28):
                rows.append(
                    {"name": name, "group": group, "holder": HOLDERS[fields], **rank_position(series)}
                )
        funding = []
        for coin, name in FUNDING_COINS:
            values = optional(
                f"funding for {name}",
                lambda: fetch(f"funding_{coin}", lambda: sources.fetch_funding(coin)),
            )
            if values is not None:
                series = pd.Series(values)
                series.index = pd.to_datetime(series.index)
                funding.append(funding_view(name, series[series.index < today]))
        return crowding_view(rows, funding)

    payload = {
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "rates": priced,
        "liquidity": optional("liquidity path", liquidity),
        "calendar": optional("calendar", calendar),
        "crowding": optional("positions", crowding),
        "stress": optional("stress test", lambda: stress_view(prices)),
    }
    if not any(payload[key] for key in ("rates", "liquidity", "calendar", "crowding", "stress")):
        raise RuntimeError("No forward-looking section could be built")
    if save:
        path = CURATED_DATA_PATH / "ahead" / "ahead.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, allow_nan=False))
    return payload
