"""What the Federal Reserve is doing and what it does to market liquidity.

Net liquidity is Fed assets minus the Treasury's cash account minus overnight
reverse repo. Because that is an identity, every weekly change splits exactly
into money the Fed created and cash that moved between accounts it already owed.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..config import CURATED_DATA_PATH
from ..data_sources import fed_policy
from ..etl.fetcher import DataFetcher
from .backtest import (
    HORIZONS,
    MULTIPLE_TESTING_ALPHA,
    RNG_SEED,
    _benjamini_yekutieli_qvalues,
    compute_forward_returns,
    regime_gap,
    rolling_zscore_regime,
)
from .printing import compute_printing
from .risk_metrics import ASSET_CONFIG


WINDOWS = (1, 4, 13, 52)
SIGNAL_WEEKS = 13
RECENT_CHANGE_DAYS = 120
FLAT_BN = 5.0

FLOW_LABELS = {
    "treasury_bills": "Fed holdings of Treasury bills",
    "treasury_notes": "Fed holdings of notes and bonds",
    "mortgage_securities": "Fed holdings of mortgage securities",
    "lending": "Fed repo, discount window and swap lending",
    "other_assets": "Other Fed assets",
    "treasury_account": "Treasury cash account",
    "reverse_repo": "Reverse repo balances",
}
FED_FLOWS = tuple(list(FLOW_LABELS)[:5])
SIGNAL_LABELS = {
    "net_liquidity": "Net liquidity, all causes",
    "fed_created": "Money the Fed added or withdrew",
    "cash_moved": "Cash moving out of the Treasury account and reverse repo",
}
SIGNAL_ASSETS = (
    "sp500_price",
    "nasdaq100",
    "gold_price",
    "bitcoin_price",
    "ethereum_price",
    "zcash_price",
)
NEWS_TOPICS = (
    "monetary", "balance sheet", "reserves", "liquidity", "outlook", "econom",
    "inflation", "money market", "repo", "treasury market", "interest rate",
)


def _series(fetcher: DataFetcher, series_id: str) -> pd.Series:
    frame = fetcher.fetch_series(series_id)
    dates = pd.to_datetime(frame["date"])
    if dates.dt.tz is not None:
        dates = dates.dt.tz_localize(None)
    dates = dates.dt.normalize()
    return (
        pd.Series(pd.to_numeric(frame["value"]).to_numpy(), index=dates)
        .dropna()
        .sort_index()
        .groupby(level=0)
        .last()
    )


def balance_sheet(fetcher: DataFetcher) -> pd.DataFrame:
    """Weekly balance sheet in billions, on the Fed's Wednesday dates."""
    columns = {
        "total_assets": "fed_total_assets",
        "treasuries": "fed_treasury_holdings",
        "bills": "fed_bill_holdings",
        "mortgage_securities": "fed_mbs_holdings",
        "repo": "fed_repo_lending",
        "loans": "fed_loans",
        "swaps": "fed_swap_lines",
        "treasury_account": "fed_treasury_general_account",
        "reserves": "fed_reserve_balances",
    }
    table = pd.DataFrame(
        {name: _series(fetcher, series_id) for name, series_id in columns.items()}
    )
    table[["repo", "loans", "swaps"]] = table[["repo", "loans", "swaps"]].fillna(0.0)
    table = table.dropna() / 1000
    reverse_repo = _series(fetcher, "fed_reverse_repo").reindex(
        table.index, method="ffill", tolerance=pd.Timedelta(days=7)
    )
    # The facility had no balance on days without a reported operation.
    table["reverse_repo"] = reverse_repo.fillna(0.0)
    table["net_liquidity"] = (
        table["total_assets"] - table["treasury_account"] - table["reverse_repo"]
    )
    return table


