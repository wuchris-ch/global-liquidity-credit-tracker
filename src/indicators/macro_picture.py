"""The full macro picture: world money, the Fed, the Treasury, rates, stress and crypto.

Every factor is measured as a 13-week change on a weekly grid and compared with
the 13-week moves of coins, stocks and gold. A link only counts when it has
kept its direction through most two-year stretches since 2015.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..config import CURATED_DATA_PATH, get_series_config
from ..etl.fetcher import DataFetcher
from ..release_calendar import period_ends
from .fed_watch import _series


WINDOW = 13
YEAR = 52
RECENT_WEEKS = 104
START = "2015-01-01"
BLOCK_YEARS = 2
MIN_BLOCK_WEEKS = 26
SAME_SIGN_SHARE = 0.75
LINK_T = 2.0
FLAT_SHARE = 0.25  # of a normal 13-week move
MAX_AGE_DAYS = {"daily": 21, "weekly": 28, "monthly": 130}
TRADE_COST = 0.0013
BIG_FALL = -0.2
HELPED = 0.1

ASSETS = {
    "bitcoin": ("Bitcoin", "bitcoin_price"),
    "ether": ("Ether", "ethereum_price"),
    "zcash": ("Zcash", "zcash_price"),
    "ethena": ("Ethena", "ena_price"),
    "sp500": ("S&P 500", "sp500_price"),
    "nasdaq": ("Nasdaq 100", "nasdaq100"),
    "chips": ("Chip stocks", "semis_price"),
    "gold": ("Gold", "gold_price"),
}
SIGNAL_ASSETS = ("bitcoin", "ether", "zcash", "sp500")
GROUPS = {
    "world": "World money",
    "fed": "Dollar plumbing",
    "treasury": "US Treasury",
    "rates": "The dollar, the yen and rates",
    "stress": "Market stress",
    "economy": "Economy",
    "crypto": "Crypto",
}
AREAS = {
    "us": ("United States", "us_m2", "fed_total_assets"),
    "china": ("China", "china_m2", "pboc_total_assets"),
    "euro": ("Euro area", "eu_m3", "ecb_total_assets"),
    "japan": ("Japan", "japan_m2", "boj_total_assets"),
}
# Multiply by these to reach trillions of local currency.
TRILLIONS = {
    "us_m2": 1e-3, "fed_total_assets": 1e-6, "china_m2": 1e-4, "pboc_total_assets": 1e-3,
    "eu_m3": 1e-6, "ecb_total_assets": 1e-6, "japan_m2": 1e-4, "boj_total_assets": 1e-4,
}


@dataclass(frozen=True)
class Factor:
    """One row of the picture. "Relative" factors change in percent, the rest in their own units."""

    id: str
    group: str
    label: str
    now: Callable[[float], str]
    relative: bool = True
    change: Callable[[float], str] | None = None


def _signed(value: float, text: str) -> str:
    return f"{'−' if value < 0 else '+'}{text}"


def _dollars(trillions: float) -> str:
    size = abs(trillions)
    if size >= 1:
        return f"${size:.1f}T" if size >= 10 else f"${size:.2f}T"
    return f"${size * 1000:.0f}B"


def _dollar_change(trillions: float) -> str:
    return "$0B" if abs(trillions) < 0.0005 else _signed(trillions, _dollars(trillions))


def _points(value: float) -> str:
    return _signed(value, f"{abs(value):.2f} pts")


def _percent(value: float) -> str:
    return f"{value:.2f}%"


def _index(value: float) -> str:
    return f"{value:.1f}"


def _trillions(symbol: str) -> Callable[[float], str]:
    return lambda value: f"{symbol}{value:,.0f}T" if value >= 10 else f"{symbol}{value:.1f}T"


FACTORS = (
    Factor("world_money", "world", "World money supply, in dollars", _dollars),
    Factor("world_money_fixed", "world", "World money supply, currencies held fixed", _dollars),
    Factor("china_money", "world", "China's money supply", _trillions("¥")),
    Factor("central_banks", "world", "Big four central banks, in dollars", _dollars),
    Factor("fed", "world", "Federal Reserve assets", _dollars),
    Factor("pboc", "world", "People's Bank of China assets", _trillions("¥")),
    Factor("ecb", "world", "European Central Bank assets", _trillions("€")),
    Factor("boj", "world", "Bank of Japan assets", _trillions("¥")),
    Factor("net_liquidity", "fed", "Fed net liquidity", _dollars, False, _dollar_change),
    Factor("reserves", "fed", "Bank reserves", _dollars, False, _dollar_change),
    Factor("reverse_repo", "fed", "Reverse repo", _dollars, False, _dollar_change),
    Factor("treasury_account", "fed", "Treasury cash account", _dollars, False, _dollar_change),
    Factor("bill_share", "treasury", "Short-term bills, share of debt", lambda v: f"{v:.1f}%", False, _points),
    Factor("buybacks", "treasury", "Treasury buybacks, past year", _dollars, False, lambda v: f"{_dollars(v)} bought"),
    Factor("dollar", "rates", "The dollar against other currencies", _index),
    Factor("yen", "rates", "Yen per dollar", _index),
    Factor("two_year", "rates", "US 2-year yield", _percent, False, _points),
    Factor("real_yield", "rates", "US 10-year yield after inflation", _percent, False, _points),
    Factor("term_premium", "rates", "Extra yield for holding long bonds", _percent, False, _points),
    Factor("japan_10y", "rates", "Japan 10-year yield", _percent, False, _points),
    Factor("vix", "stress", "Stock volatility (VIX)", _index),
    Factor("move", "stress", "Bond volatility (MOVE)", _index),
    Factor("corporate_spread", "stress", "Corporate bond spread", _percent, False, _points),
    Factor("conditions", "stress", "Chicago Fed conditions index", lambda v: f"{v:.2f}".replace("-", "−"), False,
           lambda v: _signed(v, f"{abs(v):.2f}")),
    Factor("oil", "economy", "Oil", lambda v: f"${v:.0f}"),
    Factor("copper_gold", "economy", "Copper against gold", lambda v: f"{v * 1000:.2f}"),
    Factor("expected_inflation", "economy", "Expected inflation, 10 years", _percent, False, _points),
    Factor("stablecoins", "crypto", "Dollar stablecoins", _dollars),
)


def on_grid(series: pd.Series, grid: pd.DatetimeIndex, max_age_days: int) -> pd.Series:
    """The latest value at each date, blank once it is too old to stand in for today."""
    series = series.dropna()
    known = series.index.searchsorted(grid, side="right") - 1
    found = known >= 0
    values = np.full(len(grid), np.nan)
    values[found] = series.to_numpy()[known[found]]
    age = np.full(len(grid), np.inf)
    age[found] = (grid[found] - series.index[known[found]]).days
    return pd.Series(np.where(age <= max_age_days, values, np.nan), index=grid)


class Panel:
    """Weekly inputs, either by the date they describe or by the date they were published."""

    def __init__(self, fetcher: DataFetcher, grid: pd.DatetimeIndex, published: bool) -> None:
        self.fetcher, self.grid, self.published = fetcher, grid, published

    def read(self, series_id: str) -> pd.Series:
        config = get_series_config(series_id)
        frequency = config["frequency"]
        series = _series(self.fetcher, series_id)
        series.index = period_ends(series.index, frequency)
        lag = int(config.get("availability_lag_days") or 0) if self.published else 0
        series.index = series.index + pd.Timedelta(days=lag)
        return on_grid(series, self.grid, MAX_AGE_DAYS[frequency] + lag)

    def trillions(self, series_id: str) -> pd.Series:
        return self.read(series_id) * TRILLIONS[series_id]

    def rates(self) -> dict[str, pd.Series]:
        """Dollars per unit of each currency."""
        return {
            "us": pd.Series(1.0, index=self.grid),
            "china": 1 / self.read("fx_usdcny"),
            "euro": self.read("fx_eurusd"),
            "japan": 1 / self.read("fx_usdjpy"),
        }

    def total(self, column: int, fixed: bool = False) -> pd.Series:
        """Add the four areas in dollars, at each week's exchange rates or at today's."""
        rates = self.rates()
        parts = [
            self.trillions(area[column]) * (rates[key].dropna().iloc[-1] if fixed else rates[key])
            for key, area in AREAS.items()
        ]
        return pd.concat(parts, axis=1).sum(axis=1, min_count=len(parts))


def build_factors(panel: Panel) -> dict[str, pd.Series]:
    """Weekly levels for every factor. One failed source drops only the rows that need it."""
    read, trillions = panel.read, panel.trillions
    build = {
        "world_money": lambda: panel.total(1),
        "world_money_fixed": lambda: panel.total(1, fixed=True),
        "china_money": lambda: trillions("china_m2"),
        "central_banks": lambda: panel.total(2),
        "fed": lambda: trillions("fed_total_assets"),
        "pboc": lambda: trillions("pboc_total_assets"),
        "ecb": lambda: trillions("ecb_total_assets"),
        "boj": lambda: trillions("boj_total_assets"),
        "net_liquidity": lambda: read("fed_net_liquidity_level") * 1e-6,
        "reserves": lambda: read("fed_reserve_balances") * 1e-6,
        "reverse_repo": lambda: read("fed_reverse_repo") * 1e-3,
        "treasury_account": lambda: read("fed_treasury_general_account") * 1e-6,
        "bill_share": lambda: read("treasury_bill_share"),
        "buybacks": lambda: read("treasury_buybacks") * 1e-6,
        "dollar": lambda: read("dollar_index"),
        "yen": lambda: read("fx_usdjpy"),
        "two_year": lambda: read("treasury_2y"),
        "real_yield": lambda: read("real_yield_10y"),
        "term_premium": lambda: read("term_premium_10y"),
        "japan_10y": lambda: read("japan_10y"),
        "vix": lambda: read("vix"),
        "move": lambda: read("bond_volatility"),
        "corporate_spread": lambda: read("corporate_baa_spread"),
        "conditions": lambda: read("nfci"),
        "oil": lambda: read("oil_price"),
        "copper_gold": lambda: read("copper_price") / read("gold_futures"),
        "expected_inflation": lambda: read("breakeven_10y"),
        "stablecoins": lambda: read("stablecoin_supply") * 1e-12,
    }
    levels = {}
    for factor in FACTORS:
        try:
            series = build[factor.id]()
            if series.notna().sum() < YEAR or pd.isna(series.iloc[-1]):
                raise ValueError("no current reading")
            levels[factor.id] = series
        except Exception as exc:
            print(f"Warning: macro factor {factor.id} unavailable ({type(exc).__name__}: {exc})")
    return levels


def change(series: pd.Series, relative: bool, weeks: int = WINDOW) -> pd.Series:
    if relative:
        return np.log(series.where(series > 0)).diff(weeks)
    return series.diff(weeks)


def overlap_t(x: np.ndarray, y: np.ndarray, lags: int = 2 * WINDOW) -> float:
    """t statistic of a slope whose errors stay correlated for up to `lags` weeks."""
    x, y = x - x.mean(), y - y.mean()
    spread = x @ x
    if spread == 0:
        return 0.0
    slope = x @ y / spread
    score = x * (y - slope * x)
    variance = score @ score
    for lag in range(1, min(lags, len(x) - 1) + 1):
        variance += 2 * (1 - lag / (lags + 1)) * (score[lag:] @ score[:-lag])
    return float(slope * spread / np.sqrt(variance)) if variance > 0 else 0.0


def measure_link(factor: pd.Series, asset: pd.Series) -> dict | None:
    """Correlation of overlapping 13-week changes, and whether it has kept its direction."""
    pair = pd.concat([factor, asset], axis=1, keys=["x", "y"]).loc[START:].dropna()
    if len(pair) < YEAR or pair["x"].std() == 0:
        return None
    whole = float(pair["x"].corr(pair["y"]))
    blocks = [
        block["x"].corr(block["y"])
        for _, block in pair.groupby((pair.index.year - int(START[:4])) // BLOCK_YEARS)
        if len(block) >= MIN_BLOCK_WEEKS and block["x"].std() > 0
    ]
    same = sum(np.sign(value) == np.sign(whole) for value in blocks)
    t = overlap_t(pair["x"].to_numpy(), pair["y"].to_numpy())
    recent = pair.iloc[-RECENT_WEEKS:]
    current = float(recent["x"].corr(recent["y"])) if recent["x"].std() > 0 else None
    return {
        "since": round(whole, 2),
        "t": round(t, 1),
        "same": int(same),
        "blocks": len(blocks),
        "lasting": bool(len(blocks) >= 3 and same >= SAME_SIGN_SHARE * len(blocks) and abs(t) > LINK_T),
        "recent": None if current is None else round(current, 2),
        # About eight separate quarters fit in two years, so only strong readings stand out.
        "recent_clear": bool(current is not None and abs(current) >= 2 / np.sqrt(len(recent) / WINDOW)),
    }


def push(link: dict | None, move: float, normal: float) -> str | None:
    """What this factor's latest change has meant for the asset, if the link has lasted."""
    if link is None or not link["lasting"] or pd.isna(move):
        return None
    if abs(move) < FLAT_SHARE * normal:
        return "flat"
    return "helps" if np.sign(move) == np.sign(link["since"]) else "hurts"


