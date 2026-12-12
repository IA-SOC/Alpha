"""#210: confidence must survive misleading rules, copies and missing data."""

from copy import deepcopy

import pytest

from agent.investigation import (
    build_actions,
    build_attack_analysis,
    correlated_attack_analysis,
    ordinal_confidence,
)
from agent.normalize import normalize_case
from agent.provenance import corroboration, source_provenance
from app.services.traceability import _resolve_pointer
from core.logic import map_alerts_to_mitre


def ecs(aid, provider="sensor-a", *, host="web-01", user="alice"):
    return {
        "@timestamp": "2026-10-09T12:00:00Z",
        "event": {"id": aid, "kind": "event", "provider": provider},
        "host": {"name": host},
        "user": {"name": user},
        "rule_name": f"rule-{aid}",
        "tags": ["brute_force"],
    }


def confidence(raw, *, tactic="Credential Access", synthetic=False, against=False):
    alerts, _ = normalize_case({"alerts": raw})
    return ordinal_confidence(alerts, [{}] if against else [], synthetic, tactic)


def test_distinct_rule_names_do_not_establish_independent_sources():
    raw = [ecs(str(i)) for i in range(3)]
    assert confidence(raw)["confidence"] == "media"
    for alert in raw:
        alert["event"].pop("provider")
    result = confidence(raw)
    assert result["confidence"] == "media"
    assert "procedencia" in result["confidence_basis"].lower()


def test_three_original_observations_from_two_producers_allow_high_confidence():
    assert (
        confidence([ecs("a"), ecs("b"), ecs("c", "sensor-b")])["confidence"] == "alta"
    )


@pytest.mark.parametrize(
    "host, timestamp, expected",
    [
        ("web-01", "2026-10-09T12:01:00Z", ["backup"]),
        ("other-host", "2026-10-09T12:01:00Z", []),
        (None, "2026-10-09T12:01:00Z", []),
        ("web-01", "2026-10-09T12:06:00Z", []),
    ],
)
def test_benign_counter_evidence_needs_the_same_host_and_time_window(
    host,
    timestamp,
    expected,
):
    backup = ecs("backup", host=host)
    backup["tags"] = ["backup"]
    backup["@timestamp"] = timestamp
    alerts, _ = normalize_case({"alerts": [ecs("attack"), backup]})
    [hypothesis] = build_attack_analysis(
        alerts,
        map_alerts_to_mitre(alerts),
        synthetic=False,
    )["hypotheses"]
    assert [item["alert_id"] for item in hypothesis["evidence_against"]] == expected


@pytest.mark.parametrize("analyst_mark", [False, True])
def test_counter_evidence_explains_analyst_marks_separately_from_benign_tags(
    analyst_mark,
):
    raw = [ecs("attack")]
    if analyst_mark:
        raw[0]["tags"].append("analyst_legitimate")
    else:
        backup = ecs("backup")
        backup["tags"] = ["backup"]
        raw.append(backup)
    alerts, _ = normalize_case({"alerts": raw})
    [hypothesis] = build_attack_analysis(
        alerts,
        map_alerts_to_mitre(alerts),
        synthetic=False,
    )["hypotheses"]
    [evidence] = hypothesis["evidence_against"]
    assert ("analista" in evidence["relevance"]) is analyst_mark


@pytest.mark.parametrize("mode", ["event_id", "original", "payload"])
def test_copies_cannot_inflate_observation_count_or_producer_count(mode):
    first = ecs("original")
    copy = ecs("copy", "sensor-b")
    if mode == "event_id":
        copy["event"]["id"] = "original"
    elif mode == "original":
        first["event"]["original"] = '{"event": "one", "value": 2}'
        copy["event"]["original"] = '{"value": 2,"event":"one"}'
    else:
        copy = deepcopy(first)
        copy["alert_id"] = "another-wrapper"
    result = confidence([first, copy])
    assert result["confidence"] == "baja"
    assert "copia" in result["confidence_basis"]


def test_derived_detection_is_not_an_originating_producer():
    raw = [ecs("a"), ecs("b"), ecs("c", "sensor-b")]
    raw[-1]["event"]["kind"] = "alert"
    assert confidence(raw)["confidence"] == "media"


def test_conflicting_flat_or_wrapped_provenance_cannot_raise_confidence():
    raw = [ecs("a"), ecs("b"), ecs("c", "sensor-b")]
    raw[-1]["event.provider"] = "a-different-provider"
    assert confidence(raw)["confidence"] == "media"
    raw[-1].pop("event.provider")
    raw[-1]["_source"] = {"event": {"provider": "a-different-provider"}}
    assert confidence(raw)["confidence"] == "media"


