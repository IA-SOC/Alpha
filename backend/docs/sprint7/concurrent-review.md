# Concurrent review of several open cases (#266)

The brief asks that the analyst interface supports concurrent review of multiple open
cases. This records a reproducible check against a real backend.

## How to run

From `backend/`, with the dev environment active:

```
python scripts/measure_concurrent_review.py --cases 5 10 --output result.json
```

It starts one uvicorn worker with an isolated SQLite database and no Gemini key, so no
tokens are spent. First one case of 10, 25 and 50 alerts runs alone as a reference.
Then each burst runs N synthetic Wazuh cases at the same time, mixing 10, 25 and 50
alerts and three simulated analysts. Every case goes through submit, automatic
investigation, reading the report, a per-finding review and close, and checks:

- a wrong `X-Analyst-Id` on an instruction gets 403;
- a stale revision gets 409, without starting a run;
- two analysts reviewing the same case at once end with exactly one 200 and one 409;
- the report mentions no other case of the burst;
- the findings (hypotheses, techniques, timeline length) match the same case run alone;
- the server log has no `database is locked` and no 5xx.

The exit code is 0 only if every check passes.

## Result on 12 December 2026

Revision `441a674` (main after the rename to `backend/`), Windows 11, Python 3.14.7,
16 CPUs, offline.

| Concurrent cases | All checks | Burst time | Time to report (min / median / max) |
|---|---|---|---|
| 1 (alone, 10/25/50 alerts) | pass | n/a | 5.5 s / 6.4 s / 8.2 s |
| 5 | pass | 28.9 s | 5.3 s / 18.3 s / 27.8 s |
| 10 | pass | 94.3 s | 6.0 s / 45.3 s / 87.4 s |
| 15 | pass | 153.0 s | 9.0 s / 75.1 s / 146.0 s |

No `database is locked`, no 5xx, no data mixed between cases, and every double review
ended with one 200 and one 409.

## What the numbers say

Investigations are processed one after another inside the single worker: the time to
report grows by roughly 9 to 10 seconds per extra case. With 15 cases at once the slowest
report still arrives in under the 300-second target, but around 30 cases submitted at the
same moment the last one would pass it. One MCP process per tool call is the known cost
(see `docs/sprint6/acceptance-latency.md`).

## Limits

- Offline only: a live run adds the Gemini time per case (25 to 33 s observed on
  8 December) and was not measured under load.
- One worker and SQLite, as designed. Several workers were not tested and are not claimed.
- The two-browser UI check is manual, recorded below.

## Two-browser UI check (13 December, offline)

Backend with auto-investigation and no Gemini, frontend from Vite. Each analyst signed in
from a different origin (`127.0.0.1:5173` and `localhost:5173`), so each had its own
browser session. Two copies of `examples/sprint2_demo.json`, UI266-A and UI266-B.

| Scenario | Result |
|---|---|
| Different cases: analyst-a reviews UI266-A while analyst-b has UI266-B open | pass: A's review saved (200), B's case stayed "Waiting for review" |
| Same case: both fill a review of UI266-B, analyst-a saves first, then analyst-b | pass: A gets 200, B gets 409 and sees "This investigation can no longer take a review. This run already has a review, maybe saved from another tab." |
| B recovers | pass: "Show the saved review" shows analyst-a's review; B's draft did not overwrite it |

Minor: after the 409, B's case list still showed UI266-B as "Waiting for review" until the
list reloads.
