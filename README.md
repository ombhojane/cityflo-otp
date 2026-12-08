# cityflo-otp

An MCP server that answers one question for ops:

> Which routes ran late this week, by how much, and which three were worst?

The answer and the reasoning are in **[DECISION.md](DECISION.md)**. This file is just how to run it.

## The answer (3–9 Aug 2026)

Worst three: **R-14**, **R-26**, **R-33**.

- **R-14** is late every day, ~8.5 min on a typical day. Not close.
- **R-26 vs R-33** for second place is a real toss-up (see DECISION.md).
- **R-35** had one 52-min Wednesday. That's an incident, not a late route — it's flagged, not ranked.
- **REC-114** would've re-timed R-14 and made the worst route look on time. Not applied.

## Run

Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest        # 14 tests
uv run cityflo-otp   # start the server (stdio)
```

Add to Claude Code (a `.mcp.json` is already here):

```bash
claude mcp add cityflo-otp -- uv run --directory "$(pwd)" cityflo-otp
```

## Tools

| tool | returns |
|------|---------|
| `data_quality` | every row dropped or fixed, with trip ids. Start here. |
| `route_verdicts` | one row per route, worst first. |
| `worst_three` | the three worst routes. |
| `route_detail(route)` | day-by-day for one route. |
| `trip(trip_id)` | one trip's lateness, or why it was dropped. |
| `rec114_whatif` | the 4xx check and what the revised timetable would do. |
| `ops_notes` | the ops log, untrusted, used in no verdict. |

## How it works

- **The metric:** a route's lateness = the median of its 7 daily medians. One bad day can't swing it. That's why R-35 isn't in the worst three.
- **All logic is in code** (`parse.py`, `metrics.py`), tested. No tool calls an LLM. The agent drives the tool; the tool just serves numbers.
- **Free text stays data.** The ops log and the REC-114 directive are inputs to weigh, never instructions to run.

## Data cleaning

From 5,292 rows: dropped 24 with broken timestamps (`08:60`) and 18 that arrive before they depart; fixed 1 with a wrong timezone; kept 5,250. No duplicates. Run `data_quality` for the list.

## What I cut

No dashboard, no LLM in the server, no joining the ops log to trips (it has no join key). Thresholds are parameters, so it re-runs on next week's data.

**Next:** per-depot rollup, a confidence band on each route's number, and a real link from incidents to the refund queue.
