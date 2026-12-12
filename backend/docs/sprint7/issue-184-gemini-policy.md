# #184 — Sprint 7 Gemini policy

Prepared on 12 December 2026 against main `4d162f0`. The issue owner selected
this profile in the working chat. Francisco's coordination/review, reviewed
integration and a bounded live synthetic check remain pending.

| Setting | Runtime / `.env.example` | Explicit demo profile |
| --- | --- | --- |
| Primary | `gemini-3.6-flash` | Same |
| Fallback | `gemini-3.5-flash` | Same |
| Optional final fallback | `gemini-3.5-flash-lite`, opt in | Same |
| Thinking | `high` | Same |
| Retries | 2, within each model's share | Same |
| Total model-review deadline | 90 seconds | 240 seconds |

The larger demo deadline preserves time for two full models without making a
new global latency claim. Lite remains optional because speed and availability
do not establish equivalent opinion quality. Model names are retained project
configuration, not a fresh provider recommendation or availability statement.
The runtime remains deterministic unless a provider is explicitly enabled.

The existing #229 behavior remains: bounded per-model shares, immediate fallback
on 504/invalid output, recorded attempts and errors that never masquerade as a
successful model opinion. #240 / [PR #251](https://github.com/IA-SOC/Alpha/pull/251)
is a separate dependency for the minimum valid attempt deadline.

## Evidence and remaining acceptance

- Source: [issue #184](https://github.com/IA-SOC/Alpha/issues/184) and its
  [29 November comment](https://github.com/IA-SOC/Alpha/issues/184#issuecomment-7260524825).
  Their model availability and timings are historical observations.
- `.env.demo.example` is explicit configuration, not an automatically loaded file.
  Copy it locally without overwriting an existing secret file, then load its
  variables using the frontend runbook before starting one backend worker.
- Windows 11, Python 3.12.2, declared main development dependencies:
  `python -m pytest tests/unit/test_llm_fallback.py -q --tb=short` —
  **30 passed in 1.86 seconds** on main `4d162f0` plus this profile change.
  Three new cases cover default retention, two-model demo fallback and optional
  lite fallback. They verify the primary is attempted, the demo's initial
  120/80-second share, attempt order, final model and fallback explanation.
- `python -m ruff check .` and `git diff --check` passed. Existing tests were
  preserved; no repeated test scenarios were consolidated in this change.
- The first sandboxed run stalled on asyncio and was stopped; the successful
  run was outside the Windows socket-restricted sandbox with provider doubles.
- Compatibility checkout `test/184-with-251`, local merge `cbbc026`, combines
  profile implementation `22c2e8a`, current main and PR #251 head `9fc2291`.
  `python -m pytest tests/unit/test_llm_fallback.py
  tests/integration/test_model_review_report.py tests/integration/test_llm.py
  -q --tb=short` — **54 passed in 84.81 seconds**. Whole-backend Ruff and
  whitespace checks passed there too. This includes #251's controlled-clock
  tests for short budgets and a ticking clock never skipping an eligible
  primary, plus model-report and guard integration. It is a local compatibility
  result; #251 is not duplicated in this branch or claimed integrated into main.
- No live calls or customer records are needed for deterministic tests.
- No live budget has been authorized in this task. The final live synthetic
  smoke, final main integration and reviewer agreement remain pending.
- Actual human effort is not inferred from the five-hour planning estimate.
- Branch publication was declined in the working session. This is a local
  delivery, with no new remote PR, CI result or message to a teammate.
