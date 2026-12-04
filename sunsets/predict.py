"""Run tonight's prediction if we're in a scheduled window before sunset.

    python -m sunsets.predict            # scheduled mode: only runs inside a slot window
    python -m sunsets.predict --force    # run now regardless of time
    python -m sunsets.predict --dry-run  # print, don't store
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from datetime import datetime, timedelta

from . import config, features, fetch, geometry, notify, score, store


def current_slot(now: datetime, sunset: datetime) -> str | None:
    minutes = geometry.minutes_until(sunset, now)
    for slot, (lo, hi) in config.RUN_SLOTS.items():
        if lo <= minutes < hi:
            return slot
    return None


def build_prediction(now: datetime, slot: str) -> dict:
    day = now.astimezone(config.TZ).date()
    sunset, az = geometry.sunset_info(day)
    points = geometry.sample_points(az)

    clouds = fetch.fetch_clouds(points, sunset)
    air = fetch.fetch_air(points, sunset)

    per_model = {m: features.compute(rows, air, points) for m, rows in clouds.items()}
    mean_features = features.average(list(per_model.values()))
    result = score.evaluate(mean_features, per_model)

    peak = sunset + timedelta(minutes=result["peak_offset_min"])
    return {
        "date": day.isoformat(),
        "slot": slot,
        "generated_at": now.astimezone(config.TZ).isoformat(timespec="seconds"),
        "sunset": sunset.isoformat(timespec="seconds"),
        "azimuth": round(az, 1),
        "peak_time": peak.isoformat(timespec="minutes"),
        **result,
        "features": {k: round(v, 3) for k, v in mean_features.items()},
        "points": [asdict(p) for p in points],
        "clouds": clouds,
        "air": air,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="run now, ignoring slot windows")
    parser.add_argument("--dry-run", action="store_true", help="print the prediction, don't store it")
    args = parser.parse_args(argv)

    now = datetime.now(config.TZ)
    sunset, _ = geometry.sunset_info(now.date())
    slot = current_slot(now, sunset)

    if slot is None and not args.force:
        print(f"Outside run windows ({geometry.minutes_until(sunset, now):.0f} min to sunset); nothing to do.")
        return 0
    slot = slot or "manual"
    if not args.force and store.has_run(now.date().isoformat(), slot):
        print(f"Slot '{slot}' already recorded for today.")
        return 0

    try:
        record = build_prediction(now, slot)
    except Exception as exc:
        if os.environ.get("GITHUB_ACTIONS"):
            message = f"{type(exc).__name__}: {exc}".replace("\n", " ")
            print(f"::error title=Prediction failed::{message}")
        raise
    summary = {k: record[k] for k in ("date", "slot", "sunset", "score", "type_label", "confidence", "peak_time")}
    print(json.dumps(summary, indent=2))
    if not args.dry_run:
        earlier_today = [p for p in store.load_predictions() if p["date"] == record["date"]]
        notify.maybe_alert(record, earlier_today)
        store.append_prediction(record)
    return 0


if __name__ == "__main__":
    sys.exit(main())
