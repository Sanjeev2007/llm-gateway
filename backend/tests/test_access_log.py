"""Task 131: what someone searches for doesn't stand in the gateway's log."""
import http.client
import re

from tests.helpers import started_gateway


def test_an_access_line_is_the_same_with_a_search_as_without_one(tmp_path, key_secret):
    # Only a real server writes access lines.
    with started_gateway(tmp_path) as (port, gateway):
        # One connection, so that both lines name the same client.
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        for address in ("/api/requests", "/api/requests?search=zebra&before=giraffe"):
            connection.request("GET", address)
            connection.getresponse().read()
        connection.close()
        gateway.terminate()
        output = gateway.stdout.read()

    plain, searched = [line for line in output.splitlines() if "/api/requests" in line]
    assert re.fullmatch(r'INFO: +127\.0\.0\.1:\d+ - "GET /api/requests HTTP/1\.1" 401 Unauthorized', plain)
    assert searched == plain
    assert "zebra" not in output and "giraffe" not in output
