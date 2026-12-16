"""Opt-in live Gemini smoke check using only the bundled synthetic cases."""

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.main import create_app

FIXTURES = Path(__file__).resolve().parents[1] / "examples" / "sprint3"
SCENARIOS = (("us6_attack.json", True), ("us6_benign.json", False))
TIMEOUT_SECONDS = 90
CALL_BUDGET = 4  # Two automatic investigations and two chat turns.
DEMO_PROFILE = FIXTURES.parents[1] / ".env.demo.example"
POLICY_ATTEMPT_BUDGET = 6
POLICY_TIMEOUT_SECONDS = 240
POLICY_OUTPUT_TOKENS = 4096


def record(event, **details):
    print(json.dumps({"event": event, **details}), flush=True)


def investigate(
    client,
    filename,
    has_hypotheses,
    *,
    timeout_seconds=TIMEOUT_SECONDS,
    max_attempts=1,
):
    payload = json.loads((FIXTURES / filename).read_text(encoding="utf-8"))
    payload["case_id"] = f"live-smoke-{uuid4()}"
    valid_alert_ids = {alert["alert_id"] for alert in payload["alerts"]}

    accepted = client.post("/api/v1/cases", json=payload)
    assert accepted.status_code == 201, f"{filename}: synthetic case was rejected"
    case_id = accepted.json()["case_id"]
    base = f"/api/v1/cases/{case_id}"

    deadline = time.monotonic() + timeout_seconds + 30
    while time.monotonic() < deadline:
        status = client.get(base + "/analysis-status").json()
        if status["status"] in {"completed", "error"}:
            break
        time.sleep(0.25)
    else:
        raise AssertionError(f"{filename}: automatic investigation did not finish")

    assert status["status"] == "completed", f"{filename}: {status['status']}"
    response = client.get(base + "/investigation")
    assert response.status_code == 200, f"{filename}: no saved investigation"
    saved = response.json()
    report = saved["report"]
    review = report.get("model_review") or {}
    attempts = review.get("attempts", [])
    candidates = review.get("candidate_hypotheses", [])
    record(
        "investigation",
        fixture=filename,
        case_id=case_id,
        status=review.get("status"),
        model=review.get("model"),
        attempts=attempts,
        usage=review.get("usage"),
        hypotheses=len(report["hypotheses"]),
        candidates=len(candidates),
        rejected_candidates=review.get("candidate_hypotheses_rejected"),
        primary_model=review.get("primary_model"),
        fallback_used=review.get("fallback_used"),
        latency_ms=review.get("latency_ms"),
        error_type=(review.get("error") or "").partition(":")[0] or None,
    )
    assert saved["validation"]["ok"]
    assert bool(report["hypotheses"]) == has_hypotheses
    assert review.get("status") == "ok" and review.get("provider") == "gemini"
    assert 1 <= len(attempts) <= max_attempts and attempts[-1]["outcome"] == "ok"
    assessment = review.get("initial_assessment")
    assert assessment and assessment["assessment"], (
        f"{filename}: no validated assessment"
    )
    assert set(assessment["cited_alert_ids"]) <= valid_alert_ids
    for item in (*review["items"], *candidates):
        assert set(item["cited_alert_ids"]) <= valid_alert_ids
    for candidate in candidates:
        assert candidate["status"] == "candidate" and candidate["source"] == "model"
    return base, sorted(valid_alert_ids)[0], len(candidates)


def chat(client, base, alert_id):
    catalog = client.get(base + "/chat-evidence").json()["evidence"]
    evidence_ref = f"alert:{alert_id}"
    for turn, message in enumerate(
        (
            f"What does alert {alert_id} show? Cite its evidence.",
            "What evidence is missing to confirm your previous answer?",
        ),
        start=1,
    ):
        response = client.post(
            base + "/messages",
            headers={"X-Analyst-Id": "smoke"},
            json={
                "analyst_id": "smoke",
                "message": message,
                "evidence_refs": [evidence_ref],
            },
        )
        record("chat", turn=turn, http_status=response.status_code)
        assert response.status_code == 200, (
            f"Chat turn {turn}: HTTP {response.status_code}"
        )
        answer = response.json()["message"]
        refs = set(answer["evidence_refs"])
        assert answer["content"].strip() and refs <= catalog.keys()
        if turn == 1:
            assert evidence_ref in refs, "First answer did not cite the selected alert"
    history = client.get(base + "/messages").json()["messages"]
    assert [message["role"] for message in history] == ["user", "assistant"] * 2
    return history


