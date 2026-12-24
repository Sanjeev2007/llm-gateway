"""Dashboard addresses for the People and Person pages."""
from fastapi import APIRouter, Request
from sqlalchemy import Row

from app.models import DashboardUser
from app.schemas.login import Username
from app.schemas.people import NewPassword, NewRole, WhichPerson
from app.services import people
from app.services.audit import describe_record
from app.services.role_check import Admin, LoggedIn

router = APIRouter(prefix="/people")


def _describe(person: DashboardUser | Row) -> dict[str, str]:
    return {"username": person.username, "email": person.email, "role": person.role, "status": person.status}


# Viewers get the same three lists as admins.
@router.get("")
async def list_people(request: Request) -> dict:
    return await people.list_people(request.app.state.session_factory)


@router.get("/person")
async def person_page(username: Username, asker: LoggedIn, request: Request) -> dict:
    # Only an admin reads the audit, so for a viewer it isn't even looked at.
    person, changes = await people.look_up(
        request.app.state.session_factory, username, with_changes=asker.role == "admin"
    )
    page = _describe(person)
    if changes is None:
        return page
    return page | {"recent_changes": [describe_record(record) for record in changes]}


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
