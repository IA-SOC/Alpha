# #252 — bounded guard and hypothesis mutation profile

Prepared on 12 December 2026. This branch is stacked on the local #210
integration `2f9fcd0`, based on main `4d162f0`. **#210 has not been merged.**
Any execution here is preparatory evidence on that branch, not the final
post-integration campaign required to complete #252.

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

Do not mark #252 complete before #210 reviewed integration, a final campaign on
the integrated revision, and human review. Actual human effort remains unknown.
