import logging

from celery import shared_task
from django.utils.timezone import now

from .models import Visit, VisitStatus

logger = logging.getLogger(__name__)


@shared_task
def mark_missed_visits():
    """
    Periodic Celery task that marks visits as Missed.

    A visit is considered Missed when its end_date_time has already passed and
    its status is still one of the following active states:
    - Scheduled  – the caregiver never started the visit.
    - In Progress – the caregiver started but never marked the visit as Completed
                   before the scheduled window closed.

    Triggered by django-celery-beat; configure the schedule via Django Admin
    under Periodic Tasks (e.g. every 5 minutes).
    """
    updated_count = Visit.objects.filter(
        status__in=[VisitStatus.SCHEDULED, VisitStatus.IN_PROGRESS],
        end_date_time__lt=now(),
    ).update(status=VisitStatus.MISSED)

    logger.info("mark_missed_visits: marked %d visit(s) as Missed.", updated_count)
    return updated_count
