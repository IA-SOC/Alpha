# #252 — bounded guard and hypothesis mutation profile

Originally prepared on 12 December 2026 against the local #210 integration
`2f9fcd0`, based on main `4d162f0`. That preparation is historical. PR #223
subsequently integrated #210 into main at `3ce6ae6`; the final campaign below
was repeated on 15 December against main `b7fbb74`. Human review of PR #275
and its integration remain pending.

## Selection and limits

`scripts/mutation_check.py run --profile s7-252-guard-hypotheses-v2`
keeps the original #206 profile as its default and adds these bounded targets:

| Module | Included functions |
| --- | --- |
| `core/llm_guard.py` | `check_model_output` |
| `agent/investigation.py` | `ordinal_confidence`, `_same_host_and_window`, `_hypothesis_order`, `build_attack_analysis`, `correlated_attack_analysis` |

The generated inventory is reported separately from candidates inside the AST
function ranges. Select the first ten candidate identities per module after
sorting SHA-256 identities; job order and random Cosmic Ray job IDs do not
affect selection. Fail if a function disappears or a target has no candidates.
Record all function ranges and test arguments so a changed selection cannot
be compared as if it were the same campaign.

Version 1 exposed one invalid generated mutation: identity
`025c7de747424bb7d085ee62f29f9be1fc126412c5c0bef03a5477eec04b0a71`,
`core/ReplaceBinaryOperator_Pow_RShift`, changes dictionary unpacking
`**confidence` to `>>confidence`. This is a syntax error, not an equivalent
application behavior. Version 2 records this exact exclusion and proves the
original module parses while the exact replacement fails `ast.parse`. A changed
identity/source or a syntactically valid replacement stops the campaign.
The excluded record remains in the report and the original failed v1 campaigns
remain checked in. This creates a **new selection**, never a repaired score for v1.

Twenty selected mutants, at most twenty seconds each, bound worker execution
to roughly 400 seconds plus baseline, generation and subprocess overhead.
Reserve ten minutes per campaign; stop and diagnose rather than enlarge the
sample if the harness fails. The CLI caps this profile at twenty per module;
the prepared campaign uses ten. No whole-repository mutation score or accuracy
claim is justified by this sample.

The pure test profile uses `tests/security/test_llm_security.py` and
`tests/unit/test_hypothesis_criteria.py`, excluding only the graph-backed
`test_unsupported_model_claim_cannot_rewrite_canonical_findings`. That integration
test remains in normal CI, not consolidated or deleted. Provenance internals,
other guard task paths and broad Gemini-fallback consolidation are outside this
increment. Inputs are synthetic; no live provider or customer data is needed.

## Reproduce and acceptance boundary

From the backend directory, in the declared development environment plus
`requirements-mutation.txt` (Cosmic Ray 8.9.0):

```powershell
python scripts/mutation_check.py run --profile s7-252-guard-hypotheses-v2 --per-module 10 --output .mutation-runs/s7-252-v2-before
# Inspect survivors; add regressions only for real behavioral gaps.
python scripts/mutation_check.py run --profile s7-252-guard-hypotheses-v2 --per-module 10 --output .mutation-runs/s7-252-v2-after
python scripts/mutation_check.py compare .mutation-runs/s7-252-v2-before/summary.json .mutation-runs/s7-252-v2-after/summary.json
```

Keep the runtime and selection unchanged across comparison. Record detected,
surviving, errored and timed-out identities separately. Harness failures are
not detected application mutants. Do not exclude suspected equivalent mutants
without an explicit adjudication. Test-source changes are reported separately.

## Executed preparation

Windows 11 10.0.26300, Python 3.12.2, Cosmic Ray 8.9.0 and main's declared
development dependencies. Application/runtime hashes, harness hashes, selection
metadata, test commands, platform and all twenty mutant identities match within
each before/after pair. Report revisions are captured before disposable copies
are created. Both v2 workspaces were copied and baselined before mutation runs;
the subsequent local branch switch does not alter either disposable workspace.

| Campaign | Revision | Unmutated tests | Detected | Survived | Non-verdicts |
| --- | --- | --- | --- | --- | --- |
| [v1 before](mutation-252/v1-before.json) | `a070f82` | 85 passed | 14 | 5 | 1 syntax-generation/runner error |
| [v1 after](mutation-252/v1-after.json) | `383d61a` | 95 passed | 19 | 0 | Same error |
| [v2 before](mutation-252/v2-before.json) | `2c83bc3` (`test/252-v2-before`) | 85 passed | 15 | 5 | 0 |
| [v2 after](mutation-252/v2-after.json) | `a6a5120` | 95 passed | 20 | 0 | 0 |

All campaigns generated 830 mutants; 285 were within the selected functions.
V2 explicitly excludes one proven syntax error, leaving 284 candidates and
selecting twenty. Do not compare v1 and v2 as the same sample. Both v1 runs
exited nonzero and strict comparison refused them; the error was never counted
as detection or removed from those twenty-record results. Both v2 runs and
strict comparison passed, with **zero lost detections** and no worker/test
errors or timeouts. Individual identities, diffs and exclusion proof are in
the linked reports, not just aggregate counts.

The five inspected survivors exposed missing length/blank-text boundaries,
same-host/time checks and analyst-mark explanations in the selected tests.
Ten new parameterized cases cover those behaviors without changing application
code. All five are detected afterward. No safe consolidation was justified:
the existing malformed-reference, claim, provenance, missing-field and API
scenarios exercise distinct boundaries and are retained.

Final focused command:

