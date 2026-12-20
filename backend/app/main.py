
import logging
import os
import re
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import check_database_connection
from app.core.exceptions import register_exception_handlers
from app.core.logging import set_log_context, reset_log_context


settings = get_settings()

logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Foundation API for the IPO Note and "
        "Investment Working Automation system."
    ),
)

register_exception_handlers(app)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_middleware(
    request: Request,
    call_next,
):
    """
    Read or generate a request ID.

    Attach it to request state, logging context
    and the response header.
    """

    supplied_id = request.headers.get("X-Request-ID")

    # Accept only a bounded, safe identifier.
    if (
        supplied_id
        and len(supplied_id) <= 128
        and re.fullmatch(r"[A-Za-z0-9._:-]+", supplied_id)
    ):
        request_id = supplied_id
    else:
        request_id = str(uuid4())

    request.state.request_id = request_id

    tokens = set_log_context(request_id=request_id)

    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    finally:
        reset_log_context(tokens)


@app.get("/", tags=["system"])
def root():
    return {
        "message": settings.app_name,
        "docs": "/docs",
    }


@app.get(
    f"{settings.api_prefix}/health/live",
    tags=["system"],
)
def health_live():
    """
    Liveness check.

    Returns 200 if the application process is running.
    Does not depend on database availability.
    """

    return {
        "status": "alive",
    }


def _readiness_response() -> JSONResponse:
    """Build readiness check payload for /health and /health/ready."""

    checks: dict[str, bool] = {}

    # Database check
    checks["db"] = check_database_connection()

    # Storage check
    try:
        storage_path = settings.storage_root

        checks["storage"] = (
            storage_path.exists()
            and storage_path.is_dir()
            and os.access(storage_path, os.W_OK)
        )

    except OSError:
        checks["storage"] = False

    ready = all(checks.values())

    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "not_ready",
            "checks": checks,
        },
    )


@app.get(
    f"{settings.api_prefix}/health",
    tags=["system"],
)
def health():
    """
    Health check endpoint used by the frontend smoke check.

    Uses the same readiness checks as /health/ready (200 or 503).
    """

    return _readiness_response()


@app.get(
    f"{settings.api_prefix}/health/ready",
    tags=["system"],
)
def health_ready():
    """
    Readiness check.

    Requires database and storage availability.
    """

    return _readiness_response()

from app.api.routers.cases import router as cases_router
app.include_router(cases_router, prefix=settings.api_prefix)

from app.api.routers.workspace import router as workspace_router
app.include_router(workspace_router, prefix=settings.api_prefix)
