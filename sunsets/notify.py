"""Push alerts via ntfy.sh when tonight's sunset looks good.

    NTFY_TOPIC=... python -m sunsets.notify --test   # send a test notification
"""
from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from datetime import datetime

from . import config


def _page_url() -> str | None:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo:
        return None
    owner, name = repo.split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}/"


def _hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H:%M")


def decide(record: dict, earlier_today: list[dict]) -> str | None:
    """Return "good", "cancel" or None for this run."""
    sent = {p.get("alert") for p in earlier_today}
    if "good" not in sent:
        return "good" if record["score"] >= config.ALERT_THRESHOLD else None
    if "cancel" not in sent and record["score"] < config.ALERT_THRESHOLD - config.ALERT_CANCEL_MARGIN:
        return "cancel"
    return None


def compose(kind: str, record: dict) -> dict:
    if kind == "good":
        return {
            "title": f"Sunset tonight: {record['score']}/10",
            "body": (
                f"{record['type_label']}. Sunset {_hhmm(record['sunset'])}, "
                f"best around {_hhmm(record['peak_time'])}. Confidence: {record['confidence']}."
            ),
            "priority": "high",
            "tags": "city_sunset",
        }
    return {
        "title": "Sunset update: probably not",
        "body": f"Latest forecast dropped to {record['score']}/10 ({record['type_label']}).",
        "priority": "default",
        "tags": "cloud",
    }


def send(message: dict, topic: str | None = None) -> None:
    topic = topic or os.environ["NTFY_TOPIC"]
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    headers = {"Title": message["title"], "Priority": message["priority"], "Tags": message["tags"]}
    url = _page_url()
    if url:
        headers["Click"] = url
    req = urllib.request.Request(
        f"{server}/{topic}", data=message["body"].encode(), headers=headers, method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        resp.read()


def maybe_alert(record: dict, earlier_today: list[dict]) -> None:
    """Send an alert if warranted and mark it on the record. Never raises."""
    if not os.environ.get("NTFY_TOPIC"):
        return
    kind = decide(record, earlier_today)
    if not kind:
        return
    try:
        send(compose(kind, record))
        record["alert"] = kind
        print(f"Sent '{kind}' alert")
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::warning title=Alert not sent::{message}")
        print(f"Alert not sent: {message}", file=sys.stderr)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="send a test notification")
    args = parser.parse_args(argv)
    if not args.test:
        parser.print_help()
        return 0
    send({
        "title": "Sunset alerts are set up",
        "body": f"You'll get a notification when the forecast is {config.ALERT_THRESHOLD}/10 or better.",
        "priority": "default",
        "tags": "city_sunset",
    })
    print("Test notification sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
