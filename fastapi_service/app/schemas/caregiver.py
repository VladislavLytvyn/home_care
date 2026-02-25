from pydantic import BaseModel, Field


class CaregiverStatsResponse(BaseModel):
    caregiver_id: int = Field(..., examples=[42])
    unfinished_visits: int = Field(
        ...,
        description="Visits with status 'scheduled' or 'in_progress'.",
        examples=[3],
    )
    unfinished_duties: int = Field(
        ...,
        description="DutyResult rows with status 'not_done' across non-deleted visits.",
        examples=[7],
    )
