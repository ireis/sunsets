"""Parse a GitHub issue-form rating and store it.

    ISSUE_BODY="..." python -m sunsets.ratings
"""
from __future__ import annotations

import os
import re
import sys
from datetime import date

from . import store

FIELDS = {"Date": "date", "Rating": "rating", "Type": "type", "Notes": "notes"}
EMPTY = "_No response_"


def parse_issue_body(body: str) -> dict:
    sections = re.split(r"^###\s+", body, flags=re.MULTILINE)
    out = {}
    for section in sections:
        if not section.strip():
            continue
        heading, _, value = section.partition("\n")
        key = FIELDS.get(heading.strip())
        value = value.strip()
        if key and value != EMPTY:
            out[key] = value

    day = date.fromisoformat(out.get("date", ""))
    rating = int(re.match(r"\s*(\d)", out.get("rating", "")).group(1))
    if not 1 <= rating <= 5:
        raise ValueError(f"rating out of range: {rating}")
    return {
        "date": day.isoformat(),
        "rating": rating,
        "type": out.get("type", ""),
        "notes": " ".join(out.get("notes", "").split()),
        "source": "issue",
    }


def main() -> int:
    body = os.environ.get("ISSUE_BODY", "")
    try:
        row = parse_issue_body(body)
    except (ValueError, AttributeError) as exc:
        print(f"Could not parse rating: {exc}", file=sys.stderr)
        return 1
    store.upsert_rating(row)
    print(f"Stored rating {row['rating']} for {row['date']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
