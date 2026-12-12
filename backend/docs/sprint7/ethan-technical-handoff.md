# Sprint 7 technical handoff (#253)

This handoff links the development changes to their requirements, executed
checks and remaining integration gates. It covers main `441a674` and the exact
PR heads below on 12 December 2026. Final integrated-main acceptance is pending;
a passing feature branch does not close an unmet requirement.

## Delivery and acceptance map

| Task / criteria | Delivery | Executed evidence | Remaining gate |
| --- | --- | --- | --- |
| #210, R6/R8, HY-08/09/10/15/16/18 | [PR #223](https://github.com/IA-SOC/Alpha/pull/223), head `2dc9b50` | 873 passed, 4 skipped, 4 subtests on Python 3.12 and 3.14; frontend/e2e green; 165 focused local checks | Current human review and main integration |
| #184, US24 configuration | [PR #276](https://github.com/IA-SOC/Alpha/pull/276), head `02acfd3`; reuses original #251 commits | 800 passed, 3 skipped, 4 subtests on Python 3.12 and 3.14; frontend/e2e green; 59 focused local checks; authorized live synthetic check passed | Current policy review and main integration |
| #252, US28 mutation follow-up | [PR #275](https://github.com/IA-SOC/Alpha/pull/275), head `a264c67`, stacked on #223 | 888 passed, 4 skipped, 4 subtests on both CI interpreters; frontend/e2e green; bounded v2 sample 15/20 before, 20/20 after | Final campaign after reviewed #210 integration, then retarget/review/merge |
| #253, final development verification | This evidence index and reproducible runbook | Combined candidate `9e36cf5`: 903 passed, 4 external-data skips, 4 subtests; whole-backend Ruff and synthetic HTTP smoke passed | Final main SHA, affected checks/smoke on that SHA, CI inspection and UI walkthrough coordination |

Exact workflow URLs, job IDs, durations and head SHAs are in the
[machine-readable verification index](verification-index.json). Backend CI
includes whole-backend Ruff and the full suite. Frontend workflow jobs `checks`
and `e2e` were separately inspected and both succeeded for each listed PR head.
Skipped tests require external Aligo/Wazuh prepared-data inputs; their skips are
not passing customer-data evidence. No client records were uploaded or bundled.

