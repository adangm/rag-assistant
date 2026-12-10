from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import Mock

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import PoolClosed, PoolTimeout, TooManyRequests

from app.api import create_app
from app.config import Settings
from app.db import create_pool


class FakePool:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.executed: list[str] = []
        self.timeout: float | None = None

    @contextmanager
    def connection(self, timeout: float) -> Iterator["FakePool"]:
        self.timeout = timeout
        if self.error is not None:
            raise self.error
        yield self

    def execute(self, query: str) -> None:
        self.executed.append(query)


def test_healthz_returns_ok_when_database_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    pool = FakePool()
    with TestClient(create_app(pool=pool)) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert pool.executed == ["SELECT 1"]
    assert pool.timeout == 2.0


@pytest.mark.parametrize(
    "error_type", [psycopg.OperationalError, PoolTimeout, PoolClosed, TooManyRequests]
)
def test_healthz_returns_unavailable_when_pool_fails(error_type: type[Exception]) -> None:
    with TestClient(create_app(pool=FakePool(error_type("Database unavailable")))) as client:
        response = client.get("/healthz")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_healthz_returns_unavailable_when_query_fails() -> None:
    pool = FakePool()
    pool.execute = Mock(side_effect=psycopg.OperationalError("Query failed"))
    with TestClient(create_app(pool=pool)) as client:
        response = client.get("/healthz")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_healthz_uses_configured_timeout() -> None:
    settings = Settings(database_url="dbname=unused", db_health_timeout_s=0.25, _env_file=None)
    pool = FakePool()
    with TestClient(create_app(settings=settings, pool=pool)) as client:
        assert client.get("/healthz").status_code == 200
    assert pool.timeout == 0.25


def test_app_opens_owned_pool_without_waiting_and_closes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool = Mock()
    monkeypatch.setattr("app.api.create_pool", lambda settings: pool)
    settings = Settings(database_url="dbname=unused", _env_file=None)
    app = create_app(settings=settings)
    pool.open.assert_not_called()
    with TestClient(app):
        pool.open.assert_called_once_with(wait=False)
        pool.close.assert_not_called()
    pool.close.assert_called_once_with()


def test_create_pool_preserves_sizes_and_stays_closed() -> None:
    settings = Settings(
        database_url="dbname=unused", db_pool_min_size=2, db_pool_max_size=4, _env_file=None
    )
    pool = create_pool(settings)
    assert pool.closed
    assert pool.min_size == 2
    assert pool.max_size == 4