def liquidity_flows(table: pd.DataFrame) -> pd.DataFrame:
    """Levels whose changes add up exactly to the change in net liquidity."""
    lending = table["repo"] + table["loans"] + table["swaps"]
    return pd.DataFrame(
        {
            "treasury_bills": table["bills"],
            "treasury_notes": table["treasuries"] - table["bills"],
            "mortgage_securities": table["mortgage_securities"],
            "lending": lending,
            "other_assets": table["total_assets"]
            - table["treasuries"]
            - table["mortgage_securities"]
            - lending,
            "treasury_account": -table["treasury_account"],
            "reverse_repo": -table["reverse_repo"],
        }
    )


def summarize_flows(table: pd.DataFrame) -> dict:
    flows = liquidity_flows(table)
    windows = {}
    for weeks in WINDOWS:
        if len(table) <= weeks:
            continue
        moves = flows.iloc[-1] - flows.iloc[-1 - weeks]
        windows[str(weeks)] = {
            "from": table.index[-1 - weeks].strftime("%Y-%m-%d"),
            "net_liquidity_change": round(float(moves.sum()), 1),
            "fed_created": round(float(moves[list(FED_FLOWS)].sum()), 1),
            "cash_moved": round(
                float(moves[["treasury_account", "reverse_repo"]].sum()), 1
            ),
            "reserves_change": round(
                float(table["reserves"].iloc[-1] - table["reserves"].iloc[-1 - weeks]), 1
            ),
            "flows": [
                {"id": name, "label": FLOW_LABELS[name], "change": round(float(value), 1)}
                for name, value in moves.items()
            ],
        }
    return windows


def purchase_status(
    schedule: list[dict],
    purchases: list[dict],
    now: pd.Timestamp | None = None,
) -> dict:
    """Place today's bill buying against the New York Fed's published plan."""
    today = (now or pd.Timestamp.now()).strftime("%Y-%m-%d")
    started = [period for period in schedule if period["start"] <= today]
    if not started:
        return {"state": "unknown", "current": None, "schedule": schedule}
    current = dict(started[-1])
    planned = current["reinvestment_bn"] + current["reserve_management_bn"]
    bought = sum(
        item["accepted_bn"]
        for item in purchases
        if current["start"] <= item["date"] <= current["end"]
    )
    previous = started[-2]["reserve_management_bn"] if len(started) > 1 else None
    amount = current["reserve_management_bn"]
    if amount == 0:
        state = "paused"
    elif previous == 0:
        state = "restarted"
    elif previous is None or amount == previous:
        state = "steady"
    else:
        state = "increased" if amount > previous else "reduced"
    current.update(
        planned_bn=round(planned, 1),
        bought_bn=round(bought, 1),
        covers_today=today <= current["end"],
    )
    recent = [period for period in started if period["start"] >= "2025-12-01"]
    return {
        "state": state,
        "previous_bn": previous,
        "peak_bn": max(p["reserve_management_bn"] for p in recent or started),
        "total_since_restart_bn": round(
            sum(p["reserve_management_bn"] for p in recent), 1
        ),
        "current": current,
        "schedule": schedule,
    }


def policy_rate(upper: pd.Series, lower: pd.Series, now: pd.Timestamp | None = None) -> dict:
    moves = upper.diff()
    changes = moves[moves.abs() > 1e-9]
    today = (now or pd.Timestamp.now()).normalize()
    last = changes.index[-1]
    recent = (today - last).days <= RECENT_CHANGE_DAYS
    direction = "raising" if changes.iloc[-1] > 0 else "cutting"
    year = changes[changes.index > today - pd.Timedelta(days=365)]
    return {
        "lower": float(lower.iloc[-1]),
        "upper": float(upper.iloc[-1]),
        "stance": direction if recent else "holding",
        "last_change_date": last.strftime("%Y-%m-%d"),
        "last_change": float(changes.iloc[-1]),
        "change_12m": round(float(year.sum()), 2),
    }


