"""#215: the latency harness builds a valid, deterministic case of up to 50 alerts."""

import importlib.util
from pathlib import Path

import pytest

from app.schemas.case import IncidentCase

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "measure_acceptance_latency.py"


@pytest.fixture(scope="module")
def harness():
    spec = importlib.util.spec_from_file_location("measure_acceptance_latency", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("count", [1, 10, 50])
def test_the_case_is_valid_and_has_the_requested_number_of_alerts(harness, count):
    case = IncidentCase.model_validate(harness.build_case(count))
    assert len(case.alerts) == count
    assert len({alert.alert_id for alert in case.alerts}) == count


def test_the_case_is_reproducible_and_carries_native_mitre_data(harness):
    first, second = harness.build_case(50), harness.build_case(50)
    assert first == second
    with_mitre = [a for a in first["alerts"] if a["raw_alert"]["rule"].get("mitre")]
    assert 0 < len(with_mitre) < 50


@pytest.mark.parametrize("count", [0, 51])
def test_more_than_fifty_alerts_or_none_is_refused(harness, count):
    with pytest.raises(ValueError):
        harness.build_case(count)


def test_the_summary_reports_min_median_and_max(harness):
    assert harness.summarise([6.2, 6.1, 9.0]) == {"min": 6.1, "median": 6.2, "max": 9.0}
