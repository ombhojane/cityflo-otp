"""Tests over the specific messy cases in this week's export.

Each test names a real trip id or pattern from trips.csv, so a reviewer can
open the row and check the rule did what we claim.
"""

from datetime import datetime
from pathlib import Path

from cityflo_otp.parse import Trip, _normalise_arrival, load_trips

DATA = Path(__file__).resolve().parents[1] / "data"


def _load():
    return load_trips(DATA / "trips.csv")


def test_overall_clean_count():
    trips, rep = _load()
    assert rep.total_rows == 5292
    assert rep.clean == 5250
    assert len(trips) == 5250


def test_impossible_timestamp_dropped():
    # T1-00136 arrives at '08:60' -- not a real time. Must be dropped.
    _, rep = _load()
    ids = {d.trip_id for d in rep.dropped if d.reason == "unparseable_timestamp"}
    assert "T1-00136" in ids
    assert len([d for d in rep.dropped if d.reason == "unparseable_timestamp"]) == 24


def test_arrival_before_departure_dropped():
    # T1-00417 (R-04): arrival stamped before departure -> impossible runtime.
    _, rep = _load()
    ids = {d.trip_id for d in rep.dropped if d.reason == "arrival_before_departure"}
    assert "T1-00417" in ids
    assert len(ids) == 18


def test_tz_misconfig_is_fixed_not_dropped():
    # T1-02864 (R-23) is stamped +00:00. Face value => -332 min (absurd).
    # We correct it to IST and keep it as a normal trip.
    trips, rep = _load()
    assert "T1-02864" in rep.tz_corrected
    t = next(t for t in trips if t.trip_id == "T1-02864")
    assert t.tz_corrected is True
    assert -20 < t.lateness_min < 60   # back in a sane range after correction


def test_tz_correction_math():
    # +00:00 arrival 01:32 should read as 07:02 IST.
    arr = datetime(2026, 8, 3, 1, 32)
    fixed, changed = _normalise_arrival(arr, "+00:00")
    assert changed is True
    assert fixed == datetime(2026, 8, 3, 7, 2)
    # a correct device is left untouched
    same, changed2 = _normalise_arrival(arr, "+05:30")
    assert changed2 is False and same == arr


def test_no_true_duplicates():
    # The pairs that share an arrival minute are distinct scheduled trips, so
    # keying on content finds zero duplicates. Guards against over-dropping.
    _, rep = _load()
    assert rep.counts().get("duplicate", 0) == 0


def test_lateness_sign_convention():
    trips, _ = _load()
    t = next(t for t in trips if t.trip_id == "T1-00001")
    runtime = (t.arrival - t.departure).total_seconds() / 60
    assert t.lateness_min == round(runtime - t.scheduled_runtime_min, 1)
