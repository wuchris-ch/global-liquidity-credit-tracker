"""The macro picture must line up dates, count only lasting links and report its misses."""

import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from src.data_sources import world_money
from src.indicators import macro_picture as macro


WEEKS = pd.date_range("2015-01-02", periods=600, freq="W-FRI")


def _walk(seed, scale=0.02):
    return pd.Series(np.random.default_rng(seed).normal(0, scale, len(WEEKS)).cumsum(), index=WEEKS)


def test_grid_uses_the_latest_known_value_and_drops_old_ones():
    series = pd.Series([1.0, 2.0], index=pd.to_datetime(["2026-01-01", "2026-01-20"]))
    grid = pd.to_datetime(["2025-12-26", "2026-01-02", "2026-01-23", "2026-03-06"])
    values = macro.on_grid(series, pd.DatetimeIndex(grid), max_age_days=28)
    assert values.isna().tolist() == [True, False, False, True]
    assert values.dropna().tolist() == [1.0, 2.0]


def test_published_panel_waits_for_the_release(monkeypatch):
    config = {"frequency": "monthly", "availability_lag_days": 15}
    monkeypatch.setattr(macro, "get_series_config", lambda _: config)
    months = pd.date_range("2025-10-01", periods=3, freq="MS")
    monkeypatch.setattr(macro, "_series", lambda *_: pd.Series([1.0, 2.0, 3.0], index=months))
    grid = pd.DatetimeIndex(["2025-12-05", "2025-12-19", "2026-01-09", "2026-01-16"])
    assert macro.Panel(None, grid, True).read("x").tolist() == [1.0, 2.0, 2.0, 3.0]
    assert macro.Panel(None, grid, False).read("x").tolist() == [2.0, 2.0, 3.0, 3.0]


def test_total_can_hold_exchange_rates_fixed(monkeypatch):
    panel = macro.Panel(None, WEEKS[:3], False)
    monkeypatch.setattr(panel, "trillions", lambda _: pd.Series(1.0, index=WEEKS[:3]))
    euro = pd.Series([2.0, 1.0, 0.5], index=WEEKS[:3])
    one = pd.Series(1.0, index=WEEKS[:3])
    monkeypatch.setattr(panel, "rates", lambda: {"us": one, "china": one, "euro": euro, "japan": one})
    assert panel.total(1).tolist() == [5.0, 4.0, 3.5]
    assert panel.total(1, fixed=True).tolist() == [3.5, 3.5, 3.5]


def test_link_lasts_only_when_it_keeps_its_direction():
    factor, noise = _walk(1), _walk(2, 0.005)
    steady = macro.measure_link(factor.diff(13), (factor + noise).diff(13))
    assert steady["lasting"] and steady["recent_clear"] and steady["since"] > 0.8
    turn = factor.diff().where(factor.index < WEEKS[300], -factor.diff()).cumsum()
    assert not macro.measure_link(factor.diff(13), (turn + noise).diff(13))["lasting"]


def test_young_assets_never_have_a_lasting_link():
    factor = _walk(3)
    assert not macro.measure_link(factor.diff(13), factor.diff(13).iloc[-120:])["lasting"]


def test_overlap_t_is_smaller_than_the_naive_one():
    x, y = _walk(4).diff(13).dropna().to_numpy(), _walk(5).diff(13).dropna().to_numpy()
    r = np.corrcoef(x, y)[0, 1]
    naive = r * np.sqrt((len(x) - 2) / (1 - r * r))
    assert abs(macro.overlap_t(x, y)) < abs(naive)


@pytest.mark.parametrize(
    ("since", "move", "expected"),
    [(0.5, 1.0, "helps"), (0.5, -1.0, "hurts"), (-0.5, 1.0, "hurts"), (-0.5, 0.1, "flat")],
)
def test_push_follows_the_link(since, move, expected):
    assert macro.push({"since": since, "lasting": True}, move, normal=1.0) == expected
    assert macro.push({"since": since, "lasting": False}, move, normal=1.0) is None


def test_yearly_record_trades_a_week_late_and_pays_costs():
    price = pd.Series([100.0, 100, 100, 110, 121], index=pd.date_range("2025-01-03", periods=5, freq="W-FRI"))
    growing = pd.Series([False, True, True, False, False], index=price.index)
    record = macro.yearly_record(growing, price)
    # Known in week 2 and traded in week 3, so it earns weeks 4 and 5.
    assert record == [{"year": 2025, "rule": pytest.approx((1.1 - macro.TRADE_COST) * 1.1 - 1, abs=1e-3), "hold": 0.21}]