def explained_share(factors: dict[str, pd.Series], price: pd.Series, relative: dict[str, bool]) -> float | None:
    """Share of an asset's weekly moves that the daily-priced macro factors account for."""
    names = [name for name in ("dollar", "real_yield", "expected_inflation", "corporate_spread", "oil") if name in factors]
    if len(names) < 4:
        return None
    moves = pd.concat([change(factors[name], relative[name], 1) for name in names], axis=1, keys=names)
    frame = moves.assign(y=np.log(price).diff())[START:].dropna()
    if len(frame) < RECENT_WEEKS:
        return None
    x = np.column_stack([np.ones(len(frame)), frame[names]])
    y = frame["y"].to_numpy()
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    left, count = y - x @ beta, len(y)
    share = 1 - (left @ left / (count - x.shape[1])) / (y.var(ddof=1))
    return round(max(float(share), 0.0), 3)


def _growth(series: pd.Series, weeks: int) -> float | None:
    move = series.iloc[-1] / series.iloc[-1 - weeks] - 1
    return None if pd.isna(move) else round(float(move), 4)


def world_table(panel: Panel) -> dict:
    """Money and central bank assets by area, and the totals in dollars."""
    rates = panel.rates()
    areas = []
    for key, (name, money_id, bank_id) in AREAS.items():
        row = {"id": key, "name": name}
        for field, series_id in (("money", money_id), ("bank", bank_id)):
            local = panel.trillions(series_id)
            latest = _series(panel.fetcher, series_id).index[-1]
            row[field] = {
                "usd_tn": round(float(local.iloc[-1] * rates[key].dropna().iloc[-1]), 2),
                "year": _growth(local, YEAR),
                "as_of": latest.strftime("%Y-%m-%d"),
            }
        areas.append(row)
    totals = {}
    for field, column in (("money", 1), ("bank", 2)):
        actual, fixed = panel.total(column), panel.total(column, fixed=True)
        totals[field] = {
            "usd_tn": round(float(actual.iloc[-1]), 1),
            "quarter": _growth(actual, WINDOW),
            "year": _growth(actual, YEAR),
            "quarter_fixed": _growth(fixed, WINDOW),
            "year_fixed": _growth(fixed, YEAR),
        }
    actual, fixed = (np.log(panel.total(1, fixed=flag)).diff(YEAR)[START:] for flag in (False, True))
    history = pd.DataFrame({"actual": np.expm1(actual) * 100, "fixed": np.expm1(fixed) * 100}).dropna()
    swings = [np.log(panel.total(1, fixed=flag)).diff(WINDOW)[START:].var() for flag in (False, True)]
    return {
        "areas": areas,
        "totals": totals,
        "currency_share": round(float(1 - swings[1] / swings[0]), 2),
        "history": [
            {"date": date.strftime("%Y-%m-%d"), "actual": round(row.actual, 2), "fixed": round(row.fixed, 2)}
            for date, row in history.iterrows()
        ],
    }


