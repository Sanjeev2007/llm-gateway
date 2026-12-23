"""Dashboard addresses for getting in: sign-up, login, log out and who am I.

They aren't under the role check, because people who aren't approved, or not logged in, need them too.
"""
from typing import Annotated
import unicodedata

from fastapi import APIRouter, Request, Response
from pydantic import AfterValidator, BaseModel, StringConstraints, TypeAdapter, ValidationError
from pydantic_core import PydanticCustomError

from app import logins, people
from app.dashboard_errors import wrong_details
from app.login_cookie import clear_login_cookie, read_login_cookie, set_login_cookie
from app.models import Person
from app.role_check import LoggedIn

router = APIRouter(prefix="/api")


def _one_spelling(username: str) -> str:
    """The same letters always as the same characters, or a look-alike could pose as someone else."""
    if not username.isprintable():
        raise PydanticCustomError("invisible_character", "can't contain invisible characters")
    return unicodedata.normalize("NFC", username)  # "é" can also be typed as "e" and an accent


# Spaces around a name don't count, or "raj " could pose as "raj".
# The database can't index a very long text (254 is the longest an email address can be).
Name = StringConstraints(strip_whitespace=True, min_length=1, max_length=254)
Username = Annotated[str, Name, AfterValidator(_one_spelling)]
# The database can't store a zero byte.
Email = Annotated[str, Name, StringConstraints(pattern=r"^[^\x00]*$")]
Password = Annotated[str, StringConstraints(min_length=8)]


class SignUp(BaseModel):
    username: Username
    password: Password
    email: Email


class LogIn(BaseModel):
    username: str
    password: str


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
