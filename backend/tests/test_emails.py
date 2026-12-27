"""Task 110: each admin gets an email when someone waits for approval."""
import asyncio
import smtplib
import ssl
import threading

import pytest

from app.core.settings import SettingsError, load_settings
from app.services import emails as emails_module
from app.services.emails import Emails
from tests.helpers import (
    StandInGmail,
    make_settings,
    running_gateway,
    set_person,
    sign_up,
    write_settings_file,
)


def _admins_are_read(monkeypatch, client, addresses=(), error=None):
    """Sending to the admins finds these addresses, or the database fails."""

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc_info):
            pass

        async def scalars(self, query):
            if error:
                raise error
            return self

        def all(self):
            return list(addresses)

    monkeypatch.setattr(client.app.state, "session_factory", Session)


async def _sign_up_these(client, *names):
    for name in names:
        answer = await sign_up(client, name, f"{name.lower()}@example.com")
        assert answer.status_code == 200
        await client.app.state.emails.finish()


async def _two_admins_then(client, engine, gmail):
    """Raj and Ana are admins, Mia a viewer and Tom a removed admin. Forgets the emails about them."""
    await _sign_up_these(client, "Raj", "Ana", "Mia", "Tom")
    for name, role, status in (("Ana", "admin", "approved"), ("Mia", "viewer", "approved"), ("Tom", "admin", "removed")):
        await set_person(engine, name, "role", role)
        await set_person(engine, name, "status", status)
    gmail.sent.clear()


async def test_each_approved_admin_gets_their_own_email(engine, monkeypatch):
    gmail = StandInGmail(monkeypatch)
    async with running_gateway(make_settings(dashboard_url="https://gateway.example.com")) as client:
        await _two_admins_then(client, engine, gmail)
        await _sign_up_these(client, "Zoe")

    assert sorted(to for to, _ in gmail.sent) == [["ana@example.com"], ["raj@example.com"]]
    for to, message in gmail.sent:
        assert message["To"] == to[0]
        assert message["From"] == "gateway@example.com"
        assert message["Subject"] == "Zoe is waiting for approval"
        assert "Zoe (zoe@example.com)" in message.get_content()
        assert "https://gateway.example.com/people" in message.get_content()


async def test_it_goes_to_gmail_over_checked_tls_with_a_timeout(engine, monkeypatch):
    gmail = StandInGmail(monkeypatch)
    async with running_gateway() as client:
        await _sign_up_these(client, "Raj", "Mia")

    [(host, port, timeout, context)] = gmail.connections
    assert (host, port) == ("smtp.gmail.com", 465)
    assert timeout > 0
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert gmail.logins == [("gateway@example.com", "abcdefghijklmnop")]


async def test_the_first_person_waits_for_nobody_so_no_email_goes_out(engine, monkeypatch):
    gmail = StandInGmail(monkeypatch)
    async with running_gateway() as client:
        await _sign_up_these(client, "Raj")
    assert gmail.connections == []


async def test_a_refused_sign_up_sends_nothing(engine, monkeypatch):
    gmail = StandInGmail(monkeypatch)
    async with running_gateway() as client:
        await _sign_up_these(client, "Raj", "Mia")
        gmail.sent.clear()
        assert (await sign_up(client, "Mia", "mia@example.com")).status_code == 409
    assert gmail.sent == []


async def test_the_sign_up_does_not_wait_for_gmail(engine, monkeypatch):
    gmail = StandInGmail(monkeypatch)
    answered = threading.Event()
    send = gmail.send_message
    gmail.send_message = lambda message, to_addrs: answered.wait(10) and send(message, to_addrs)
    async with running_gateway() as client:
        await sign_up(client)
        async with asyncio.timeout(5):
            answer = await sign_up(client, "Mia", "mia@example.com")
        assert answer.status_code == 200
        assert gmail.sent == []
        answered.set()
    # Stopping the gateway let the email finish.
    assert [to for to, _ in gmail.sent] == [["raj@example.com"]]


async def test_stopping_gives_up_on_emails_that_take_too_long_and_says_how_many(engine, monkeypatch, capsys):
    gmail = StandInGmail(monkeypatch)
    monkeypatch.setattr(emails_module, "SECONDS_TO_FINISH", 0.1)
    release = threading.Event()
    gmail.send_message = lambda message, to_addrs: release.wait(10)
    async with running_gateway() as client:
        await sign_up(client)
        await sign_up(client, "Mia", "mia@example.com")
        waiting = set(client.app.state.emails._tasks)
        async with asyncio.timeout(5):
            await client.app.state.emails.finish()
        err = capsys.readouterr().err
    release.set()
    assert [task.cancelled() for task in waiting] == [True]
    assert "gave up on 1 email(s)" in err
    assert "@" not in err