def repo_pressure(spread: pd.Series) -> dict:
    latest = float(spread.iloc[-1])
    average = spread.rolling(20).mean().dropna()
    return {
        "date": spread.index[-1].strftime("%Y-%m-%d"),
        "spread_bp": round(latest * 100, 1),
        "average_4w_bp": round(float(average.iloc[-1]) * 100, 1),
        "average_percentile": round(float((average <= average.iloc[-1]).mean()) * 100),
        "since": spread.index[0].strftime("%Y-%m-%d"),
        "data": [
            {"date": date.strftime("%Y-%m-%d"), "value": round(float(value) * 100, 1)}
            for date, value in spread.iloc[-520:].items()
        ],
    }


def liquidity_signals(table: pd.DataFrame) -> dict[str, pd.Series]:
    """13-week flows as a share of net liquidity, dated the Friday after release."""
    flows = liquidity_flows(table)
    base = table["net_liquidity"].shift(SIGNAL_WEEKS)
    change = flows.diff(SIGNAL_WEEKS)
    signals = {
        "net_liquidity": change.sum(axis=1, min_count=1) / base,
        "fed_created": change[list(FED_FLOWS)].sum(axis=1, min_count=1) / base,
        "cash_moved": change[["treasury_account", "reverse_repo"]].sum(
            axis=1, min_count=1
        )
        / base,
    }
    # Wednesday balances are published on Thursday, so Friday can use them.
    return {
        name: values.dropna().resample("W-FRI").last().ffill(limit=1)
        for name, values in signals.items()
    }


def signal_tests(
    fetcher: DataFetcher,
    signals: dict[str, pd.Series],
    assets: dict[str, tuple[str, ...]],
) -> list[dict]:
    """Compare returns after unusually high and low readings of each signal.

    ``assets`` lists the assets tested against each signal. Every test in the
    returned list shares one correction for multiple testing.
    """
    rng = np.random.default_rng(RNG_SEED)
    regimes = {name: rolling_zscore_regime(signal)["regime"] for name, signal in signals.items()}
    rows = []
    for asset_id in dict.fromkeys(asset for names in assets.values() for asset in names):
        prices = _series(fetcher, asset_id).resample("W-FRI").last().ffill(limit=1)
        returns = compute_forward_returns(prices, HORIZONS)
        for name in signals:
            if asset_id not in assets[name]:
                continue
            for horizon in HORIZONS:
                result = regime_gap(
                    returns[f"fwd_{horizon}w"].to_numpy(),
                    regimes[name].reindex(returns.index).to_numpy(),
                    block_size=horizon,
                    rng=rng,
                    n_iter=2000,
                )
                rows.append(
                    {
                        "signal": name,
                        "asset_id": asset_id,
                        "asset": ASSET_CONFIG[asset_id]["name"],
                        "horizon": horizon,
                        **result,
                    }
                )
    tested = [row for row in rows if row["p_value"] is not None]
    for row, q_value in zip(
        tested, _benjamini_yekutieli_qvalues([row["p_value"] for row in tested])
    ):
        row["q_value"] = float(q_value)
        row["supported"] = bool(q_value <= MULTIPLE_TESTING_ALPHA)
    return rows


def describe_tests(
    signals: dict[str, pd.Series], labels: dict[str, str], rows: list[dict]
) -> dict:
    return {
        "labels": labels,
        "tests": sum(row["p_value"] is not None for row in rows),
        "alpha": MULTIPLE_TESTING_ALPHA,
        "history_start": min(s.index[0] for s in signals.values()).strftime("%Y-%m-%d"),
        "results": rows,
    }


def evaluate_signals(fetcher: DataFetcher, table: pd.DataFrame) -> dict:
    """Ask whether each kind of liquidity has come before different returns."""
    signals = liquidity_signals(table)
    rows = signal_tests(fetcher, signals, dict.fromkeys(signals, SIGNAL_ASSETS))
    return describe_tests(signals, SIGNAL_LABELS, rows)


