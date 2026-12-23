"""Dashboard addresses for getting in: sign-up."""
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints

from app import people

router = APIRouter(prefix="/api")

# Spaces around a name don't count, or "raj " could pose as "raj". The database can't store a zero byte,
# and can't index a very long text (254 is the longest an email address can be).
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254, pattern=r"^[^\x00]*$")]


class SignUp(BaseModel):
    username: Name
    password: Annotated[str, StringConstraints(min_length=8)]
    email: Name


@router.post("/sign-up")
async def sign_up(details: SignUp, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.sign_up(
        state.session_factory, details.username, details.password, details.email, state.clock.now()
    )
    return {"username": person.username, "role": person.role, "status": person.status}
