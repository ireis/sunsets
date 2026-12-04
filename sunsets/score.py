"""Rule-based sunset score (v1). Weights are first guesses, to be tuned on ratings."""
from __future__ import annotations

from statistics import pstdev

from .geometry import cloud_lit_minutes

LAYER_HEIGHT_KM = {"high": 9.0, "mid": 4.5, "low": 1.5}
LAYER_WEIGHT = {"high": 1.0, "mid": 0.9, "low": 0.5}

TYPE_LABELS = {
    "fiery_high": "Fiery high clouds",
    "fiery_mid": "Fiery mid-level clouds",
    "fiery_low": "Glowing low clouds",
    "clean_clear": "Clean clear sunset",
    "hazy_sun": "Hazy red sun",
    "rays": "Rays & golden edges",
    "dud": "Dud (blocked / overcast)",
}


def _air_factor(aod: float, dust: float) -> float:
    f = 1.0
    if aod > 0.3:
        f -= min(0.6, (aod - 0.3) * 0.8)
    if dust > 100:
        f -= min(0.3, (dust - 100) / 1000)
    return max(0.2, f)


def score_features(f: dict) -> dict:
    canvas = {"high": f["high_local"], "mid": f["mid_local"], "low": f["low_local"]}
    clear = {"high": f["clear_high"], "mid": f["clear_mid"], "low": f["clear_low"]}

    # A thick low deck overhead hides the higher layers from view.
    view_above_low = 1 - 0.9 * max(0.0, f["low_local"] - 0.5) * 2
    visibility = {"high": view_above_low, "mid": view_above_low, "low": 1.0}

    contrib = {
        layer: canvas[layer] * clear[layer] * visibility[layer] * LAYER_WEIGHT[layer]
        for layer in canvas
    }
    not_lit = 1.0
    for c in contrib.values():
        not_lit *= 1 - c
    fire = 1 - not_lit

    air = _air_factor(f["aod"], f["dust"])
    raining = f["precip_now"] > 0.2
    weather = 1.0
    if raining:
        weather *= 0.6
    elif f["precip_24h"] > 2:
        weather *= 1.1  # rain-washed air

    fire_score = min(10.0, 10 * (fire ** 0.8) * air * weather)

    total_canvas = 1 - (1 - canvas["high"]) * (1 - canvas["mid"]) * (1 - canvas["low"])
    alternatives = {}
    if not raining:
        if total_canvas < 0.25 and f["clear_low"] > 0.6:
            if f["aod"] >= 0.4 or f["dust"] > 150:
                alternatives["hazy_sun"] = 3.0
            else:
                alternatives["clean_clear"] = 3.5 + (0.5 if f["aod"] < 0.15 else 0.0)
        if 0.3 <= f["low_near_band"] <= 0.8 and f["clear_high"] > 0.3:
            alternatives["rays"] = 4.5 * air

    best_alt = max(alternatives.items(), key=lambda kv: kv[1], default=(None, 0.0))

    if fire_score >= max(best_alt[1], 3.0):
        dominant = max(contrib, key=contrib.get)
        kind = f"fiery_{dominant}"
        peak_offset = 0.6 * cloud_lit_minutes(LAYER_HEIGHT_KM[dominant])
        value = fire_score
    elif best_alt[0]:
        kind, value = best_alt
        peak_offset = -5.0 if kind == "rays" else 0.0
        value = max(value, fire_score)
    else:
        kind, value, peak_offset = "dud", fire_score, 0.0

    return {
        "score": round(value, 1),
        "type": kind,
        "type_label": TYPE_LABELS[kind],
        "peak_offset_min": round(peak_offset),
        "components": {
            "fire": round(fire, 3),
            "air_factor": round(air, 3),
            "weather_factor": round(weather, 3),
            **{f"contrib_{k}": round(v, 3) for k, v in contrib.items()},
        },
    }


def evaluate(mean_features: dict, per_model_features: dict) -> dict:
    result = score_features(mean_features)
    model_scores = {m: score_features(f)["score"] for m, f in per_model_features.items()}
    spread = pstdev(model_scores.values()) if len(model_scores) > 1 else 0.0
    result["model_scores"] = model_scores
    result["spread"] = round(spread, 2)
    result["confidence"] = "high" if spread < 1 else "medium" if spread < 2 else "low"
    return result
