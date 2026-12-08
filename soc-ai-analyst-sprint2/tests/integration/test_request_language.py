"""#213: the language (en or es) is chosen per request and saved with the result.

Contract: the optional `language` query parameter on POST /cases, POST .../investigate,
POST .../instructions and POST .../messages. The incident-case body (input v1.0) is
unchanged.
"""

import asyncio
import json
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from agent import llm
from app.main import create_app
from app.storage.case_store import CaseStore
from core import i18n
from tests.helpers import CASES_URL, investigate, tagged
from tests.integration.test_language_graph import _contains_spanish, _free_text
from tests.regression.test_finding_review_and_json_export import decision_for
from tests.unit.test_correlation_engine import case_for, event

REPORT_FIELDS = ("executive_summary", "recommended_actions", "limitations", "timeline")


def accept(client, alert, language=None):
    payload = case_for(alert).model_dump(exclude_unset=True)
    payload["case_id"] = f"TEST-{uuid4()}"
    suffix = f"?language={language}" if language else ""
    response = client.post(f"{CASES_URL}{suffix}", json=payload)
    assert response.status_code == 201, response.text
    return response.json()["case_id"]


def run(client, case_id, language=None, force=False):
    query = [f"force={'true' if force else 'false'}"]
    if language:
        query.append(f"language={language}")
    response = client.post(f"{CASES_URL}/{case_id}/investigate?" + "&".join(query))
    assert response.status_code == 200, response.text
    return response.json()


def free_text(result):
    return list(_free_text({name: result["report"][name] for name in REPORT_FIELDS}))


def is_spanish(result):
    return any(_contains_spanish(text) for text in free_text(result))


@pytest.fixture(autouse=True)
def default_spanish(monkeypatch):
    monkeypatch.delenv("REPORT_LANGUAGE", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)


def test_the_requested_language_wins_over_the_server_default(client):
    english = run(client, accept(client, tagged("a", ["brute_force"])), "en")
    spanish = run(client, accept(client, tagged("b", ["brute_force"])), "es")
    assert english["language"] == "en" and not is_spanish(english)
    assert spanish["language"] == "es" and is_spanish(spanish)
    assert not _contains_spanish(english["report_markdown"])


def test_without_a_request_the_server_default_applies_and_is_saved(client, monkeypatch):
    assert investigate(client, tagged("a", ["brute_force"]))["language"] == "es"
    monkeypatch.setenv("REPORT_LANGUAGE", "en")
    assert investigate(client, tagged("b", ["brute_force"]))["language"] == "en"


@pytest.mark.parametrize("url", [CASES_URL, f"{CASES_URL}/{uuid4()}/investigate"])
def test_an_unsupported_language_is_rejected(client, url):
    payload = case_for(tagged("a", ["brute_force"])).model_dump(exclude_unset=True)
    response = client.post(f"{url}?language=fr", json=payload)
    assert response.status_code == 422


