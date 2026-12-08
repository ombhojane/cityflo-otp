"""Deterministic parsing and cleaning of the GPS trip export.

No model, no judgment lives here. Every row is kept, fixed, or dropped by a
rule a stranger can re-run. The cleaning decisions and their counts are the
first thing Priya should be able to click into, so this module also returns a
quality report listing exactly what it did and to which trip ids.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

IST = timedelta(hours=5, minutes=30)
_FMT = "%Y-%m-%d %H:%M"


def data_dir() -> Path:
    """Where the CSVs live. Override with CITYFLO_DATA_DIR."""
    env = os.environ.get("CITYFLO_DATA_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "data"


@dataclass
class Trip:
    trip_id: str
    route: str
    vehicle_series: str
    departure: datetime          # scheduled departure, IST wall-clock
    arrival: datetime            # actual arrival, normalised to IST
    scheduled_runtime_min: int
    lateness_min: float          # actual runtime - scheduled runtime
    day: str                     # e.g. "Wed 08-05"
    tz_corrected: bool = False   # True if we rewrote a bad tz_offset


@dataclass
class Dropped:
    trip_id: str
    route: str
    reason: str
    detail: str


@dataclass
class QualityReport:
    total_rows: int = 0
    clean: int = 0
    dropped: list[Dropped] = field(default_factory=list)
    tz_corrected: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for d in self.dropped:
            out[d.reason] = out.get(d.reason, 0) + 1
        return out


def _parse_dt(s: str) -> datetime | None:
    try:
        return datetime.strptime(s.strip(), _FMT)
    except (ValueError, AttributeError):
        return None


def _normalise_arrival(arr: datetime, tz_offset: str) -> tuple[datetime, bool]:
    """Devices should stamp +05:30. A few are misconfigured. We trust the
    wall-clock reading as a UTC-offset instant and re-express it in IST, so a
    +00:00 device reads as the IST time it really arrived. Returns (arr, fixed).
    """
    off = (tz_offset or "").strip()
    if off == "+05:30":
        return arr, False
    try:
        sign = 1 if off[0] == "+" else -1
        hh, mm = int(off[1:3]), int(off[4:6])
    except (ValueError, IndexError):
        # Unreadable offset: leave the instant alone, flag nothing special;
        # downstream runtime checks will drop it if it is nonsense.
        return arr, False
    device_off = sign * timedelta(hours=hh, minutes=mm)
    return arr - device_off + IST, True


def load_trips(path: Path | None = None) -> tuple[list[Trip], QualityReport]:
    """Return (clean trips, quality report).

    Drop rules, in order:
      1. unparseable_timestamp  - departure or arrival will not parse
                                  (e.g. the '08:60' stuck-unit rows).
      2. arrival_before_departure - runtime <= 0 after tz normalisation;
                                  physically impossible, a corrupt stamp.
      3. duplicate              - identical (route, dep, arr, sched runtime);
                                  a repeated emit. (In this week's export: none.)
    A misconfigured tz_offset is FIXED (not dropped) and recorded.
    """
    p = path or (data_dir() / "trips.csv")
    report = QualityReport()
    clean: list[Trip] = []
    seen: set[tuple] = set()

    with open(p, newline="") as fh:
        for row in csv.DictReader(fh):
            report.total_rows += 1
            tid = row["trip_id"].strip()
            route = row["route"].strip()
            dep = _parse_dt(row["scheduled_departure"])
            arr_raw = _parse_dt(row["actual_arrival"])
            if dep is None or arr_raw is None:
                report.dropped.append(Dropped(
                    tid, route, "unparseable_timestamp",
                    f"dep={row['scheduled_departure']!r} arr={row['actual_arrival']!r}"))
                continue

            arr, fixed = _normalise_arrival(arr_raw, row["tz_offset"])
            if fixed:
                report.tz_corrected.append(tid)

            runtime = (arr - dep).total_seconds() / 60.0
            if runtime <= 0:
                report.dropped.append(Dropped(
                    tid, route, "arrival_before_departure",
                    f"runtime={runtime:.0f}min tz={row['tz_offset'].strip()}"))
                continue

            try:
                sched = int(row["scheduled_runtime_min"])
            except ValueError:
                report.dropped.append(Dropped(
                    tid, route, "unparseable_timestamp",
                    f"scheduled_runtime_min={row['scheduled_runtime_min']!r}"))
                continue

            key = (route, row["scheduled_departure"].strip(),
                   row["actual_arrival"].strip(), sched)
            if key in seen:
                report.dropped.append(Dropped(tid, route, "duplicate", str(key)))
                continue
            seen.add(key)

            clean.append(Trip(
                trip_id=tid, route=route,
                vehicle_series=row["vehicle_series"].strip(),
                departure=dep, arrival=arr, scheduled_runtime_min=sched,
                lateness_min=round(runtime - sched, 1),
                day=dep.strftime("%a %m-%d"), tz_corrected=fixed,
            ))

    report.clean = len(clean)
    return clean, report
