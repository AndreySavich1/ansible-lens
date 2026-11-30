from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.api.auth import router as auth_router
from app.config import get_settings
from app.persistence.db import init_db
from app.services.auto_sync import auto_sync_worker


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    from app.persistence.runs import fail_orphaned_runs
    from app.services.bootstrap import initialize_index_store

    fail_orphaned_runs()
    initialize_index_store()
    auto_sync_worker.start()
    yield
    auto_sync_worker.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Ansible Lens API",
        version="0.1.0",
        description="Control-plane API for Ansible infrastructure exploration",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    return app


app = create_app()
