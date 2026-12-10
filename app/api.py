from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool

from app.config import Settings, get_settings
from app.db import create_pool, ping


def create_app(settings: Settings | None = None, pool: ConnectionPool | None = None) -> FastAPI:
    owns_pool = pool is None
    if pool is None:
        settings = settings or get_settings()
        pool = create_pool(settings)
    timeout_s = settings.db_health_timeout_s if settings is not None else 2.0

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if owns_pool:
            pool.open(wait=False)
        try:
            yield
        finally:
            if owns_pool:
                pool.close()

    app = FastAPI(lifespan=lifespan)

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        if ping(pool, timeout_s):
            return JSONResponse({"status": "ok"})
        return JSONResponse({"status": "unavailable"}, status_code=503)

    return app