def _money(value: float) -> str:
    value = abs(value)
    return f"${value / 1000:.2f} trillion" if value >= 1000 else f"${value:,.0f} billion"


def _day(value: str) -> str:
    date = pd.Timestamp(value)
    return f"{date:%B} {date.day}, {date.year}"


def purchase_news(status: dict) -> list[dict]:
    """Turn changes in the purchase plan into dated news items."""
    items = []
    schedule = status["schedule"]
    for before, after in zip(schedule, schedule[1:]):
        old, new = before["reserve_management_bn"], after["reserve_management_bn"]
        if after["start"] < "2025-12-01" or old == new:
            continue
        if old == 0:
            title = f"Reserve management purchases restart at ${new:g} billion a month"
        elif new == 0:
            title = "Reserve management purchases stop"
        else:
            verb = "rise" if new > old else "slow"
            title = f"Reserve management purchases {verb} to ${new:g} billion a month"
        items.append(
            {
                "kind": "operations",
                "title": title,
                "summary": (
                    f"Plan for {_day(after['start'])} to {_day(after['end'])}, on top of "
                    f"${after['reinvestment_bn']:g} billion that replaces maturing securities."
                ),
                "url": fed_policy.SCHEDULE_URL,
                "date": after["start"],
            }
        )
    return items


def select_news(items: list[dict], limit: int = 14) -> list[dict]:
    """Keep policy releases, operations, and speeches about policy or markets."""
    kept = [
        item
        for item in items
        if item["kind"] != "speech"
        or any(topic in f"{item['title']}".lower() for topic in NEWS_TOPICS)
    ]
    return sorted(kept, key=lambda item: item["date"], reverse=True)[:limit]


def write_brief(policy: dict, status: dict, windows: dict, repo: dict) -> dict:
    """State what the Fed is doing in plain sentences built from the data."""
    current = status.get("current") or {}
    amount = current.get("reserve_management_bn")
    month = windows["4"]
    adding = bool(amount)
    rate = {
        "raising": "raising rates",
        "cutting": "cutting rates",
        "holding": "holding rates steady",
    }[policy["stance"]]
    if amount is None:
        headline = f"The Fed is {rate}."
    elif adding:
        joiner = "while" if policy["stance"] == "raising" else "and"
        headline = f"The Fed is {rate} {joiner} adding ${amount:g} billion a month in new money."
    else:
        headline = f"The Fed is {rate} and is not adding new money."

    sentences = [
        f"The target range is {policy['lower']:.2f}% to {policy['upper']:.2f}% after a "
        f"{abs(policy['last_change']):.2f} point {'increase' if policy['last_change'] > 0 else 'cut'} "
        f"effective {_day(policy['last_change_date'])}."
    ]
    if amount is not None:
        reinvested = current["reinvestment_bn"]
        lead = {
            "restarted": f"Reserve management purchases have restarted at ${amount:g} billion for this period",
            "paused": "Reserve management purchases are paused",
            "steady": f"Reserve management purchases are steady at ${amount:g} billion for this period",
            "increased": f"Reserve management purchases rose to ${amount:g} billion for this period",
            "reduced": f"Reserve management purchases slowed to ${amount:g} billion for this period",
        }[status["state"]]
        if adding and status["peak_bn"] > amount:
            lead += f", against a peak of ${status['peak_bn']:g} billion"
        sentences.append(
            f"{lead}. Another ${reinvested:g} billion of bill buying replaces maturing "
            "securities and adds nothing."
        )

    total = month["net_liquidity_change"]
    created, moved = month["fed_created"], month["cash_moved"]
    if abs(total) < FLAT_BN:
        sentences.append("Net liquidity is little changed over four weeks.")
    else:
        verb = "rose" if total > 0 else "fell"
        parts = []
        for value, up, down in (
            (created, "the Fed's own balance sheet added", "the Fed's own balance sheet withdrew"),
            (
                moved,
                "the Treasury account and reverse repo released",
                "the Treasury account and reverse repo absorbed",
            ),
        ):
            if abs(value) >= FLAT_BN:
                parts.append((abs(value), f"{up if value > 0 else down} {_money(value)}"))
        parts.sort(reverse=True)
        cause = " and ".join(text for _, text in parts)
        sentences.append(
            f"Net liquidity {verb} {_money(total)} over four weeks."
            + (f" {cause[0].upper()}{cause[1:]}." if cause else "")
        )
    pressure = repo["average_4w_bp"]
    side = "above" if pressure >= 0 else "below"
    sentences.append(
        f"Overnight repo has averaged {abs(pressure):.0f} basis points {side} what the Fed "
        "pays on reserves"
        + (
            ", a level that points to scarce cash."
            if pressure >= 10
            else f", higher than {repo['average_percentile']}% of readings since "
            f"{repo['since'][:4]}. Cash is tighter than usual."
            if repo["average_percentile"] >= 80
            else ", within its normal range."
        )
    )
    return {"headline": headline, "sentences": sentences}


