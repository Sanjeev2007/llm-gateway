"""Dashboard addresses for getting in: sign-up, login, log out and who am I."""
from typing import Annotated
import unicodedata

from fastapi import APIRouter, Request, Response
from pydantic import AfterValidator, BaseModel, StringConstraints, TypeAdapter, ValidationError
from pydantic_core import PydanticCustomError

from app import logins, people
from app.dashboard_errors import wrong_details
from app.models import Person

router = APIRouter(prefix="/api")

# The gateway decides when a login ends, so the cookie stays as long as browsers allow: 400 days.
COOKIE_SECONDS = 400 * 24 * 60 * 60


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


class SignUp(BaseModel):
    username: Username
    password: Annotated[str, StringConstraints(min_length=8)]
    email: Email


class LogIn(BaseModel):
    username: str
    password: str


def _cookie_name(request: Request) -> str:
    """A browser shares cookies between ports, so two copies of the gateway on one computer need two names."""
    return f"login_{request.app.state.settings.port}"


def _set_login_cookie(request: Request, response: Response, login_id: str) -> None:
    # HttpOnly: the page's own code can't read it. SameSite: other websites can't use it.
    # Not Secure (HTTPS only), because the dashboard runs on http://localhost.
    response.set_cookie(
        _cookie_name(request), login_id, max_age=COOKIE_SECONDS, httponly=True, samesite="strict"
    )


def _read_login_cookie(request: Request) -> str | None:
    login_id = request.cookies.get(_cookie_name(request))
    # A made-up cookie can hold a zero byte. No login's id does, and the database can't even look for one.
    return login_id and login_id.replace("\x00", "")


def _describe(person: Person) -> dict[str, str]:
    return {"username": person.username, "role": person.role, "status": person.status}


@router.post("/sign-up")
async def sign_up(details: SignUp, request: Request, response: Response) -> dict[str, str]:
    state = request.app.state
    person, login_id = await people.sign_up(
        state.session_factory, details.username, details.password, details.email, state.clock.now()
    )
    _set_login_cookie(request, response, login_id)
    return _describe(person)


@router.post("/login")
async def log_in(details: LogIn, request: Request, response: Response) -> dict[str, str]:
    try:
        username = TypeAdapter(Username).validate_python(details.username)
    except ValidationError:  # nobody can have signed up with this username
        raise wrong_details() from None
    state = request.app.state
    person, login_id = await logins.log_in(state.session_factory, username, details.password, state.clock.now())
    _set_login_cookie(request, response, login_id)
    return _describe(person)


@router.post("/logout", status_code=204)
async def log_out(request: Request, response: Response) -> None:
    login_id = _read_login_cookie(request)
    # Another website can send this too. Its request comes without the cookie, but the browser would
    # still obey an answer that clears it. So it's only cleared when it came along.
    if login_id is not None:
        await logins.log_out(request.app.state.session_factory, login_id)
        response.delete_cookie(_cookie_name(request))


@router.get("/me")
async def who_am_i(request: Request) -> dict[str, str]:
    state = request.app.state
    person = await logins.use_login(state.session_factory, _read_login_cookie(request), state.clock.now())
    return _describe(person) | {"company_name": state.settings.company_name}
