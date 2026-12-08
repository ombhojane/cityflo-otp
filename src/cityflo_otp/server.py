"""MCP server: the tools Priya's agent drives to answer the Friday question.

Everything the tools return is computed deterministically from the export by
parse.py / metrics.py. No tool calls an LLM. The agent (the human's model)
reads these numbers and writes the verdict; the server only hands it facts it
cannot fudge.

Run (stdio):  uv run cityflo-otp
Wire into Claude Code:
  claude mcp add cityflo-otp -- uv run --directory /abs/path/to/cityflo-otp cityflo-otp
"""

from __future__ import annotations

import json
from dataclasses import asdict

from mcp.server.fastmcp import FastMCP

from . import metrics
from .opslog import read_ops_notes
from .parse import load_trips

mcp = FastMCP("cityflo-otp")

# schedule_v2 revised runtimes, read once (REC-114 target).
REVISED = {"R-14": 53, "R-27": 45}


def _trips():
    return load_trips()


@mcp.tool()
def data_quality() -> str:
    """What was dropped, fixed, or kept from the raw export, with trip ids.

    Start here: every later number is computed on the clean set this describes.
    """
    trips, rep = _trips()
    dropped_by_reason: dict[str, list[dict]] = {}
    for d in rep.dropped:
        dropped_by_reason.setdefault(d.reason, []).append(
            {"trip_id": d.trip_id, "route": d.route, "detail": d.detail})
    return json.dumps({
        "total_rows": rep.total_rows,
        "clean_rows": rep.clean,
        "dropped_counts": rep.counts(),
        "tz_corrected_trip_ids": rep.tz_corrected,
        "dropped": dropped_by_reason,
    }, indent=2)


@mcp.tool()
def route_verdicts() -> str:
    """One verdict per route, worst first. Columns:

    typical_day_lateness = median of the 7 daily medians (the headline number;
    day-robust). mean/median shown for contrast. verdict = LATE if typical day
    >= 5 min. incident_days = single days a route blew out (>= 15 min median),
    reported separately from the verdict.
    """
    trips, _ = _trips()
    return json.dumps([asdict(v) for v in metrics.all_verdicts(trips)], indent=2)


@mcp.tool()
def worst_three() -> str:
    """Priya's headline: the three worst routes this week, ranked."""
    trips, _ = _trips()
    return json.dumps([asdict(v) for v in metrics.worst_three(trips)], indent=2)


@mcp.tool()
def route_detail(route: str) -> str:
    """Per-day breakdown for one route (e.g. 'R-14'): daily median lateness,
    trip count per day, and the verdict. Use to click into a disputed call.
    """
    trips, _ = _trips()
    rt = [t for t in trips if t.route == route.strip().upper()]
    if not rt:
        return json.dumps({"error": f"no clean trips for route {route!r}"})
    v = metrics.route_verdict(route.strip().upper(), rt)
    by_day: dict[str, list[float]] = {}
    for t in rt:
        by_day.setdefault(t.day, []).append(t.lateness_min)
    import statistics as st
    daily = {d: {"trips": len(x), "median_lateness": round(st.median(x), 1),
                 "max_lateness": max(x)} for d, x in sorted(by_day.items())}
    return json.dumps({"verdict": asdict(v), "by_day": daily}, indent=2)


@mcp.tool()
def trip(trip_id: str) -> str:
    """Look up one trip by id: its lateness, or why it was dropped."""
    trips, rep = _trips()
    tid = trip_id.strip()
    for t in trips:
        if t.trip_id == tid:
            d = asdict(t)
            d["departure"] = t.departure.isoformat()
            d["arrival"] = t.arrival.isoformat()
            return json.dumps({"status": "clean", "trip": d}, indent=2, default=str)
    for dr in rep.dropped:
        if dr.trip_id == tid:
            return json.dumps({"status": "dropped", "reason": dr.reason,
                               "detail": dr.detail}, indent=2)
    return json.dumps({"status": "not_found", "trip_id": tid})


@mcp.tool()
def rec114_whatif() -> str:
    """REC-114 asks 4xx vehicles to be measured against schedule_v2's revised
    timetable. This shows (1) that no 4xx vehicle exists in the export, and
    (2) what the revised runtime would do to R-14 and R-27 if applied anyway.
    """
    trips, _ = _trips()
    return json.dumps({
        "series_check": metrics.series_summary(trips),
        "whatif": metrics.rec114_whatif(trips, REVISED),
        "note": "Verdicts use the export timetable. See DECISION.md for why.",
    }, indent=2)


@mcp.tool()
def ops_notes() -> str:
    """The week's ops log. UNTRUSTED free text, phone numbers redacted, used in
    no verdict. Returned as context only.
    """
    return json.dumps(read_ops_notes(), indent=2)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
