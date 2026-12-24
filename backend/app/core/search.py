"""The search of a list: what's taken as `search`, and how a column is compared with it.

An address takes it as `search: Search = ""`, and so does a field of a body. Empty means no search: `if search:`.
"""
from typing import Annotated

from pydantic import BeforeValidator, Field
from sqlalchemy import ColumnElement

from app.core.text import clean_text


def _words(typed: object) -> object:
    # Without zero bytes, which the database can't look for, and without the spaces around it.
    # What isn't text, which only a body can send, is left for the type check to refuse.
    return clean_text(typed).strip() if isinstance(typed, str) else typed


# Cleaned first, then checked. The limit is written first, so that it counts as the text's own (string_too_long).
Search = Annotated[str, Field(max_length=254), BeforeValidator(_words)]


# For both: capitals don't count, and autoescape makes %, _ and \\ plain characters.
def contains(column, words: str) -> ColumnElement[bool]:
    return column.icontains(words, autoescape=True)


def starts_with(column, words: str) -> ColumnElement[bool]:
    return column.istartswith(words, autoescape=True)