def yearly_record(growing: pd.Series, price: pd.Series) -> list[dict]:
    """Bitcoin by year, held all the time and only while the signal is on, traded a week late."""
    returns = price.pct_change().reindex(growing.index).fillna(0.0)
    held = growing.astype(float).shift(2).fillna(0.0)
    rule = held * returns - held.diff().abs().fillna(0.0) * TRADE_COST
    total = lambda values: round(float((1 + values).prod() - 1), 3)  # noqa: E731
    years = growing.index.year
    return [
        {"year": int(year), "rule": total(rule[years == year]), "hold": total(returns[years == year])}
        for year in years.unique()
    ]


def record_sentence(years: list[dict]) -> str:
    """Name the big falls the signal avoided and the ones it sat through."""
    falls = [row for row in years if row["hold"] <= BIG_FALL]
    avoided = [str(row["year"]) for row in falls if row["rule"] - row["hold"] >= HELPED]
    missed = [row for row in falls if row["rule"] - row["hold"] < HELPED]
    parts = []
    if avoided:
        parts.append(f"Selling when world money shrank avoided much of the fall in {_list(avoided)}.")
    for row in missed:
        parts.append(f"It did not help in {row['year']}, when Bitcoin fell {_move(row['hold'], 0)}.")
    costly = [str(row["year"]) for row in years if row["rule"] - row["hold"] <= -2 * HELPED]
    if costly:
        parts.append(f"It gave up gains in {_list(costly)}.")
    return " ".join(parts)


