from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import get_caregiver_repo, verify_api_key
from app.repositories.caregiver import CaregiverRepository
from app.schemas.caregiver import CaregiverStatsResponse

router = APIRouter(
    prefix="/caregiver",
    tags=["Caregiver"],
    dependencies=[Depends(verify_api_key)],
)


@router.get(
    "/{caregiver_id}/stats",
    response_model=CaregiverStatsResponse,
    summary="Get unfinished visit and duty counts for a caregiver",
)
async def caregiver_stats(
    caregiver_id: int,
    repo: CaregiverRepository = Depends(get_caregiver_repo),
) -> CaregiverStatsResponse:
    """
    Returns:
    - **unfinished_visits**: count of visits with status `scheduled` or `in_progress`.
    - **unfinished_duties**: count of duty results with status `not_done` across
      all non-deleted visits assigned to this caregiver.
    """
    stats = await repo.get_stats(caregiver_id)
    if stats is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Caregiver not found.")
    return stats
