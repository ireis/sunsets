from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from . import config
from .geometry import SamplePoint

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

CLOUD_VARS = ["cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "relative_humidity_2m", "precipitation"]
AIR_VARS = ["aerosol_optical_depth", "dust"]


class FetchError(RuntimeError):
    pass


def _get_json(url: str, params: dict, retries: int = 4):
    full = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(full, headers={"User-Agent": "sunsets-forecast (github.com/ireis/sunsets)"})
    errors = []
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=45) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode(errors="replace")[:300]
            errors.append(f"HTTP {exc.code}: {body}")
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
        if attempt < retries - 1:
            time.sleep(5 * (attempt + 1))
    raise FetchError(f"{url} failed after {retries} attempts: " + " | ".join(errors))


def _coords(points: list[SamplePoint]) -> dict:
    return {
        "latitude": ",".join(str(p.lat) for p in points),
        "longitude": ",".join(str(p.lon) for p in points),
    }


def _interp(times: list[str], values: list, at: datetime):
    """Linearly interpolate an hourly series at a local naive datetime."""
    base = at.replace(minute=0, second=0, microsecond=0)
    key = base.strftime("%Y-%m-%dT%H:%M")
    if key not in times:
        return None
    i = times.index(key)
    v0 = values[i]
    v1 = values[i + 1] if i + 1 < len(values) else None
    if v0 is None:
        return v1
    if v1 is None:
        return v0
    frac = (at - base).total_seconds() / 3600
    return v0 + (v1 - v0) * frac


def _sum_window(times: list[str], values: list, start: datetime, end: datetime) -> float:
    total = 0.0
    for t, v in zip(times, values):
        if v is not None and start <= datetime.fromisoformat(t) < end:
            total += v
    return total


def fetch_clouds(points: list[SamplePoint], at: datetime) -> dict:
    """Per model, per point: cloud layers etc. interpolated at `at`, plus 24h rain."""
    params = {
        **_coords(points),
        "hourly": ",".join(CLOUD_VARS),
        "models": ",".join(config.MODELS),
        "timezone": config.TZ.key,
        "past_days": 1,
        "forecast_days": 2,
    }
    resp = _get_json(FORECAST_URL, params)
    if isinstance(resp, dict):
        resp = [resp]
    local = at.astimezone(config.TZ).replace(tzinfo=None)
    out: dict = {m: {} for m in config.MODELS}
    for point, loc in zip(points, resp):
        hourly = loc["hourly"]
        times = hourly["time"]
        for model in config.MODELS:
            row = {}
            for var in CLOUD_VARS:
                series = hourly.get(f"{var}_{model}")
                row[var] = _interp(times, series, local) if series else None
            precip = hourly.get(f"precipitation_{model}")
            row["precip_24h"] = (
                _sum_window(times, precip, local - timedelta(hours=24), local) if precip else None
            )
            out[model][point.name] = row
    return out


def fetch_air(points: list[SamplePoint], at: datetime) -> dict:
    params = {
        **_coords(points),
        "hourly": ",".join(AIR_VARS),
        "timezone": config.TZ.key,
        "forecast_days": 2,
    }
    resp = _get_json(AIR_URL, params)
    if isinstance(resp, dict):
        resp = [resp]
    local = at.astimezone(config.TZ).replace(tzinfo=None)
    out = {}
    for point, loc in zip(points, resp):
        hourly = loc["hourly"]
        out[point.name] = {var: _interp(hourly["time"], hourly[var], local) for var in AIR_VARS}
    return out
