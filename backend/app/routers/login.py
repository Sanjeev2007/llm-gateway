"""Dashboard addresses for getting in: sign-up, login, log out and who am I.

They aren't under the role check, because people who aren't approved, or not logged in, need them too.
"""

from fastapi import APIRouter, Request, Response
from pydantic import TypeAdapter, ValidationError

from app.core.dashboard_errors import too_many_tries
from app.core.login_cookie import clear_login_cookie, read_login_cookie, set_login_cookie
from app.models import DashboardUser
from app.schemas.login import LogIn, SignUp, SignUpCheck, Username
from app.services import logins, people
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
