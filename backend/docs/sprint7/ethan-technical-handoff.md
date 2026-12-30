# Sprint 7 technical handoff (#253)

Updated 15 December 2026. This is the **post-main review candidate**, based on
main `b7fbb74`, with #210/#184/#211 already integrated. It records completed
technical checks and the remaining review/integration gates separately.
It is not final merged-main acceptance and does not close #253.

## Current delivery and evidence

| Task | Current delivery | Verification and remaining gate |
| --- | --- | --- |
| #210, R6/R8, HY-08/09/10/15/16/18 | [PR #223](https://github.com/IA-SOC/Alpha/pull/223), merged into main at `3ce6ae6` | Native provenance/copy collapse, missing-field deductions, bounded counter-evidence and global display ordering are integrated. Broader US6 acceptance is not inferred. |
| #184 / #240, US24 policy | [PR #276](https://github.com/IA-SOC/Alpha/pull/276), merged at `9e330e0` | Main retains the original #251 fix, explicit 240-second demo profile, 90-second runtime default and bounded attempts. |
| #211, US18 context | [PR #226](https://github.com/IA-SOC/Alpha/pull/226), merged at `146744f` | Bounded read-only stored context is wired into the investigation; no live SIEM integration is claimed. |
| #252, US28 mutation follow-up | [PR #275](https://github.com/IA-SOC/Alpha/pull/275), head `7a22f3d`, base main | Main conflict resolved. Post-main campaign: 15/20 before, 20/20 after, same identities/runtime/harness and zero lost detections/errors/timeouts. Review and merge remain pending. |
| #253, technical handoff | [PR #277](https://github.com/IA-SOC/Alpha/pull/277), based on #275 | Current candidate checked below. Final merged-main checks and human UI acceptance remain pending. |

[Current machine-readable record](current-review-verification.json) includes
commands, revisions, runtime identity, environment, mutation comparison,
stdout/JUnit hashes and current-head #275 CI/job URLs. The
[verification index](verification-index.json) retains the 12 December branch
results as explicitly historical and links this current record.

The full backend suite ran against `a942931`, the merge of current main into
the mutation branch. Head `7a22f3d` adds documentation/raw mutation reports only.
This handoff branch has identical runtime, scripts, dependencies and tests,
verified with `git diff --exit-code a942931 --` over those paths.

## Executed current-candidate checks

Windows 11 10.0.26300, Python 3.12.2, SQLite 3.43.1, main's declared development
dependencies and Cosmic Ray 8.9.0. Gemini and customer-data opt-ins were disabled.

| Check | Result |
| --- | --- |
| Full backend suite | 917 passed, 4 skipped, 4 subtests passed in 584.77s (0:09:44) |
| Focused runner/hypothesis/security checks | 134 passed, one explicitly deselected, 0.43 s |
| Whole-backend Ruff | Passed |
| Dependency consistency / whitespace | Passed |
| Real HTTP synthetic smoke | Passed: four alerts, valid references/traceability, `pending_review`, 4.759-second pipeline observation |
| Final bounded mutation comparison | Same twenty identities; 15 detected before, 20 after; no lost detections/errors/timeouts |
| PR #275 backend Python 3.12/3.14 | Passed |
| PR #275 frontend checks / e2e | Passed |