@pytest.mark.parametrize(
    "error",
    [
        smtplib.SMTPAuthenticationError(535, b"not accepted: abcdefghijklmnop"),
        TimeoutError("timed out"),
    ],
)
async def test_the_sign_up_works_when_gmail_fails_and_the_log_has_no_password(engine, monkeypatch, capsys, error):
    StandInGmail(monkeypatch, error=error)
    async with running_gateway() as client:
        await _sign_up_these(client, "Raj", "Mia")

    out, err = capsys.readouterr()
    assert f"an email couldn't be sent: {type(error).__name__}" in err
    assert "abcd" not in out + err


async def test_a_gmail_that_keeps_failing_is_logged_once_in_ten_minutes(engine, monkeypatch, capsys):
    gmail = StandInGmail(monkeypatch, error=OSError("no network"))
    async with running_gateway() as client:
        await _sign_up_these(client, "Raj", "Mia", "Tom")

    assert len(gmail.logins) == 2  # it's still tried every time
    assert capsys.readouterr().err.count("couldn't be sent") == 1


@pytest.mark.parametrize("odd", ["x:;@a.co", "a@[b.co"])
async def test_one_address_that_cannot_be_sent_to_does_not_stop_the_others(engine, monkeypatch, capsys, odd):
    gmail = StandInGmail(monkeypatch)
    async with running_gateway() as client:
        await _sign_up_these(client, "Raj")
        _admins_are_read(monkeypatch, client, [odd, "ana@example.com"])
        state = client.app.state
        assert await state.emails.send_to_admins(state.session_factory, "Hi", "text") is True

    assert [to for to, _ in gmail.sent] == [["ana@example.com"]]
    assert "an email couldn't be sent: AttributeError" in capsys.readouterr().err


async def test_a_database_that_fails_in_the_background_is_in_the_log(engine, monkeypatch, capsys):
    gmail = StandInGmail(monkeypatch)
    async with running_gateway() as client:
        _admins_are_read(monkeypatch, client, error=OSError("database is gone\n[parameters: secret]"))
        state = client.app.state
        state.emails.in_background(state.emails.send_to_admins(state.session_factory, "Hi", "text"))
        await state.emails.finish()

    assert gmail.sent == []
    err = capsys.readouterr().err
    assert "an email couldn't be sent: OSError: database is gone" in err
    assert "parameters" not in err


@pytest.mark.parametrize("missing", ["GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"])
async def test_without_both_settings_the_email_goes_to_the_log(engine, monkeypatch, capsys, missing):
    gmail = StandInGmail(monkeypatch)
    monkeypatch.delenv(missing)
    async with running_gateway() as client:
        assert "emails are written to this log instead" in capsys.readouterr().out
        await _sign_up_these(client, "Raj", "Mia")

    assert gmail.connections == []
    out = capsys.readouterr().out
    assert "Email to raj@example.com\nSubject: Mia is waiting for approval" in out
    assert "http://localhost:5173/people" in out


@pytest.mark.parametrize("to, subject", [("a@b.com\r\nBcc: x@y.com", "Hi"), ("a@b.com", "Hi\nBcc: x@y.com")])
async def test_a_line_break_adds_no_header_and_sends_nothing(monkeypatch, capsys, to, subject):
    gmail = StandInGmail(monkeypatch)
    assert await Emails().send(to, subject, "text") is False
    assert gmail.connections == []
    assert "couldn't be sent" in capsys.readouterr().err


@pytest.mark.parametrize(
    "written, read",
    [(None, "http://localhost:5173"), ("https://gateway.example.com/", "https://gateway.example.com")],
)
def test_the_dashboard_address_comes_from_the_settings_and_may_be_left_out(tmp_path, written, read):
    assert load_settings(write_settings_file(tmp_path, dashboard_url=written)).dashboard_url == read


def test_a_dashboard_address_without_http_stops_the_start(tmp_path):
    with pytest.raises(SettingsError, match="dashboard_url must start with http:// or https://"):
        load_settings(write_settings_file(tmp_path, dashboard_url="gateway.example.com"))


async def test_no_test_can_reach_a_real_mail_server():
    with pytest.raises(AssertionError, match="tried to reach smtp.gmail.com"):
        smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=1)