def money_signal(world_money: pd.Series, prices: pd.DataFrame) -> dict | None:
    """What followed when published world money, in dollars, was above or below 13 weeks earlier."""
    move = np.log(world_money).diff(WINDOW)[START:].dropna()
    growing = move > 0
    if len(move) < 5 * YEAR:
        return None
    after = []
    for asset in SIGNAL_ASSETS:
        if asset not in prices:
            continue
        ahead = (prices[asset].shift(-WINDOW) / prices[asset] - 1).reindex(move.index).dropna()
        state = growing.reindex(ahead.index)
        row = {"id": asset, "name": ASSETS[asset][0]}
        for name, chosen in (("growing", ahead[state]), ("shrinking", ahead[~state])):
            row[name] = {"median": round(float(chosen.median()), 3), "up": round(float((chosen > 0).mean()), 2)}
        after.append(row)

    runs = (growing != growing.shift()).cumsum()
    shrinking = [
        {"start": run.index[0].strftime("%Y-%m-%d"), "end": run.index[-1].strftime("%Y-%m-%d")}
        for _, run in growing.groupby(runs)
        if not run.iloc[0]
    ]
    since = growing.groupby(runs).get_group(runs.iloc[-1]).index[0]
    path = prices["bitcoin"].reindex(move.index).dropna()
    years = yearly_record(growing, prices["bitcoin"])
    return {
        "growing": bool(growing.iloc[-1]),
        "change_13w": round(float(np.expm1(move.iloc[-1])), 4),
        "since": since.strftime("%Y-%m-%d"),
        "as_of": move.index[-1].strftime("%Y-%m-%d"),
        "after": after,
        "years": years,
        "reading": record_sentence(years),
        "shrinking": shrinking,
        "history": [{"date": d.strftime("%Y-%m-%d"), "bitcoin": round(float(v), 0)} for d, v in path.items()],
    }


