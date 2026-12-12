"""Language of the text the agent generates itself (en or es).

The language of a run comes from the request that started it (`use_language`);
without one, REPORT_LANGUAGE (default es) applies. It lives in a ContextVar, so runs
that execute at the same time with different languages never see each other's.
Protocol values (confidence levels, statuses, roles) are not translated: the
frontend does that.
"""

import os
from contextlib import contextmanager
from contextvars import ContextVar

LANGUAGES = ("en", "es")
_requested: ContextVar[str | None] = ContextVar("report_language", default=None)


def default_language() -> str:
    value = os.getenv("REPORT_LANGUAGE", "es").strip().lower()
    return value if value in LANGUAGES else "es"


def language() -> str:
    return _requested.get() or default_language()


@contextmanager
def use_language(value: str | None):
    """Generate in `value` (en or es) inside the block.

    None keeps the current language.
    """
    if value is not None and value not in LANGUAGES:
        raise ValueError(f"Unsupported language: {value!r}")
    token = _requested.set(value or _requested.get())
    try:
        yield
    finally:
        _requested.reset(token)


def tr(es: str, en: str) -> str:
    """The Spanish text by default, the English one when the language is en."""
    return en if language() == "en" else es


# Confidence levels stay in Spanish as protocol values; only the words inside generated
# text change.
_CONFIDENCE_EN = {
    "alta": "high",
    "media": "medium",
    "baja": "low",
    "insuficiente": "insufficient",
}


def confidence_word(level: str) -> str:
    """How a confidence level reads inside text in the current language (#243)."""
    return _CONFIDENCE_EN.get(level, level) if language() == "en" else level