The [combined candidate source](https://github.com/IA-SOC/Alpha/commit/9e36cf590a1d40fa31e6996e81ff57bdc7dcc425)
is published for reproduction; it is not merged main. On Windows/Python 3.12.2,
its full backend suite passed **903 tests, 4 skips and 4 subtests in 464.67 s**.
Whole-backend Ruff passed. The existing HTTP smoke passed with four synthetic
alerts, valid structure/references/traceability and pending human review;
pipeline observation was 3.431 s. No real model calls were made in these checks.
Exact heads, commands, environment, result counters and local stdout/JUnit
hashes are in [the candidate verification record](combined-candidate-verification.json).
Raw stdout/JUnit and ignored smoke output remain local; branch CI is separately
linked above. Final checks must still run on the actual merged-main revision.

## Implementation policy and source evidence

- **Hypotheses:** [implementation and verification](issue-210-integration.md),
  [native-origin/confidence policy](../sprint6/issue-210-completion.md) and
  [original HY criteria](../sprint3/S3-US6-T01-hypothesis-criteria.md). Copies and
  rule names do not establish independent corroboration; missing key fields
  produce explicit ordinal deductions. Counter-evidence is bounded by host/time.
  Alternatives/questions are case-scoped, and ranking is display order.
- **Gemini configuration:** [policy and bounded live evidence on PR #276](https://github.com/IA-SOC/Alpha/blob/feat/184-sprint7-gemini-policy/backend/docs/sprint7/issue-184-gemini-policy.md).
  The existing primary/full fallback and high thinking are retained; lite stays
  optional. Runtime deadline is 90 seconds, explicit demo deadline 240 seconds.
  #251's corrected minimum-attempt behavior is included through its original
  commits, preserving authorship rather than a separate implementation.
- **Mutation scope:** [profile and all four raw reports](issue-252-mutation-profile.md).
  V1 retains the original syntax-generation error. V2 is a new selection with
  one exact parser-proven exclusion, twenty stable selected identities and zero
  lost detections/errors/timeouts. Ten new cases close the inspected guard and
  counter-evidence test gaps. Distinct existing scenarios remain; no test
  consolidation was justified. This is a bounded sample, not agent accuracy or
  whole-program mutation effectiveness.

## Reproduce the backend checks

Use the existing backend/frontend READMEs. Current application directory:
`backend/`; Python 3.12 is the local runbook baseline and CI also exercises 3.14.
For a fresh environment, from `backend/`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:LLM_PROVIDER = 'none'
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest tests -q --tb=short
.\.venv\Scripts\python.exe demo/verify_local.py
```

Executed local environment: Windows 11 10.0.26300, Python 3.12.2, SQLite 3.43.1,
and the declared development requirements. The existing interpreter was kept
at its original absolute location after the rename; moving a venv is not a
supported setup step. A fresh checkout creates its venv in `backend/`.
API/TestClient/local-MCP checks were run outside the Windows socket-restricted
sandbox. Tests use temporary databases; real HTTP smoke uses an unused localhost
port, one backend worker and isolated SQLite. Its outputs remain ignored under
`demo/output/`. Bundled reports and the static demo were not regenerated.

The HTTP smoke validates intake, investigation, report structure, evidence
pointers and `pending_review`; it does not approve a case. The suite separately
exercises human decisions, JSON/PDF retrieval/export and SQLite reopening.
Preserve these boundaries when repeating the final checks on merged main.

## Gemini live verification and budget

The owner authorized one synthetic investigation, at most six provider attempts,
a 240-second review deadline and 4,096 output tokens per attempt. At `f2a8075`,
`python scripts/smoke_gemini.py --demo-policy` passed with one
`gemini-3.6-flash` attempt: 19.572 s provider latency, 26.300 s model-review
latency, and **4,157 total tokens** (922 input, 446 output, 2,789 thinking).
The assessment and case references validated. No fallback, client data or extra
chat turn was used. The machine-readable record is on
[PR #276](https://github.com/IA-SOC/Alpha/blob/feat/184-sprint7-gemini-policy/backend/docs/sprint7/issue-184-live-smoke.json).
No further live requests are needed for this handoff.

The opt-in mode loads public `.env.demo.example` settings while preserving the
caller's key. Files are loaded explicitly; the backend does not automatically
read `.env`. Keep real credentials only in a local secret environment. The
original four-call primary-only smoke is a separate mode and does not validate
the two-model demo policy by itself. Deterministic tests cover fallback,
minimum-deadline handling and error reporting; the single live observation does
not establish availability, accuracy or the five-minute/50-alert target.

## External dependencies and limits

| Dependency | Recorded state | Consequence |
| --- | --- | --- |
| #211 / PR #226 | Open | Stored read-only MCP tools exist; investigation-flow wiring is not accepted as integrated |
| #215 / PR #231 | Issue open; offline harness merged | [Recorded offline timing](../sprint6/acceptance-latency.md) is tied to `46efd77`; no new live 50-alert benchmark here |
| #240 / PR #251 | Original fix reused by #276 | Retain attempt history, minimum deadlines and eligible-primary regression checks through final integration |
| #241 / PR #247 | Closed/merged | Existing e2e now runs in CI; inspect the final integration run |
| #243 / PR #250 | Closed/merged | Preserve English confidence labels when integrating #210 |
| #245 | Open; labelled client outcomes unavailable in recorded scope | No labelled client accuracy percentage can be claimed |
| #216 | Closed | Existing UI/live-chat evidence remains historical; this session did not repeat live multi-turn chat |

Containers (#265), multi-case load verification (#266), input limits (#264) and
client integration scope (#267) are separate work. The new live smoke is one
synthetic case, and earlier four-alert/offline measurements do not establish
those requirements. Use one worker. Original values/IDs, input v1.0, resolvable
evidence and human authority remain intact. Correlations, ATT&CK candidates,
provider scores and model opinions do not establish an attack; no automatic
response is introduced.

## Gates before closing #253

1. Obtain current human review and merge #223 and #276; record actual main SHAs.
2. Repeat #252's bounded before/after campaign on the integrated runtime, retain
   individual identities/errors, retarget #275 to main and integrate reviewed work.
3. Record the final main SHA and PRs. Run affected regressions, existing CI lint
   scope and synthetic smoke there; inspect frontend/e2e results on that revision.
4. Coordinate the final synthetic UI walkthrough with Isabella using the existing
   frontend runbook; retain any missing external acceptance explicitly.
5. Replace the provisional candidate row with actual integrated-main evidence.
   Keep implementation, automated checks and human acceptance separate. Actual
   human effort is not inferred from planning hours or automated run durations.