def test_record_sentence_names_the_misses():
    years = [
        {"year": 2018, "rule": -0.43, "hold": -0.73},
        {"year": 2023, "rule": 0.79, "hold": 1.53},
        {"year": 2026, "rule": -0.46, "hold": -0.46},
    ]
    text = macro.record_sentence(years)
    assert "avoided much of the fall in 2018" in text
    assert "did not help in 2026, when Bitcoin fell 46%" in text
    assert "gave up gains in 2023" in text


def test_brief_reads_the_direction_of_lasting_links():
    total = {"usd_tn": 104.5, "quarter": -0.006, "year": 0.06, "quarter_fixed": 0.01, "year_fixed": 0.0}
    areas = [
        {"name": name, "bank": {"year": year}}
        for name, year in (("United States", 0.03), ("China", 0.07), ("Euro area", -0.04), ("Japan", -0.1))
    ]
    asset = lambda name, helps, hurts: {  # noqa: E731
        "id": name, "helps": helps, "hurts": hurts, "lasting": helps + hurts, "explained": 0.04,
    }
    world = {"areas": areas, "totals": {"money": total, "bank": total}}
    brief = macro.write_brief(world, [asset("bitcoin", 0, 5), asset("sp500", 1, 4)])
    assert brief["headline"] == (
        "Over 13 weeks, world money shrank in dollar terms and every lasting macro link turned against Bitcoin."
    )
    split = macro.write_brief(world, [asset("bitcoin", 2, 2)])
    assert split["headline"].endswith("gave Bitcoin no clear direction.")
    assert "most lasting macro links moved in Bitcoin's favor" in macro.write_brief(
        world, [asset("bitcoin", 3, 1)]
    )["headline"]
    assert "because the dollar rose" in brief["sentences"][0]
    assert "rose in the United States and China and fell in the euro area and Japan" in brief["sentences"][1]
    assert "4% of Bitcoin's weekly moves" in brief["sentences"][2]


class _Reply:
    def __init__(self, **values):
        self.__dict__.update(values)

    def json(self):
        return self.payload


def test_china_central_bank_is_read_from_the_bis_table(monkeypatch):
    table = pd.DataFrame({
        "FREQ": ["M", "Q", "M"], "REF_AREA": ["CN", "CN", "JP"], "UNIT_MEASURE": ["XDC"] * 3,
        "TRANSFORMATION": ["B"] * 3, "2026": [None, None, None], "2026-08": ["10", None, "7"],
        "2026-09": ["11", None, "8"], "2026-Q3": [None, "11", None],
    })
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("table.csv", table.to_csv(index=False))
    client = world_money.WorldMoneyClient()
    monkeypatch.setattr(client, "_get", lambda *args, **kwargs: _Reply(content=content.getvalue()))
    frame = client.get_series("pboc_assets")
    assert frame["value"].tolist() == [10.0, 11.0]
    assert frame["date"].iloc[-1] == pd.Timestamp("2026-09-01")


def test_bill_share_and_buybacks_read_every_page(monkeypatch):
    debt = [
        {"record_date": "2026-11-30", "security_type_desc": "Marketable", "security_class_desc": "Bills",
         "debt_held_public_mil_amt": "25"},
        {"record_date": "2026-11-30", "security_type_desc": "Total Marketable", "security_class_desc": "_",
         "debt_held_public_mil_amt": "100"},
    ]
    client = world_money.WorldMoneyClient()
    pages = lambda rows: lambda url, **params: _Reply(payload={  # noqa: E731
        "data": [rows[params["page[number]"] - 1]], "meta": {"total-pages": len(rows)},
    })
    monkeypatch.setattr(client, "_get", pages(debt))
    assert client.get_series("bill_share")["value"].tolist() == [25.0]
    bought = [
        {"settlement_date": "2026-12-23", "total_par_amt_accepted": "6000000000"},
        {"settlement_date": "2026-12-16", "total_par_amt_accepted": "4000000000"},
    ]
    monkeypatch.setattr(client, "_get", pages(bought))
    assert client.get_series("buybacks")["value"].tolist() == [4000.0, 10000.0]


def test_unknown_series_is_rejected():
    with pytest.raises(ValueError, match="Unknown world money series"):
        world_money.WorldMoneyClient().get_series("nope")
