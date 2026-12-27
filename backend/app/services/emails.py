"""Sends every email the gateway writes: through Gmail, or to the gateway's log while .env has no app password."""
import asyncio
from collections.abc import Coroutine, Sequence
from email.message import EmailMessage
import os
import smtplib
import ssl
import sys
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import IS_APPROVED_ADMIN, DashboardUser

GMAIL = ("smtp.gmail.com", 465)  # TLS from the first byte
TIMEOUT_SECONDS = 10
# A Gmail that refuses would otherwise write a line for every email there is to send.
SECONDS_BETWEEN_FAILURE_LINES = 600
SECONDS_TO_FINISH = 5


def short_reason(exc: BaseException) -> str:
    """For the log. The first line only: a database error goes on with the values of its query."""
    return f"{type(exc).__name__}: {str(exc).partition(chr(10))[0]}"


async def admin_addresses(session_factory: async_sessionmaker[AsyncSession]) -> Sequence[str]:
    async with session_factory() as session:
        return (await session.scalars(select(DashboardUser.email).where(IS_APPROVED_ADMIN))).all()


class Emails:
    def __init__(self) -> None:
        self.address = os.environ.get("GMAIL_ADDRESS", "").strip()
        # Google shows an app password in groups of four, and the spaces aren't part of it.
        self._password = "".join(os.environ.get("GMAIL_APP_PASSWORD", "").split())
        self.to_log_only = not (self.address and self._password)
        self._tasks: set[asyncio.Task] = set()
        # One at a time: a Gmail that doesn't answer mustn't use up the threads that check passwords.
        self._one_at_a_time = asyncio.Lock()
        self._failure_logged_at: float | None = None
        self._unsent = 0  # emails on their way to Gmail or waiting for their turn

    def say_if_to_log_only(self) -> None:
        if self.to_log_only:
            print("No GMAIL_ADDRESS and GMAIL_APP_PASSWORD in .env: emails are written to this log instead.", flush=True)

    async def send(self, to: str, subject: str, text: str) -> bool:
        """One email to one person. False if it couldn't be sent: the reason is then in the log."""
        if self.to_log_only:
            print(f"Email to {to}\nSubject: {subject}\n\n{text}", flush=True)
            return True
        self._unsent += 1
        try:
            # Refuses a line break, so nothing typed by a person can add a header.
            message = EmailMessage()
            message["From"] = self.address
            message["To"] = to
            message["Subject"] = subject
            message.set_content(text)
            async with self._one_at_a_time:
                await asyncio.to_thread(self._deliver, message, to)
        # Anything: an odd address alone can raise several kinds of error. Whatever fails for one person is logged
        # here, and the next one is still sent to.
        except Exception as exc:  # noqa: BLE001
            self._log_failure(exc)
            return False
        finally:
            self._unsent -= 1
        return True

    async def send_to_admins(
        self, session_factory: async_sessionmaker[AsyncSession], subject: str, text: str
    ) -> bool:
        """An email to every approved admin. True if any was sent."""
        return await self.send_to_each(await admin_addresses(session_factory), subject, text)

    async def send_to_each(self, addresses: Sequence[str], subject: str, text: str) -> bool:
        """Each gets their own, so nobody sees the others' addresses. True if any was sent."""
        # All at once, so that each one not sent yet is counted if the gateway stops. They still go out one by one.
        return any(await asyncio.gather(*(self.send(to, subject, text) for to in addresses)))

    def in_background(self, sending: Coroutine) -> None:
        """Run this without anybody waiting for it."""
        task = asyncio.create_task(sending)
        self._tasks.add(task)  # or Python could drop the task halfway
        task.add_done_callback(self._ended)

    def _ended(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (exc := task.exception()):
            print(f"Warning: an email couldn't be sent: {short_reason(exc)}", file=sys.stderr, flush=True)

    async def finish(self) -> None:
        """As the gateway stops: give what's being sent a moment, then give up on it."""
        if not self._tasks:
            return
        _, unfinished = await asyncio.wait(self._tasks, timeout=SECONDS_TO_FINISH)
        if unfinished and self._unsent:
            print(f"Warning: gave up on {self._unsent} email(s) as the gateway stops.", file=sys.stderr, flush=True)
        for task in unfinished:
            task.cancel()
        await asyncio.gather(*unfinished, return_exceptions=True)

    def _deliver(self, message: EmailMessage, to: str) -> None:
        # Without a context of our own, smtplib doesn't check that it's really Gmail that answers.
        with smtplib.SMTP_SSL(*GMAIL, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context()) as gmail:
            gmail.login(self.address, self._password)
            gmail.send_message(message, to_addrs=[to])

    def _log_failure(self, exc: Exception) -> None:
        now = time.monotonic()
        if self._failure_logged_at is not None and now - self._failure_logged_at < SECONDS_BETWEEN_FAILURE_LINES:
            return
        self._failure_logged_at = now
        reason = f"{type(exc).__name__}: {exc}".replace(self._password, "***")
        print(f"Warning: an email couldn't be sent: {reason}", file=sys.stderr, flush=True)
