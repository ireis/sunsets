from pathlib import Path
from zoneinfo import ZoneInfo

NAME = "Tel Aviv"
LAT = 32.08
LON = 34.77
TZ = ZoneInfo("Asia/Jerusalem")

# Distances (km) sampled along the sunset azimuth, out over the sea.
PATH_DISTANCES_KM = [0, 25, 50, 100, 150, 200, 300, 400]
# Extra "canvas" points around the city (relative bearing to sunset azimuth, km).
CANVAS_OFFSETS = [(180, 30), (90, 30), (-90, 30)]

MODELS = ["ecmwf_ifs025", "icon_seamless", "gfs_seamless"]

# Minutes before sunset during which each scheduled run slot fires.
RUN_SLOTS = {
    "early": (55, 150),
    "late": (10, 55),
}

ALERT_THRESHOLD = 6.0
# After a "good" alert, send a follow-up if the score falls this far below the threshold.
ALERT_CANCEL_MARGIN = 1.5

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PREDICTIONS_FILE = DATA_DIR / "predictions.jsonl"
RATINGS_FILE = DATA_DIR / "ratings.csv"
SITE_SRC = ROOT / "site"
