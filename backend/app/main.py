from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.infra.db import init_db
from app.infra.queue import RedisJobQueueAdapter


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or get_settings()
    active_settings.assert_production_security()
    application = FastAPI(
        title=active_settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/healthz", tags=["health"])
    def healthz() -> dict[str, str]:
        if active_settings.job_queue_backend == "redis":
            redis_ok = RedisJobQueueAdapter(
                active_settings.redis_url, active_settings.redis_queue_key
            ).ping()
            return {"status": "ok" if redis_ok else "degraded", "queue": "redis"}
        return {"status": "ok", "queue": "local"}

    application.include_router(api_v1_router, prefix=active_settings.api_v1_prefix)
    return application


app = create_app()
