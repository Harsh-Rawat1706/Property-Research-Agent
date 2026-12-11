import logging
from contextlib import ExitStack, asynccontextmanager

import anyio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes.auth import router as auth_router
from backend.api.routes.health import router as health_router
from backend.api.routes.preferences import router as preferences_router
from backend.api.routes.research import router as research_router
from backend.config.settings import get_settings
from backend.db.session import dispose_engine


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.graph = None
    app.state.store = None
    app.state.checkpointer = None
    app.state.database_pool = None
    app.state.database_ready = False
    app.state.persistence_initialized = False
    app.state.startup_error = None

    try:
        get_settings().require_complete_configuration()
    except ValueError as error:
        app.state.startup_error = str(error)
        logger.error("EstateIQ configuration is incomplete: %s", error)
        raise RuntimeError(
            "EstateIQ startup configuration validation failed."
        ) from error

    stack = ExitStack()

    def close_resources():
        try:
            stack.close()
        finally:
            dispose_engine()

    try:
        from backend.agents.graph import build_graph
        from backend.config.database import create_database_components

        def initialize_database():
            checkpointer_context, store_context = (
                create_database_components()
            )
            checkpointer = stack.enter_context(checkpointer_context)
            store = stack.enter_context(store_context)
            checkpointer.setup()
            store.setup()
            pool = checkpointer.conn
            return checkpointer, store, pool

        checkpointer, store, pool = await anyio.to_thread.run_sync(
            initialize_database
        )

        app.state.checkpointer = checkpointer
        app.state.store = store
        app.state.database_pool = pool
        app.state.graph = build_graph(checkpointer, store)
        app.state.database_ready = True
        app.state.persistence_initialized = True
        logger.info("EstateIQ PostgreSQL graph services initialized")
    except Exception as error:
        app.state.startup_error = "Database or graph initialization failed."
        logger.error(
            "EstateIQ startup initialization failed (%s)",
            type(error).__name__,
        )
        await anyio.to_thread.run_sync(close_resources)
        app.state.graph = None
        app.state.store = None
        app.state.checkpointer = None
        app.state.database_pool = None
        app.state.database_ready = False
        app.state.persistence_initialized = False
        raise RuntimeError(
            "EstateIQ startup initialization failed; refusing to serve requests."
        ) from error

    try:
        yield
    finally:
        await anyio.to_thread.run_sync(close_resources)
        app.state.database_ready = False
        app.state.persistence_initialized = False
        app.state.database_pool = None
        app.state.checkpointer = None
        app.state.store = None
        app.state.graph = None


def create_app() -> FastAPI:
    application = FastAPI(
        title="EstateIQ",
        version="1.0.0",
        lifespan=lifespan,
    )
    cors_origins = get_settings().configured_cors_origins
    if cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @application.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "application": "EstateIQ",
            "docs": "/docs",
            "health": "/health",
        }

    application.include_router(auth_router)
    application.include_router(health_router)
    application.include_router(research_router)
    application.include_router(preferences_router)
    return application


app = create_app()
