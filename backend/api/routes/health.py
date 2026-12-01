import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from backend.api.schemas import HealthResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(request: Request):
    state = request.app.state
    pool = getattr(state, "database_pool", None)
    persistence_initialized = bool(
        getattr(state, "persistence_initialized", False)
        and getattr(state, "checkpointer", None) is not None
        and getattr(state, "store", None) is not None
        and getattr(state, "graph", None) is not None
    )
    database_status = "unavailable"

    if pool is not None:
        try:
            with pool.connection(timeout=2) as connection:
                connection.execute("SELECT 1")
            database_status = "connected"
        except Exception as error:
            logger.warning(
                "Database health check failed (%s)",
                type(error).__name__,
            )

    status = (
        "ok"
        if database_status == "connected" and persistence_initialized
        else "unhealthy"
    )
    response = HealthResponse(
        status=status,
        application="EstateIQ",
        database_status=database_status,
        persistence_initialized=persistence_initialized,
    )
    return JSONResponse(
        status_code=200 if status == "ok" else 503,
        content=response.model_dump(),
    )
