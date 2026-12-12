# #252 — bounded guard and hypothesis mutation profile

Prepared on 12 December 2026. This branch is stacked on the local #210
integration `2f9fcd0`, based on main `4d162f0`. **#210 has not been merged.**
Any execution here is preparatory evidence on that branch, not the final
post-integration campaign required to complete #252.

## Selection and limits

`scripts/mutation_check.py run --profile s7-252-guard-hypotheses-v1`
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
python scripts/mutation_check.py run --profile s7-252-guard-hypotheses-v1 --per-module 10 --output .mutation-runs/s7-252-before
# Inspect survivors; add regressions only for real behavioral gaps.
python scripts/mutation_check.py run --profile s7-252-guard-hypotheses-v1 --per-module 10 --output .mutation-runs/s7-252-after
python scripts/mutation_check.py compare .mutation-runs/s7-252-before/summary.json .mutation-runs/s7-252-after/summary.json
```

Keep the runtime and selection unchanged across comparison. Record detected,
surviving, errored and timed-out identities separately. Harness failures are
not detected application mutants. Do not exclude suspected equivalent mutants
without an explicit adjudication. Test-source changes are reported separately.

Pre-campaign checks on Windows/Python 3.12.2: whole-backend Ruff passed;
runner, pure hypothesis and security checks passed **123 tests**, with the
single graph-backed test explicitly deselected (0.48 seconds).
Campaign execution and survivor inspection are pending.

Do not mark #252 complete before #210 reviewed integration, a final campaign on
the integrated revision, and human review. Actual human effort remains unknown.
