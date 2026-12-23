"""Dashboard addresses for the People and Person pages."""
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import people
from app.dashboard_login import Password, Username
from app.models import Person
from app.role_check import Admin

router = APIRouter(prefix="/people")


# A username can hold "/" or be "..", so it comes in the body and is never part of an address.
class WhichPerson(BaseModel):
    username: Username


class NewRole(WhichPerson):
    role: Literal["admin", "viewer"]


class NewPassword(WhichPerson):
    password: Password


def _describe(person: Person) -> dict[str, str]:
    return {"username": person.username, "email": person.email, "role": person.role, "status": person.status}


@router.post("/approve")
async def approve(which: WhichPerson, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.approve(state.session_factory, which.username, admin.username, state.clock.now())
    return _describe(person)


@router.post("/reject")
async def reject(which: WhichPerson, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.reject(state.session_factory, which.username, admin.username, state.clock.now())
    return _describe(person)


@router.post("/unblock", status_code=204)
async def unblock(which: WhichPerson, admin: Admin, request: Request) -> None:
    state = request.app.state
    await people.unblock(state.session_factory, which.username, admin.username, state.clock.now())


@router.post("/role")
async def change_role(change: NewRole, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.change_role(
        state.session_factory, change.username, change.role, admin.username, state.clock.now()
    )
    return _describe(person)


@router.post("/password", status_code=204)
async def set_password(change: NewPassword, admin: Admin, request: Request) -> None:
    state = request.app.state
    await people.set_password(
        state.session_factory, change.username, change.password, admin.username, state.clock.now()
    )


@router.post("/remove")
async def remove(which: WhichPerson, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.remove(state.session_factory, which.username, admin.username, state.clock.now())
    return _describe(person)


@router.post("/bring-back")
async def bring_back(which: WhichPerson, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.bring_back(state.session_factory, which.username, admin.username, state.clock.now())
    return _describe(person)
