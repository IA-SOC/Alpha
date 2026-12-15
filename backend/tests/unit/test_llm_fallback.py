import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from agent import llm
from agent.llm import GeminiProvider, ProviderUnavailable


def _response():
    return SimpleNamespace(
        text='{"items":[{"rank":1,"assessment":"weak",'
        '"explanation":"Needs review","cited_alert_ids":["a-1"]}]}'
    )


def _client(monkeypatch, outcomes):
    from google import genai

    client = Mock()
    client.models.generate_content.side_effect = outcomes
    monkeypatch.setattr(genai, "Client", Mock(return_value=client))
    return client


def _provider(**kwargs):
    return GeminiProvider("test-secret", sleep=lambda _: None, **kwargs)


def test_retries_retryable_503_before_success(monkeypatch):
    from google.genai.errors import ServerError
    from google.genai.types import ThinkingLevel

    client = _client(monkeypatch, [ServerError(503, {}), _response()])
    provider = _provider(model="primary", retry_attempts=2, thinking_level="high")
    output, _ = provider.review({"hypotheses": []})
    assert output["items"][0]["rank"] == 1
    assert [item["outcome"] for item in provider.last_attempts] == ["http_503", "ok"]
    calls = client.models.generate_content.call_args_list
    assert [call.kwargs["model"] for call in calls] == [
        "primary",
        "primary",
    ]
    assert client.models.generate_content.call_args.kwargs["config"][
        "thinking_config"
    ] == {"thinking_level": ThinkingLevel.HIGH}


def test_uses_fallback_after_primary_retry_budget(monkeypatch):
    from google.genai.errors import ServerError

    _client(monkeypatch, [ServerError(503, {}), _response()])
    provider = _provider(
        model="primary", fallback_models=["backup"], retry_attempts=0,
        thinking_level="high",
    )
    output, _ = provider.review({"hypotheses": []})
    assert output["items"]
    assert provider.last_model == "backup"
    assert [item["model"] for item in provider.last_attempts] == ["primary", "backup"]


def test_model_review_reports_fallback_model(monkeypatch):
    from google.genai.errors import ServerError

    _client(monkeypatch, [ServerError(503, {}), _response()])
    provider = _provider(
        model="primary", fallback_models=["backup"], retry_attempts=0,
        thinking_level="high",
    )
    monkeypatch.setattr(llm, "get_provider", lambda: provider)

    async def guard_call(name, payload):
        if name == "prepare_model_context":
            return {"hypotheses": [], "stats": {}}
        return {"items": [], "rejected": []}

    result = asyncio.run(llm.build_model_review([], [], guard_call))
    assert result["status"] == "ok"
    assert result["model"] == "backup"
    assert result["fallback_used"] is True
    assert result["primary_model"] == "primary"
    assert result["analyzed_at"].endswith("+00:00")
    assert result["fallback_reason"] == (
        "backup was used because the earlier model failed: "
        "primary: overloaded or unavailable (503) x1."
    )


def test_does_not_retry_non_retryable_400(monkeypatch):
    from google.genai.errors import ClientError

    client = _client(monkeypatch, [ClientError(400, {})])
    provider = _provider(model="primary", retry_attempts=2, thinking_level="high")
    with pytest.raises(ClientError):
        provider.review({"hypotheses": []})
    assert client.models.generate_content.call_count == 1
    assert provider.last_attempts[0]["outcome"] == "http_400"


