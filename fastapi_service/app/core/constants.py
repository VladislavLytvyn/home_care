"""
Shared domain constants for the FastAPI service.

These values mirror the choices defined in the Django app's models.
If Django model choices change, update this file accordingly.
"""

UNFINISHED_VISIT_STATUSES: tuple[str, ...] = ("scheduled", "in_progress")
DUTY_STATUS_NOT_DONE: str = "not_done"
USER_ROLE_CAREGIVER: str = "caregiver"

# Database table names — follow Django's default app_label_modelname convention.
# Update here if the Django app label or model name ever changes.
DB_TABLE_USERS: str = "users_user"
DB_TABLE_VISITS: str = "visits_visit"
DB_TABLE_DUTY_RESULTS: str = "visits_dutyresult"
