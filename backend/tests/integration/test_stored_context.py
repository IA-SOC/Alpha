import asyncio
import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from agent.stored_context import retrieve_stored_context
from app.main import create_app
from core import context_store
from tests.unit.test_correlation_engine import case_for, event


def create_context_db(path):
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript(context_store.SCHEMA)
        connection.executemany(
            "INSERT INTO iocs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    "stored-ioc-shared",
                    "ip",
                    "192.0.2.1",
                    "synthetic-provider",
                    "malicious",
                    json.dumps({"score": 99, "vendor_note": "untrusted text"}),
                    "synthetic/iocs.json#ioc[0]",
                    "2026-10-20T10:00:00Z",
                ),
                (
                    "stored-ioc-case-only",
                    "domain",
                    "historic.example.test",
                    "synthetic-case-provider",
                    "unknown",
                    json.dumps({"source": "historical"}),
                    "synthetic/iocs.json#ioc[1]",
                    None,
                ),
            ],
        )
        connection.execute(
            "INSERT INTO cases VALUES (?, ?, ?, ?)",
            (
                "TEST-CORRELATION",
                "Anonymized historical case",
                "Synthetic context record",
                "synthetic/cases.json#case[0]",
            ),
        )
        connection.executemany(
            "INSERT INTO case_iocs VALUES (?, ?)",
            [
                ("TEST-CORRELATION", "stored-ioc-shared"),
                ("TEST-CORRELATION", "stored-ioc-case-only"),
            ],
        )


def submitted_case():
    alert = event("alert-1")
    alert["raw_alert"]["tags"] = ["brute_force"]
    return case_for(alert).model_dump(exclude_unset=True)


def run_investigation(tmp_path):
    app = create_app(database_path=tmp_path / "cases.sqlite3")
    with TestClient(app) as client:
        accepted = client.post("/api/v1/cases", json=submitted_case())
        assert accepted.status_code == 201
        case_id = accepted.json()["case_id"]
        response = client.post(f"/api/v1/cases/{case_id}/investigate")
        assert response.status_code == 200, response.text
        return response.json()


def test_api_investigation_includes_stored_mcp_context_and_provenance(
    tmp_path, monkeypatch
):
    context_db = tmp_path / "context.sqlite3"
    create_context_db(context_db)
    monkeypatch.setenv("SOC_AUTO_INVESTIGATE", "false")
    monkeypatch.setenv("LLM_PROVIDER", "none")
    monkeypatch.setenv("CONTEXT_DB_PATH", str(context_db))

    result = run_investigation(tmp_path)

    report = result["report"]
    stored = report["stored_context"]
    assert stored["status"] == "ok"
    assert stored["case_lookup"]["status"] == "ok"
    assert stored["case"]["source"]["source_ref"] == "synthetic/cases.json#case[0]"
    records = {item["record_id"]: item for item in stored["iocs"]}
    shared = records["stored-ioc-shared"]
    assert shared["provider"] == "synthetic-provider"
    assert shared["raw_verdict"] == "malicious"
    assert shared["raw_result"] == {"score": 99, "vendor_note": "untrusted text"}
    assert shared["source"]["source_ref"] == "synthetic/iocs.json#ioc[0]"
    assert shared["retrieved_by"] == ["case_id", "observable"]
    assert shared["current_case_references"] == [
        {
            "kind": "alert_field",
            "alert_id": "alert-1",
            "path": "/alerts/0/raw_alert/source/ip",
            "value": "192.0.2.1",
        }
    ]
    assert report["enrichment"]["items"] == []
    assert report["hypotheses"][0]["confidence"] == "baja"
    assert "Stored read-only context" in result["report_markdown"]
    assert "synthetic/iocs.json&#35;ioc&#91;0&#93;" in result["report_markdown"]


