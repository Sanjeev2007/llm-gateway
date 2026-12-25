"""Task 42: what the People page and one person's page read."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import event, text

from app.core.db import create_session_factory
from app.services.audit import add_audit_record
from tests.helpers import PASSWORD, another_browser, query_rows, run_sql, running_gateway, sign_up, user_id

# A moment on the gateway's clock. Each step of a test moves it on by a minute.
START = datetime(2026, 12, 20, 9, 0).astimezone()


class Clock:
    def __init__(self):
        self.time = START

    def __call__(self):
        self.time += timedelta(minutes=1)
        return self.time


@pytest.fixture
async def admin(engine):
    """Raj's browser. He signed up first, so he's the admin."""
    async with running_gateway() as running:
        running.app.state.clock.now = Clock()
        await sign_up(running)
        yield running


async def _join(admin, username):
    """A new person signs up on their own browser and waits."""
    async with another_browser(admin) as browser:
        assert (await sign_up(browser, username, f"{username.lower()}@example.com")).status_code == 200


async def _act(admin, action, username, **extra):
    answer = await admin.post(f"/api/people/{action}", json={"username": username, **extra})
    assert answer.status_code in (200, 204), answer.text


async def _answer(browser, search=""):
    answer = await browser.get("/api/people", params={"search": search})
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _lists(browser, search=""):
    """The three lists, without the numbers for the tiles."""
    answer = await _answer(browser, search)
    del answer["everyone"]
    return answer


async def _page(browser, username):
    return await browser.get("/api/people/person", params={"username": username})


def _names(listed):
    return [person["username"] for person in listed["people"]]


async def _more(browser, name, after, search=""):
    answer = await browser.get("/api/people/more", params={"list": name, "after": after, "search": search})
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _add(engine, status, names, *, role="viewer", at=START):
    """People put into the database directly, all signed up at the same moment."""
    for name in names:
        await run_sql(
            engine,
            "INSERT INTO dashboard_users (username, email, password_hash, role, status, created_at)"
            " VALUES (:name, :email, 'x', CAST(:role AS dashboard_user_role), CAST(:status AS dashboard_user_status),"
            " :at)",
            name=name, email=f"{name}@veridian.com", role=role, status=status, at=at,
        )


async def _block_all(engine, names):
    async with create_session_factory(engine)() as session, session.begin():
        for name in names:
            add_audit_record(session, done_by_id=1, action="person_rejected", done_to_id=user_id(name), when=START)
            await session.flush()


async def _every_name(browser, name, search=""):
    """The list from its first page to its last, as pressing "Load more" goes through it."""
    page = (await _lists(browser, search))[name]
    names = _names(page)
    while page["more"]:
        page = await _more(browser, name, names[-1], search)
        names += _names(page)
    return names


def _time(text_):
    return datetime.fromisoformat(text_)


async def test_each_person_is_in_the_right_list_with_the_fields_the_page_shows(admin):
    for username in ("zoe", "Ann", "Bob", "Cat"):
        await _join(admin, username)
    await _act(admin, "approve", "Bob")
    await _act(admin, "remove", "Bob")
    await _act(admin, "approve", "Cat")
    await _join(admin, "Dan")
    await _act(admin, "reject", "Dan")

    lists = await _lists(admin)

    # Longest waiting first, which isn't the order of the alphabet.
    assert _names(lists["waiting"]) == ["zoe", "Ann"]
    waiting = lists["waiting"]["people"]
    assert set(waiting[0]) == {"username", "email", "signed_up_at"}
    assert _time(waiting[0]["signed_up_at"]) < _time(waiting[1]["signed_up_at"])
    # By username, capitals not counting.
    assert lists["people"]["people"] == [
        {"username": "Bob", "email": "bob@example.com", "role": "viewer", "status": "removed"},
        {"username": "Cat", "email": "cat@example.com", "role": "viewer", "status": "approved"},
        {"username": "Raj", "email": "raj@example.com", "role": "admin", "status": "approved"},
    ]
    assert [(lists[name]["total"], lists[name]["more"]) for name in ("waiting", "people", "blocked")] == [
        (2, False), (3, False), (1, False),
    ]
    [dan] = lists["blocked"]["people"]
    assert dan | {"blocked_at": None} == {
        "username": "Dan", "email": "dan@example.com", "blocked_by": "Raj", "blocked_at": None,
    }
    assert START < _time(dan["blocked_at"]) <= admin.app.state.clock.now.time


async def test_the_tiles_count_everyone_whatever_is_searched(admin, engine):
    await _add(engine, "waiting", [f"w{number:02}" for number in range(51)])
    await _add(engine, "removed", ["old"])
    await _add(engine, "rejected", ["eve", "mia"])

    # More than a page holds, and a removed person is in "People", as in the lists.
    everyone = {"waiting": 51, "people": 2, "blocked": 2}
    for search in ("", "eve", "nobody"):
        assert (await _answer(admin, search))["everyone"] == everyone


async def test_blocked_list_shows_the_last_block_newest_first(admin):
    await _join(admin, "Mia")
    await _act(admin, "reject", "Mia")
    await _act(admin, "unblock", "Mia")
    await _join(admin, "Tom")
    await _act(admin, "approve", "Tom")
    await _act(admin, "role", "Tom", role="admin")
    await _join(admin, "Eve")
    await _act(admin, "reject", "Eve")
    # Mia waits again: her earlier block doesn't keep her on the list.
    lists = await _lists(admin)
    assert (_names(lists["waiting"]), _names(lists["blocked"])) == (["Mia"], ["Eve"])
    async with another_browser(admin) as tom:
        await tom.post("/api/login", json={"username": "Tom", "password": PASSWORD})
        await _act(tom, "reject", "Mia")

    blocked = (await _lists(admin))["blocked"]["people"]

    assert [(person["username"], person["blocked_by"]) for person in blocked] == [("Mia", "Tom"), ("Eve", "Raj")]
    assert _time(blocked[0]["blocked_at"]) > _time(blocked[1]["blocked_at"])


async def test_neither_address_reads_or_sends_a_password_hash(admin, engine):
    await _join(admin, "Mia")
    await _join(admin, "Eve")
    await _act(admin, "reject", "Eve")
    async with engine.connect() as conn:
        hashes = (await conn.scalars(text("SELECT password_hash FROM dashboard_users"))).all()
    queries = []
    event.listen(
        admin.app.state.engine.sync_engine, "before_cursor_execute", lambda *args: queries.append(args[2])
    )

    answers = [await admin.get("/api/people"), await _page(admin, "Mia")]

    for answer in answers:
        assert "password" not in answer.text
        assert not any(password_hash in answer.text for password_hash in hashes)
    # The role check's UPDATE hands back whoever is asking, whole. No SELECT of these two addresses reads the hash.
    selects = [query for query in queries if query.startswith("SELECT")]
    assert selects and not any("password_hash" in query for query in selects)


async def test_an_admin_sees_the_changes_about_that_person_newest_first(admin):
    await _join(admin, "Mia")
    await _join(admin, "Tom")
    await _act(admin, "approve", "Mia")
    await _act(admin, "approve", "Tom")
    await _act(admin, "password", "Mia", password="another password")

    page = (await _page(admin, "Mia")).json()

    assert page | {"recent_changes": None} == {
        "username": "Mia", "email": "mia@example.com", "role": "viewer", "status": "approved", "recent_changes": None,
    }
    password, approval = page["recent_changes"]
    assert password | {"id": 0, "when": ""} == {
        "id": 0, "when": "", "who": "Raj", "what": "Set a new password for Mia", "from": None, "to": None,
    }
    assert approval | {"id": 0, "when": ""} == {
        "id": 0, "when": "", "who": "Raj", "what": "Approved Mia as Viewer", "from": "waiting", "to": "approved",
    }
    assert password["id"] > approval["id"]
    assert _time(password["when"]) > _time(approval["when"])


async def test_only_the_newest_50_changes_are_listed(admin, engine):
    async with create_session_factory(engine)() as session, session.begin():
        for minute in range(51):
            add_audit_record(
                session, done_by_id=1, action="password_changed", done_to_id=1, when=START + timedelta(minutes=minute)
            )
            await session.flush()

    changes = (await _page(admin, "Raj")).json()["recent_changes"]

    assert len(changes) == 50
    assert _time(changes[0]["when"]) == START + timedelta(minutes=50)
    assert _time(changes[-1]["when"]) == START + timedelta(minutes=1)


async def test_only_an_admin_gets_the_lists_and_a_page_and_a_changed_role_counts_at_once(admin):
    await _join(admin, "Mia")
    await _act(admin, "approve", "Mia")
    async with another_browser(admin) as mia:
        await mia.post("/api/login", json={"username": "Mia", "password": PASSWORD})
        for role, status in (("viewer", 403), ("admin", 200), ("viewer", 403)):
            if role != (await mia.get("/api/me")).json()["role"]:
                await _act(admin, "role", "Mia", role=role)
            answers = [await mia.get("/api/people"), await _page(mia, "Raj")]
            assert [answer.status_code for answer in answers] == [status, status]
            assert any("raj@example.com" in answer.text for answer in answers) == (role == "admin")


@pytest.mark.parametrize("username", ["a/b?c", "..", "a & b=#c"])
async def test_an_odd_username_has_a_page(admin, username):
    async with another_browser(admin) as browser:
        await sign_up(browser, username, "odd@example.com")

    page = (await _page(admin, username)).json()

    assert (page["username"], page["status"]) == (username, "waiting")


@pytest.mark.parametrize("username", ["Nobody", "raj"])  # exact, like the actions
async def test_a_username_nobody_has_is_not_found(admin, username):
    answer = await _page(admin, username)

    assert (answer.status_code, answer.json()) == (
        404, {"error": {"type": "not_found", "message": "Nobody has this username"}}
    )


async def test_the_audit_lists_all_seven_actions_with_who_what_and_both_values(admin):
    """Task 43's "Done when": each action through its address, then the Audit page's address."""
    await _join(admin, "Mia")
    await _join(admin, "Eve")
    await _act(admin, "approve", "Mia")
    await _act(admin, "reject", "Eve")
    await _act(admin, "unblock", "Eve")
    await _act(admin, "role", "Mia", role="admin")
    await _act(admin, "password", "Mia", password="another password")
    await _act(admin, "remove", "Mia")
    await _act(admin, "bring-back", "Mia")

    listed = (await admin.get("/api/audit")).json()

    assert listed["total"] == 7
    assert [(r["who"], r["kind"], r["what"], r["from"], r["to"]) for r in reversed(listed["records"])] == [
        ("Raj", "Person", "Approved Mia as Viewer", "waiting", "approved"),
        ("Raj", "Person", "Blocked Eve", "waiting", "rejected"),
        ("Raj", "Person", "Removed Eve from the blocked list", "rejected", "waiting"),
        ("Raj", "Person", "Mia's role", "viewer", "admin"),
        ("Raj", "Person", "Set a new password for Mia", None, None),
        ("Raj", "Person", "Removed Mia", "approved", "removed"),
        ("Raj", "Person", "Approved Mia again", "removed", "approved"),
    ]


@pytest.mark.parametrize("name, status", [("waiting", "waiting"), ("people", "approved"), ("blocked", "rejected")])
async def test_each_list_comes_50_at_a_time_with_nothing_skipped_or_twice(admin, engine, name, status):
    # All signed up at the same moment, so the waiting list's time doesn't tell them apart.
    new = [f"p{number:03}" for number in range(120)]
    await _add(engine, status, new)
    await _block_all(engine, new if status == "rejected" else [])
    expected = {"waiting": new, "people": new + ["Raj"], "blocked": new[::-1]}[name]

    first = (await _lists(admin))[name]
    second = await _more(admin, name, _names(first)[-1])

    assert (len(first["people"]), first["total"], first["more"]) == (50, len(expected), True)
    assert (len(second["people"]), second["total"], second["more"]) == (50, len(expected), True)
    assert await _every_name(admin, name) == expected


@pytest.mark.parametrize(
    "name, status, leaves_by",
    [("waiting", "waiting", "approve"), ("people", "approved", "remove"), ("blocked", "rejected", "unblock")],
)
async def test_load_more_goes_on_after_the_last_person_shown_has_changed(admin, engine, name, status, leaves_by):
    new = [f"p{number:03}" for number in range(60)]
    await _add(engine, status, new)
    await _block_all(engine, new if status == "rejected" else [])
    shown = _names((await _lists(admin))[name])

    # Approved or unblocked, they have left the list. Removed, they're still on it, at the same place.
    await _act(admin, leaves_by, shown[-1])
    rest = await _more(admin, name, shown[-1])

    everyone = {"waiting": new, "people": new + ["Raj"], "blocked": new[::-1]}[name]
    assert _names(rest) == everyone[50:]


@pytest.mark.parametrize(
    "search, waiting, listed, blocked",
    [
        ("admin", [], ["Ada", "Raj"], []),
        ("VIEW", [], ["Gone", "Vic"], []),  # roles show only in the People list
        ("waiting", ["Walt"], [], []),
        ("appr", [], ["Ada", "Raj", "Vic"], []),
        ("removed", [], ["Gone"], []),
        ("Blocked", [], [], ["Bea"]),
        ("rejected", [], [], []),  # the database's word, which no page writes
        ("ocked", [], [], []),  # a status counts from its start
        ("alt", ["Walt"], [], []),  # any part of a username
        ("A@VERIDIAN", [], ["Ada"], ["Bea"]),  # any part of an email
        ("  vic  ", [], ["Vic"], []),
    ],
)
async def test_a_search_filters_all_three_lists(admin, engine, search, waiting, listed, blocked):
    await _add(engine, "waiting", ["Walt"])
    await _add(engine, "approved", ["Ada"], role="admin")
    await _add(engine, "approved", ["Vic"])
    await _add(engine, "removed", ["Gone"])
    await _add(engine, "rejected", ["Bea"])
    await _block_all(engine, ["Bea"])

    lists = await _lists(admin, search)

    found = {name: (_names(listed_), listed_["total"]) for name, listed_ in lists.items()}
    assert found == {
        "waiting": (waiting, len(waiting)), "people": (listed, len(listed)), "blocked": (blocked, len(blocked)),
    }


async def _one_of_each(engine):
    """Besides Raj, the admin who signed up: a person of each kind a search can tell apart."""
    await _add(engine, "waiting", ["Walt"])
    await _add(engine, "approved", ["Raj Iyer", "Ada"], role="admin")
    await _add(engine, "approved", ["Vic"])
    await _add(engine, "removed", ["Gone"])
    await _add(engine, "rejected", ["Bea"])
    await _block_all(engine, ["Bea"])


@pytest.mark.parametrize(
    "search, found",
    [
        ("name:AL", ["Walt"]),
        ("name:veridian", []),  # not the email
        ("email:ada@", ["Ada"]),
        ("email:veridian.com", ["Walt", "Ada", "Gone", "Raj Iyer", "Vic", "Bea"]),  # not Raj's example.com
        ("role:admin", ["Ada", "Raj", "Raj Iyer"]),
        ("role:adm", ["Ada", "Raj", "Raj Iyer"]),
        ("role:dmin", []),  # from the word's start
        ("role:viewer", ["Gone", "Vic"]),  # not who is waiting or blocked
        ("role:ada", []),
        ("status:blocked", ["Bea"]),
        ("status:approved", ["Ada", "Raj", "Raj Iyer", "Vic"]),
        ("status:rejected", []),
        ("role:admin status:approved", ["Ada", "Raj", "Raj Iyer"]),
        ("role:admin status:removed", []),
        ("role:admin raj", ["Raj", "Raj Iyer"]),
        ("role:admin raj iyer", ["Raj Iyer"]),
        ('name:"raj iyer"', ["Raj Iyer"]),
        ("ROLE: Admin name:ada", ["Ada"]),
        ("role:admin role:", ["Ada", "Raj", "Raj Iyer"]),  # the second isn't finished
        ("team:admin", []),
        ("ſtatus:blocked", []),  # a long s is no s: no such field
        ("name:%", []),
        ("name:_a", []),
    ],
)
async def test_a_search_by_field_looks_only_there_and_every_part_has_to_fit(admin, engine, search, found):
    await _one_of_each(engine)

    lists = await _lists(admin, search)

    assert [name for listed in lists.values() for name in _names(listed)] == found
    assert sum(listed["total"] for listed in lists.values()) == len(found)


async def test_a_field_that_isnt_finished_is_left_out(admin, engine):
    await _one_of_each(engine)

    assert await _lists(admin, "role:") == await _lists(admin)


async def test_load_more_searches_by_field_too(admin, engine):
    await _add(engine, "approved", [f"aaa{number:03}" for number in range(60)])
    admins = [f"zed{number:03}" for number in range(70)]
    await _add(engine, "approved", admins, role="admin")

    first = (await _lists(admin, "role:admin zed"))["people"]

    assert (first["total"], first["more"], _names(first)) == (70, True, admins[:50])
    assert await _every_name(admin, "people", "role:admin zed") == admins


@pytest.mark.parametrize("sign", ["%", "_", "\\"])
async def test_a_wildcard_in_a_search_is_a_plain_character(admin, engine, sign):
    await _add(engine, "approved", [f"a{sign}b", "axb"])

    assert _names((await _lists(admin, sign))["people"]) == [f"a{sign}b"]
    assert _names((await _lists(admin, f"name:{sign}"))["people"]) == [f"a{sign}b"]


async def test_a_search_finds_people_past_the_first_50_and_load_more_keeps_it(admin, engine):
    await _add(engine, "approved", [f"aaa{number:03}" for number in range(60)])
    matching = [f"zed{number:03}" for number in range(70)]
    await _add(engine, "approved", matching)

    first = (await _lists(admin, "zed"))["people"]

    assert (first["total"], first["more"], _names(first)) == (70, True, matching[:50])
    assert await _every_name(admin, "people", "zed") == matching


@pytest.mark.parametrize(
    "params",
    [
        {"list": "people"},
        {"after": "Raj"},
        {"list": "everyone", "after": "Raj"},
        {"list": "people", "after": "Raj", "search": "a" * 255},
    ],
)
async def test_load_more_refuses_what_it_cant_read(admin, params):
    answer = await admin.get("/api/people/more", params=params)

    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")


async def _how_many_wait(browser):
    answer = await browser.get("/api/people/waiting")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_the_number_of_waiting_people_goes_up_with_a_sign_up_and_down_with_an_answer(admin):
    assert await _how_many_wait(admin) == {"waiting": 0}

    await _join(admin, "Mia")
    await _join(admin, "Eve")
    assert await _how_many_wait(admin) == {"waiting": 2}

    await _act(admin, "approve", "Mia")
    assert await _how_many_wait(admin) == {"waiting": 1}
    await _act(admin, "reject", "Eve")
    assert await _how_many_wait(admin) == {"waiting": 0}
    await _act(admin, "unblock", "Eve")
    assert await _how_many_wait(admin) == {"waiting": 1}


async def test_asking_how_many_wait_isnt_using_the_dashboard(admin, engine):
    last_used = "SELECT last_used_at FROM logins"
    signed_up_at = await query_rows(engine, last_used)

    # Asked every 5 hours, by a tab that nobody uses. The clock moves a minute more each time it's read.
    for hours in (5, 10, 15, 20):
        admin.app.state.clock.now.time = START + timedelta(hours=hours)
        assert await _how_many_wait(admin) == {"waiting": 0}

    assert await query_rows(engine, last_used) == signed_up_at
    admin.app.state.clock.now.time = START + timedelta(hours=25)
    answer = await admin.get("/api/people/waiting")
    assert (answer.status_code, answer.json()["error"]["type"]) == (401, "logged_out")