def test_build_model_review_returns_all_failed_attempts_without_key(monkeypatch):
    from google.genai.errors import ServerError

    _client(monkeypatch, [ServerError(503, {}), ServerError(503, {})])
    provider = _provider(
        model="primary", fallback_models=["backup"], retry_attempts=0,
        thinking_level="high",
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret")
    monkeypatch.setattr(llm, "get_provider", lambda: provider)

    async def guard_call(name, payload):
        if name == "prepare_model_context":
            return {"hypotheses": [], "stats": {}}
        return {"items": [], "rejected": []}

    result = asyncio.run(llm.build_model_review([], [], guard_call))
    assert result["status"] == "error"
    assert [item["outcome"] for item in result["attempts"]] == [
        "http_503",
        "http_503",
    ]
    assert "test-secret" not in str(result)
    assert result["fallback_used"] is False  # nothing answered, so no fallback was used


def test_get_provider_defaults_to_high_thinking(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_THINKING_LEVEL", raising=False)
    provider = llm.get_provider()
    assert provider.thinking_level == "high"


def test_review_has_no_output_cap_unless_configured(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MAX_OUTPUT_TOKENS", raising=False)
    assert llm.get_provider().max_output_tokens is None
    monkeypatch.setenv("GEMINI_MAX_OUTPUT_TOKENS", "4096")
    assert llm.get_provider().max_output_tokens == 4096


def test_invalid_thinking_level_is_unavailable(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "maximum")
    with pytest.raises(ProviderUnavailable, match="GEMINI_THINKING_LEVEL"):
        llm.get_provider()


def test_httpx_read_timeout_is_retried_and_logged_as_timeout(monkeypatch):
    client = _client(monkeypatch, [httpx.ReadTimeout("slow"), _response()])
    provider = _provider(model="primary", retry_attempts=1)
    output, _ = provider.review({"hypotheses": []})
    assert output["items"]
    assert client.models.generate_content.call_count == 2
    assert [a["outcome"] for a in provider.last_attempts] == ["timeout", "ok"]


def test_httpx_connect_error_moves_to_the_fallback_model(monkeypatch):
    _client(monkeypatch, [httpx.ConnectError("down"), _response()])
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=0)
    provider.review({"hypotheses": []})
    assert provider.last_model == "backup"
    assert [a["outcome"] for a in provider.last_attempts] == ["connection", "ok"]


def test_chat_retries_and_has_no_output_cap_by_default(monkeypatch):
    from google.genai.errors import ServerError

    answer = SimpleNamespace(text='{"answer":"ok","evidence_refs":[]}')
    client = _client(monkeypatch, [ServerError(503, {}), answer])
    provider = _provider(model="primary", retry_attempts=1)
    assert provider.chat({"current_message": "hi"})["answer"] == "ok"
    config = client.models.generate_content.call_args.kwargs["config"]
    assert config["max_output_tokens"] is None


def test_fallback_reason_is_none_when_the_first_model_answers():
    attempts = [{"model": "primary", "outcome": "ok", "latency_ms": 5}]
    assert llm.fallback_reason(attempts, "primary") is None
    assert llm.fallback_reason([], None) is None


def test_fallback_reason_in_spanish_groups_repeated_failures():
    attempts = [
        {"model": "primary", "outcome": "http_503", "latency_ms": 1},
        {"model": "primary", "outcome": "http_504", "latency_ms": 2},
        {"model": "backup", "outcome": "ok", "latency_ms": 3},
    ]
    reason = llm.fallback_reason(attempts, "backup", "es")
    assert reason == (
        "Se usó backup porque falló antes: primary: saturado o no disponible (503), "
        "no respondió a tiempo (504) x2."
    )


def test_failed_review_records_when_and_primary_model_but_no_fallback(monkeypatch):
    from google.genai.errors import ServerError

    _client(monkeypatch, [ServerError(503, {})])
    provider = _provider(model="primary", retry_attempts=0)
    monkeypatch.setattr(llm, "get_provider", lambda: provider)

    async def guard_call(name, payload):
        return {"hypotheses": [], "stats": {}}

    result = asyncio.run(llm.build_model_review([], [], guard_call))
    assert result["status"] == "error" and result["primary_model"] == "primary"
    assert result["fallback_used"] is False and result["fallback_reason"] is None
    assert result["analyzed_at"]


async def _guard_call(name, payload):
    if name == "prepare_model_context":
        return {"hypotheses": [], "stats": {}}
    return {"items": [], "rejected": []}


def test_hung_primary_leaves_time_for_the_fallback(monkeypatch):
    import time

    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "90")
    now = [0.0]
    monkeypatch.setattr(llm, "time", SimpleNamespace(
        monotonic=lambda: now[0], perf_counter=time.perf_counter,
    ))
    timeouts = []

    def generate(model, contents, config):
        timeouts.append(config["http_options"]["timeout"])
        if model == "primary":
            now[0] += timeouts[-1] / 1000  # hangs for its whole share
            raise httpx.ReadTimeout("hung")
        return _response()

    _client(monkeypatch, generate)
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=0)
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    result = asyncio.run(llm.build_model_review([], [], _guard_call))
    assert timeouts == [45000, 45000]
    assert result["status"] == "ok" and result["fallback_used"] is True
    assert result["attempts"] is not provider.last_attempts


