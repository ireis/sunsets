"""Turn raw per-point forecasts into sunset-relevant features (fractions 0..1)."""
from __future__ import annotations

from statistics import mean

from .geometry import SamplePoint

LOCAL_POINTS = ("path_0", "path_25")


def _vals(rows: dict, names, var: str) -> list[float]:
    return [rows[n][var] for n in names if n in rows and rows[n].get(var) is not None]


def _soft_max(values: list[float]) -> float:
    """Blend of max and mean: one solid cloud bank blocks light, but forecasts are noisy."""
    if not values:
        return 0.0
    return 0.6 * max(values) + 0.4 * mean(values)


def _mean(values: list[float], default: float = 0.0) -> float:
    return mean(values) if values else default


def compute(rows: dict, air: dict, points: list[SamplePoint]) -> dict:
    """`rows`: point name -> forecast vars for one model. `air`: point name -> aerosol vars."""
    path = [p for p in points if p.kind == "path"]
    local = list(LOCAL_POINTS) + [p.name for p in points if p.kind == "canvas"]

    def path_names(lo, hi):
        return [p.name for p in path if lo <= p.distance_km <= hi]

    def pct(var, names, agg=_mean):
        return agg(_vals(rows, names, var)) / 100

    low_block_far = pct("cloud_cover_low", path_names(50, 400), _soft_max)
    mid_block_far = pct("cloud_cover_mid", path_names(150, 400), _soft_max)

    air_names = [p.name for p in path]
    return {
        "high_local": pct("cloud_cover_high", local),
        "mid_local": pct("cloud_cover_mid", local),
        "low_local": pct("cloud_cover_low", local),
        # How clear the sun's path is for lighting clouds at each height. Higher
        # clouds are lit by rays that graze the surface further away.
        "clear_high": 1 - max(low_block_far, 0.5 * mid_block_far),
        "clear_mid": 1 - pct("cloud_cover_low", path_names(50, 250), _soft_max),
        "clear_low": 1 - pct("cloud_cover_low", path_names(25, 150), _soft_max),
        "low_near_band": pct("cloud_cover_low", path_names(25, 100)),
        "rh_local": pct("relative_humidity_2m", ["path_0"]),
        "precip_now": _mean(_vals(rows, ["path_0", "path_25"], "precipitation")),
        "precip_24h": _mean(_vals(rows, ["path_0"], "precip_24h")),
        "aod": _mean([air[n]["aerosol_optical_depth"] for n in air_names
                      if n in air and air[n].get("aerosol_optical_depth") is not None], 0.15),
        "dust": _mean([air[n]["dust"] for n in air_names
                       if n in air and air[n].get("dust") is not None], 0.0),
    }


def average(feature_sets: list[dict]) -> dict:
    keys = feature_sets[0].keys()
    return {k: mean(f[k] for f in feature_sets) for k in keys}
