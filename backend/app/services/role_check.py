"""The role check of every dashboard address: logged in? approved? admin where needed?
And for a change: was it sent by the dashboard's own page?

main.py puts `check_role` on the whole dashboard, so an address has it without asking.
An address that needs to know who is asking takes a `LoggedIn` or an `Admin`:

    async def rename_app(change: NewName, admin: Admin): ...

A router that is for admins only, looking included, has `admin_only` on all of it:

    router = APIRouter(prefix="/people", dependencies=[Depends(admin_only)])

What the dashboard asks for by itself, again and again, mustn't count as using it, or an open tab would never be
logged out. Such an address has `approved_without_using`, or `admin_only_without_using` if only admins may look, on a
router that main.py doesn't put `check_role` on.

An address that is asked both ways, by a person and by an open page itself, stays as it is: the page then sends the
header BY_ITSELF. A browser that sends it when it shouldn't only makes its own login end sooner.
"""
from typing import Annotated

from fastapi import Depends, Request

from app.core.dashboard_errors import not_allowed, not_from_the_dashboard, still_waiting
from app.core.login_cookie import read_login_cookie
from app.models import DashboardUser
from app.services import logins

# A POST that only looks, so everyone approved may: it's a POST to keep what's typed out of the address.
LOOKS_BY_POST = ("/api/apps/search",)
BY_ITSELF = "Asked-By-Itself"


async def _logged_in(request: Request) -> DashboardUser:
    state = request.app.state
    return await logins.use_login(
        state.session_factory,
        read_login_cookie(request),
        state.clock.now(),
        mark_used=BY_ITSELF not in request.headers,
    )


# FastAPI works each of these out once per request, so asking for the person costs no second lookup.
LoggedIn = Annotated[DashboardUser, Depends(_logged_in)]


async def _approved(person: LoggedIn) -> DashboardUser:
    if person.status == "waiting":
        raise still_waiting()
    return person


async def admin_only(person: Annotated[DashboardUser, Depends(_approved)]) -> DashboardUser:
    if person.role != "admin":
        raise not_allowed()
    return person


Admin = Annotated[DashboardUser, Depends(admin_only)]


async def approved_without_using(request: Request) -> DashboardUser:
    """Everyone approved can look, without moving the login's "last used"."""
    state = request.app.state
    person = await logins.use_login(
        state.session_factory, read_login_cookie(request), state.clock.now(), mark_used=False
    )
    return await _approved(person)


async def admin_only_without_using(person: Annotated[DashboardUser, Depends(approved_without_using)]) -> None:
    """The same refusals as `admin_only`, without moving the login's "last used"."""
    await admin_only(person)


async def check_role(request: Request, person: Annotated[DashboardUser, Depends(_approved)]) -> None:
    """Everyone approved can look (GET, and LOOKS_BY_POST). Only an admin can change something (every other)."""
    if request.method != "GET":
        # A page on another localhost port brings the login cookie too, because SameSite ignores ports.
        # The browser says here which page sent the request, and no page can change that. Origin and Host
        # can't tell: they differ for the real dashboard too when Vite passes its requests on.
        # curl and scripts don't send it. They have no browser that adds someone's cookie, so they may pass.
        if request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            raise not_from_the_dashboard()
        if request.url.path not in LOOKS_BY_POST:
            await admin_only(person)