def test_internal_deadline_beats_outer_wait_for(monkeypatch):
    import time

    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "1")
    # A real 1 s deadline is under Gemini's minimum;
    # this test is only about the outer wait_for.
    monkeypatch.setattr(llm, "MIN_ATTEMPT_SECONDS", 0)

    def generate(model, contents, config):
        time.sleep(config["http_options"]["timeout"] / 1000)
        raise httpx.ReadTimeout("slow")

    _client(monkeypatch, generate)
    provider = _provider(model="primary", retry_attempts=0)
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    result = asyncio.run(llm.build_model_review([], [], _guard_call))
    assert result["status"] == "error" and result["error"].startswith("ReadTimeout")
    assert [a["outcome"] for a in result["attempts"]] == ["timeout"]
    assert result["attempts"] is not provider.last_attempts


def test_408_and_502_are_retried_and_explained():
    from google.genai.errors import ServerError

    assert GeminiProvider._retryable(ServerError(502, {}))
    assert GeminiProvider._retryable(SimpleNamespace(code=408))
    attempts = [
        {"model": "primary", "outcome": "http_408", "latency_ms": 1},
        {"model": "primary", "outcome": "http_502", "latency_ms": 1},
        {"model": "backup", "outcome": "ok", "latency_ms": 1},
    ]
    assert llm.fallback_reason(attempts, "backup", "es") == (
        "Se usó backup porque falló antes: primary: tiempo de espera de la "
        "solicitud (408), puerta de enlace incorrecta (502) x2."
    )
    assert "bad gateway (502)" in llm.fallback_reason(attempts, "backup")


def test_invalid_answer_moves_to_the_fallback_model(monkeypatch):
    _client(monkeypatch, [SimpleNamespace(text="not json"), _response()])
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=0)
    output, _ = provider.review({"hypotheses": []})
    assert output["items"] and provider.last_model == "backup"
    assert [a["outcome"] for a in provider.last_attempts] == ["invalid_response", "ok"]
    assert "empty or invalid answer" in llm.fallback_reason(
        provider.last_attempts, "backup"
    )


def test_duplicate_fallback_models_are_not_retried(monkeypatch):
    from google.genai.errors import ServerError

    monkeypatch.setenv("GEMINI_MODEL", "same")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "same, other ,same")
    assert llm._gemini_models() == ["same", "other"]
    client = _client(monkeypatch, [ServerError(503, {})])
    provider = _provider(model="same", fallback_models=["same"], retry_attempts=0)
    with pytest.raises(ServerError):
        provider.review({"hypotheses": []})
    assert client.models.generate_content.call_count == 1


def test_failed_review_reports_the_model_that_failed_last(monkeypatch):
    from google.genai.errors import ClientError, ServerError

    _client(monkeypatch, [ServerError(503, {}), ClientError(400, {})])
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=0)
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    result = asyncio.run(llm.build_model_review([], [], _guard_call))
    assert result["status"] == "error"
    assert result["model"] == "backup" and result["primary_model"] == "primary"


def test_invalid_answer_skips_to_the_next_model_without_same_model_retry(monkeypatch):
    client = _client(monkeypatch, [SimpleNamespace(text="not json"), _response()])
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=2)
    provider.review({"hypotheses": []})
    assert client.models.generate_content.call_count == 2
    assert [a["outcome"] for a in provider.last_attempts] == ["invalid_response", "ok"]
    assert provider.last_model == "backup"


# --- #212: bounded attempts inside the overall deadline ---
def _fake_clock(monkeypatch, seconds="90"):
    """A clock the test moves by hand."""
    import time

    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", seconds)
    now = [0.0]
    monkeypatch.setattr(llm, "time", SimpleNamespace(
        monotonic=lambda: now[0], perf_counter=time.perf_counter,
    ))
    return now


def test_a_504_is_not_retried_on_the_same_model(monkeypatch):
    from google.genai.errors import ServerError

    client = _client(monkeypatch, [ServerError(504, {}), _response()])
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=2)
    provider.review({"hypotheses": []})
    assert client.models.generate_content.call_count == 2
    assert [(a["model"], a["outcome"]) for a in provider.last_attempts] == [
        ("primary", "http_504"), ("backup", "ok"),
    ]


def test_a_503_is_still_retried_on_the_same_model(monkeypatch):
    from google.genai.errors import ServerError

    outcomes = [ServerError(503, {}), ServerError(503, {}), _response()]
    client = _client(monkeypatch, outcomes)
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=2)
    provider.review({"hypotheses": []})
    assert client.models.generate_content.call_count == 3
    assert provider.last_model == "primary"


