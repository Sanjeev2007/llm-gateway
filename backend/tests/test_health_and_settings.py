import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.core.settings import SettingsError, load_settings
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import make_settings, running_gateway, write_settings_file

UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://sanjeev@localhost:54399/llm_gateway_test"


async def test_health_reports_ok_when_database_is_running():
    async with running_gateway() as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "company_name": "Veridian Insights",
        "database": "ok",
    }


async def test_health_reports_database_down_when_postgres_is_unreachable():
    async with running_gateway(make_settings(database_url=UNREACHABLE_DATABASE_URL)) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "company_name": "Veridian Insights",
        "database": "down",
    }


def test_settings_reads_updated_port(tmp_path: Path):
    loaded = load_settings(
        write_settings_file(tmp_path, company_name="QuickBites", port=9012, database_url=TEST_DATABASE_URL)
    )
    assert loaded.company_name == "QuickBites"
    assert loaded.port == 9012
    assert loaded.database_url == TEST_DATABASE_URL


def test_missing_settings_file_raises_clear_error(tmp_path: Path):
    missing = tmp_path / "does-not-exist.yaml"
    with pytest.raises(SettingsError, match="Settings file not found"):
        load_settings(missing)


def test_starting_gateway_without_settings_file_exits_cleanly(tmp_path: Path):
    missing = tmp_path / "missing.yaml"
    env = os.environ.copy()
    env["SETTINGS_FILE"] = str(missing)
    backend_dir = Path(__file__).resolve().parents[1]

    result = subprocess.run(
        [sys.executable, "-m", "app.main"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Settings file not found" in result.stderr
    assert "Traceback" not in result.stderr
