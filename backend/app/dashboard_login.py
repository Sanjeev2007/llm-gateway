"""Dashboard addresses for getting in: sign-up."""
from typing import Annotated
import unicodedata

from fastapi import APIRouter, Request
from pydantic import AfterValidator, BaseModel, StringConstraints
from pydantic_core import PydanticCustomError

from app import people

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


class SignUp(BaseModel):
    username: Username
    password: Annotated[str, StringConstraints(min_length=8)]
    email: Email


@router.post("/sign-up")
async def sign_up(details: SignUp, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.sign_up(
        state.session_factory, details.username, details.password, details.email, state.clock.now()
    )
    return {"username": person.username, "role": person.role, "status": person.status}
