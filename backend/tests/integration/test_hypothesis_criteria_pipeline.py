"""#210 across intake, direct graph, local MCP, validation and SQLite."""

import json
import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent.normalize import normalize_case
from app.main import create_app
from app.services.traceability import _resolve_pointer, verify_traceability
from app.services.wazuh_enrichment import build_wazuh_case
from tests.helpers import case_for
from tests.integration.test_hypotheses import direct_report
from tests.unit.test_hypothesis_criteria import ecs


@pytest.mark.parametrize("wrapped", [False, True])
def test_original_provenance_and_pending_review_survive_both_paths_and_reopen(
    tmp_path, wrapped
):
    raw = [ecs("a"), ecs("b"), ecs("c", "sensor-b")]
    if wrapped:
        raw = [{"_source": alert} for alert in raw]
    payload = case_for(
        *[
            {"alert_id": aid, "source_system": "elastic", "raw_alert": alert}
            for aid, alert in zip(("a", "b", "c"), raw, strict=True)
        ]
    ).model_dump(exclude_unset=True)
    original = deepcopy(payload)
    database = tmp_path / "criteria.sqlite3"
    application = create_app(database_path=database)
    if wrapped:
        service = application.state.case_service
        service.settings = replace(
            service.settings, elastic_alert_id_pointer="/_source/event/id"
        )
    with TestClient(application) as client:
        response = client.post("/api/v1/cases", json=payload)
        assert response.status_code == 201
        base = "/api/v1/cases/" + response.json()["case_id"]
        result = client.post(base + "/investigate").json()
        assert result["validation"]["ok"] and result["validation"]["traceability_ok"]
        assert result["status"] == "pending_review"
        [hypothesis] = result["report"]["hypotheses"]
        assert hypothesis["confidence"] == "alta"
        for evidence in hypothesis["evidence_for"]:
            assert any(
                "provider" in field["path"] for field in evidence["source_fields"]
            )
            for field in evidence["source_fields"]:
                assert _resolve_pointer(payload, field["path"]) == (
                    True,
                    field["value"],
                )
        assert all(
            action["requires_human_approval"]
            for action in result["report"]["recommended_actions"]
        )
        assert client.get(base).json()["submitted_case"] == original
        verify_traceability(result["investigation_context"], result["report"])
    with TestClient(create_app(database_path=database)) as reopened:
        assert reopened.get(base + "/investigation").json() == result
    if not wrapped:
        direct = direct_report({"case_id": "HY210-DIRECT", "alerts": raw})
        assert direct["hypotheses"][0]["confidence"] == "alta"
        assert direct["review"]["status"] == "pending"
    assert payload == original


def test_sampled_aligo_records_preserve_provenance_and_never_treat_rules_as_sources(
    tmp_path,
):
    sample_path = os.getenv("SOC_ALIGO_HY_SAMPLE")
    if not sample_path:
        pytest.skip("Opt-in local Aligo sample; customer records are not bundled")
    selected = json.loads(Path(sample_path).read_text(encoding="utf-8"))
    assert 1 <= len(selected) <= 20
    raw = [entry["raw"] for entry in selected]
    original = deepcopy(raw)
    payload = build_wazuh_case(
        raw, case_id="ALIGO-HY210-SAMPLE", submitted_at="2026-11-28T12:00:00Z"
    ).case.model_dump(exclude_unset=True)
    with TestClient(create_app(database_path=tmp_path / "aligo.sqlite3")) as client:
        response = client.post("/api/v1/cases", json=payload)
        assert response.status_code == 201
        base = "/api/v1/cases/" + response.json()["case_id"]
        response = client.post(base + "/investigate")
        assert response.status_code == 200
        result = response.json()
        assert result["validation"]["ok"] and result["validation"]["traceability_ok"]
        assert result["report"]["input"]["processed_alert_count"] == len(raw)
        assert result["status"] == "pending_review"
        verify_traceability(result["investigation_context"], result["report"])
        adapted, _ = normalize_case({"alerts": raw})
        assert any(alert["provenance"]["producer"] for alert in adapted)
        assert result["report"]["hypotheses"]
        assert all(
            h["alternatives"] and h["unknowns"] for h in result["report"]["hypotheses"]
        )
        assert client.get(base).json()["submitted_case"] == payload
    with TestClient(create_app(database_path=tmp_path / "aligo.sqlite3")) as reopened:
        assert reopened.get(base + "/investigation").json() == result
    direct = direct_report({"case_id": "ALIGO-HY210-DIRECT", "alerts": raw})
    assert direct["input"]["processed_alert_count"] == len(raw)
    assert direct["review"]["status"] == "pending"
    assert [h["confidence"] for h in direct["hypotheses"]] == [
        h["confidence"] for h in result["report"]["hypotheses"]
    ]
    assert raw == original
