"""The search of a list: what an address takes as `search`, and how a column is compared with it.

An address takes it as `search: Search = ""`, and empty means no search: `if search:`.
"""
from typing import Annotated

from fastapi import Query
from pydantic import BeforeValidator
from sqlalchemy import ColumnElement

from app.core.text import clean_text


def _words(typed: str) -> str:
    # Without zero bytes, which the database can't look for, and without the spaces around it.
    return clean_text(typed).strip()


# Its length is checked after that.
Search = Annotated[str, BeforeValidator(_words), Query(max_length=254)]


# For both: capitals don't count, and autoescape makes %, _ and \\ plain characters.
def contains(column, words: str) -> ColumnElement[bool]:
    return column.icontains(words, autoescape=True)


def starts_with(column, words: str) -> ColumnElement[bool]:
    return column.istartswith(words, autoescape=True)
