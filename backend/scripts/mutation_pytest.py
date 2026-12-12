"""Run the scoped tests and emit evidence distinguishing failures from errors."""

import json
import sys

import pytest

MARKER = "SOC_MUTATION_RESULT "
TESTS = (
    "tests/security/test_export_redaction.py",
    "tests/unit/test_correlation_engine.py",
)


class Outcomes:
    def __init__(self):
        self.failures = 0
        self.errors = 0
        self.subtests = 0
        self.collected = 0

    def pytest_runtest_logreport(self, report):
        if hasattr(report, "context"):
            self.subtests += 1
        if report.failed:
            if report.when == "call":
                self.failures += 1
            else:
                self.errors += 1

    def pytest_sessionfinish(self, session, exitstatus):
        self.collected = session.testscollected


def main():
    evidence = Outcomes()
    code = int(
        pytest.main(
            [*(sys.argv[1:] or TESTS), "-x", "-q", "-p", "no:cacheprovider"],
            plugins=[evidence],
        )
    )
    print(MARKER + json.dumps({"exit_code": code, **vars(evidence)}), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
