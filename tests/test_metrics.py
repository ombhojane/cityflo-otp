"""Tests over the verdict logic: the day-robust metric, the worst-three
ranking, the incident flag, and the REC-114 what-if.
"""

from datetime import datetime, timedelta
from pathlib import Path

from cityflo_otp import metrics
from cityflo_otp.parse import Trip, load_trips

DATA = Path(__file__).resolve().parents[1] / "data"


def _load():
    return load_trips(DATA / "trips.csv")[0]


def _mk(route, day_offset, lateness, i=0):
    dep = datetime(2026, 8, 3) + timedelta(days=day_offset, minutes=i)
    arr = dep + timedelta(minutes=40 + lateness)
    return Trip(f"X{route}-{day_offset}-{i}", route, "01", dep, arr, 40,
                float(lateness), dep.strftime("%a %m-%d"))


def test_one_bad_day_does_not_make_a_route_late():
    # 6 clean days at 1 min, 1 day at 50 min. Mean is dragged up; the
    # typical-day metric ignores the single blowout.
    trips = []
    for d in range(6):
        trips += [_mk("R-X", d, 1, i) for i in range(10)]
    trips += [_mk("R-X", 6, 50, i) for i in range(10)]
    v = metrics.route_verdict("R-X", trips)
    assert v.typical_day_lateness == 1.0
    assert v.verdict == "ON TIME"
    assert v.incident_days == ["Sun 08-09"]   # day 6 flagged separately
    assert v.mean_lateness > 7                 # the floor would have lied


def test_consistently_late_route_is_late():
    trips = []
    for d in range(7):
        trips += [_mk("R-Y", d, 8, i) for i in range(10)]
    v = metrics.route_verdict("R-Y", trips)
    assert v.typical_day_lateness == 8.0
    assert v.verdict == "LATE"
    assert v.days_late == 7
    assert v.incident_days == []


def test_real_worst_three_is_r14_r26_r33():
    trips = _load()
    w = [v.route for v in metrics.worst_three(trips)]
    assert w == ["R-14", "R-26", "R-33"]


def test_r14_is_clearly_worst():
    trips = _load()
    r14 = metrics.route_verdict("R-14", [t for t in trips if t.route == "R-14"])
    assert r14.verdict == "LATE"
    assert r14.typical_day_lateness >= 8
    assert r14.days_late == 7
    assert r14.share_gt_tail > 0.2   # ~1 in 4 trips over 10 min late


def test_r35_is_an_incident_not_a_late_route():
    trips = _load()
    r35 = metrics.route_verdict("R-35", [t for t in trips if t.route == "R-35"])
    assert r35.verdict == "ON TIME"
    assert r35.typical_day_lateness <= 2
    assert r35.incident_days == ["Wed 08-05"]
    assert r35.mean_lateness > 7     # the mean alone would have mis-ranked it


def test_rec114_would_erase_the_worst_route():
    trips = _load()
    wf = metrics.rec114_whatif(trips, {"R-14": 53})["R-14"]
    assert wf["typical_day_lateness_export"] >= 8
    assert wf["typical_day_lateness_revised"] <= 0   # worst route -> "on time"


def test_no_4xx_vehicle_exists():
    trips = _load()
    s = metrics.series_summary(trips)
    assert s["any_4xx_match"] is False
    assert s["series_equals_route_number"] is True