def test_fast_retries_reuse_the_models_share(monkeypatch):
    from google.genai.errors import ServerError

    now = _fake_clock(monkeypatch)
    timeouts = []

    def generate(model, contents, config):
        timeouts.append(config["http_options"]["timeout"])
        if model == "primary":
            now[0] += 10  # each 503 comes back after 10 s
            raise ServerError(503, {})
        return _response()

    _client(monkeypatch, generate)
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=2)
    provider.review({"hypotheses": []})
    # The primary's 45 s share shrinks by what its attempts used;
    # the fallback gets everything left.
    assert timeouts == [45000, 35000, 25000, 60000]
    assert provider.last_model == "backup"


def test_repeated_hangs_cannot_spend_the_fallbacks_time(monkeypatch):
    now = _fake_clock(monkeypatch)
    timeouts = []

    def generate(model, contents, config):
        timeouts.append(config["http_options"]["timeout"])
        if model == "primary":
            now[0] += timeouts[-1] / 1000  # hangs for its whole timeout
            raise httpx.ReadTimeout("hung")
        return _response()

    client = _client(monkeypatch, generate)
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=2)
    provider.review({"hypotheses": []})
    # No second attempt on the primary: its share is spent.
    assert timeouts == [45000, 45000]
    assert [a["outcome"] for a in provider.last_attempts] == ["timeout", "ok"]
    assert client.models.generate_content.call_count == 2


def test_total_deadline_stops_before_starting_another_model(monkeypatch):
    now = _fake_clock(monkeypatch, seconds="10")

    def generate(model, contents, config):
        now[0] += 20  # overruns the whole deadline
        raise httpx.ReadTimeout("hung")

    client = _client(monkeypatch, generate)
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=2)
    with pytest.raises(TimeoutError, match="total timeout"):
        provider.review({"hypotheses": []})
    assert client.models.generate_content.call_count == 1
    assert [a["model"] for a in provider.last_attempts] == ["primary"]


def test_exhausted_models_report_every_attempt_and_never_a_success(monkeypatch):
    from google.genai.errors import ServerError

    key = "test-secret"
    _client(monkeypatch, [
        ServerError(504, {"message": f"key={key}"}),
        ServerError(503, {"message": key}),
    ])
    provider = _provider(model="primary", fallback_models=["backup"], retry_attempts=0)
    monkeypatch.setenv("GEMINI_API_KEY", key)
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    result = asyncio.run(llm.build_model_review([], [], _guard_call))
    assert result["status"] == "error"
    assert [(a["model"], a["outcome"]) for a in result["attempts"]] == [
        ("primary", "http_504"), ("backup", "http_503"),
    ]
    assert result["fallback_used"] is False
    assert "items" not in result and "initial_assessment" not in result
    assert key not in str(result)


# --- #240: Gemini rejects any request whose deadline is under 10 s ---
def test_a_retry_with_under_ten_seconds_left_is_skipped(monkeypatch):
    from google.genai.errors import ServerError

    now = _fake_clock(monkeypatch, seconds="30")
    timeouts = []

    def generate(model, contents, config):
        timeouts.append(config["http_options"]["timeout"])
        now[0] += 11.5  # each 503 takes 11.5 s, so 7 s are left for a third try
        raise ServerError(503, {})

    client = _client(monkeypatch, generate)
    provider = _provider(model="primary", retry_attempts=2)
    with pytest.raises(TimeoutError, match="10 s") as caught:
        provider.review({"hypotheses": []})
    assert timeouts == [30000, 18500]
    assert client.models.generate_content.call_count == 2
    assert [a["outcome"] for a in provider.last_attempts] == ["http_503", "http_503"]
    assert isinstance(caught.value.__cause__, ServerError)


def test_a_short_share_still_gets_one_valid_attempt(monkeypatch):
    now = _fake_clock(monkeypatch, seconds="24")
    timeouts = []

    def generate(model, contents, config):
        timeouts.append(config["http_options"]["timeout"])
        if model == "primary":
            now[0] += timeouts[-1] / 1000
            raise httpx.ReadTimeout("hung")
        return _response()

    _client(monkeypatch, generate)
    provider = _provider(
        model="primary", fallback_models=["second", "third"], retry_attempts=0)
    provider.review({"hypotheses": []})
    # 24 s over 3 models would be 8 s each, under Gemini's minimum:
    # each one gets 10 s instead.
    assert timeouts == [10000, 10000]
    assert provider.last_model == "second"


