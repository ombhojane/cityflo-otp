"""Lateness metrics, verdicts, ranking, and the REC-114 what-if.

The one idea here: rank routes by a TYPICAL DAY, not a typical trip.

A mean (or even a route-wide median over all trips) lets one catastrophic day
crown a route. R-35 is ~50 min late on one waterlogged Wednesday and on time
the rest of the week; its all-trip mean is 8.1 but it is not a late route.

So the headline number is the *typical-day lateness* (TDL): take each day's
median trip lateness, then take the median of those 7 daily medians. One bad
day is one value out of seven and cannot move the median. That same bad day is
reported separately as an incident, because the riders who stood in the rain
still deserve the refund even though the route is sound.

All thresholds are parameters so the tool re-runs cleanly on next week's slice.
"""

from __future__ import annotations

import statistics as st
from dataclasses import dataclass

from .parse import Trip

LATE_MIN = 5.0        # a route is "late" if its typical day is >= this
INCIDENT_MIN = 15.0   # a single route-day at/above this is flagged as an incident
TAIL_MIN = 10.0       # a trip past this is one a rider notices / may be refunded


@dataclass
class RouteVerdict:
    route: str
    trips: int
    typical_day_lateness: float   # median of daily medians (the headline)
    mean_lateness: float          # the floor, shown for contrast
    median_lateness: float        # all-trip median, shown for contrast
    days_observed: int
    days_late: int                # daily median >= LATE_MIN
    share_gt_tail: float          # fraction of trips later than TAIL_MIN
    verdict: str                  # "LATE" or "ON TIME"
    incident_days: list[str]      # route-days at/above INCIDENT_MIN


def _daily_medians(trips: list[Trip]) -> dict[str, float]:
    by_day: dict[str, list[float]] = {}
    for t in trips:
        by_day.setdefault(t.day, []).append(t.lateness_min)
    return {d: st.median(v) for d, v in by_day.items()}


def route_verdict(route: str, trips: list[Trip],
                  late_min: float = LATE_MIN,
                  incident_min: float = INCIDENT_MIN,
                  tail_min: float = TAIL_MIN) -> RouteVerdict:
    lat = [t.lateness_min for t in trips]
    dm = _daily_medians(trips)
    tdl = st.median(sorted(dm.values()))
    return RouteVerdict(
        route=route,
        trips=len(trips),
        typical_day_lateness=round(tdl, 1),
        mean_lateness=round(st.mean(lat), 1),
        median_lateness=round(st.median(lat), 1),
        days_observed=len(dm),
        days_late=sum(1 for v in dm.values() if v >= late_min),
        share_gt_tail=round(sum(1 for x in lat if x > tail_min) / len(lat), 3),
        verdict="LATE" if tdl >= late_min else "ON TIME",
        incident_days=sorted(d for d, v in dm.items() if v >= incident_min),
    )


def all_verdicts(trips: list[Trip], **kw) -> list[RouteVerdict]:
    by_route: dict[str, list[Trip]] = {}
    for t in trips:
        by_route.setdefault(t.route, []).append(t)
    verdicts = [route_verdict(r, ts, **kw) for r, ts in by_route.items()]
    return sorted(verdicts, key=_rank_key)


def _rank_key(v: RouteVerdict) -> tuple:
    # Worst first. TDL is the rule; days-late then tail break genuine ties.
    return (-v.typical_day_lateness, -v.days_late, -v.share_gt_tail, v.route)


def worst_three(trips: list[Trip], **kw) -> list[RouteVerdict]:
    return all_verdicts(trips, **kw)[:3]


# ---- REC-114 what-if -------------------------------------------------------
# REC-114 says 4xx-series vehicles are measured against schedule_v2's revised
# runtime. Two facts make this a judgment call, not a lookup:
#   - No 4xx vehicle exists in the export (vehicle_series tops out at 40 and
#     equals the route number on every row), so the rule as literally written
#     matches zero trips.
#   - schedule_v2 only re-times R-14 (-> 53) and R-27 (-> 45, "no change").
#     R-14 is the single worst route; the revised runtime is long enough to
#     erase that. We compute the effect so Priya can see it, and keep the
#     verdict on the export timetable.

def rec114_whatif(trips: list[Trip], revised: dict[str, int]) -> dict:
    out = {}
    for route, new_runtime in revised.items():
        rt = [t for t in trips if t.route == route]
        if not rt:
            continue
        export_dm = _daily_medians(rt)
        # recompute lateness against the revised flat runtime
        rev_by_day: dict[str, list[float]] = {}
        for t in rt:
            actual_runtime = (t.arrival - t.departure).total_seconds() / 60.0
            rev_by_day.setdefault(t.day, []).append(actual_runtime - new_runtime)
        rev_dm = {d: st.median(v) for d, v in rev_by_day.items()}
        out[route] = {
            "revised_runtime_min": new_runtime,
            "typical_day_lateness_export": round(st.median(sorted(export_dm.values())), 1),
            "typical_day_lateness_revised": round(st.median(sorted(rev_dm.values())), 1),
        }
    return out


def series_summary(trips: list[Trip]) -> dict:
    """What vehicle_series actually contains, for the REC-114 4xx question.

    The export's vehicle_series is a two-digit value that equals the route
    number on every row (01..40). A '4xx' class cannot be expressed in two
    digits, and nothing here looks like one, so REC-114's 4xx selector matches
    no trip. We report the raw values rather than guess.
    """
    values = sorted({t.vehicle_series for t in trips})
    equals_route = all(t.vehicle_series == t.route.split("-")[-1] for t in trips)
    return {
        "distinct_series_values": values,
        "series_equals_route_number": equals_route,
        "any_4xx_match": False,
    }
