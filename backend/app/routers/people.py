"""Dashboard addresses for the People and Person pages."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import Row

from app.core.search import Search
from app.models import DashboardUser
from app.schemas.login import Username
from app.schemas.people import NewPassword, NewRole, WhichPerson
from app.services import logins, people
from app.services.audit import describe_record
from app.services.role_check import Admin, admin_only, admin_only_without_using

# On the whole router, so that an address added here is for admins only by itself.
router = APIRouter(prefix="/people", dependencies=[Depends(admin_only)])

# Not on the router above, or in main.py's dashboard: both move the login's "last used".
menu_router = APIRouter(prefix="/api/people", dependencies=[Depends(admin_only_without_using)])


@menu_router.get("/waiting")
async def how_many_are_waiting(request: Request) -> dict[str, int]:
    return {"waiting": await people.count_waiting(request.app.state.session_factory)}


def _describe(person: DashboardUser | Row) -> dict[str, str]:
    return {"username": person.username, "email": person.email, "role": person.role, "status": person.status}


@router.get("")
async def list_people(request: Request, search: Search = "") -> dict:
    return await people.list_people(request.app.state.session_factory, search)


@router.get("/more")
async def more_people(
    name: Annotated[Literal["waiting", "people", "blocked"], Query(alias="list")],
    after: Username,
    request: Request,
    search: Search = "",
) -> dict:
    return await people.more_people(request.app.state.session_factory, name, after, search)


@router.get("/person")
async def person_page(username: Username, request: Request) -> dict:
    person, changes = await people.look_up(request.app.state.session_factory, username)
    return _describe(person) | {"recent_changes": [describe_record(record) for record in changes]}


@router.post("/approve")
async def approve(which: WhichPerson, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.approve(state.session_factory, which.username, admin.id, state.clock.now())
    return _describe(person)


@router.post("/reject")
async def reject(which: WhichPerson, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.reject(state.session_factory, which.username, admin.id, state.clock.now())
    return _describe(person)


@router.post("/unblock", status_code=204)
async def unblock(which: WhichPerson, admin: Admin, request: Request) -> None:
    state = request.app.state
    await people.unblock(state.session_factory, which.username, admin.id, state.clock.now())


@router.post("/role")
async def change_role(change: NewRole, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.change_role(
        state.session_factory, change.username, change.role, admin.id, state.clock.now()
    )
    return _describe(person)


@router.post("/password", status_code=204)
async def set_password(change: NewPassword, admin: Admin, request: Request) -> None:
    state = request.app.state
    await people.set_password(
        state.session_factory, change.username, change.password, admin.id, state.clock.now()
    )
    logins.forget_wrong_passwords(state.wrong_passwords, change.username)


@router.post("/remove")
async def remove(which: WhichPerson, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.remove(state.session_factory, which.username, admin.id, state.clock.now())
    return _describe(person)


@router.post("/bring-back")
async def bring_back(which: WhichPerson, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    person = await people.bring_back(state.session_factory, which.username, admin.id, state.clock.now())
    return _describe(person)
