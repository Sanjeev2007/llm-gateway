"""Dashboard addresses for getting in: sign-up, login, forgot password, log out and who am I.

They aren't under the role check, because people who aren't approved, or not logged in, need them too.
"""

from fastapi import APIRouter, Request, Response
from pydantic import TypeAdapter, ValidationError

from app.core.dashboard_errors import too_many_tries, whole_minutes
from app.core.login_cookie import clear_login_cookie, read_login_cookie, set_login_cookie
from app.models import DashboardUser
from app.schemas.login import ForgotPassword, LogIn, PasswordByLink, SignUp, SignUpCheck, Username
from app.services import logins, password_links, people
from app.services.role_check import LoggedIn

router = APIRouter(prefix="/api")


def _describe(person: DashboardUser) -> dict[str, str]:
    return {"username": person.username, "role": person.role, "status": person.status}


@router.post("/sign-up")
async def sign_up(details: SignUp, request: Request, response: Response) -> dict[str, str]:
    state = request.app.state
    person, cookie_secret = await people.sign_up(
        state.session_factory, details.username, details.password, details.email, state.clock.now()
    )
    set_login_cookie(request, response, cookie_secret)
    if person.status == "waiting":  # the very first person is an admin at once
        people.tell_admins_who_waits(state.emails, state.session_factory, person, state.settings.dashboard_url)
    return _describe(person)


# Open to anyone, like sign-up itself. A POST, so that what's typed is in no address and no log.
@router.post("/sign-up/check")
async def check_sign_up(typed: SignUpCheck, request: Request) -> dict:
    if seconds := request.app.state.sign_up_checks.count_or_wait(request.client.host):
        raise too_many_tries(seconds)
    async with request.app.state.session_factory() as session:
        return {"problem": await people.sign_up_problem(session, typed.username, typed.email)}


@router.post("/login")
async def log_in(details: LogIn, request: Request, response: Response) -> dict[str, str]:
    try:
        username = TypeAdapter(Username).validate_python(details.username)
    except ValidationError:
        username = ""  # nobody can have signed up with this one, or with none
    state = request.app.state
    person, cookie_secret = await logins.log_in(
        state.session_factory,
        state.wrong_passwords,
        username,
        details.password,
        request.client.host,
        state.clock.now(),
    )
    set_login_cookie(request, response, cookie_secret)
    return _describe(person)


@router.post("/forgot-password", status_code=204)
async def forgot_password(typed: ForgotPassword, request: Request) -> None:
    """The same answer whether or not the email has an account."""
    state = request.app.state
    # Said, or three made-up emails would silently end this for everyone at the same address.
    if seconds := state.password_emails.count_or_wait(("address", request.client.host)):
        raise too_many_tries(seconds)
    # Not said: someone else at another address may have asked for this email.
    if state.password_emails.count_or_wait(("email", logins.without_capitals(typed.email))):
        return
    # Looking the email up is in the background too, or how long the answer takes would tell what it found.
    state.emails.in_background(
        password_links.send_link(
            state.emails, state.session_factory, typed.email, state.settings.dashboard_url, state.clock.now()
        )
    )


# The link alone says whose password it is. Who is logged in on this browser doesn't matter and isn't looked at.
@router.post("/new-password")
async def set_new_password(change: PasswordByLink, request: Request) -> dict[str, int]:
    state = request.app.state
    # Before anything else: one good link sent a hundred times at once would otherwise be hashed for each.
    if seconds := state.new_passwords.count_or_wait(request.client.host):
        raise too_many_tries(seconds)
    username = await password_links.set_password(
        state.session_factory, change.token, change.password, state.clock.now()
    )
    logins.forget_wrong_passwords(state.wrong_passwords, username)
    # The count of the address stays, so logging in from here may still be refused for a while.
    seconds = logins.seconds_address_waits(state.wrong_passwords, request.client.host)
    return {"wait_minutes": whole_minutes(seconds)}


@router.post("/logout", status_code=204)
async def log_out(request: Request, response: Response) -> None:
    cookie_secret = read_login_cookie(request)
    # A website elsewhere can send this too. Its request comes without the cookie, but the browser would
    # still obey an answer that clears it. So it's only cleared when it came along.
    # (A page on another localhost port does bring the cookie: SameSite ignores ports.)
    if cookie_secret is not None:
        await logins.log_out(request.app.state.session_factory, cookie_secret)
        clear_login_cookie(request, response)


@router.get("/me")
async def who_am_i(request: Request, person: LoggedIn) -> dict[str, str]:
    return _describe(person) | {"company_name": request.app.state.settings.company_name}
