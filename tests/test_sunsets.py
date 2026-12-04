from datetime import date, datetime, timedelta

import pytest

from sunsets import config, geometry, notify, predict, ratings, score


def test_sunset_azimuth_follows_seasons():
    _, winter = geometry.sunset_info(date(2026, 12, 21))
    _, summer = geometry.sunset_info(date(2026, 6, 21))
    assert 238 < winter < 246
    assert 294 < summer < 302


def test_sunset_time_is_local():
    ss, _ = geometry.sunset_info(date(2026, 12, 4))
    assert ss.tzinfo is not None
    assert (ss.hour, ss.minute // 10) == (16, 3)


def test_destination_point_heads_west():
    lat, lon = geometry.destination(config.LAT, config.LON, 270, 100)
    assert lat == pytest.approx(config.LAT, abs=0.05)
    assert lon < config.LON - 1


def test_sample_points_cover_path_and_canvas():
    pts = geometry.sample_points(243)
    assert [p.distance_km for p in pts if p.kind == "path"] == config.PATH_DISTANCES_KM
    assert sum(p.kind == "canvas" for p in pts) == len(config.CANVAS_OFFSETS)


def test_high_clouds_stay_lit_longer():
    assert geometry.cloud_lit_minutes(9) > geometry.cloud_lit_minutes(4.5) > geometry.cloud_lit_minutes(1.5)


BASE = dict(
    high_local=0.0, mid_local=0.0, low_local=0.0,
    clear_high=1.0, clear_mid=1.0, clear_low=1.0, low_near_band=0.0,
    rh_local=0.6, precip_now=0.0, precip_24h=0.0, aod=0.12, dust=10.0,
)


def feats(**kw):
    return {**BASE, **kw}


def test_high_clouds_with_clear_path_is_fiery():
    r = score.score_features(feats(high_local=0.6, mid_local=0.3))
    assert r["type"] == "fiery_high"
    assert r["score"] >= 6
    assert r["peak_offset_min"] > 0


def test_blocked_horizon_kills_the_show():
    r = score.score_features(feats(high_local=0.6, mid_local=0.3, clear_high=0.05, clear_mid=0.05, clear_low=0.05))
    assert r["score"] < 3


def test_clear_clean_sky():
    r = score.score_features(feats())
    assert r["type"] == "clean_clear"
    assert 3 <= r["score"] <= 5


def test_dusty_clear_sky_is_hazy_sun():
    r = score.score_features(feats(aod=0.8, dust=300))
    assert r["type"] == "hazy_sun"


def test_dust_lowers_fiery_score():
    clean = score.score_features(feats(high_local=0.6))["score"]
    dusty = score.score_features(feats(high_local=0.6, aod=0.9, dust=400))["score"]
    assert dusty < clean


def test_rain_at_sunset_suppresses_alternatives():
    r = score.score_features(feats(
        low_local=0.75, mid_local=0.6, clear_high=0.6, clear_mid=0.6, clear_low=0.36,
        low_near_band=0.5, precip_now=1.5,
    ))
    assert r["type"] not in ("rays", "clean_clear")
    assert r["score"] < 3


def test_evaluate_reports_confidence():
    good, bad = feats(high_local=0.7), feats(high_local=0.7, clear_high=0.0, clear_mid=0.0, clear_low=0.0)
    r = score.evaluate(good, {"a": good, "b": bad})
    assert r["confidence"] in ("medium", "low")
    r = score.evaluate(good, {"a": good, "b": good})
    assert r["confidence"] == "high"


ISSUE_BODY = """### Date

2026-12-04

### Rating

4 - Great: strong colour

### Type

Fiery high clouds

### Notes

_No response_"""


def test_parse_rating_issue():
    row = ratings.parse_issue_body(ISSUE_BODY)
    assert row == {"date": "2026-12-04", "rating": 4, "type": "Fiery high clouds", "notes": "", "source": "issue"}


def test_parse_rating_rejects_bad_date():
    with pytest.raises(ValueError):
        ratings.parse_issue_body(ISSUE_BODY.replace("2026-12-04", "yesterday"))


def rec(score_value, alert=None):
    return {
        "score": score_value, "alert": alert, "type_label": "Fiery high clouds", "confidence": "high",
        "sunset": "2026-12-04T16:35:46+02:00", "peak_time": "2026-12-04T16:44+02:00",
    }


def test_alert_when_score_reaches_threshold():
    assert notify.decide(rec(config.ALERT_THRESHOLD), []) == "good"
    assert notify.decide(rec(config.ALERT_THRESHOLD - 0.1), []) is None


def test_alert_not_repeated():
    assert notify.decide(rec(8.0), [rec(7.0, "good")]) is None


def test_cancel_after_big_drop_only_once():
    low = config.ALERT_THRESHOLD - config.ALERT_CANCEL_MARGIN - 0.1
    assert notify.decide(rec(low), [rec(7.0, "good")]) == "cancel"
    assert notify.decide(rec(low), [rec(7.0, "good"), rec(low, "cancel")]) is None
    assert notify.decide(rec(config.ALERT_THRESHOLD - 0.5), [rec(7.0, "good")]) is None


def test_alert_message_has_times():
    msg = notify.compose("good", rec(7.2))
    assert msg["title"] == "Sunset tonight: 7.2/10"
    assert "16:35" in msg["body"] and "16:44" in msg["body"]


def test_run_slots():
    ss = datetime(2026, 12, 4, 16, 36, tzinfo=config.TZ)
    assert predict.current_slot(ss - timedelta(minutes=100), ss) == "early"
    assert predict.current_slot(ss - timedelta(minutes=30), ss) == "late"
    assert predict.current_slot(ss - timedelta(minutes=200), ss) is None
    assert predict.current_slot(ss + timedelta(minutes=5), ss) is None
