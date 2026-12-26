import asyncio
from typing import Annotated

from pydantic import Field
from sqlalchemy import Select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as NoFreeConnection
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

LARGEST_INTEGER = 2**31 - 1  # what the database's integer can hold, so also the largest id there can be
# A whole number from 1 that the database can hold: an id, or one of an app's limits.
PositiveInteger = Annotated[int, Field(ge=1, le=LARGEST_INTEGER)]


# How long the gateway waits for one statement. The slowest one of a page took 0.3 seconds with 100,000 requests in the
# log, and locks are only held for moments. So one that takes this long means that the database hangs.
STATEMENT_SECONDS = 10


def create_engine_for_url(database_url: str, statement_seconds: float | None = None) -> AsyncEngine:
    """`statement_seconds` is only for the gateway: a script may add so many rows at once that it takes longer."""
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        # Or a failed statement's text in the log would hold password hashes and people's prompts.
        hide_parameters=True,
        # Plan each statement for its own values. Otherwise, from about its 6th use on a connection, PostgreSQL
        # may keep one plan for any value: a search then reads the whole table by index, in one process, and
        # takes 3 times as long.
        connect_args={
            "server_settings": {"plan_cache_mode": "force_custom_plan"},
            "timeout": 5,  # seconds to connect. The usual 60 are too long for an app that waits.
            "command_timeout": statement_seconds,
        },
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def read_dict(session: AsyncSession, query: Select) -> dict:
    """What a query of two columns finds, as {first: second}."""
    return dict((await session.execute(query)).all())


# How PostgreSQL's codes start when it can't be used: the connection failed (08), it's being stopped or is starting up
# (57P), or it has too many connections (53300).
DOWN_CODES = ("08", "57P", "53300")


def is_database_down(error: Exception) -> bool:
    """Whether the database couldn't be reached, or didn't answer in time. Its other errors, such as a rule that was
    broken, are bugs."""
    if isinstance(error, DBAPIError):
        code = getattr(error.orig, "sqlstate", None) or ""
        return error.connection_invalidated or code.startswith(DOWN_CODES)
    return isinstance(error, OSError | NoFreeConnection)  # a TimeoutError is an OSError too


async def check_database(engine: AsyncEngine, timeout_seconds: float = 2.0) -> bool:
    async def _ping() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(_ping(), timeout=timeout_seconds)
        return True
    except Exception:  # noqa: BLE001 - whatever went wrong, the database can't be used
        return False
