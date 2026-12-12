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
  result from the initial local preparation; main integration was still pending.
- No live calls or customer records are needed for deterministic tests.
- The initial preparation had no live budget. The subsequent authorization
  and bounded smoke are described below.
- Actual human effort is not inferred from the five-hour planning estimate.
- Publication was initially declined and subsequently authorized by the user.

## Continued delivery on current main

Main `441a674` renamed the application to `backend/`. This branch incorporates
that layout and reuses the original PR #251 commits, including head `9fc2291`,
without reimplementing its fix. The reviewer approved the corrected first-attempt
handling on that dependency. A reviewed merge of this branch can integrate the
policy together with that existing dependency while retaining its authorship.

The current focused fallback, smoke, guard and model-report selection passed
**59 tests in 62.43 seconds** on Windows/Python 3.12.2 using the declared main
dependencies. Whole-backend Ruff passed. New smoke regressions prove that one
synthetic investigation is used, no chat is called, caller secrets are omitted
from records, profile drift cannot increase the budget, and a provider failure
never produces a pass event. Those tests use doubles, not real Gemini.

The user authorized one real synthetic investigation, at most six provider
attempts total, a 240-second model-review deadline and 4,096 output tokens per
attempt. Input/thinking usage is included in the provider's returned usage
record when available; failed calls may not return usage, so do not report an
unknown total as zero. No customer records or extra chat turns are authorized.

From `backend/`, with `GEMINI_API_KEY` supplied through a local secret environment:

```powershell
python scripts/smoke_gemini.py --demo-policy
```

The opt-in mode loads public `.env.demo.example` settings, preserves the caller's
key, enforces the authorized profile budget before submitting a case and caps
generation output at 4,096. It uses one bundled attack fixture, one automatic
investigation and a temporary SQLite database. It records model/attempts,
status, latency and returned usage without copying alert payloads or the key.
The installed google-genai 3.7.0 SDK uses one transport attempt by default;
the application's two-model/two-retry loop therefore permits at most six
provider attempts. The original primary-only four-call smoke remains separate.

### Executed bounded live check

At implementation `f2a8075`, on 12 December 2026, the approved command passed
with one synthetic investigation and **one successful primary attempt**:
`gemini-3.6-flash`, 19,572 ms provider latency and 26,300 ms model-review latency.
Returned usage was **922 input + 446 output + 2,789 thinking = 4,157 total tokens**;
cached input was zero. No fallback, extra chat turn or customer record was used.
The result had a validated assessment and case-scoped references; the smoke's
pass event followed those checks. No additional live calls were made.

The [machine-readable execution record](issue-184-live-smoke.json) includes
revision, environment, profile/budget, command, attempts, status, latency and
returned usage. The local raw log is outside Git; the committed record contains
public settings and synthetic metadata, not the key or alert payloads.
This single observation does not establish reliability, model quality, labelled
accuracy or the full 50-alert latency target. Fallback/error/minimum-deadline
coverage remains the deterministic evidence above.

Human review of the selected policy and final main integration remain required.
