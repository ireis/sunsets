from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime

from astral import Observer
from astral.sun import azimuth, sunset

from . import config

EARTH_RADIUS_KM = 6371.0


@dataclass
class SamplePoint:
    name: str
    kind: str  # "path" or "canvas"
    distance_km: float
    lat: float
    lon: float


def sunset_info(day: date, lat: float = config.LAT, lon: float = config.LON):
    """Return (sunset datetime in local tz, sun azimuth in degrees at sunset)."""
    obs = Observer(latitude=lat, longitude=lon, elevation=0)
    ss = sunset(obs, day, tzinfo=config.TZ)
    return ss, azimuth(obs, ss)


def destination(lat: float, lon: float, bearing_deg: float, distance_km: float):
    p1, l1 = math.radians(lat), math.radians(lon)
    b = math.radians(bearing_deg)
    dr = distance_km / EARTH_RADIUS_KM
    p2 = math.asin(math.sin(p1) * math.cos(dr) + math.cos(p1) * math.sin(dr) * math.cos(b))
    l2 = l1 + math.atan2(
        math.sin(b) * math.sin(dr) * math.cos(p1),
        math.cos(dr) - math.sin(p1) * math.sin(p2),
    )
    return round(math.degrees(p2), 3), round(math.degrees(l2), 3)


def sample_points(sunset_azimuth: float) -> list[SamplePoint]:
    points = []
    for d in config.PATH_DISTANCES_KM:
        lat, lon = destination(config.LAT, config.LON, sunset_azimuth, d)
        points.append(SamplePoint(f"path_{d}", "path", d, lat, lon))
    for rel, d in config.CANVAS_OFFSETS:
        lat, lon = destination(config.LAT, config.LON, (sunset_azimuth + rel) % 360, d)
        points.append(SamplePoint(f"canvas_{rel % 360}", "canvas", d, lat, lon))
    return points


def cloud_lit_minutes(cloud_height_km: float, lat: float = config.LAT) -> float:
    """Approximate minutes after sunset that a cloud at this height stays sunlit.

    The cloud keeps receiving direct light until the sun's depression angle
    exceeds the angle subtended by the cloud's horizon dip, ~sqrt(2h/R).
    """
    dip_deg = math.degrees(math.sqrt(2 * cloud_height_km / EARTH_RADIUS_KM))
    sun_descent_deg_per_min = 0.25 * math.cos(math.radians(lat))
    return dip_deg / sun_descent_deg_per_min


def minutes_until(target: datetime, now: datetime) -> float:
    return (target - now).total_seconds() / 60
