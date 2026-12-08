"""Build the static site into _site/.

    python -m sunsets.site [--out _site]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from statistics import mean

from . import config, store

LAYERS = ("cloud_cover_low", "cloud_cover_mid", "cloud_cover_high")


def _cross_section(record: dict) -> list[dict]:
    """Model-averaged cloud layers for each path point, ordered by distance."""
    out = []
    for p in record["points"]:
        if p["kind"] != "path":
            continue
        row = {"distance_km": p["distance_km"], "lat": p["lat"], "lon": p["lon"]}
        for var in LAYERS:
            vals = [m[p["name"]][var] for m in record["clouds"].values()
                    if m.get(p["name"], {}).get(var) is not None]
            row[var.replace("cloud_cover_", "")] = round(mean(vals)) if vals else None
        out.append(row)
    return out


def _head_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=config.ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def build_data() -> dict:
    predictions = store.load_predictions()
    ratings = store.load_ratings()

    by_date: dict[str, dict] = {}
    for p in predictions:
        prev = by_date.get(p["date"])
        if prev is None or p["generated_at"] > prev["generated_at"]:
            by_date[p["date"]] = p

    history = []
    for day in sorted(set(by_date) | set(ratings)):
        p, r = by_date.get(day), ratings.get(day)
        history.append({
            "date": day,
            "score": p["score"] if p else None,
            "type_label": p["type_label"] if p else None,
            "rating": int(r["rating"]) if r and r.get("rating") else None,
            "rating_type": r.get("type") if r else None,
        })

    latest = None
    if by_date:
        rec = by_date[max(by_date)]
        latest = {k: rec[k] for k in (
            "date", "slot", "generated_at", "sunset", "azimuth", "peak_time", "score",
            "type", "type_label", "confidence", "spread", "model_scores", "features", "components",
        )}
        latest["cross_section"] = _cross_section(rec)

    return {
        "location": config.NAME,
        "repo": os.environ.get("GITHUB_REPOSITORY", ""),
        "commit": _head_commit(),
        "latest": latest,
        "history": history,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(config.ROOT / "_site"))
    args = parser.parse_args(argv)

    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(config.SITE_SRC, out)
    (out / "data.json").write_text(json.dumps(build_data(), indent=1))
    print(f"Site built in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
