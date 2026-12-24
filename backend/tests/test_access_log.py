"""Task 131: what someone searches for doesn't stand in the gateway's log."""
import http.client
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

from tests.conftest import TEST_DATABASE_URL
from tests.helpers import write_settings_file


def test_an_access_line_is_the_same_with_a_search_as_without_one(tmp_path, key_secret):
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    settings = write_settings_file(tmp_path, port=port, database_url=TEST_DATABASE_URL)
    # Started as the README says: only a real server writes access lines.
    with subprocess.Popen(
        [sys.executable, "-m", "app.main"],
        cwd=Path(__file__).resolve().parents[1],
        env=os.environ | {"SETTINGS_FILE": str(settings)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    ) as gateway:
        try:
            assert any("Uvicorn running on" in line for line in gateway.stdout)
            # One connection, so that both lines name the same client.
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            for address in ("/api/requests", "/api/requests?search=zebra&before=giraffe"):
                connection.request("GET", address)
                connection.getresponse().read()
            connection.close()
        finally:
            gateway.terminate()
        output = gateway.stdout.read()

    plain, searched = [line for line in output.splitlines() if "/api/requests" in line]
    assert re.fullmatch(r'INFO: +127\.0\.0\.1:\d+ - "GET /api/requests HTTP/1\.1" 401 Unauthorized', plain)
    assert searched == plain
    assert "zebra" not in output and "giraffe" not in output