[Backend CI](https://github.com/IA-SOC/Alpha/actions/runs/49695910911) and
[frontend/e2e CI](https://github.com/IA-SOC/Alpha/actions/runs/49695911115) apply to
#275 head `7a22f3d`. PR #277's own checks are available on its Checks tab.
Do not substitute candidate results for the final merged-main revision.

The HTTP smoke validates structure, evidence pointers and pending review.
It does not approve a case. Full-suite review, export, persistence and
isolation checks are automated evidence; they do not replace human UI acceptance.
Synthetic smoke timing is not a 50-alert live-provider benchmark.

## Reproduce

Use the backend/frontend READMEs. From `backend/`, in a fresh Python 3.12
development environment (CI also covers 3.14):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:LLM_PROVIDER = 'none'
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -u -m pytest tests -q --tb=short
.\.venv\Scripts\python.exe demo/verify_local.py
```

The executed review checkout kept its venv at its original pre-rename path
`../soc-ai-analyst-sprint2/.venv/Scripts/python.exe`; it was synchronized to
current requirements instead of moved. API/MCP checks ran outside the Windows
socket-restricted sandbox, with temporary SQLite and one backend worker.
The exact JUnit command and log hashes are in the current record; local raw logs
remain under `D:/Repositorios/outputs/project-review-2026-12-15/`.

For the final before/after fixture reconstruction, exact actual commands and raw
individual outcomes, use the [#252 method](issue-252-mutation-profile.md).
All original v1/v2 reports remain intact, including the parser-proven invalid
syntax mutation. This sample does not measure agent accuracy.

## Policy, live evidence and historical results

- Hypotheses: [integration](issue-210-integration.md),
  [rubric](../sprint6/issue-210-completion.md) and
  [HY criteria](../sprint3/S3-US6-T01-hypothesis-criteria.md).
  Copies, rule names, correlations, ATT&CK candidates and provider scores do not
  establish an attack. Ranking is display order, not an inferred sequence.
- Gemini: [policy](issue-184-gemini-policy.md) and
  [authorized 12 December live record](issue-184-live-smoke.json). That
  historical one-case smoke used one attempt and 4,157 total tokens; it is
  distinct from this execution, which made **zero live model calls**.
- The [12 December combined-candidate record](combined-candidate-verification.json)
  remains historical at `9e36cf5`; its old counts and dependencies are not the
  current main result. Actual human effort is not inferred from test duration.

## External requirements and remaining limits

| Item | Current state and boundary |
| --- | --- |
| #215 | Closed with a 15 December offline 50-alert measurement on main `9e330e0`: five runs, median 7.12 s. [Recorded evidence](https://github.com/IA-SOC/Alpha/issues/215#issuecomment-7747622033). No recorded live 50-alert measurement. |
| #245 | Closed because client labels were unavailable. [Closure rationale](https://github.com/IA-SOC/Alpha/issues/245#issuecomment-7683648501). No labelled Aligo accuracy percentage is justified. |
| #266 / #274 | Integrated offline load and two-browser review checks; [method and results](concurrent-review.md). One worker, at most fifteen simultaneous cases tested; investigations serialize. |
| #239 / #241 / #243 | English-review fix, CI e2e and confidence translations are integrated; retain them in final verification. |
| #264 / #265 / #267 | Supported-input limits, containers and client integration scope remain open separate work. Derived IDs in #273 do not prove useful firewall analysis or live SIEM/n8n operation. |
| #216 / human UI review | Existing team UI evidence is historical. Current automated e2e is green; this execution did not repeat a manual live multi-turn walkthrough. |
| Demo provider quota | #281 records exhausted quota on 15 December; no new calls were made. Use synthetic deterministic cases when quota is unavailable. |

Preserve FastAPI, SQLite, LangGraph, local MCP, input v1.0, original source values
and resolvable evidence. Keep one worker and analyst authority; no automatic
response actions. Customer records and credentials remain outside public evidence.

## Review and merge order

1. Roberto (`@Antoniazog493`) reviews #275; merge it only after the required
   approval and checks. Its former #210/main-conflict and final-campaign blockers
   are resolved.
2. Keep #277 based on #275 while reviewing its documentation-only diff.
   After #275 merges, retarget #277 to main and inspect the resulting diff/checks.
3. Record the actual merged-main revision, inspect its backend/frontend/e2e CI
   and repeat the affected smoke there. Current candidate checks are already
   recorded and must retain their original revision.
4. Coordinate the final human UI acceptance with the team; keep missing external
   evidence explicit. Close #253 only when its actual acceptance gates are met.
