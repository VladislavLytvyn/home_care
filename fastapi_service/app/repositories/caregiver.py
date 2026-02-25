from sqlalchemy import Column, DateTime, ForeignKey, Integer, MetaData, String, Table, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.constants import (
    DB_TABLE_DUTY_RESULTS,
    DB_TABLE_USERS,
    DB_TABLE_VISITS,
    DUTY_STATUS_NOT_DONE,
    UNFINISHED_VISIT_STATUSES,
    USER_ROLE_CAREGIVER,
)
from app.schemas.caregiver import CaregiverStatsResponse

# ---------------------------------------------------------------------------
# Table metadata — mirrors the Django model table layout (no ORM models needed).
# Column definitions are intentionally minimal: only the columns used in queries.
# ---------------------------------------------------------------------------

_metadata = MetaData()

_users = Table(
    DB_TABLE_USERS,
    _metadata,
    Column("id", Integer, primary_key=True),
    Column("role", String(20), nullable=False),
)

_visits = Table(
    DB_TABLE_VISITS,
    _metadata,
    Column("id", Integer, primary_key=True),
    Column("caregiver_id", Integer, nullable=False),
    Column("status", String(20), nullable=False),
    Column("deleted_at", DateTime(timezone=True), nullable=True),
)

_duty_results = Table(
    DB_TABLE_DUTY_RESULTS,
    _metadata,
    Column("id", Integer, primary_key=True),
    Column("visit_id", Integer, ForeignKey(f"{DB_TABLE_VISITS}.id"), nullable=False),
    Column("status", String(20), nullable=False),
)


class CaregiverRepository:
    """
    Encapsulates all read operations for the Caregiver entity.

    The router never touches the database directly — it only calls methods here.
    This makes the data access layer easy to swap or mock in unit tests.
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def _caregiver_exists(self, caregiver_id: int) -> bool:
        """Return True when a user with the given id and role='caregiver' exists."""
        stmt = select(func.count()).where(
            _users.c.id == caregiver_id,
            _users.c.role == USER_ROLE_CAREGIVER,
        )
        return bool(await self._conn.scalar(stmt))

    async def get_stats(self, caregiver_id: int) -> CaregiverStatsResponse | None:
        if not await self._caregiver_exists(caregiver_id):
            return None

        stmt = (
            select(
                func.count(_visits.c.id.distinct())
                .filter(_visits.c.status.in_(UNFINISHED_VISIT_STATUSES))
                .label("unfinished_visits"),
                func.count(_duty_results.c.id)
                .filter(
                    _duty_results.c.status == DUTY_STATUS_NOT_DONE,
                    _visits.c.status.in_(UNFINISHED_VISIT_STATUSES),
                )
                .label("unfinished_duties"),
            )
            .select_from(
                _visits.outerjoin(_duty_results, _duty_results.c.visit_id == _visits.c.id)
            )
            .where(
                _visits.c.caregiver_id == caregiver_id,
                _visits.c.deleted_at.is_(None),
            )
        )

        result = await self._conn.execute(stmt)
        row = result.first()
        if row is None:
            return None
        return CaregiverStatsResponse(
            caregiver_id=caregiver_id,
            unfinished_visits=row.unfinished_visits or 0,
            unfinished_duties=row.unfinished_duties or 0,
        )
