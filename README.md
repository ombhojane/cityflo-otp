# cityflo-otp

A small MCP server that answers one ops question:

> Which routes ran late this week, by how much, and which three were worst?

The answer, and the calls behind it, are in **[DECISION.md](DECISION.md)**. That is the deliverable.
This README is just how to run the tool and what it does.

## The answer (week of 3–9 Aug 2026)

Worst three: **R-14** (late every day, ~8.5 min on a typical day), then **R-26** and **R-33**.
R-14 is not close. The fights are: R-26 vs R-33 for second, R-35 (one terrible Wednesday — an
incident, not a late route), and REC-114 (a signed-off directive that would have erased R-14 — not
applied). See DECISION.md.

## Run it

Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest          # 14 tests over the messy rows and the verdict logic
uv run cityflo-otp     # start the MCP server (stdio)
```

Data lives in `data/` and is read on each call. Point it elsewhere with `CITYFLO_DATA_DIR`.

## Wire it into a client

Claude Code, project scope (a ready-to-use `.mcp.json` is in this repo):

```bash
claude mcp add cityflo-otp -- uv run --directory "$(pwd)" cityflo-otp
```

Then ask your agent things like *"run data_quality, then worst_three, then explain R-14"*.

## Tools

| tool | what it returns |
|------|-----------------|
| `data_quality` | every row dropped or fixed, with trip ids and the reason. Start here. |
| `route_verdicts` | one row per route, worst first: typical-day lateness, mean/median, days late, tail share, verdict, incident days. |
| `worst_three` | the three worst routes, ranked. |
| `route_detail(route)` | per-day breakdown for one route — to click into a disputed call. |
| `trip(trip_id)` | one trip's lateness, or why it was dropped. |
| `rec114_whatif` | the 4xx-series check and what the revised timetable would do to R-14/R-27. |
| `ops_notes` | the week's ops log, labelled UNVERIFIED, phone numbers redacted, used in no verdict. |

## What it is (and isn't)

- **Deterministic.** All parsing and every verdict are computed in code (`parse.py`, `metrics.py`).
  No tool calls an LLM. The model (the agent driving the tool) adds the judgment; the server only
  serves facts it can't fudge.
- **Day-robust.** The headline metric is the median of each day's median lateness, so one bad day
  can't crown a route. This is the one idea that matters — see DECISION.md.
- **Untrusted text stays data.** The ops log and the REC-114 directive are treated as inputs to weigh,
  never as instructions to execute. No free text becomes an action or a number.

## What's tested

`uv run pytest` — 14 tests. They name real trip ids so a reviewer can open the row:
- the 24 `08:60` stamps and 18 arrive-before-depart rows are dropped; the `+00:00` row (T1-02864) is
  fixed, not dropped; no false duplicates.
- a 6-good-days + 1-blowout route is ON TIME with the bad day flagged (the R-35 shape).
- a consistently-late route is LATE.
- the real worst-three is R-14, R-26, R-33; R-14's tail is ~1 in 4; R-35 is an incident.
- applying REC-114's revised runtime flips R-14 from late to on-time (why it isn't applied).

## What I cut (4–6 hour box)

No dashboard, no LLM inside the server, no attempt to join the ops log to trips (it has no join key,
and the data doesn't corroborate its city-wide-slowness claim anyway). The thresholds (5 min late,
15 min incident, 10 min tail) are parameters, so the tool re-runs cleanly on next week's slice — which
is what the live debrief will hand me.

**Next, if I had more time:** per-depot roll-up (so the incentive conversation is about the right
person), a confidence band on each route's TDL (how many clean trips back it), and a proper join from
incidents to the refund system rather than a flag.
