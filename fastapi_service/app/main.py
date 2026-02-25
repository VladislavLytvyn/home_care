"""
FastAPI Caregiver Stats Microservice
=====================================
Read-only microservice that connects directly to the same PostgreSQL database
as the Django app and exposes a single endpoint for caregiver statistics.

Why FastAPI here instead of Django?
- Pure read-only, no side effects → no need for Django ORM overhead.
- Async by default → better throughput for I/O-bound DB queries.
- Clean, self-contained service that can be deployed / scaled independently.

Authentication: API key via X-API-Key header (shared secret between services).
"""

from fastapi import FastAPI

from app.api.v1.routers import caregiver
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.db.pool import lifespan
from app.middleware.request_id import RequestIdMiddleware

setup_logging()

app = FastAPI(
    title="Home Care – Caregiver Stats Service",
    description="Read-only microservice that exposes caregiver statistics from the Home Care database.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)

app.include_router(caregiver.router, prefix="/api/v1")


@app.get("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}
