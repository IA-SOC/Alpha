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


def _fake_call(report_status, report_body):
    def call(method, url, body=None, timeout=60):
        if method == "POST":
            return 201, {"case_id": "X"}
        if url.endswith("/analysis-status"):
            return 200, {"status": "completed"}
        return report_status, report_body
    return call


def test_an_unreadable_report_is_not_a_completed_run(harness, monkeypatch):
    monkeypatch.setattr(harness, "call", _fake_call(503, "unavailable"))
    run = harness.measure_once("http://x", 1, 1, 5)
    assert run["analysis_status"] == "completed"
    assert run["report_retrieved"] is False


def test_a_run_counts_only_when_the_report_has_a_summary(harness, monkeypatch):
    good = {"report": {"executive_summary": "ok"}}
    monkeypatch.setattr(harness, "call", _fake_call(200, good))
    assert harness.measure_once("http://x", 1, 1, 5)["report_retrieved"] is True
    monkeypatch.setattr(harness, "call", _fake_call(200, {"report": {}}))
    assert harness.measure_once("http://x", 1, 1, 5)["report_retrieved"] is False


@pytest.mark.parametrize("env, runs, calls", [
    ({}, 1, 6),  # 2 default models x (1 + 2 retries)
    ({"GEMINI_RETRY_ATTEMPTS": "0"}, 1, 2),
    ({"GEMINI_FALLBACK_MODELS": "gemini-3.6-flash"}, 2, 6),  # same as primary
    ({"GEMINI_FALLBACK_MODELS": "a, b"}, 1, 9),
])
def test_the_live_budget_counts_every_model_and_retry(harness, env, runs, calls):
    assert harness.max_live_calls(env, runs) == calls
