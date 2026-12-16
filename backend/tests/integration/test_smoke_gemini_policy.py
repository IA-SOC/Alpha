"""The demo-policy smoke runs one case and keeps provider failures visible."""

import json

import pytest

from agent import llm
from scripts import smoke_gemini as smoke


@pytest.mark.parametrize("fails", [False, True])
def test_policy_smoke_makes_one_investigation_without_chat(
    monkeypatch,
    capsys,
    fails,
):
    class ProviderDouble:
        name = "gemini"
        model = "gemini-3.6-flash"
        last_model = "gemini-3.6-flash"
        calls = 0
        last_attempts = []

        def review(self, context):
            self.calls += 1
            self.last_attempts = [
                {
                    "model": self.model,
                    "outcome": "timeout" if fails else "ok",
                    "latency_ms": 1,
                }
            ]
            if fails:
                raise TimeoutError("simulated provider failure")
            return llm.MockProvider().review(context)

    provider = ProviderDouble()
    monkeypatch.setattr(llm, "get_provider", lambda *args: provider)
    # Restore every setting the script deliberately owns after this test.
    for key, value in smoke.demo_policy_environment().items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-test-key")
    if fails:
        with pytest.raises(AssertionError):
            smoke.demo_policy_smoke()
    else:
        smoke.demo_policy_smoke()
    text = capsys.readouterr().out
    events = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    assert provider.calls == 1
    assert not any(event["event"] == "chat" for event in events)
    assert any(event["event"] == "pass" for event in events) is not fails
    assert "synthetic-test-key" not in text
    if fails:
        [result] = [event for event in events if event["event"] == "investigation"]
        assert result["status"] == "error" and result["error_type"] == "TimeoutError"
