"""Keep the opt-in live smoke inside its agreed profile and request budget."""

import pytest

from scripts import smoke_gemini as smoke


def test_demo_policy_retains_the_callers_secret_without_logging_it(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-test-key")
    settings = smoke.demo_policy_environment()
    assert "GEMINI_API_KEY" not in settings
    assert settings["GEMINI_MAX_OUTPUT_TOKENS"] == "4096"
    assert settings["LLM_TIMEOUT_SECONDS"] == "240"
    assert settings["GEMINI_MODEL"] == "gemini-3.6-flash"
    assert settings["GEMINI_FALLBACK_MODELS"] == "gemini-3.5-flash"


@pytest.mark.parametrize(
    "change, message",
    [
        ("GEMINI_FALLBACK_MODELS=backup,extra", "six-attempt"),
        ("LLM_TIMEOUT_SECONDS=241", "240-second"),
    ],
)
def test_a_changed_profile_cannot_silently_expand_the_live_budget(
    tmp_path,
    monkeypatch,
    change,
    message,
):
    original = smoke.DEMO_PROFILE.read_text(encoding="utf-8")
    key = change.partition("=")[0]
    lines = [
        change if line.startswith(key + "=") else line for line in original.splitlines()
    ]
    profile = tmp_path / "public.env"
    profile.write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setattr(smoke, "DEMO_PROFILE", profile)
    with pytest.raises(ValueError, match=message):
        smoke.demo_policy_environment()
