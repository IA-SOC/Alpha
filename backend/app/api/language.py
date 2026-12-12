"""The optional `language` query parameter of the operations that generate text."""

from typing import Annotated, Literal

from fastapi import Query

LanguageQuery = Annotated[
    Literal["en", "es"] | None,
    Query(
        description=(
            "Language of the generated text (en or es). Omitted: the language of the "
            "stored investigation, or the server default for a new one."
        )
    ),
]
