# Ethan — Sprint 7 technical handoff (#253)

Prepared on 12 December 2026. This is a **local, provisional handoff**, not
acceptance of the final integrated sprint. Remote main remains `4d162f0`.
The user declined branch publication; no remote changes or new PRs were made.
#262 Scrum documentation is omitted at the user's request.

## Deliveries and evidence

| Task | Local delivery | Verification | Remaining acceptance |
| --- | --- | --- | --- |
| [#210](https://github.com/IA-SOC/Alpha/issues/210), R6/R8, HY-08/09/10/15/16/18 | `feat/210-sprint7-integration`, implementation merge `2f9fcd0`, evidence `80c3012` | 873 passed, 4 skipped, 4 subtests; whole-backend Ruff; dependency and whitespace checks; real HTTP synthetic smoke | Current-diff human review and merge into main; prior #223 remains closed/unmerged |
| [#184](https://github.com/IA-SOC/Alpha/issues/184), US24 | `feat/184-sprint7-gemini-policy`, implementation/evidence `f615856`, local-only status clarified in a later doc commit | 30 fallback tests; 54 fallback/guard/report tests in local compatibility merge `cbbc026` with PR #251; Ruff | Reviewer agreement, integration of #251 and profile, bounded live synthetic check |
| [#252](https://github.com/IA-SOC/Alpha/issues/252), US28 | `feat/252-guard-hypothesis-mutations`, `1dd621c` | 134 focused checks passed; same twenty v2 mutants: 15 detected before, 20 after, zero lost detections/errors/timeouts | Final campaign after #210 merge; reviewed integration |
| [#253](https://github.com/IA-SOC/Alpha/issues/253) | This evidence index and reproducible handoff | Reuses the exact checks below and current remote CI | Identify final integrated main and rerun affected checks there; coordinate UI walkthrough with Isabella |

Local repositories:

- `D:/Repositorios/.reviews/issue-210-complete`: #210 and this handoff.
- `D:/Repositorios/.reviews/sprint7-delivery-2026-12-12`: #184 and #252 branches.
- `D:/Repositorios/Alpha`: original checkout, still `a53e0f0`; unrelated
  `frontend/package-lock.json` modification preserved.

The two repositories have independent `.git` directories. Branch names in this
document are local refs, not published GitHub branches. Do not merge #252 before
reviewed #210 integration; its branch includes that local dependency.

Review copies/patches are in `D:/Repositorios/outputs/sprint7-2026-12-12/`.
The #184 policy review copy remains readable while the second repository is
checked out on #252. Review the isolated branch diffs rather than combining
unrelated task changes into one acceptance decision.

#252 retains the initial v1 results (14 then 19 detections plus one invalid
generated mutation each time). Its v2 selection has a separately recorded,
parser-proven syntax exclusion and a new selected set; v1 and v2 are not
compared as the same sample. All four raw reports are committed with the
[profile record](../../../../sprint7-delivery-2026-12-12/soc-ai-analyst-sprint2/docs/sprint7/issue-252-mutation-profile.md).
The strict v2 comparison passes. This bounded sample does not measure agent
accuracy or whole-program mutation effectiveness; no tests were consolidated.

## Reproduce the verified #210 environment

Use Python 3.12, the current backend folder `soc-ai-analyst-sprint2/` and the
existing runbook. A fresh installation uses:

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

Executed environment: Windows 11 10.0.26300, Python 3.12.2, SQLite 3.43.1 and
declared development requirements. Exact versions, executed commands, results
and initial environment failures are in [#210 verification](issue-210-integration.md).
Full stdout/JUnit are outside Git in `.reviews/issue-210-sprint7-pytest.*`.
These are branch results, not newly executed main or Python 3.14 results.

The smoke starts a temporary backend on an unused localhost port, with one
worker and isolated SQLite. Four synthetic alerts passed intake, investigation,
report validation and source-pointer traceability; output is `pending_review`.
It does not approve the case. The full suite separately exercises human review,
JSON/PDF retrieval/export and restart behavior through the existing integration
and regression tests. No customer datasets or live Gemini requests were used.
The four skipped tests require explicitly supplied external local datasets.

## Configuration and UI verification

The runtime remains rules-only unless a provider is enabled. #184 retains
`gemini-3.6-flash`, `gemini-3.5-flash` fallback, `high` thinking, two retries and
the runtime 90-second deadline. Its explicit `.env.demo.example` selects 240 s;
lite is optional. Files must be loaded explicitly; the backend does not read
`.env` automatically. Real credentials stay in a local environment.

The existing `scripts/smoke_gemini.py` is a **separate** four-call primary-only
smoke: it overrides fallback/retry settings and uses 90 seconds. Do not claim
that running it validates the two-model 240-second profile. Before any live
check, agree the exact profile, logical/maximum provider attempts and token
budget with the team. Deterministic #184 tests already verify profile selection,
primary eligibility, fallback order and recorded model/error information.

Remote main `4d162f0` has successful
[backend Python 3.12/3.14 CI](https://github.com/IA-SOC/Alpha/actions/runs/48932417700)
and [frontend/e2e CI](https://github.com/IA-SOC/Alpha/actions/runs/48932417830).
These are main's runs, not CI for the new local branches. No new local frontend
installation/build was required for backend-only #210. Recheck frontend/e2e on
the eventual integrated PR and coordinate the final UI walkthrough; no message
has been sent to a teammate in this session.

## Dependency status, read from GitHub on 12 December

| Dependency | Current state | Implication |
| --- | --- | --- |
| [#211](https://github.com/IA-SOC/Alpha/issues/211) | Open; PR #226 open | Context tools exist, but investigation-flow wiring is not accepted as integrated |
| [#215](https://github.com/IA-SOC/Alpha/issues/215) | Open; offline harness PR #231 merged | Historical offline timing is available; no fresh full-provider latency acceptance here |
| [#240](https://github.com/IA-SOC/Alpha/issues/240) | Open; PR #251 open | Minimum attempt deadline remains a final integration dependency |
| [#241](https://github.com/IA-SOC/Alpha/issues/241) | Closed; PR #247 merged | e2e now runs in CI; inspect its final-head result |
| [#243](https://github.com/IA-SOC/Alpha/issues/243) | Closed; PR #250 merged | Preserve English confidence labels while integrating hypotheses |
| [#245](https://github.com/IA-SOC/Alpha/issues/245) | Open; client labels unavailable in recorded scope | No labelled client accuracy percentage can be claimed |
| [#216](https://github.com/IA-SOC/Alpha/issues/216) | Closed | Reuse its existing evidence as historical; this session did not repeat its live UI acceptance |

The [recorded #215 measurements](../sprint6/acceptance-latency.md) are tied to
revision `46efd77` and exclude Gemini. The new four-alert 5.942-second smoke is
neither a 50-alert benchmark nor proof of the five-minute target with a provider.
Multi-case load verification, containers and input limitations remain separately
tracked as #266, #265 and #264; do not imply they were delivered by this work.

## Final integration checklist

1. Review the concrete local diffs and authorize publication when appropriate.
2. Obtain current human review of #210, integrate it, and record the main SHA.
3. Integrate #251 and the reviewed #184 policy; agree a bounded live synthetic
   plan before execution. Provider failure remains a reported failure.
4. Repeat #252 on the integrated runtime with identical selected before/after
   identities and explicit non-verdict accounting; preserve distinct tests.
5. Run the affected regressions/lint and existing smoke at final main, inspect
   frontend/e2e CI, and update this index with actual results and limitations.

Preserve input v1.0, original values and IDs, resolvable evidence, the single
worker and human decision authority. Correlations, ATT&CK candidates, supplied
IoCs and provider scores do not establish an attack. No automatic response is
introduced. Recorded test durations and planning hours are not human effort.
