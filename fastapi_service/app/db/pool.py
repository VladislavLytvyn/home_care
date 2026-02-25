import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage the SQLAlchemy async engine for the full application lifetime."""
    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.db_pool_min_size,
        max_overflow=settings.db_pool_max_size - settings.db_pool_min_size,
        echo=False,
    )
    app.state.engine = engine
    logger.info("Database engine created.")
    yield
    await engine.dispose()
    logger.info("Database engine disposed.")
