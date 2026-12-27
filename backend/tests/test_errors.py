"""What an app gets when it's refused or its request fails: the number, the words and the headers."""
import json

import pytest

from app.core.errors import database_down, too_many_at_once, too_many_requests, too_many_wrong_keys


def _sent(response) -> tuple[int, dict, str | None]:
    return response.status_code, json.loads(response.body)["error"], response.headers.get("Retry-After")


@pytest.mark.parametrize(
    ("which", "seconds", "hint"),
    [("requests", 12, "Try again in 12 seconds."), ("tokens", 1, "Try again in 1 second.")],
)
def test_over_a_limit_for_a_minute_says_which_and_when_to_try_again(which, seconds, hint):
    error = {
        "type": "too_many_requests",
        "message": f"too many requests: {which} per minute",
        "request_id": "pilot_1",
        "hint": hint,
    }

    assert _sent(too_many_requests(which, seconds).to_response("pilot_1")) == (429, error, str(seconds))


@pytest.mark.parametrize(
    ("made", "number", "type_", "message"),
    [
        (too_many_at_once, 429, "too_many_at_once", "too many at once, try again"),
        (too_many_wrong_keys, 429, "too_many_wrong_keys", "too many wrong keys, try again later"),
        (database_down, 503, "database_down", "the gateway's database is down, try again"),
    ],
)
def test_an_error_of_a_request_that_was_not_saved_has_no_request_id(made, number, type_, message):
    assert _sent(made().to_response()) == (number, {"type": type_, "message": message}, None)
