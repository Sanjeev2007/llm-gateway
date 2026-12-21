import os
from pathlib import Path
import subprocess
import sys

import httpx
import pytest

from app.main import create_app
from app.settings import Settings, SettingsError, load_settings


TEST_DATABASE_URL = "postgresql+asyncpg://sanjeev@localhost:5432/llm_gateway_test"
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://sanjeev@localhost:54399/llm_gateway_test"


async def test_health_reports_ok_when_database_is_running():
    settings = Settings(
        company_name="Veridian Insights",
        port=8000,
        database_url=TEST_DATABASE_URL,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "company_name": "Veridian Insights",
        "database": "ok",
    }


async def test_health_reports_database_down_when_postgres_is_unreachable():
    settings = Settings(
        company_name="Veridian Insights",
        port=8000,
        database_url=UNREACHABLE_DATABASE_URL,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "company_name": "Veridian Insights",
        "database": "down",
    }


def test_settings_reads_updated_port(tmp_path: Path):
    settings_file = tmp_path / "settings.yaml"
    settings_file.write_text(
        "company_name: QuickBites\n"
        "port: 9012\n"
        f"database_url: {TEST_DATABASE_URL}\n"
        "price_list: real\n"
        "models:\n"
        "  northwind-1:\n"
        "    company: northwind\n"
        "    backup_model: gpt-4.1-nano\n"
        "    prices:\n"
        "      real: { input_per_1m: '0.10', output_per_1m: '0.40' }\n"
        "      demo: { input_per_1m: '50.00', output_per_1m: '200.00' }\n"
        "  gpt-4.1-nano:\n"
        "    company: openai\n"
        "    backup_model: northwind-1\n"
        "    prices:\n"
        "      real: { input_per_1m: '0.10', output_per_1m: '0.40' }\n"
        "      demo: { input_per_1m: '50.00', output_per_1m: '200.00' }\n",
        encoding="utf-8",
    )

    loaded = load_settings(settings_file)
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