```powershell
python -m pytest tests/unit/test_mutation_check.py tests/unit/test_hypothesis_criteria.py tests/security/test_llm_security.py -k 'not test_unsupported_model_claim_cannot_rewrite_canonical_findings' -q --tb=short
python -m ruff check .
git diff --check 2f9fcd0
```

**134 passed, 1 explicitly deselected, 0.47 seconds**. Whole-backend Ruff and
whitespace checks passed. The runner's 39 integrity cases also passed separately.
These are synthetic preparation results, not model accuracy or a whole-program
mutation score. The profile's source/test hash evidence establishes what ran;
human effort is not inferred from elapsed time or planning hours.

## Current backend layout and PR dependency

The user authorized continued development and publication after the local
preparation. This branch now includes #210 head `2dc9b50` and current main
`441a674`, including the `backend/` directory rename. The two bounded mutation
target files are byte-identical to the recorded v2 source hashes; the original
campaign reports remain tied to their recorded revisions.

At relocation commit `524be6e`, from `backend/`, the same focused command passed
**134 tests, 1 explicitly deselected, 0.33 seconds**. Whole-backend Ruff passed.
Run commands above now start in `backend/`; historical paths in recorded
evidence are retained as execution history. The PR is stacked on #223 so its
diff contains the mutation profile/tests/evidence without duplicating the
hypothesis implementation in the review.

Those were the preparation gates. The following campaign satisfies the
post-#210 technical gate; reviewed integration of PR #275 remains required
before closing #252. Actual human effort remains unknown.

## Final campaign after #210 main integration — 15 December 2026

Merge `a9429311b5d86dc649688a63d5595a2cc6a8e03c` brings main
`b7fbb7417efcf372947573caca248b968f895720` into PR #275. Its only merge
conflict was `docs/TEST_MAP.md`: retain main's #184 fallback/smoke entries
and this branch's #252 mutation-runner entry. No production code changed
beyond importing the already merged main changes.

Environment: Windows 11 10.0.26300, Python 3.12.2, SQLite 3.43.1,
Cosmic Ray 8.9.0, pytest 9.2.0, Ruff 0.17.7, FastAPI 0.167.0,
uvicorn 0.56.0, LangGraph 1.3.2, google-genai 3.9.0, Pydantic 2.14.4
and MCP 2.3.0. `pip check` passed after synchronizing the existing review
environment to main's declared development requirements. No customer-data
opt-ins or live provider calls were enabled.

The before fixture is local commit `c066e2f9265ecbda9869d5b3a076e393c72fd107`,
parent `a942931`, with only these files restored from main `b7fbb74`:
`tests/security/test_llm_security.py` and
`tests/unit/test_hypothesis_criteria.py`. It removes precisely this PR's ten
parameterized regression cases. Reproduce it in a disposable checkout by
restoring those two files from `b7fbb74`; keep the runtime, runner, dependencies
and other tests unchanged. The after fixture is the unmodified `a942931` tree.
The before fixture is not part of the PR branch.

The after run was prepared first; a corrected before fixture was then committed
and run independently. Each runner copies and baselines its own disposable
workspace before mutation execution. The after output directory's original
`before` label is retained in the exact commands below; its baseline has 95
tests and its recorded revision/test hashes identify it as the after fixture.
No incomplete 95-test preparation was used as an 85-test baseline.

From `backend/`, with the existing interpreter (kept at its original path
after the directory rename):

```powershell
# After fixture: a942931, 95 tests. This directory name was retained as run.
../soc-ai-analyst-sprint2/.venv/Scripts/python.exe scripts/mutation_check.py run --profile s7-252-guard-hypotheses-v2 --per-module 10 --output .mutation-runs/final-main-b7fbb74-before
# Before fixture: c066e2f, main's two test files, 85 tests.
../soc-ai-analyst-sprint2/.venv/Scripts/python.exe scripts/mutation_check.py run --profile s7-252-guard-hypotheses-v2 --per-module 10 --output .mutation-runs/final-main-b7fbb74-before-verified
../soc-ai-analyst-sprint2/.venv/Scripts/python.exe scripts/mutation_check.py compare .mutation-runs/final-main-b7fbb74-before-verified/summary.json .mutation-runs/final-main-b7fbb74-before/summary.json
```

| Final campaign | Revision | Unmutated tests | Detected | Survived | Errors/timeouts |
| --- | --- | --- | --- | --- | --- |
| [Before](mutation-252/final-main-before.json) | `c066e2f` | 85 passed | 15 | 5 | 0 |
| [After](mutation-252/final-main-after.json) | `a942931` | 95 passed | 20 | 0 | 0 |

Strict comparison passed: the same twenty identities, selection, target hashes,
entire runtime hashes, harness hashes and environment; **zero lost detections**.
Both runs generated 830 mutations, with 285 in the function ranges and the same
one parser-proven syntax exclusion, leaving 284 candidates. Historical v1/v2
reports remain unchanged. No additional exclusions, test removals or production
behavior changes were introduced.

The existing focused runner/hypothesis/security command passed **134 tests,
one explicitly deselected, in 0.43 s**. Whole-backend `python -m ruff check .`,
`git diff --check` and the existing synthetic HTTP smoke passed. The smoke used
four synthetic alerts, one worker and temporary SQLite: references and
traceability validated, result `pending_review`, pipeline observation 4.759 s.
It is not a performance benchmark, live Gemini result or analyst approval.

PR #275 now targets main directly. The final full-backend suite and remote
frontend/e2e evidence are linked by the #253 handoff; this bounded campaign
does not establish agent accuracy or whole-program mutation effectiveness.
