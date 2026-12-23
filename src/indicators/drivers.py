"""Exact attribution of index moves to individual inputs.

Every step from input to index is linear once the model is fitted, so a change
in the index splits into one contribution per input with nothing left over.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import get_series_config


WINDOWS = (1, 4, 13)


def input_contributions(
    pillar_results: dict,
    composite: pd.Series,
    weights: dict[str, float],
    signs: dict[str, int],
    stdev: float,
) -> pd.DataFrame:
    """Return each input's weekly contribution in index points.

    Contributions omit a constant, so only their differences are meaningful.
    """
    dates = composite.index
    scaled = {}
    raw = pd.Series(0.0, index=dates)
    for name, result in pillar_results.items():
        model = result.model
        data = model._full_data
        loadings = model._shrunk_loadings[:, 0] * float(model._factor_orientations[0])
        parts = pd.DataFrame(
            model._scaler.transform(data)
            * loadings
            / float(model._factor_projection_std[0]),
            index=data.index,
            columns=data.columns,
        ).loc[dates]
        factor = signs.get(name, 1) * result.factor.loc[dates]
        scale = weights[name] * signs.get(name, 1) / float(factor.std())
        scaled[name] = parts * scale
        raw += weights[name] * (factor - factor.mean()) / factor.std()

    points = pd.concat(scaled, axis=1) * (stdev / float(raw.std()))
    moves = points.sum(axis=1).diff().iloc[1:]
    if not np.allclose(moves, composite.diff().iloc[1:], atol=1e-6):
        raise ValueError("Input contributions do not add up to the index")

    owners = {
        f"{item}_{transform}": item
        for result in pillar_results.values()
        for item, transform in result.metadata["feature_sources"]
    }
    points.columns = pd.MultiIndex.from_tuples(
        [(pillar, owners[feature]) for pillar, feature in points.columns]
    )
    return points.T.groupby(level=[0, 1]).sum().T


def build_drivers(
    contributions: pd.DataFrame,
    published: pd.Series,
    windows: tuple[int, ...] = WINDOWS,
) -> dict:
    """Summarize which inputs moved the published index over each window."""
    payload = {
        "as_of": published.index[-1].strftime("%Y-%m-%d"),
        "windows": {},
    }
    for weeks in windows:
        if len(published) <= weeks or len(contributions) <= weeks:
            continue
        change = float(published.iloc[-1] - published.iloc[-1 - weeks])
        moves = contributions.iloc[-1] - contributions.iloc[-1 - weeks]
        inputs = [
            {
                "series_id": series_id,
                "label": get_series_config(series_id).get("label", series_id),
                "pillar": pillar,
                "points": round(float(points), 3),
            }
            for (pillar, series_id), points in moves.items()
        ]
        inputs.sort(key=lambda item: -abs(item["points"]))
        payload["windows"][str(weeks)] = {
            "from": published.index[-1 - weeks].strftime("%Y-%m-%d"),
            "index_change": round(change, 3),
            # The published value weeks ago came from that week's fit. Refitting
            # since then shifts it slightly, and this line carries the shift.
            "refit": round(change - float(moves.sum()), 3),
            "inputs": inputs,
        }
    return payload
