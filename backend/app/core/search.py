"""The search of a list: what's taken as `search`, how a column is compared with it, and fields like role:admin.

An address takes it as `search: Search = ""`, and so does a field of a body. Empty means no search: `if search:`.
"""
from collections.abc import Callable
import re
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


# What a row has to meet to hold these words.
Fits = Callable[[str], ColumnElement[bool]]


def field_conditions(search: str, fields: dict[str, Fits], plain: Fits) -> list[ColumnElement[bool]]:
    """What a row has to meet to be found, all of it. Nothing for an empty search.

    `fields` are what can be typed as name:value: `role:admin`, `role: admin`, or `name:"raj iyer"` for a value
    with a space. The words beside them stay one text, which `plain` looks for. A name that isn't a field, as in
    team:red, is such a word, and a field without a value is left out.
    """
    names = "|".join(fields)
    # A field starts a word, in capitals or not. A closing quote that's missing is at the end of the text.
    # The value of `role: status:blocked` is nothing, not the next field.
    field = re.compile(rf'(?<!\S)(?ai:({names})):\s*(?:"([^"]*)"?|(?!(?ai:{names}):)(\S*))\s*')
    conditions = [
        fields[name.lower()](value) for name, quoted, bare in field.findall(search) if (value := quoted or bare)
    ]
    words = field.sub("", search).strip()
    if words:
        conditions.append(plain(words))
    return conditions
