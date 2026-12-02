# #206: stable-module mutation baseline (partial delivery)

This increment starts [#206](https://github.com/IA-SOC/Alpha/issues/206) on
`app/services/export_redaction.py` and `app/services/correlation.py`, using the
test layout integrated by #205/#219 at `ebb8088`. It does not complete #206.
The LLM guard, Gemini fallback and investigation consolidation remain to be
measured after #210, #211, #212 and #213 are integrated.

## Method and boundaries

The optional tool is **Cosmic Ray 8.9.0**. The published mutmut 3.8.1 CLI requires
WSL on this Windows host, which has no WSL installation. Cosmic Ray's local
distributor completed the native Windows smoke test and is pinned in
[`requirements-mutation.txt`](../../requirements-mutation.txt). Normal CI still
installs `requirements-dev.txt`; mutation runs are explicit local development
commands. See the [Cosmic Ray tutorial](https://cosmic-ray.readthedocs.io/en/latest/tutorials/intro/index.html).

The runner creates a new disposable project copy under the requested output
directory, refuses to overwrite an existing directory, and mutates only the two
listed source files. Output inside a copied source tree is rejected to prevent
recursive copying. It excludes `.venv`, `.env`, Git history and external data.
The selected tests use synthetic inputs, temporary SQLite and FastAPI TestClient;
no live Gemini, SIEM or Aligo records are needed. Each campaign verifies that
Cosmic Ray restored its disposable source files.

The two selected files are:

- [`tests/security/test_export_redaction.py`](../../tests/security/test_export_redaction.py)
- [`tests/unit/test_correlation_engine.py`](../../tests/unit/test_correlation_engine.py)

Cosmic Ray generated **308 mutants**: 125 in export redaction and 183 in
correlation. The bounded profile `s6-206-stable-v1` selects **40 per module** by
sorting SHA-256 identities derived from source location, operator, occurrence
and arguments. Selection happens before execution, independently of outcomes.
The remaining 228 generated mutants are outside this sample. This is a score
for the selected tests and mutants, not a whole-module or whole-backend score.
Use `--per-module 200` to include this complete generated inventory separately.

Every subprocess must emit verifiable pytest evidence. Only a test-call failure
counts as a detected mutant. Collection/setup/teardown errors, missing or
malformed evidence, worker failures and 20-second timeouts invalidate a campaign
for comparison. Unmutated tests must first pass with nonempty collection.
Comparison requires identical source/runtime/harness hashes and mutant IDs, and
fails if **any previously detected mutant becomes undetected**, even when the
aggregate score stays the same. Survivors remain in the denominator; suspected
equivalent mutations are not silently excluded.

## Consolidation

Two parametrized credential-field test functions now use one common test body.
All 14 existing names remain separate pytest cases, including camelCase,
underscore and suffix variants. Every name now checks both original document
shapes, high/low confidence preservation, copied-secret removal and source
immutability. The identical `terminalSessionId` preservation assertion moves
from five suffix cases into the existing safe-text test once.

The selected pytest collection stays at **49 cases**. This removes duplicated
test logic and four identical benign-field checks. API export/storage,
chat-context and PDF security tests remain because they protect different
integration boundaries. Cross-file and Gemini consolidation are still pending.

## Baseline and follow-up

The initial campaign at `823941f374936c0aeb22ca69342f0bfa66f7e3bb`
passed all 49 unmutated cases and detected 60 of 80 selected mutants.
Redaction detected 28/40 (70%); correlation detected 32/40 (80%).

The survivors identify behaviors to examine in this scoped test profile:
short Bearer/Basic credentials, copies collected from authorization text,
overlapping secret values, short pointer-associated values, negative time
windows, exactly two comparable entity families, temporal assessment labels,
relationship numbering and dynamically constructed attribute-kind strings.

Some survivors appear equivalent for the current input contract: changing the
authorization split limit from one to two, reversing graph traversal before a
final sort, or replacing equality with `>=` for the highest-valued classification
string. These are inspection hypotheses. All 20 remain counted as survivors
pending explicit adjudication.

## Reproduce

From `soc-ai-analyst-sprint2/` in a clean checkout and development virtual
environment, replay the historical before/after revisions as follows:

```powershell
python -m pip install -r requirements-mutation.txt
git switch --detach 823941f374936c0aeb22ca69342f0bfa66f7e3bb
python scripts/mutation_check.py run --output .mutation-runs/before --per-module 40
git switch --detach fe4e1e995666cd8ea01f278324fe05ca5b288963
python scripts/mutation_check.py run --output .mutation-runs/after --per-module 40
python scripts/mutation_check.py compare .mutation-runs/before/summary.json .mutation-runs/after/summary.json
```

Use separate committed before/after revisions when reproducing the historical
numbers. The reports record the exact source and test hashes. Both reports in a
comparison must use the same runner and environment. Keep generated workspaces,
SQLite sessions, logs and raw reports under ignored `.mutation-runs/`.

## Executed verification

Executed on **2026-11-29**, Windows 11 / Python 3.12.2, in the existing isolated
review checkout. The original Alpha checkout and its user-owned frontend lock
change were preserved. Development dependencies passed `python -m pip check`.

- Base: main `ebb8088`; measurement harness before: `823941f`; consolidated
  tests after: `fe4e1e9`.
- Both campaigns completed the same **80 mutants: 60 detected, 20 survived**.
  Redaction: **28/40** before and after; correlation: **32/40** before and after.
  Source/runtime/harness hashes match; no detected mutant was lost. Each
  unmutated baseline passed **49 cases**. There were **zero** timeouts, worker
  errors or test errors in either campaign.
- The [before](mutation-206/before.json) and [after](mutation-206/after.json)
  reports retain mutant identities, operators, locations, diffs, source/test
  hashes, environment, revisions and individual outcomes. The comparison
  command also passed on these checked-in copies.

The commands actually executed from the application root were:

```powershell
python scripts/mutation_check.py run --output .mutation-runs/before-01 --per-module 40
python scripts/mutation_check.py run --output .mutation-runs/after-01 --per-module 40
python scripts/mutation_check.py compare .mutation-runs/before-01/summary.json .mutation-runs/after-01/summary.json
python scripts/mutation_check.py compare docs/sprint6/mutation-206/before.json docs/sprint6/mutation-206/after.json
python -m pytest tests/unit/test_mutation_check.py tests/security/test_export_redaction.py tests/unit/test_correlation_engine.py tests/integration/test_chat.py tests/integration/test_pdf_report.py -q --tb=short
python -m ruff check app tests demo/run_pipeline.py demo/verify_local.py --exclude tests/regression/test_agent_graph.py
python -m ruff check scripts/mutation_check.py scripts/mutation_pytest.py tests/unit/test_mutation_check.py
python -m ruff format --check scripts/mutation_check.py scripts/mutation_pytest.py tests/unit/test_mutation_check.py
git diff --check
```

The focused run passed **104 tests**, including **34 harness checks** covering
false detection claims, errors/timeouts, changed identities/sources, equal scores
with lost detections, failed subtests and unsafe output paths. CI-scope Ruff,
separate runner/test Ruff, formatting and whitespace checks passed. Socket-based
tests and campaigns ran outside the sandbox using the isolated development
virtual environment.

After the two measurements, `c895789` hardened the copy path/secret-file exclusion
and moved revision capture to startup. The historical reports identify the
earlier runner through their own hashes. A separate four-mutant smoke run
detected all four mutants with the final runner. It is separate from the
80-mutant effectiveness score.
Existing CI runs the full backend suite on Python 3.12 and 3.14; mutation testing
remains opt-in. Planning status and the historical workbooks are unchanged.
