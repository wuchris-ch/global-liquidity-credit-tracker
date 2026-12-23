#!/usr/bin/env python3
"""
Export curated time-series data to API-shaped JSON for static hosting (e.g., Cloudflare R2).

Outputs are written under a target directory (default: data/export/latest) using the
same paths as the FastAPI endpoints, so a static host can serve them directly:

  <base>/api/series
  <base>/api/series/{id}
  <base>/api/series/{id}/latest
  <base>/api/indices
  <base>/api/indices/{id}
  <base>/api/glci
  <base>/api/glci/latest
  <base>/api/glci/pillars
  <base>/api/glci/freshness
  <base>/api/glci/trust
  <base>/api/glci/regime-history

Optional snapshots can be copied to snapshots/YYYY-MM-DD for long-cache hosting.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

# Ensure repository root is on sys.path for module imports when run in CI
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import (
    CURATED_DATA_PATH,
    RAW_DATA_PATH,
    get_all_indices,
    get_all_series,
    get_index_config,
)
from src.data_quality import build_glci_trust_payload, series_freshness
from src.etl.source_cache import SourceCache
from src.release_calendar import next_release_due, period_end
from src.etl.storage import DataStorage

# Mirrors CATEGORY_MAP in src/api/server.py; kept here to avoid FastAPI import.
CATEGORY_MAP: Dict[str, str] = {
    "fed_total_assets": "Central Banks",
    "ecb_total_assets": "Central Banks",
    "boj_total_assets": "Central Banks",
    "pboc_total_assets": "Central Banks",
    "fed_treasury_general_account": "Central Banks",
    "fed_reverse_repo": "Central Banks",
    "fed_reserve_balances": "Central Banks",
    "sofr": "Funding Rates",
    "fed_funds_rate": "Funding Rates",
    "euro_short_term_rate": "Funding Rates",
    "us_m2": "Money Supply",
    "eu_m3": "Money Supply",
    "china_m2": "Money Supply",
    "japan_m2": "Money Supply",
    "ted_spread": "Credit Spreads",
    "ice_bofa_us_high_yield_spread": "Credit Spreads",
    "ice_bofa_us_ig_spread": "Credit Spreads",
    "sp500_price": "Equities",
    "russell2000_price": "Equities",
    "nasdaq100": "Equities",
    "semis_price": "Equities",
    "gold_price": "Commodities",
    "silver_price": "Commodities",
    "bitcoin_price": "Crypto",
    "ethereum_price": "Crypto",
    "zcash_price": "Crypto",
    "ena_price": "Crypto",
    "long_bond_price": "Fixed Income",
    "vix": "Volatility",
    "move_index": "Volatility",
    "nfci": "Financial Conditions",
    "us_bank_credit_total": "Bank Credit",
    "us_bank_loans_leases": "Bank Credit",
    "us_consumer_credit": "Consumer Credit",
    "us_commercial_paper": "Commercial Paper",
    "bis_credit_us": "BIS Credit",
    "bis_credit_eu": "BIS Credit",
    "bis_credit_cn": "BIS Credit",
    "bis_credit_jp": "BIS Credit",
    "bis_credit_gap_us": "Credit Gap",
    "bis_credit_gap_eu": "Credit Gap",
    "bis_credit_gap_cn": "Credit Gap",
    "bis_credit_gap_jp": "Credit Gap",
}

REGIME_LABELS = {-1: "tight", 0: "neutral", 1: "loose"}
REQUIRED_SECTOR_TICKERS = {
    "XLB",
    "XLC",
    "XLE",
    "XLF",
    "XLI",
    "XLK",
    "XLP",
    "XLRE",
    "XLU",
    "XLV",
    "XLY",
}

REQUIRED_PRODUCTION_EXPORT_PATHS = (
    "api/series/index.json",
    "api/series/fed_total_assets/index.json",
    "api/series/fed_total_assets/latest/index.json",
    "api/series/ecb_total_assets/index.json",
    "api/series/ecb_total_assets/latest/index.json",
    "api/series/boj_total_assets/index.json",
    "api/series/boj_total_assets/latest/index.json",
    "api/series/fed_treasury_general_account/index.json",
    "api/series/fed_reverse_repo/index.json",
    "api/series/sofr/index.json",
    "api/series/sofr/latest/index.json",
    "api/series/fed_funds_rate/index.json",
    "api/series/ice_bofa_us_high_yield_spread/index.json",
    "api/series/ice_bofa_us_high_yield_spread/latest/index.json",
    "api/series/ice_bofa_us_ig_spread/index.json",
    "api/series/sp500_price/index.json",
    "api/series/sp500_price/latest/index.json",
    "api/indices/fed_net_liquidity/index.json",
    "api/indices/usd_funding_stress/index.json",
    "api/glci/index.json",
    "api/glci/latest/index.json",
    "api/glci/pillars/index.json",
    "api/glci/freshness/index.json",
    "api/glci/trust/index.json",
    "api/glci/regime-history/index.json",
    "api/risk/index.json",
    "api/backtest/track_record/index.json",
    "api/flows/index.json",
)


def fmt_date(value: Any) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.strftime("%Y-%m-%d")
    return str(value)[:10]


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(payload, f, indent=2, default=str)


def export_series_list(
    series_cfg: Dict[str, dict],
    output_dir: Path,
    exported_series_ids: set[str] | None = None,
) -> None:
    items = []
    for series_id, cfg in series_cfg.items():
        if exported_series_ids is not None and series_id not in exported_series_ids:
            continue
        items.append(
            {
                "id": series_id,
                "name": cfg.get("description", series_id),
                "source": cfg.get("source", "unknown").upper(),
                "category": CATEGORY_MAP.get(series_id, "Other"),
                "frequency": cfg.get("frequency", "unknown"),
                "unit": cfg.get("unit", ""),
            }
        )
    write_json(output_dir / "api" / "series" / "index.json", items)


def export_single_series(
    storage: DataStorage, series_id: str, cfg: dict, output_dir: Path
) -> bool:
    if cfg.get("publish") is False:
        return False
    source = cfg.get("source")
    df = storage.load_raw(source, series_id)
    if df is None or df.empty:
        return False

    df = df.sort_values("date")
    data_points = [
        {"date": fmt_date(row["date"]), "value": float(row["value"])}
        for _, row in df.iterrows()
        if not pd.isna(row["value"])
    ]

    payload = {
        "id": series_id,
        "name": cfg.get("description", series_id),
        "source": source.upper() if source else "",
        "unit": cfg.get("unit", ""),
        "data": data_points,
    }
    write_json(output_dir / "api" / "series" / series_id / "index.json", payload)

    # Latest endpoint
    latest = df.iloc[-1]
    change_pct = 0.0
    if len(df) > 7:
        prev = df.iloc[-8]["value"]
        if prev not in (0, None) and not pd.isna(prev):
            change_pct = ((latest["value"] - prev) / prev) * 100
    latest_payload = {
        "id": series_id,
        "date": fmt_date(latest["date"]),
        "value": float(latest["value"]),
        "change": round(change_pct, 2),
        "unit": cfg.get("unit", ""),
    }
    write_json(output_dir / "api" / "series" / series_id / "latest" / "index.json", latest_payload)
    return True


def export_indices_list(index_cfg: Dict[str, dict], output_dir: Path) -> None:
    items = []
    for index_id, cfg in index_cfg.items():
        items.append(
            {
                "id": index_id,
                "name": cfg.get("name", index_id.replace("_", " ").title()),
                "description": cfg.get("description", ""),
                "frequency": cfg.get("frequency", ""),
                "components": len(cfg.get("components", cfg.get("pillars", {}))),
            }
        )
    write_json(output_dir / "api" / "indices" / "index.json", items)


def export_single_index(
    storage: DataStorage, index_id: str, output_dir: Path
) -> bool:
    df = storage.load_curated("indices", index_id)
    if df is None or df.empty:
        return False

    df = df.sort_values("date")
    data_points = [
        {"date": fmt_date(row["date"]), "value": float(row["value"])}
        for _, row in df.iterrows()
        if not pd.isna(row["value"])
    ]
    config = get_index_config(index_id)
    payload = {
        "id": index_id,
        "name": config.get("name", index_id.replace("_", " ").title()),
        "description": config.get("description", ""),
        "data": data_points,
    }
    write_json(output_dir / "api" / "indices" / index_id / "index.json", payload)
    return True


def export_glci(storage: DataStorage, output_dir: Path) -> bool:
    glci_df = storage.load_curated("indices", "glci")
    pillars_df = storage.load_curated("indices", "glci_pillars")
    weights_path = CURATED_DATA_PATH / "indices" / "glci_weights.json"

    if glci_df is None or glci_df.empty or pillars_df is None or pillars_df.empty:
        return False
    if not weights_path.exists():
        return False

    with open(weights_path, "r") as f:
        weights = json.load(f)
    pillar_weights = weights.get("pillar_weights", {})

    glci_df = glci_df.sort_values("date")
    pillars_df = pillars_df.sort_values("date")

    latest = glci_df.iloc[-1]
    regime_code = int(latest.get("regime", 0))
    regime_label = REGIME_LABELS.get(regime_code, "unknown")

    # Build pillar list for latest
    latest_pillars = pillars_df.iloc[-1]
    pillar_list = []
    for name, weight in pillar_weights.items():
        if name in latest_pillars:
            value = float(latest_pillars[name]) if not pd.isna(latest_pillars[name]) else 0
            pillar_list.append(
                {
                    "name": name,
                    "value": value,
                    "weight": weight,
                    "contribution": value * weight,
                }
            )

    data_series = [
        {"date": fmt_date(row["date"]), "value": float(row["value"])}
        for _, row in glci_df.iterrows()
        if not pd.isna(row["value"])
    ]

    pillar_data: Dict[str, List[Dict[str, float]]] = {}
    for name in pillar_weights.keys():
        if name in pillars_df.columns:
            pillar_data[name] = [
                {"date": fmt_date(row["date"]), "value": float(row[name])}
                for _, row in pillars_df.iterrows()
                if not pd.isna(row[name])
            ]

    payload = {
        "value": float(latest["value"]),
        "zscore": float(latest.get("zscore", 0) or 0),
        "regime": regime_label,
        "regime_code": regime_code,
        "date": fmt_date(latest["date"]),
        "momentum": float(latest.get("momentum", 0) or 0),
        "prob_regime_change": float(latest.get("prob_regime_change", 0) or 0),
        "pillars": pillar_list,
        "data": data_series,
        "pillar_data": pillar_data,
    }

    write_json(output_dir / "api" / "glci" / "index.json", payload)
    write_json(
        output_dir / "api" / "glci" / "latest" / "index.json",
        {
            "date": fmt_date(latest["date"]),
            "value": float(latest["value"]),
            "zscore": float(latest.get("zscore", 0) or 0),
            "regime": regime_code,
            "regime_label": regime_label,
            "momentum": float(latest.get("momentum", 0) or 0),
        },
    )

    # Pillar breakdown (latest)
    write_json(
        output_dir / "api" / "glci" / "pillars" / "index.json",
        {
            "date": fmt_date(latest_pillars["date"]),
            "pillars": {
                name: {
                    "value": float(latest_pillars[name])
                    if not pd.isna(latest_pillars[name])
                    else 0,
                    "weight": pillar_weights.get(name, 0),
                    "contribution": (
                        float(latest_pillars[name]) * pillar_weights.get(name, 0)
                        if not pd.isna(latest_pillars[name])
                        else 0
                    ),
                }
                for name in pillar_weights.keys()
                if name in latest_pillars
            },
        },
    )

    # Regime history
    all_regimes = glci_df[["date", "regime"]].copy()
    latest_history_regime = None
    if pd.notna(all_regimes["regime"].iloc[-1]):
        latest_history_regime = REGIME_LABELS.get(
            int(all_regimes["regime"].iloc[-1])
        )
    regimes_df = all_regimes
    regimes_df = regimes_df.dropna(subset=["regime"]).reset_index(drop=True)
    regimes_df["regime_label"] = regimes_df["regime"].map(REGIME_LABELS)

    periods = []
    current_regime = None
    period_start = None
    for _, row in regimes_df.iterrows():
        regime = row["regime_label"]
        date = row["date"]
        if regime != current_regime:
            if current_regime is not None:
                periods.append(
                    {
                        "regime": current_regime,
                        "start": fmt_date(period_start),
                        "end": fmt_date(date),
                    }
                )
            current_regime = regime
            period_start = date
    if current_regime is not None:
        periods.append(
            {
                "regime": current_regime,
                "start": fmt_date(period_start),
                "end": fmt_date(regimes_df["date"].iloc[-1]),
            }
        )
    regime_counts = regimes_df["regime_label"].value_counts().to_dict()
    write_json(
        output_dir / "api" / "glci" / "regime-history" / "index.json",
        {
            "periods": periods,
            "counts": regime_counts,
            "current": latest_history_regime,
        },
    )

    return True


def export_glci_freshness(
    storage: DataStorage, series_cfg: Dict[str, dict], output_dir: Path
) -> None:
    index_cfg = get_index_config("global_liquidity_credit_index") or {}
    cache = SourceCache.from_env()
    statuses = cache.statuses() if cache is not None else {}
    freshness = []
    for pillar_name, pillar_cfg in index_cfg.get("pillars", {}).items():
        for comp in pillar_cfg.get("components", []):
            sid = comp["series"]
            src = series_cfg.get(sid, {}).get("source", "unknown")
            last_date = storage.get_latest_date(src, sid)
            cfg = series_cfg.get(sid, {})
            row = {
                "series_id": sid,
                "label": cfg.get("label", sid),
                "pillar": pillar_name,
                "last_date": "unknown",
                "days_old": -1,
                "is_stale": True,
                "next_due": None,
                "route": statuses.get(sid, {}).get("route"),
            }
            if last_date is not None:
                days_old, is_stale = series_freshness(last_date, cfg)
                frequency = cfg.get("frequency")
                row.update(
                    last_date=fmt_date(period_end(last_date, frequency)),
                    days_old=int(days_old),
                    is_stale=is_stale,
                    next_due=fmt_date(
                        next_release_due(
                            last_date, frequency, cfg.get("availability_lag_days")
                        )
                    ),
                )
            freshness.append(row)
    write_json(output_dir / "api" / "glci" / "freshness" / "index.json", freshness)


def export_glci_trust(
    storage: DataStorage, series_cfg: Dict[str, dict], output_dir: Path
) -> None:
    """Export transparent GLCI provenance and current fitted-input coverage."""
    write_json(
        output_dir / "api" / "glci" / "trust" / "index.json",
        build_glci_trust_payload(storage, series_cfg),
    )


def export_risk_metrics(storage: DataStorage, output_dir: Path) -> bool:
    """Export risk metrics to JSON for Risk by Regime dashboard.

    Outputs:
      <base>/api/risk/index.json - Full dashboard payload
      <base>/api/risk/{asset_id}/index.json - Per-asset details
    """
    risk_df = storage.load_curated("risk", "risk_metrics")
    if risk_df is None or risk_df.empty:
        return False

    # Get current regime from GLCI
    glci_df = storage.load_curated("indices", "glci")
    current_regime = None
    if glci_df is not None and not glci_df.empty:
        glci_df = glci_df.sort_values("date")
        regimes = pd.to_numeric(
            glci_df.get("regime", pd.Series(dtype=float)),
            errors="coerce",
        )
        if not regimes.empty and pd.notna(regimes.iloc[-1]):
            current_regime = REGIME_LABELS.get(int(regimes.iloc[-1]))

    # Build assets list
    assets = []
    for _, row in risk_df.iterrows():
        asset = {
            "id": row["asset_id"],
            "name": row["name"],
            "category": row.get("category", "Other"),
            "current_sharpe": round(float(row["current_sharpe"]), 2) if pd.notna(row["current_sharpe"]) else 0,
            "annualized_return": round(float(row["annualized_return"]), 2) if pd.notna(row["annualized_return"]) else 0,
            "annualized_volatility": round(float(row["annualized_volatility"]), 2) if pd.notna(row["annualized_volatility"]) else 0,
            "max_drawdown": round(float(row["max_drawdown"]), 2) if pd.notna(row["max_drawdown"]) else 0,
            "sharpe_by_regime": {
                "tight": round(float(row["sharpe_tight"]), 2) if pd.notna(row.get("sharpe_tight")) else None,
                "neutral": round(float(row["sharpe_neutral"]), 2) if pd.notna(row.get("sharpe_neutral")) else None,
                "loose": round(float(row["sharpe_loose"]), 2) if pd.notna(row.get("sharpe_loose")) else None,
            },
            "return_by_regime": {
                "tight": round(float(row["return_tight"]), 2) if pd.notna(row.get("return_tight")) else None,
                "neutral": round(float(row["return_neutral"]), 2) if pd.notna(row.get("return_neutral")) else None,
                "loose": round(float(row["return_loose"]), 2) if pd.notna(row.get("return_loose")) else None,
            },
            "correlation_with_glci": round(float(row["correlation_with_glci"]), 3) if pd.notna(row.get("correlation_with_glci")) else None,
        }

        # Try to load rolling sharpe data
        rolling_df = storage.load_curated("risk", f"rolling_sharpe_{row['asset_id']}")
        if rolling_df is not None and not rolling_df.empty:
            # One point a week draws the same line at a fifth of the size.
            rolling_df = rolling_df.sort_values("date")
            weeks = pd.to_datetime(rolling_df["date"]).dt.to_period("W-FRI")
            rolling_df = rolling_df.loc[~weeks.duplicated(keep="last")]
            asset["rolling_sharpe"] = [
                {"date": fmt_date(r["date"]), "value": round(float(r["value"]), 3)}
                for _, r in rolling_df.iterrows()
                if pd.notna(r["value"])
            ]
        else:
            asset["rolling_sharpe"] = []

        assets.append(asset)

    # Build regime performance matrix for heatmap
    regime_matrix = {
        "assets": [a["name"] for a in assets],
        "regimes": ["tight", "neutral", "loose"],
        "sharpe_data": [
            [a["sharpe_by_regime"][r] for r in ["tight", "neutral", "loose"]]
            for a in assets
        ],
        "return_data": [
            [a["return_by_regime"][r] for r in ["tight", "neutral", "loose"]]
            for a in assets
        ],
    }

    payload = {
        "computed_at": datetime.utcnow().isoformat(),
        "current_regime": current_regime,
        "assets": assets,
        "regime_matrix": regime_matrix,
    }

    write_json(output_dir / "api" / "risk" / "index.json", payload)

    # Per-asset endpoints
    for asset in assets:
        write_json(
            output_dir / "api" / "risk" / asset["id"] / "index.json",
            asset
        )

    return True


def export_backtest(output_dir: Path) -> bool:
    """Export backtest track-record payload to /api/backtest/track_record/index.json.

    Reads the structured JSON written by BacktestComputer._save (which is a
    faithful dump of the dataclass via to_dict).
    """
    source_path = CURATED_DATA_PATH / "backtest" / "track_record.json"
    if not source_path.exists():
        return False

    with open(source_path, "r") as f:
        payload = json.load(f)

    write_json(output_dir / "api" / "backtest" / "track_record" / "index.json", payload)
    return True


def export_flows(output_dir: Path) -> bool:
    """Export the liquidity-destinations payload to /api/flows/index.json.

    Reads the structured JSON written by FlowsComputer.compute(save=True).
    """
    source_path = CURATED_DATA_PATH / "flows" / "flows.json"
    if not source_path.exists():
        return False

    with open(source_path, "r") as f:
        payload = json.load(f)

    write_json(output_dir / "api" / "flows" / "index.json", payload)
    return True


def export_document(source: Path, output_dir: Path, endpoint: str) -> bool:
    """Publish a computed JSON document unchanged."""
    if not source.exists():
        return False
    with open(source) as f:
        write_json(output_dir / "api" / endpoint / "index.json", json.load(f))
    return True


def validate_required_exports(output_dir: Path) -> list[str]:
    """Validate the static endpoints that production pages need to render."""
    errors = []

    for rel_path in REQUIRED_PRODUCTION_EXPORT_PATHS:
        path = output_dir / rel_path
        if not path.is_file():
            errors.append(f"missing {rel_path}")
            continue

        try:
            with open(path, "r") as f:
                payload = json.load(f)
        except json.JSONDecodeError as exc:
            errors.append(f"invalid JSON in {rel_path}: {exc}")
            continue

        if (
            rel_path.startswith("api/series/")
            and rel_path.endswith("/index.json")
            and rel_path != "api/series/index.json"
            and "/latest/" not in rel_path
            and not payload.get("data")
        ):
            errors.append(f"empty data in {rel_path}")
        elif (
            rel_path.startswith("api/series/")
            and "/latest/" in rel_path
            and ("date" not in payload or "value" not in payload)
        ):
            errors.append(f"incomplete latest payload in {rel_path}")
        elif (
            rel_path.startswith("api/indices/")
            and rel_path.endswith("/index.json")
            and not payload.get("data")
        ):
            errors.append(f"empty data in {rel_path}")
        elif rel_path == "api/glci/index.json" and not payload.get("data"):
            errors.append(f"empty data in {rel_path}")
        elif rel_path == "api/glci/trust/index.json":
            required_keys = {
                "as_of",
                "historical_mode",
                "point_in_time",
                "frequency",
                "snapshots",
                "data_quality",
                "pillar_stats",
            }
            missing_keys = sorted(required_keys - set(payload))
            if missing_keys:
                errors.append(
                    f"incomplete trust payload in {rel_path}: "
                    + ", ".join(missing_keys)
                )
            elif (payload.get("point_in_time") is True) != (
                payload.get("historical_mode") == "real_time_reconstruction"
            ):
                errors.append(f"incorrect point-in-time claim in {rel_path}")
        elif rel_path == "api/risk/index.json" and not payload.get("assets"):
            errors.append(f"empty assets in {rel_path}")
        elif rel_path == "api/backtest/track_record/index.json" and not payload.get("assets"):
            errors.append(f"empty assets in {rel_path}")
        elif rel_path == "api/flows/index.json":
            if not payload.get("destinations"):
                errors.append(f"empty destinations in {rel_path}")
                continue

            rotation = payload.get("sector_rotation")
            if not isinstance(rotation, dict):
                errors.append(f"missing sector rotation in {rel_path}")
                continue

            sectors = rotation.get("sectors")
            coverage = rotation.get("coverage", {})
            if not isinstance(sectors, list):
                errors.append(f"invalid sector rows in {rel_path}")
                sectors = []
            if not isinstance(coverage, dict):
                errors.append(f"invalid sector coverage in {rel_path}")
                coverage = {}
            expected = coverage.get("expected_sectors")
            tickers = {
                sector.get("ticker")
                for sector in sectors
                if isinstance(sector, dict)
            }
            ranks = {
                sector.get("rank")
                for sector in sectors
                if isinstance(sector, dict)
            }
            if (
                expected != 11
                or len(sectors) != 11
                or tickers != REQUIRED_SECTOR_TICKERS
            ):
                errors.append(f"incomplete sector universe in {rel_path}")
            elif ranks != set(range(1, 12)):
                errors.append(f"invalid sector ranks in {rel_path}")
            if (
                coverage.get("price") != 11
                or not coverage.get("complete_price_universe")
            ):
                errors.append(f"incomplete sector prices in {rel_path}")
            if (
                coverage.get("fund_flows") != 11
                or not coverage.get("complete_fund_flow_universe")
            ):
                errors.append(f"incomplete sector fund flows in {rel_path}")
            if (
                coverage.get("options") != 11
                or coverage.get("options_status") != "complete"
            ):
                errors.append(f"incomplete sector options activity in {rel_path}")

            if (
                rotation.get("status") != "complete"
                or rotation.get("signal_status") != "descriptive_not_backtested"
                or rotation.get("price_basis") != "yahoo_adjusted_close"
            ):
                errors.append(f"invalid sector signal status in {rel_path}")

            for sector in sectors:
                if not isinstance(sector, dict):
                    continue
                flow = sector.get("fund_flow") or {}
                if not flow.get("as_of") or "flow_20d_pct_aum" not in flow:
                    errors.append(
                        f"incomplete fund-flow evidence for "
                        f"{sector.get('ticker', '<unknown>')} in {rel_path}"
                    )
                options = sector.get("options_activity") or {}
                if (
                    options.get("evidence_level") != "cleared_activity"
                    or options.get("direction") is not None
                    or options.get("trade_side") != "unavailable"
                    or options.get("open_close") != "unavailable"
                ):
                    errors.append(
                        f"invalid options evidence label for "
                        f"{sector.get('ticker', '<unknown>')} in {rel_path}"
                    )

    return errors


def export_all(
    output_dir: Path,
    add_snapshot: bool,
    require_production: bool = False,
) -> None:
    storage = DataStorage(raw_path=RAW_DATA_PATH, curated_path=CURATED_DATA_PATH)
    series_cfg = get_all_series()
    index_cfg = get_all_indices()

    if output_dir.exists():
        shutil.rmtree(output_dir)

    print(f"[export] Writing JSON to {output_dir}")

    # Series
    exported_series_ids = set()
    for sid, cfg in series_cfg.items():
        ok = export_single_series(storage, sid, cfg, output_dir)
        if not ok:
            print(f"[export] Skipped series (no data): {sid}")
            continue
        exported_series_ids.add(sid)
    export_series_list(series_cfg, output_dir, exported_series_ids)

    # Indices
    export_indices_list(index_cfg, output_dir)
    for idx in index_cfg.keys():
        ok = export_single_index(storage, idx, output_dir)
        if not ok:
            print(f"[export] Skipped index (no data): {idx}")

    # GLCI endpoints
    glci_ok = export_glci(storage, output_dir)
    if not glci_ok:
        print("[export] Skipped GLCI (missing curated data)")
    else:
        export_glci_freshness(storage, series_cfg, output_dir)
        export_glci_trust(storage, series_cfg, output_dir)

    # Risk metrics endpoints
    risk_ok = export_risk_metrics(storage, output_dir)
    if not risk_ok:
        print("[export] Skipped risk metrics (no data - run risk computation first)")
    else:
        print("[export] Exported risk metrics")

    # Backtest / track record endpoint
    backtest_ok = export_backtest(output_dir)
    if not backtest_ok:
        print("[export] Skipped backtest (no data - run backtest computation first)")
    else:
        print("[export] Exported backtest track record")

    # Liquidity flows endpoint
    flows_ok = export_flows(output_dir)
    if not flows_ok:
        print("[export] Skipped flows (no data - run flows computation first)")
    else:
        print("[export] Exported liquidity flows")

    for source, endpoint in (
        (CURATED_DATA_PATH / "indices" / "glci_drivers.json", "glci/drivers"),
        (CURATED_DATA_PATH / "fed" / "fed_watch.json", "fed"),
        (CURATED_DATA_PATH / "crypto" / "crypto.json", "crypto"),
    ):
        exported = export_document(source, output_dir, endpoint)
        print(f"[export] {'Exported' if exported else 'Skipped'} {endpoint}")

    if require_production:
        errors = validate_required_exports(output_dir)
        if errors:
            print("[export] Production export validation failed:")
            for error in errors:
                print(f"  - {error}")
            raise SystemExit(1)
        print("[export] Production export validation passed")

    if add_snapshot:
        date_stamp = datetime.utcnow().strftime("%Y-%m-%d")
        snap_dir = output_dir.parent / "snapshots" / date_stamp
        if snap_dir.exists():
            shutil.rmtree(snap_dir)
        shutil.copytree(output_dir, snap_dir)
        print(f"[export] Snapshot copied to {snap_dir}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export curated data to static JSON for CDN hosting."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/export/latest"),
        help="Output directory for JSON artifacts (default: data/export/latest)",
    )
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="Also copy output to snapshots/YYYY-MM-DD for long-cache hosting",
    )
    parser.add_argument(
        "--require-production",
        action="store_true",
        help="Fail if required production static endpoints are missing or empty",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    export_all(args.output, args.snapshot, args.require_production)