def compute_fed_watch(
    save: bool = False,
    fetcher: DataFetcher | None = None,
    now: pd.Timestamp | None = None,
) -> dict:
    fetcher = fetcher or DataFetcher()
    table = balance_sheet(fetcher)
    windows = summarize_flows(table)
    policy = policy_rate(
        _series(fetcher, "fed_target_upper"), _series(fetcher, "fed_target_lower"), now
    )
    repo = repo_pressure(_series(fetcher, "sofr_iorb_spread"))

    def official(name, fetch, fallback):
        """Official pages can fail without stopping the numbers from publishing."""
        try:
            if fetcher.cache is not None:
                return fetcher.cache.document(name, fetch)
            return fetch(), "live"
        except Exception as exc:
            print(f"Warning: Fed {name} unavailable ({type(exc).__name__})")
            return fallback, "unavailable"

    schedule, schedule_route = official("purchase_schedule", fed_policy.fetch_purchase_schedule, [])
    purchases, purchases_route = official("bill_purchases", fed_policy.fetch_bill_purchases, [])
    news, news_route = official("news", fed_policy.fetch_news, [])
    statement, statement_route = official(
        "statement", lambda: fed_policy.fetch_statement_change(news), None
    )
    status = purchase_status(schedule, purchases, now)

    latest = table.iloc[-1]
    history = table.loc[table.index >= table.index[-1] - pd.Timedelta(weeks=260)]
    payload = {
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "as_of": table.index[-1].strftime("%Y-%m-%d"),
        "brief": write_brief(policy, status, windows, repo),
        "policy": policy,
        "purchases": {**status, "recent": purchases[-12:]},
        "balance_sheet": {
            "levels": {name: round(float(value), 1) for name, value in latest.items()},
            "windows": windows,
            "history": [
                {
                    "date": date.strftime("%Y-%m-%d"),
                    "total_assets": round(float(row.total_assets), 1),
                    "reserves": round(float(row.reserves), 1),
                    "treasury_account": round(float(row.treasury_account), 1),
                    "reverse_repo": round(float(row.reverse_repo), 1),
                    "net_liquidity": round(float(row.net_liquidity), 1),
                }
                for date, row in history.iterrows()
            ],
        },
        "repo": repo,
        "news": select_news([*news, *purchase_news(status)]),
        "statement": statement,
        "signals": evaluate_signals(fetcher, table),
        "printing": compute_printing(
            table,
            policy,
            *(
                _series(fetcher, series_id)
                for series_id in ("us_gdp", "treasury_10y", "sp500_price", "bitcoin_price")
            ),
        ),
        "routes": {
            "purchase_schedule": schedule_route,
            "bill_purchases": purchases_route,
            "news": news_route,
            "statement": statement_route,
        },
    }
    if save:
        path = CURATED_DATA_PATH / "fed" / "fed_watch.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, allow_nan=False))
    return payload