def _move(value: float, decimals: int = 1) -> str:
    return f"{abs(value) * 100:.{decimals}f}%"


def _list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _area(name: str) -> str:
    return name if name in ("China", "Japan") else f"the {name[0].lower() + name[1:] if name == 'Euro area' else name}"


def _direction(value: float, flat: float = 0.005) -> str:
    return "little changed" if abs(value) < flat else f"{'up' if value > 0 else 'down'} {_move(value)}"


def write_brief(world: dict, assets: list[dict]) -> dict:
    money, bank = world["totals"]["money"], world["totals"]["bank"]
    quarter = money["quarter"]
    by_id = {asset["id"]: asset for asset in assets}
    bitcoin, stocks = by_id.get("bitcoin"), by_id.get("sp500")
    headline = f"Over 13 weeks, world money {'grew' if quarter > 0 else 'shrank'} in dollar terms"
    if bitcoin and bitcoin["lasting"] >= 3:
        lasting, helps, hurts = (bitcoin[key] for key in ("lasting", "helps", "hurts"))
        many = "every" if lasting in (helps, hurts) else "most"
        links = "lasting macro link" if many == "every" else "lasting macro links"
        if 2 * hurts > lasting:
            headline += f" and {many} {links} turned against Bitcoin"
        elif 2 * helps > lasting:
            headline += f" and {many} {links} moved in Bitcoin's favor"
        else:
            headline += " and the lasting macro links gave Bitcoin no clear direction"
    sentences = [
        f"The US, China, the euro area and Japan hold {_dollars(money['usd_tn'])} of cash and deposits. "
        f"With currencies held fixed that is {_direction(money['quarter_fixed'], 0.0005)} in 13 weeks."
        + (
            f" Counted in dollars it is {_direction(quarter, 0.0005)}, because the dollar "
            f"{'fell' if quarter > money['quarter_fixed'] else 'rose'}."
            if abs(quarter - money["quarter_fixed"]) > 0.003
            else ""
        )
    ]
    moves = {
        name: [_area(area["name"]) for area in world["areas"] if test(area["bank"]["year"] or 0)]
        for name, test in (("rose", lambda v: v > 0.005), ("fell", lambda v: v < -0.005))
    }
    parts = [f"{'rose' if name == 'rose' else 'fell'} in {_list(names)}" for name, names in moves.items() if names]
    sentences.append(
        f"The four central banks hold {_dollars(bank['usd_tn'])}, {_direction(bank['year_fixed'])} in a year "
        "with currencies held fixed." + (f" Assets {' and '.join(parts)}." if parts else "")
    )
    if bitcoin and stocks and bitcoin["explained"] is not None and stocks["explained"] is not None:
        sentences.append(
            f"Rates, the dollar, credit and oil together explain about {bitcoin['explained'] * 100:.0f}% of "
            f"Bitcoin's weekly moves and {stocks['explained'] * 100:.0f}% of the S&P 500's."
        )
    return {"headline": f"{headline}.", "sentences": sentences}


