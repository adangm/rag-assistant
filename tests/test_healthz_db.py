import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from app.db import create_pool


@pytest.mark.integration
def test_healthz_returns_ok_with_real_database(database_url: str) -> None:
    settings = Settings(database_url=database_url, _env_file=None)
    with (
        create_pool(settings) as pool,
        TestClient(create_app(settings=settings, pool=pool)) as client,
    ):
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
