# US18 stored-context investigation verification

## Revision and environment

- Implementation revision: `bf0dc3eada826856aca1dcd24ccd72a806566487`
- Environment: macOS 27.2.1 arm64, Python 3.12.15
- Pinned tools: FastAPI 0.162.5, LangGraph 1.2.21, MCP 2.3.0, pytest 9.2.0,
  Ruff 0.17.6
- Test configuration used `LLM_PROVIDER=none`; no live provider call was made.

## Checks

- `cd soc-ai-analyst-sprint2 && .venv/bin/python -m pytest -q tests/integration/test_stored_context.py tests/integration/test_context_store.py tests/integration/test_context_import.py tests/integration/test_automatic_investigation.py tests/integration/test_report_contract.py tests/unit/test_report_formatter.py`
  - **102 passed** in 29.16 seconds.
- `cd soc-ai-analyst-sprint2 && .venv/bin/python -m pytest -q`
  - **717 passed, 3 skipped, 4 subtests passed** in 135.58 seconds.
  - Skips require local customer/prepared datasets (`ALIGO_PREPARED_DIR`,
    `WAZUH_REGRESSION_DIR`, or the customer Wazuh ZIP).
- `cd soc-ai-analyst-sprint2 && .venv/bin/python -m ruff check app tests demo/run_pipeline.py demo/verify_local.py --exclude tests/regression/test_agent_graph.py`
  - **Passed**.
- `cd soc-ai-analyst-sprint2 && .venv/bin/ruff check agent/stored_context.py tests/integration/test_stored_context.py`
  - **Passed**.
- `git diff --check`
  - **Passed**.
- The Sprint 4 historical acceptance snapshot in
  [`acceptance-v1/README.md`](../sprint4/acceptance-v1/README.md) was not changed.

The integration test drives a synthetic v1.0 case through the FastAPI
investigation endpoint, LangGraph and the existing local context MCP server.
It verifies stored provider/verdict/result values, case and IoC source IDs,
source references, current-evidence pointers, and unchanged current-case
enrichment. Negative coverage verifies missing databases, no matches and
malformed MCP results.

## AI collaboration and effort

- AI use: Copilot-assisted implementation, tests and documentation.
- Human review remains required.
- Actual effort was not measured for this execution; no hours are claimed or
  inferred from an estimate.
