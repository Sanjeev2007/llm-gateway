"""Dashboard addresses for getting in: sign-up, login, log out and who am I.

They aren't under the role check, because people who aren't approved, or not logged in, need them too.
"""

from fastapi import APIRouter, Request, Response
from pydantic import TypeAdapter, ValidationError

from app.core.dashboard_errors import wrong_details
from app.core.login_cookie import clear_login_cookie, read_login_cookie, set_login_cookie
from app.models import Person
from app.schemas.login import LogIn, SignUp, Username
from app.services import logins, people
from app.services.role_check import LoggedIn

router = APIRouter(prefix="/api")


def _describe(person: Person) -> dict[str, str]:
    return {"username": person.username, "role": person.role, "status": person.status}


@router.post("/sign-up")
async def sign_up(details: SignUp, request: Request, response: Response) -> dict[str, str]:
    state = request.app.state
    person, login_id = await people.sign_up(
        state.session_factory, details.username, details.password, details.email, state.clock.now()
    )
    set_login_cookie(request, response, login_id)
    return _describe(person)


@router.post("/login")
async def log_in(details: LogIn, request: Request, response: Response) -> dict[str, str]:
    try:
        username = TypeAdapter(Username).validate_python(details.username)
    except ValidationError:  # nobody can have signed up with this username
        raise wrong_details() from None
    state = request.app.state
    person, login_id = await logins.log_in(state.session_factory, username, details.password, state.clock.now())
    set_login_cookie(request, response, login_id)
    return _describe(person)


@router.post("/logout", status_code=204)
async def log_out(request: Request, response: Response) -> None:
    login_id = read_login_cookie(request)
    # A website elsewhere can send this too. Its request comes without the cookie, but the browser would
    # still obey an answer that clears it. So it's only cleared when it came along.
    # (A page on another localhost port does bring the cookie: SameSite ignores ports.)
    if login_id is not None:
        await logins.log_out(request.app.state.session_factory, login_id)
        clear_login_cookie(request, response)


@router.get("/me")
async def who_am_i(request: Request, person: LoggedIn) -> dict[str, str]:
    return _describe(person) | {"company_name": request.app.state.settings.company_name}