def test_the_review_says_time_ran_out(monkeypatch):
    from google.genai.errors import ServerError

    now = _fake_clock(monkeypatch, seconds="30")

    def generate(model, contents, config):
        now[0] += 11.5
        raise ServerError(503, {})

    _client(monkeypatch, generate)
    provider = _provider(model="primary", retry_attempts=2)
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    result = asyncio.run(llm.build_model_review([], [], _guard_call))
    assert result["status"] == "error"
    assert result["error"].startswith("TimeoutError")
    assert "INVALID_ARGUMENT" not in result["error"]


@pytest.mark.parametrize(("seconds", "fallbacks", "expected"), [
    ("90", ["second"], 45000),
    ("20", ["second"], 10000),
    ("24", ["second", "third"], 10000),
])
def test_a_ticking_clock_never_skips_the_primary(
        monkeypatch, seconds, fallbacks, expected):
    import time

    # A real clock moves between reads. This one moves 0.1 ms on every read, so a
    # share of exactly 10 s would look a hair short if the first attempt read the
    # clock again.
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", seconds)
    now = [0.0]

    def monotonic():
        now[0] += 0.0001
        return now[0]

    monkeypatch.setattr(llm, "time", SimpleNamespace(
        monotonic=monotonic, perf_counter=time.perf_counter,
    ))
    calls = []

    def generate(model, contents, config):
        calls.append((model, config["http_options"]["timeout"]))
        return _response()

    _client(monkeypatch, generate)
    provider = _provider(model="primary", fallback_models=fallbacks, retry_attempts=2)
    provider.review({"hypotheses": []})
    assert calls == [("primary", expected)]
    assert provider.last_model == "primary"
    attempts = [(a["model"], a["outcome"]) for a in provider.last_attempts]
    assert attempts == [("primary", "ok")]


def test_a_total_deadline_under_ten_seconds_sends_nothing(monkeypatch):
    _fake_clock(monkeypatch, seconds="6")
    client = _client(monkeypatch, [_response()])
    provider = _provider(model="primary", retry_attempts=2)
    with pytest.raises(TimeoutError, match="10 s"):
        provider.review({"hypotheses": []})
    assert client.models.generate_content.call_count == 0


def test_runtime_policy_keeps_existing_defaults_and_lite_opt_in(monkeypatch):
    for name in (
        "GEMINI_MODEL",
        "GEMINI_FALLBACK_MODELS",
        "GEMINI_RETRY_ATTEMPTS",
        "GEMINI_THINKING_LEVEL",
        "LLM_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret")
    provider = llm.get_provider("gemini")
    assert provider._models() == ["gemini-3.6-flash", "gemini-3.5-flash"]
    assert provider.thinking_level == "high" and provider.retry_attempts == 2
    assert llm.review_timeout_seconds() == 90


@pytest.mark.parametrize("lite", [False, True])
def test_demo_profile_starts_primary_and_records_optional_lite_fallback(
    monkeypatch, lite
):
    from google.genai.errors import ServerError

    profile = Path(__file__).resolve().parents[2] / ".env.demo.example"
    for line in profile.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            key, value = line.split("=", 1)
            monkeypatch.setenv(key, value)
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret")
    models = ["gemini-3.6-flash", "gemini-3.5-flash"]
    if lite:
        models.append("gemini-3.5-flash-lite")
        monkeypatch.setenv("GEMINI_FALLBACK_MODELS", ",".join(models[1:]))
    assert llm.review_timeout_seconds() == 240
    now = _fake_clock(monkeypatch, seconds="240")
    timeouts = []

    def generate(model, contents, config):
        timeouts.append(config["http_options"]["timeout"])
        if model != models[-1]:
            now[0] += 28
            raise ServerError(504, {})
        return _response()

    client = _client(monkeypatch, generate)
    provider = llm.get_provider()
    provider.review({"hypotheses": []})
    assert [
        call.kwargs["model"] for call in client.models.generate_content.call_args_list
    ] == models
    assert timeouts[0] == 240000 // len(models)
    assert min(timeouts) >= 10000
    assert [attempt["outcome"] for attempt in provider.last_attempts] == [
        *["http_504"] * (len(models) - 1),
        "ok",
    ]
    assert provider.last_model == models[-1]
    assert llm.fallback_reason(provider.last_attempts, provider.last_model)