def test_native_windows_record_identity_survives_rule_and_provider_changes():
    raw = {
        "id": "wazuh-1",
        "timestamp": "2026-10-09T12:00:00Z",
        "agent": {"name": "web-01"},
        "rule": {"level": 8},
        "data": {
            "win": {
                "system": {
                    "computer": "web-01",
                    "channel": "Security",
                    "eventRecordID": "42",
                    "systemTime": "2026-10-09T12:00:00Z",
                    "providerGuid": "{11111111-1111-1111-1111-111111111111}",
                }
            }
        },
    }
    other = deepcopy(raw)
    other["id"] = "wazuh-2"
    other["rule"]["id"] = "different-rule"
    assert confidence([raw, other], tactic="Execution")["confidence"] == "baja"
    original = {"alerts": [raw]}
    [alert], _ = normalize_case(original)
    assert alert["provenance"]["producer"] is not None
    for field in alert["provenance"]["source_fields"]:
        assert _resolve_pointer(original, field["path"]) == (True, field["value"])


@pytest.mark.parametrize(
    "field", ["computer", "channel", "eventRecordID", "systemTime", "providerGuid"]
)
def test_incomplete_windows_provenance_is_unknown(field):
    system = {
        "computer": "h",
        "channel": "c",
        "eventRecordID": "1",
        "systemTime": "2026-01-01T00:00:00Z",
        "providerGuid": "11111111-1111-1111-1111-111111111111",
    }
    system.pop(field)
    raw = {"data": {"win": {"system": system}}}
    assert source_provenance(raw, "a", "/alerts/0")["producer"] is None


@pytest.mark.parametrize(
    "host,user,tactic,expected,missing",
    [
        (None, "alice", "Execution", "baja", ["host"]),
        ("web-01", None, "Credential Access", "baja", ["user"]),
        ("web-01", "-", "Lateral Movement", "baja", ["user"]),
        (" ", None, "Credential Access", "insuficiente", ["host", "user"]),
        ("web-01", None, "Execution", "media", []),
        ("web-01", None, "Execution | Credential Access", "baja", ["user"]),
    ],
)
def test_key_field_penalties_are_relevant_cumulative_and_explained(
    host, user, tactic, expected, missing
):
    raw = [ecs("a", host=host, user=user), ecs("b", host=host, user=user)]
    result = confidence(raw, tactic=tactic)
    assert result["confidence"] == expected
    for field in missing:
        assert f"falta {field}" in result["confidence_basis"]
    assert raw[0]["host"]["name"] == host


def test_timestamp_contradiction_and_synthetic_limits_remain_ordinal():
    raw = [ecs("a"), ecs("b"), ecs("c", "sensor-b")]
    assert confidence(raw, synthetic=True)["confidence"] == "media"
    raw[0]["@timestamp"] = "2026-10-09T12:00:00"
    assert confidence(raw, against=True)["confidence"] == "baja"
    for alert in raw:
        alert["user"]["name"] = None
    assert confidence(raw, against=True)["confidence"] == "insuficiente"


@pytest.mark.parametrize(
    "tactic",
    [
        "Initial Access",
        "Execution",
        "Credential Access",
        "Lateral Movement",
        "Exfiltration",
        "Impact",
        "Reconnaissance",
        "Resource Development",
        "Persistence",
        "Privilege Escalation",
        "Defense Evasion",
        "Discovery",
        "Collection",
        "Command and Control",
        "Discovery | Defense Evasion",
        "Custom tactic",
    ],
)
@pytest.mark.parametrize("language", ["en", "es"])
def test_native_and_ambiguous_tactics_have_case_scoped_alternatives(
    tactic, language, monkeypatch
):
    monkeypatch.setenv("REPORT_LANGUAGE", language)
    alerts, _ = normalize_case({"alerts": [ecs("case-specific-alert", user=None)]})
    [hypothesis] = build_attack_analysis(
        alerts,
        [
            {
                "supporting_alert_ids": [alerts[0]["id"]],
                "tactic": tactic,
                "technique_id": "T1110",
                "technique_name": "Candidate behavior",
            }
        ],
        synthetic=False,
    )["hypotheses"]
    assert hypothesis["alternatives"]
    assert hypothesis["unknowns"]
    assert any("case-specific-alert" in question for question in hypothesis["unknowns"])
    assert not any(
        "No EDR telemetry" in question or "No hay telemetría" in question
        for question in hypothesis["unknowns"]
    )
    if "Credential Access" in tactic:
        assert any("user" in question for question in hypothesis["unknowns"])


