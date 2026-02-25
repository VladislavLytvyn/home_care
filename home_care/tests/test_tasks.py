"""Unit tests for Celery tasks."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.visits.models import Visit, VisitStatus
from apps.visits.tasks import mark_missed_visits


@pytest.mark.django_db
class TestMarkMissedVisitsTask:
    def test_marks_past_scheduled_visit_as_missed(self, past_scheduled_visit):
        count = mark_missed_visits()

        assert count == 1
        past_scheduled_visit.refresh_from_db()
        assert past_scheduled_visit.status == VisitStatus.MISSED

    def test_does_not_mark_future_scheduled_visit(self, visit):
        """visit fixture has start/end in the future."""
        count = mark_missed_visits()

        assert count == 0
        visit.refresh_from_db()
        assert visit.status == VisitStatus.SCHEDULED

    def test_marks_past_in_progress_visit_as_missed(self, caregiver, patient):
        now = timezone.now()
        v = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now - timedelta(hours=2),
            end_date_time=now - timedelta(hours=1),
            status=VisitStatus.IN_PROGRESS,
        )
        count = mark_missed_visits()

        assert count == 1
        v.refresh_from_db()
        assert v.status == VisitStatus.MISSED

    def test_does_not_affect_completed_visits(self, caregiver, patient):
        now = timezone.now()
        v = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now - timedelta(hours=2),
            end_date_time=now - timedelta(hours=1),
            status=VisitStatus.COMPLETED,
        )
        count = mark_missed_visits()

        assert count == 0
        v.refresh_from_db()
        assert v.status == VisitStatus.COMPLETED

    def test_does_not_affect_canceled_visits(self, caregiver, patient):
        now = timezone.now()
        v = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now - timedelta(hours=2),
            end_date_time=now - timedelta(hours=1),
            status=VisitStatus.CANCELED,
        )
        count = mark_missed_visits()

        assert count == 0
        v.refresh_from_db()
        assert v.status == VisitStatus.CANCELED

    def test_returns_correct_updated_count(self, caregiver, patient):
        now = timezone.now()
        for i in range(3):
            Visit.objects.create(
                caregiver=caregiver,
                patient=patient,
                start_date_time=now - timedelta(hours=4 + i),
                end_date_time=now - timedelta(hours=3 + i),
                status=VisitStatus.SCHEDULED,
            )
        count = mark_missed_visits()
        assert count == 3

    def test_task_is_idempotent(self, past_scheduled_visit):
        """Running the task twice must not change the count on the second run."""
        first_run = mark_missed_visits()
        second_run = mark_missed_visits()

        assert first_run == 1
        assert second_run == 0

    def test_does_not_mark_visit_ending_exactly_now(self, caregiver, patient):
        """A visit whose end_date_time is in the future is NOT missed yet."""
        now = timezone.now()
        v = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(seconds=1),
            end_date_time=now + timedelta(seconds=60),
            status=VisitStatus.SCHEDULED,
        )
        count = mark_missed_visits()

        assert count == 0
        v.refresh_from_db()
        assert v.status == VisitStatus.SCHEDULED
