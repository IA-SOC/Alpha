# #210 — Sprint 7 integration and fresh verification

Prepared on 12 December 2026. The previous PR #223 was closed without merging;
this local branch recovers its reviewed implementation and merges current main
`4d162f08251944dd65ff9a7839c0978c641167f1` at integration commit
`2f9fcd065ac7009212cb55dfd77a49d32c511dac`.

## Integration scope

Retain the [existing implementation policy](../sprint6/issue-210-completion.md)
and [original criteria](../sprint3/S3-US6-T01-hypothesis-criteria.md).
Francisco's [prior approval in PR #223](https://github.com/IA-SOC/Alpha/pull/223)
covered the native-source/copy-collapse and missing-field rubric. The review
submission is visible in PR #223's conversation; it is historical approval,
not approval of this new integration.

Resolve conflicts in `agent/investigation.py` and `agent/normalize.py` by
preserving #210's bounded counter-evidence, native provenance, cumulative
field deductions, alternatives/questions and global ranking. Keep main's
`confidence_word` translations for actions and executive summaries. Adapt
new code to main's expanded whole-backend Ruff scope; no provider, input
contract, report contract or frontend behavior is changed by this integration.
The tactic tie-breaker remains display order, not an inferred attack sequence.

## Commands and results

Windows 11, Python 3.12.2, SQLite 3.43.1. The separate checkout's virtual
environment was synchronized to `requirements-dev.txt`: Pydantic 2.14.4,
LangGraph 1.2.24, google-genai 3.7.0, ReportLab 5.1.3, httpx 0.29.0,
opentelemetry-api 1.45.3, pytest 9.2.0 and Ruff 0.17.6.
No client-data opt-ins were enabled. `LLM_PROVIDER=none` and
`PYTHONDONTWRITEBYTECODE=1` were set.

Commands from `soc-ai-analyst-sprint2/`, using `.venv/Scripts/python.exe`:

```powershell
python -m pip install -r requirements-dev.txt --timeout 120 --progress-bar off --disable-pip-version-check
python -m pip check
python -m pytest tests/unit/test_hypothesis_criteria.py tests/unit/test_language_investigation.py -q --tb=short
python -m pytest tests -q --tb=short --junitxml=../../issue-210-sprint7-pytest.xml
python -m ruff check .
python demo/verify_local.py
git diff --check origin/main
```

| Check | Result at `2f9fcd0` |
| --- | --- |
| Focused hypothesis/language logic | 69 passed in 0.23 seconds |
| Full backend suite | **873 passed, 4 skipped, 4 subtests passed**, 719.70 seconds |
| Whole-backend Ruff | Passed |
| Installed dependency consistency / whitespace | Passed |
| Real HTTP synthetic smoke, one worker / temporary SQLite | Passed: 4 alerts, valid references and traceability, pending human review, 5.942-second pipeline observation |

Full stdout and JUnit remain local at `.reviews/issue-210-sprint7-pytest.log`
and `.reviews/issue-210-sprint7-pytest.xml`. Smoke output remains ignored under
`demo/output/`; no bundled reports or static-demo files were regenerated.
The four skips require local Aligo sample/ZIP/prepared-dataset inputs. They are
not passing customer-data checks. The synthetic smoke timing excludes setup
and is not a 50-alert latency or concurrency result.

The dependency download first failed inside the sandbox, then timed out during
an external download; the recorded retry succeeded. The full suite and HTTP
smoke ran outside the Windows socket-restricted sandbox. No real model call,
external enrichment, client upload or original Alpha checkout edit occurred.

## Remaining acceptance

### Continuation after the backend rename

The user subsequently authorized publication and continued development toward
closure. Main `441a674` integrates the directory rename from PR #269. Merge
`323116b` relocates the #210 additions into `backend/`, including this record.
No analysis behavior was changed for the rename, and the existing virtual
environment stays at its original absolute path rather than being moved.

From `backend/`, using that interpreter, whole-backend Ruff passed. The focused
command covering hypothesis criteria, language, time windows, provenance/API,
direct-agent and report contracts passed **165 tests, 1 external-data skip**
in **53.58 seconds** at `323116b`. The earlier full-suite count above remains
tied to `2f9fcd0`; final-head full-suite/frontend/e2e results must come from the
reopened PR's CI. No customer-data opt-in or live model call was used for #210.

Fresh human review and integration into main remain necessary. Do not close
#210, claim full US6 acceptance or mark its dependent #252/#253 work complete
from these branch results alone.
