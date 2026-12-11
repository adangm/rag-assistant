import psycopg
from psycopg_pool import ConnectionPool

from app.config import Settings


def create_pool(settings: Settings) -> ConnectionPool:
    return ConnectionPool(
        conninfo=settings.database_url,
        min_size=settings.db_pool_min_size,
        max_size=settings.db_pool_max_size,
        open=False,
    )


def ping(pool: ConnectionPool, timeout_s: float) -> bool:
    try:
        with pool.connection(timeout=timeout_s) as connection:
            connection.execute("SELECT 1")
        return True
    except psycopg.Error:
        return False
