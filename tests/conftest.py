import os
from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if not os.environ.get("TEST_DATABASE_URL"):
        skip_integration = pytest.mark.skip(reason="TEST_DATABASE_URL is not set")
        for item in items:
            if item.get_closest_marker("integration") is not None:
                item.add_marker(skip_integration)


@pytest.fixture
def database_url() -> Iterator[str]:
    admin_conninfo = os.environ.get("TEST_DATABASE_URL")
    if not admin_conninfo:
        pytest.skip("TEST_DATABASE_URL is not set")
    database_name = f"rag_test_{uuid4().hex}"
    with psycopg.connect(admin_conninfo, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))
        try:
            yield make_conninfo(admin_conninfo, dbname=database_name)
        finally:
            connection.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database_name))
            )