def test_global_ranking_uses_confidence_then_tactic_even_across_groups():
    raw = [ecs("impact"), ecs("initial"), ecs("exec-1"), ecs("exec-2")]
    alerts, _ = normalize_case({"alerts": raw})
    mappings = [
        {
            "supporting_alert_ids": ids,
            "tactic": tactic,
            "technique_id": technique,
            "technique_name": tactic,
        }
        for ids, tactic, technique in [
            (["impact"], "Impact", "T1486"),
            (["initial"], "Initial Access", "T1566"),
            (["exec-1", "exec-2"], "Execution", "T1569.002"),
        ]
    ]
    result = correlated_attack_analysis(
        alerts,
        mappings,
        False,
        {"correlation": {"related_groups": [["exec-1", "exec-2"]]}},
    )
    assert [h["tactic"] for h in result["hypotheses"]] == [
        "Execution",
        "Initial Access",
        "Impact",
    ]
    assert [h["rank"] for h in result["hypotheses"]] == [1, 2, 3]


def test_missing_critical_fields_can_abstain_without_creating_actions():
    alerts, _ = normalize_case({"alerts": [ecs("a", host=None, user=None)]})
    hypotheses = build_attack_analysis(alerts, map_alerts_to_mitre(alerts), False)[
        "hypotheses"
    ]
    assert hypotheses[0]["confidence"] == "insuficiente"
    assert build_actions(hypotheses) == []


def test_copied_fields_connect_transitively_without_counting_three_events():
    raw = [ecs("a"), ecs("b"), ecs("a")]
    raw[0]["event"]["original"] = "original-x"
    raw[1]["event"]["original"] = "original-y"
    raw[2]["event"]["original"] = "original-y"
    alerts, _ = normalize_case({"alerts": raw})
    assert corroboration(alerts)["observations"] == 1
    assert confidence(raw)["confidence"] == "baja"


def test_a_format_change_does_not_establish_independence():
    raw = [ecs("a"), ecs("b")]
    alerts, _ = normalize_case({"alerts": raw})
    third = deepcopy(alerts[0])
    third["id"] = "third"
    third["provenance"] = {
        "producer": ("windows", "web-01", "different-id"),
        "event": ("windows", "web-01", "Security", "42", "time"),
    }
    assert ordinal_confidence([*alerts, third], [], False)["confidence"] == "media"


@pytest.mark.parametrize(
    "field,value",
    [
        ("providerGuid", "not-a-guid"),
        ("computer", 42),
        ("systemTime", "no-time"),
        ("systemTime", "2026-01-01T00:00:00"),
        ("eventRecordID", "not-a-record"),
    ],
)
def test_malformed_native_origin_does_not_count_as_a_producer(field, value):
    system = {
        "computer": "web-01",
        "channel": "Security",
        "eventRecordID": "42",
        "systemTime": "2026-01-01T00:00:00Z",
        "providerGuid": "11111111-1111-1111-1111-111111111111",
    }
    system[field] = value
    assert (
        source_provenance({"data": {"win": {"system": system}}}, "a", "/alerts/0")[
            "producer"
        ]
        is None
    )


def test_provider_scores_do_not_raise_confidence():
    raw = [ecs("a"), ecs("b"), ecs("c")]
    before = confidence(raw)
    for index, alert in enumerate(raw):
        alert["enrichment"] = {
            "provider": f"provider-{index}",
            "score": 100,
            "verdict": "malicious",
        }
    assert confidence(raw) == before


@pytest.mark.parametrize("field", ["host", "user"])
def test_native_entity_ids_are_not_reported_as_missing_names(field):
    raw = [ecs("a"), ecs("b")]
    for alert in raw:
        alert[field] = {"id": "explicit-native-identity"}
    assert confidence(raw)["confidence"] == "media"


def test_provenance_facts_do_not_claim_a_deduction_when_known_support_is_sufficient():
    raw = [ecs("a"), ecs("b"), ecs("c", "sensor-b"), ecs("unknown")]
    raw[-1]["event"].pop("provider")
    result = confidence(raw)
    assert result["confidence"] == "alta"
    assert "desconocida" in result["confidence_basis"]
    assert "a la baja" not in result["confidence_basis"]


def test_legacy_internal_call_without_alert_ids_reports_unreferenced_support():
    result = ordinal_confidence(
        [{"rule_name": "rule", "timestamp_problem": False}], [], False
    )
    assert result["confidence"] == "insuficiente"
    assert "soporte sin referencia" in result["confidence_basis"]
