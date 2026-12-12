"""#266: the concurrent review harness compares cases without their own ids."""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "measure_concurrent_review.py"


@pytest.fixture(scope="module")
def harness():
    sys.path.insert(0, str(SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("measure_concurrent_review", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def report(name, technique="T1110.001"):
    return {
        "hypotheses": [{"statement": f"Brute force in {name}-001"}],
        "attack_mapping": [{"technique_id": technique}],
        "timeline": [{}, {}],
    }


def test_the_same_findings_match_across_case_names(harness):
    assert harness.fingerprint(report("CONC-5-1"), "CONC-5-1") == harness.fingerprint(
        report("SOLO-10"), "SOLO-10"
    )


def test_a_different_finding_is_detected(harness):
    assert harness.fingerprint(report("A"), "A") != harness.fingerprint(
        report("A", "T1078"), "A"
    )