def compute_macro_picture(
    save: bool = False,
    fetcher: DataFetcher | None = None,
    now: pd.Timestamp | None = None,
) -> dict:
    fetcher = fetcher or DataFetcher()
    today = (now or pd.Timestamp.now()).normalize()
    grid = pd.date_range("2013-01-04", today, freq="W-FRI")
    panel, published = (Panel(fetcher, grid, flag) for flag in (False, True))
    levels = build_factors(panel)
    if len(levels) < 15:
        raise ValueError(f"Only {len(levels)} macro factors loaded")

    prices = {}
    for asset, (name, series_id) in ASSETS.items():
        try:
            prices[asset] = panel.read(series_id)
        except Exception as exc:
            print(f"Warning: {name} prices unavailable ({type(exc).__name__}: {exc})")
    prices = pd.DataFrame(prices)
    moves = np.log(prices).diff(WINDOW)

    rows: dict[str, dict] = {}
    for factor in FACTORS:
        if factor.id not in levels:
            continue
        level = levels[factor.id]
        history = change(level, factor.relative)
        latest, normal = float(history.iloc[-1]), float(history[START:].std())
        links = {asset: measure_link(history, moves[asset]) for asset in moves}
        shown = level.iloc[-1] - level.iloc[-1 - YEAR] if factor.id == "buybacks" else level.iloc[-1]
        text = factor.change(latest) if factor.change else _signed(latest, _move(np.expm1(latest)))
        rows[factor.id] = {
            "id": factor.id,
            "group": factor.group,
            "label": factor.label,
            "now": factor.now(float(shown)),
            "change": text,
            "unusual": bool(abs(latest) >= 1.5 * normal),
            "links": links,
            "push": {asset: push(link, latest, normal) for asset, link in links.items()},
        }

    relative = {factor.id: factor.relative for factor in FACTORS}
    assets = []
    for asset in prices:
        pushes = [row["push"][asset] for row in rows.values()]
        assets.append({
            "id": asset,
            "name": ASSETS[asset][0],
            "since": max(prices[asset].first_valid_index(), pd.Timestamp(START)).strftime("%Y-%m-%d"),
            "explained": explained_share(levels, prices[asset], relative),
            "lasting": sum(value is not None for value in pushes),
            **{name: pushes.count(name) for name in ("helps", "hurts", "flat")},
        })

    world = world_table(panel)
    signal = money_signal(published.total(1), prices)
    payload = {
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "as_of": grid[-1].strftime("%Y-%m-%d"),
        "brief": write_brief(world, assets),
        "world": world,
        "signal": signal,
        "groups": [{"id": key, "label": label} for key, label in GROUPS.items()],
        "assets": assets,
        "factors": list(rows.values()),
    }
    if save:
        path = CURATED_DATA_PATH / "macro" / "macro.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, allow_nan=False))
    return payload
