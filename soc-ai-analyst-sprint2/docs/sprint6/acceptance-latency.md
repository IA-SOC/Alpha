# Acceptance-to-report latency with up to 50 alerts (#215)

Original non-functional target: a report in **5 minutes or less** for **up to 50 alerts**.

This document records what was measured, with the exact commands, and what was **not** measured.
Offline and live results are kept apart: only the offline numbers below exist so far.

## What is measured

`scripts/measure_acceptance_latency.py` starts one backend process (uvicorn, one worker, an isolated
SQLite database), submits a deterministic synthetic Wazuh case (about a quarter of the alerts carry
native MITRE data) with `POST /api/v1/cases`, and times the interval from the start of that request
until `GET .../investigation` returns the report. Admission alone is not the result: the interval
ends when the report can be read. The JSON output records the revision, whether the tree had
uncommitted changes, the environment, the configuration, every run and the duration of each agent
phase.

```
python scripts/measure_acceptance_latency.py --alerts 50 --runs 5 --output result.json
```

## Offline results (Gemini excluded)

Revision `46efd77`, clean tree. Windows 11 (10.0.26200), Python 3.14.7, 16 CPUs, one backend process.
No Gemini key: the model review is reported as `unavailable` and only the deterministic engine runs.
Five runs each; all five completed in every case.

| Alerts | Acceptance to report (median) | Min | Max | Target |
|---|---|---|---|---|
| 1 | 4.59 s | 4.57 s | 4.71 s | 300 s |
| 25 | 5.06 s | 5.04 s | 5.15 s | 300 s |
| 50 | **6.17 s** | 6.10 s | 6.27 s | 300 s |

Raw data: `acceptance-latency-offline-{1,25,50}-alerts.json` in this folder.

### Where the time goes (median per phase, ms)

| Phase | 1 alert | 25 alerts | 50 alerts |
|---|---|---|---|
| `recibir_validar` | 0 | 2 | 4 |
| `investigar_hipotesis` | 2659 | 2664 | 2669 |
| `cronologia_alcance` | 1327 | 1340 | 1340 |
| `consumir_ioc` | 0 | 0 | 0 |
| `generar_validar_reporte` | 299 | 375 | 669 |

- `investigar_hipotesis` (two MCP tool calls) and `cronologia_alcance` (one) cost the same with 1 or 50
  alerts: about 1.3 s per MCP tool call. Each call starts a Python process, so this is a **fixed
  start-up cost, not a cost of the data size**. Together they are about 4 s of the 6 s.
- Only report generation grows with the alert count (0.3 s to 0.7 s).
- About 1.5 s of a 50-alert run is outside the five phases (admission is about 50 ms). This was not
  attributed further.

## Result against the target

For up to 50 alerts the deterministic part takes about 6 s, far inside 300 s. This **does not**
establish the end-to-end figure with Gemini, because the model review runs inside the same
analysis.

## Not measured (needs an authorised bounded live run)

- **With Gemini.** Earlier measured answers took 30 to 80 s with full models and about 11 s with a
  lite model, so the live total is expected to stay well below 300 s, but that is an expectation, not
  a result. The model review is bounded by `LLM_TIMEOUT_SECONDS` (240 s recommended with two full
  models) and the analysis by a 300 s cap; the worst case with a timed-out model is therefore close
  to that cap, which is why the live number matters.
- A live run is `--live` (needs `GEMINI_API_KEY` in the environment). It prints its budget first:
  runs x models x (1 + `GEMINI_RETRY_ATTEMPTS`) requests at most, because a model that fails fast
  (HTTP 503) is retried. With the two default models and the default two retries one run may send up to
  6 requests (a 504 or an invalid answer moves on without repeating the model). An answered call is about
  11k to 14.5k tokens. Use one run per configuration and do not use client alerts.
- A run only counts when the analysis completed **and** the saved report was read back with an executive
  summary (`report_retrieved` in the JSON). A completed analysis whose report cannot be read is listed
  in `runs` but excluded from the median and from `within_target`.

## Remaining defects and bottlenecks (not changed here)

- A new MCP process per tool call is the main fixed cost. Keeping one session per run would remove
  most of the 4 s; that is outside this task and is not part of the deployment/container work either.
- The offline numbers come from one machine (16 CPUs). A slower runner would scale the fixed cost.
- This is one backend process with one analysis at a time; concurrent cases were not measured.