def test_unavailable_database_is_explicit_and_never_created(tmp_path, monkeypatch):
    missing = tmp_path / "missing-context.sqlite3"
    monkeypatch.setenv("SOC_AUTO_INVESTIGATE", "false")
    monkeypatch.setenv("LLM_PROVIDER", "none")
    monkeypatch.setenv("CONTEXT_DB_PATH", str(missing))

    result = run_investigation(tmp_path)

    stored = result["report"]["stored_context"]
    assert stored["status"] == "unavailable"
    assert stored["case_lookup"]["status"] == "unavailable"
    assert stored["observable_lookups"][0]["status"] == "unavailable"
    assert not missing.exists()
    assert result["report"]["enrichment"]["items"] == []


def test_missing_matches_are_distinct_from_unavailable_or_malformed():
    calls = []

    async def no_matches(server, tool, arguments):
        calls.append((server, tool, arguments))
        if tool == "lookup_case":
            return {"status": "not_found", "case": None, "iocs": []}
        return {"status": "ok", "iocs": []}

    case = {
        "case_id": "internal-api-id",
        "submitted_case_id": "absent-case",
        "investigation_context": {
            "events": [
                {
                    "attributes": [
                        {
                            "kind": "ip",
                            "evidence": {
                                "alert_id": "alert-1",
                                "path": "/alerts/0/raw_alert/source/ip",
                                "value": "192.0.2.1",
                            },
                        }
                    ]
                }
            ]
        },
    }

    result = asyncio.run(retrieve_stored_context(case, no_matches))

    assert result["status"] == "not_found"
    assert result["case_lookup"]["status"] == "not_found"
    assert result["observable_lookups"][0]["status"] == "not_found"
    assert calls == [
        ("context", "lookup_case", {"case_id": "absent-case"}),
        (
            "context",
            "lookup_iocs",
            {"value": "192.0.2.1", "observable_type": "ip"},
        ),
    ]


def test_malformed_mcp_responses_are_reported_not_used():
    async def malformed(server, tool, arguments):
        if tool == "lookup_case":
            return {"status": "ok", "case": {}, "iocs": []}
        return {"status": "ok", "iocs": [{"record_id": "incomplete"}]}

    case = {
        "submitted_case_id": "case-1",
        "investigation_context": {
            "events": [
                {
                    "attributes": [
                        {
                            "kind": "ip",
                            "evidence": {
                                "alert_id": "alert-1",
                                "path": "/alerts/0/raw_alert/source/ip",
                                "value": "192.0.2.1",
                            },
                        }
                    ]
                }
            ]
        },
    }

    result = asyncio.run(retrieve_stored_context(case, malformed))

    assert result["status"] == "malformed_response"
    assert result["case_lookup"]["status"] == "malformed_response"
    assert result["observable_lookups"][0]["status"] == "malformed_response"
    assert result["iocs"] == []


@pytest.mark.parametrize("invalid_status", [[], {}])
@pytest.mark.parametrize("malformed_tool", ["lookup_case", "lookup_iocs"])
def test_unhashable_mcp_status_is_reported_as_malformed(
    malformed_tool, invalid_status
):
    async def malformed_status(server, tool, arguments):
        if tool == malformed_tool:
            return {"status": invalid_status}
        if tool == "lookup_case":
            return {"status": "not_found", "case": None, "iocs": []}
        return {"status": "ok", "iocs": []}

    case = {
        "submitted_case_id": "case-1",
        "investigation_context": {
            "events": [
                {
                    "attributes": [
                        {
                            "kind": "ip",
                            "evidence": {
                                "alert_id": "alert-1",
                                "path": "/alerts/0/raw_alert/source/ip",
                                "value": "192.0.2.1",
                            },
                        }
                    ]
                }
            ]
        },
    }

    result = asyncio.run(retrieve_stored_context(case, malformed_status))

    if malformed_tool == "lookup_case":
        assert result["case_lookup"]["status"] == "malformed_response"
    else:
        assert result["observable_lookups"][0]["status"] == "malformed_response"
    assert result["status"] == "malformed_response"
    assert result["iocs"] == []
