from __future__ import annotations

import csv
import json
from pathlib import Path

from . import config

RATING_FIELDS = ["date", "rating", "type", "notes", "source"]


def load_predictions(path: Path = config.PREDICTIONS_FILE) -> list[dict]:
    if not path.exists():
        return []
    with path.open() as fh:
        return [json.loads(line) for line in fh if line.strip()]


def has_run(day: str, slot: str, path: Path = config.PREDICTIONS_FILE) -> bool:
    return any(p["date"] == day and p["slot"] == slot for p in load_predictions(path))


def append_prediction(record: dict, path: Path = config.PREDICTIONS_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        fh.write(json.dumps(record, separators=(",", ":")) + "\n")


def load_ratings(path: Path = config.RATINGS_FILE) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(newline="") as fh:
        return {row["date"]: row for row in csv.DictReader(fh)}


def upsert_rating(row: dict, path: Path = config.RATINGS_FILE) -> None:
    ratings = load_ratings(path)
    ratings[row["date"]] = {k: row.get(k, "") for k in RATING_FIELDS}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=RATING_FIELDS)
        writer.writeheader()
        for day in sorted(ratings):
            writer.writerow(ratings[day])