def test_reopening_exporting_and_reviewing_never_rewrite_a_saved_report(client):
    case_id = accept(client, tagged("a", ["brute_force"]))
    saved = run(client, case_id, "en")
    for path in ("investigation", "report", "export"):
        body = client.get(f"{CASES_URL}/{case_id}/{path}").json()
        report = body["report"]
        assert report["executive_summary"] == saved["report"]["executive_summary"]
    reviewed = client.post(
        f"{CASES_URL}/{case_id}/review",
        json={"status": "validated", "analyst": "analyst", "notes": "checked"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["language"] == "en"
    assert not is_spanish(reviewed.json())
    assert client.get(f"{CASES_URL}/{case_id}/investigation").json()["language"] == "en"


SPANISH_LEVELS = re.compile(r"\b(alta|media|baja|insuficiente)\b", re.IGNORECASE)


def test_an_english_report_names_confidence_levels_in_english(client):
    # #243: the summary and the action rationales said "Confidence media".
    result = run(client, accept(client, tagged("a", ["brute_force"])), "en")
    report = result["report"]
    # Indented code blocks hold the raw JSON, where the level is a
    # protocol value and stays as is.
    lines = result["report_markdown"].splitlines()
    prose = "\n".join(line for line in lines if not line.startswith("    "))
    texts = [report["executive_summary"], prose]
    texts += [action["rationale"] for action in report["recommended_actions"]]
    texts += report["limitations"]
    assert report["recommended_actions"]
    for text in texts:
        assert not SPANISH_LEVELS.search(text), text
    level = i18n._CONFIDENCE_EN[report["hypotheses"][0]["confidence"]]
    assert f"Confidence {level}." in report["executive_summary"]


@pytest.mark.parametrize("language", ["en", "es"])
def test_a_per_finding_review_saves_in_the_report_language(client, language):
    # #239: the review of an English report failed with 422 because the
    # traceability check rebuilt the audience sections in the server default.
    case_id = accept(client, tagged("a", ["brute_force"]))
    saved = run(client, case_id, language)
    decision = decision_for(saved)
    assert decision["findings"]
    reviewed = client.post(f"{CASES_URL}/{case_id}/review", json=decision)
    assert reviewed.status_code == 200, reviewed.text
    body = reviewed.json()
    assert body["language"] == language
    assert body["report"]["review"]["status"] == "corrected"
    assert is_spanish(body) == (language == "es")


def test_a_rerun_keeps_the_saved_language_unless_another_is_requested(client):
    case_id = accept(client, tagged("a", ["brute_force"]))
    assert run(client, case_id, "en")["language"] == "en"
    again = run(client, case_id, force=True)
    assert again["revision"] == 2 and again["language"] == "en"
    assert not is_spanish(again)
    spanish = run(client, case_id, "es", force=True)
    assert spanish["revision"] == 3 and spanish["language"] == "es"
    assert is_spanish(spanish)


def test_a_follow_up_instruction_keeps_or_changes_the_language(client):
    case_id = accept(client, tagged("a", ["brute_force"]))
    run(client, case_id, "en")

    def instruct(revision, language=None):
        suffix = f"?language={language}" if language else ""
        return client.post(
            f"{CASES_URL}/{case_id}/instructions{suffix}",
            headers={"X-Analyst-Id": "analyst"},
            json={
                "analyst_id": "analyst",
                "revision": revision,
                "instruction": "Focus on the affected host",
            },
        )

    kept = instruct(1)
    assert kept.status_code == 200, kept.text
    assert kept.json()["revision"] == 2 and kept.json()["language"] == "en"
    assert not is_spanish(kept.json())
    changed = instruct(2, "es")
    assert changed.status_code == 200, changed.text
    assert changed.json()["language"] == "es" and is_spanish(changed.json())


def test_concurrent_runs_in_different_languages_do_not_leak(client):
    ids = [(accept(client, tagged(f"c{i}", ["brute_force"])), lang)
           for i, lang in enumerate(["en", "es", "en", "es"])]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(lambda item: (item[1], run(client, item[0], item[1])), ids)
        )
    for language, result in results:
        assert result["language"] == language
        assert is_spanish(result) == (language == "es"), free_text(result)[:3]


def test_the_automatic_analysis_uses_the_case_language(tmp_path, monkeypatch):
    monkeypatch.setenv("SOC_AUTO_INVESTIGATE", "true")

    class GeminiDouble:
        name = "gemini"
        model = "test"

        def review(self, context):
            return llm.MockProvider().review(context)

    monkeypatch.setattr(llm, "get_provider", lambda *args: GeminiDouble())
    app = create_app(database_path=tmp_path / "cases.sqlite3")
    with TestClient(app) as client:
        case_id = accept(client, tagged("a", ["brute_force"]), "en")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            status = client.get(f"{CASES_URL}/{case_id}/analysis-status").json()
            if status["status"] in {"completed", "error"}:
                break
            time.sleep(0.05)
        assert status["status"] == "completed"
        result = client.get(f"{CASES_URL}/{case_id}/investigation").json()
    assert result["language"] == "en" and not is_spanish(result)
    review = result["report"]["model_review"]
    assert "Deterministic assessment" in review["initial_assessment"]["assessment"]


def test_the_chat_replies_in_the_requested_or_the_saved_language(tmp_path, monkeypatch):
    from app.services import chat_service

    contexts = []

    class GeminiDouble:
        def chat(self, context):
            contexts.append(deepcopy(context))
            return {"answer": "ok", "evidence_refs": [next(iter(context["evidence"]))]}

    monkeypatch.setattr(chat_service, "get_provider", lambda *args: GeminiDouble())
    app = create_app(database_path=tmp_path / "cases.sqlite3")
    with TestClient(app) as client:
        case_id = accept(client, event("a"))
        app.state.investigation_service.store.save_investigation(
            UUID(case_id),
            {"case_id": case_id, "run_id": "r", "language": "en", "report": {}},
        )

        def send(language=None):
            suffix = f"?language={language}" if language else ""
            response = client.post(
                f"{CASES_URL}/{case_id}/messages{suffix}",
                headers={"X-Analyst-Id": "analyst"},
                json={"analyst_id": "analyst", "message": "What happened?"},
            )
            assert response.status_code == 200, response.text

        send()
        send("es")
        assert client.post(
            f"{CASES_URL}/{case_id}/messages?language=fr",
            headers={"X-Analyst-Id": "analyst"},
            json={"analyst_id": "analyst", "message": "x"},
        ).status_code == 422
    assert [context["reply_language"] for context in contexts] == ["en", "es"]


def test_the_chat_prompt_names_the_language_only_when_one_is_known():
    assert llm._reply_instruction({"reply_language": "en"}) == "Reply in English."
    assert llm._reply_instruction({"reply_language": "es"}) == "Reply in Spanish."
    assert llm._reply_instruction({}) == "Reply in the analyst's language."


def test_an_existing_database_gains_the_job_language_column(tmp_path):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE analysis_jobs (case_id TEXT PRIMARY KEY, "
            "status TEXT NOT NULL, error TEXT, "
            "updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "INSERT INTO analysis_jobs (case_id, status) VALUES ('old', 'queued')"
        )
    store = CaseStore(path)
    store.initialize()
    store.initialize()  # idempotent
    # Queued before the column existed: the server default applies.
    assert store.job_language("old") is None
    case = case_for(event("a"))
    case.case_id = f"TEST-{uuid4()}"
    record = store.create(case, uuid4, "en")
    assert store.job_language(record.case_id) == "en"
    other = case_for(event("b"))
    other.case_id = f"TEST-{uuid4()}"
    record = store.create(other, uuid4)
    assert store.job_language(record.case_id) is None


def test_the_language_belongs_to_the_task_that_set_it():
    async def work(language, other):
        with i18n.use_language(language):
            await asyncio.sleep(0.01)
            seen = i18n.language()
            await asyncio.sleep(0.01)
            return seen, i18n.tr("es", "en"), other

    async def both():
        return await asyncio.gather(work("en", "a"), work("es", "b"), work("en", "c"))

    assert asyncio.run(both()) == [
        ("en", "en", "a"), ("es", "es", "b"), ("en", "en", "c"),
    ]
    assert i18n.language() == i18n.default_language()


def test_use_language_nests_restores_and_rejects_unknown_values(monkeypatch):
    monkeypatch.setenv("REPORT_LANGUAGE", "en")
    assert i18n.language() == "en"
    with i18n.use_language("es"):
        assert i18n.language() == "es"
        with i18n.use_language(None):  # None keeps the current one
            assert i18n.language() == "es"
    assert i18n.language() == "en"
    with pytest.raises(ValueError):
        with i18n.use_language("fr"):
            pass
    # An invalid server default falls back to es.
    monkeypatch.setenv("REPORT_LANGUAGE", "fr")
    assert i18n.default_language() == "es"


def test_the_mcp_servers_receive_the_language_of_the_run(monkeypatch):
    from orchestrator.client import SERVERS, McpToolClient

    monkeypatch.setenv("REPORT_LANGUAGE", "es")
    with i18n.use_language("en"):
        assert McpToolClient(SERVERS["mitre"]).params.env["REPORT_LANGUAGE"] == "en"
    assert McpToolClient(SERVERS["mitre"]).params.env["REPORT_LANGUAGE"] == "es"
    assert json.dumps(i18n.LANGUAGES)
