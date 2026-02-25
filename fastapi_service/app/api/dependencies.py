from typing import AsyncGenerator, Optional

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security.api_key import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.config import settings
from app.repositories.caregiver import CaregiverRepository

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------


async def get_connection(request: Request) -> AsyncGenerator[AsyncConnection, None]:
    """Yields a single connection from the engine pool for the duration of a request."""
    async with request.app.state.engine.connect() as conn:
        yield conn


async def get_caregiver_repo(
    conn: AsyncConnection = Depends(get_connection),
) -> CaregiverRepository:
    """Provides a CaregiverRepository bound to the current request connection."""
    return CaregiverRepository(conn)


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: Optional[str] = Security(api_key_header)) -> str:
    if api_key != settings.fastapi_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )
    return api_key