def demo_policy_environment():
    """Load public settings without replacing the caller's secret or widening budget."""
    settings = {}
    for line in DEMO_PROFILE.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            key, value = line.split("=", 1)
            if key != "GEMINI_API_KEY":
                settings[key] = value
    models = list(
        dict.fromkeys(
            [
                settings["GEMINI_MODEL"],
                *filter(None, settings["GEMINI_FALLBACK_MODELS"].split(",")),
            ]
        )
    )
    attempts = len(models) * (int(settings["GEMINI_RETRY_ATTEMPTS"]) + 1)
    if attempts > POLICY_ATTEMPT_BUDGET or attempts < 1:
        raise ValueError("Demo profile exceeds the approved six-attempt budget")
    if int(settings["LLM_TIMEOUT_SECONDS"]) != POLICY_TIMEOUT_SECONDS:
        raise ValueError("Demo profile must retain the approved 240-second deadline")
    settings["GEMINI_MAX_OUTPUT_TOKENS"] = str(POLICY_OUTPUT_TOKENS)
    return settings


def demo_policy_smoke():
    settings = demo_policy_environment()
    os.environ.update(settings)
    record(
        "start",
        profile="demo-policy",
        logical_call_budget=1,
        max_provider_attempts=POLICY_ATTEMPT_BUDGET,
        settings=settings,
    )
    with tempfile.TemporaryDirectory() as directory:
        with TestClient(
            create_app(database_path=Path(directory) / "smoke.sqlite3")
        ) as client:
            investigate(
                client,
                "us6_attack.json",
                True,
                timeout_seconds=POLICY_TIMEOUT_SECONDS,
                max_attempts=POLICY_ATTEMPT_BUDGET,
            )
    record("pass", profile="demo-policy", successful_investigations=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo-policy",
        action="store_true",
        help=(
            "One synthetic investigation; at most six attempts, 240 s, "
            "4096 output tokens/attempt"
        ),
    )
    args = parser.parse_args()
    required = (
        ("GEMINI_API_KEY",)
        if args.demo_policy
        else (
            "GEMINI_API_KEY",
            "GEMINI_MODEL",
        )
    )
    if not all(os.getenv(name, "").strip() for name in required):
        raise SystemExit(
            "Set GEMINI_API_KEY and GEMINI_MODEL in your environment first"
        )
    if args.demo_policy:
        return demo_policy_smoke()
    # The script owns this process and uses a fresh SQLite database for each run.
    os.environ.update(
        SOC_AUTO_INVESTIGATE="true",
        LLM_PROVIDER="gemini",
        GEMINI_FALLBACK_MODELS="",
        GEMINI_RETRY_ATTEMPTS="0",
        LLM_TIMEOUT_SECONDS=str(TIMEOUT_SECONDS),
    )
    record("start", call_budget=CALL_BUDGET, model=os.environ["GEMINI_MODEL"])
    with tempfile.TemporaryDirectory() as directory:
        database = Path(directory) / "smoke.sqlite3"
        with TestClient(create_app(database_path=database)) as client:
            with_hypotheses, without_hypotheses = [
                investigate(client, filename, expected)
                for filename, expected in SCENARIOS
            ]
            base, alert_id, candidates_a = with_hypotheses
            other_base, _, candidates_b = without_hypotheses
            history = chat(client, base, alert_id)
        with TestClient(create_app(database_path=database)) as reopened:
            assert reopened.get(base + "/messages").json()["messages"] == history
            assert reopened.get(other_base + "/messages").json()["messages"] == []
    assert candidates_a + candidates_b > 0, "No Gemini candidate labels were exercised"
    record("pass", successful_calls=CALL_BUDGET)


if __name__ == "__main__":
    main()
