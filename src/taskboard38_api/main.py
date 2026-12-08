"""FastAPI entry point for taskboard38-api."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks import (
    StorageUnavailableError,
    TaskRepository,
    add_rule_ids,
    db,
    get_task_store,
)
from .tasks import router as tasks_router
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Open the task storage at startup (never fails) and close it at shutdown."""
    await run_in_threadpool(db.startup)
    try:
        yield
    finally:
        # reset() closes the pool and forgets it, so a restart in-process gets a fresh one
        await run_in_threadpool(db.reset)


app = FastAPI(title="taskboard38-api", version=__version__, lifespan=lifespan)
app.add_middleware(MetricsMiddleware)
if tracing_enabled():
    FastAPIInstrumentor.instrument_app(app)


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness probe — returns 200 as long as the process is responding."""
    return HealthResponse(status="ok")


@app.get("/ready", response_model=HealthResponse)
def ready(store: Annotated[TaskRepository, Depends(get_task_store)]) -> Response:
    """Readiness probe: 200 when the task storage answers, else 503."""
    if store.ping():
        return JSONResponse(status_code=200, content={"status": "ready"})
    return JSONResponse(status_code=503, content={"status": "unavailable"})


@app.exception_handler(StorageUnavailableError)
async def storage_unavailable_handler(request: Request, exc: StorageUnavailableError) -> Response:
    """Answer 503 when the task storage cannot be reached."""
    return JSONResponse(status_code=503, content={"detail": "Task storage is unavailable"})


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError) -> Response:
    """FastAPI's 422 body, plus the contract `rule` id on title errors."""
    detail = add_rule_ids(jsonable_encoder(exc.errors()), request.method, request.url.path)
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get("/ping")
def ping() -> dict[str, str]:
    """Simple ping endpoint."""
    return {"pong": "taskboard38-api"}


@app.get("/metrics")
def metrics() -> Response:
    """Prometheus scrape endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


app.include_router(tasks_router)
