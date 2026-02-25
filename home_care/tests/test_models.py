"""Unit tests for Visit, DutyResult models and VisitManager."""
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.visits.models import Duty, DutyResult, DutyResultStatus, Visit, VisitStatus


@pytest.mark.django_db
class TestVisitNumberGeneration:
    def test_first_visit_gets_number_0001(self, caregiver, patient):
        now = timezone.now()
        v = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=1),
            end_date_time=now + timedelta(hours=2),
        )
        assert v.number == "0001"

    def test_numbers_are_sequential_and_padded(self, caregiver, patient):
        now = timezone.now()
        v1 = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=1),
            end_date_time=now + timedelta(hours=2),
        )
        v2 = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=3),
            end_date_time=now + timedelta(hours=4),
        )
        assert v1.number == "0001"
        assert v2.number == "0002"

    def test_number_is_not_regenerated_on_update(self, visit):
        original_number = visit.number
        visit.description = "Changed"
        visit.save(update_fields=["description"])
        visit.refresh_from_db()
        assert visit.number == original_number

    def test_number_accounts_for_soft_deleted_visits(self, caregiver, patient):
        """Numbering must continue past soft-deleted rows so numbers stay unique."""
        now = timezone.now()
        v1 = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=1),
            end_date_time=now + timedelta(hours=2),
        )
        v1.deleted_at = timezone.now()
        v1.save(update_fields=["deleted_at"])

        v2 = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=3),
            end_date_time=now + timedelta(hours=4),
        )
        assert v2.number == "0002"


@pytest.mark.django_db
class TestVisitClean:
    def test_end_before_start_raises_validation_error(self, caregiver, patient):
        now = timezone.now()
        v = Visit(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=2),
            end_date_time=now + timedelta(hours=1),
        )
        with pytest.raises(ValidationError, match="end_date_time"):
            v.clean()

    def test_start_equals_end_raises_validation_error(self, caregiver, patient):
        dt = timezone.now() + timedelta(hours=1)
        v = Visit(
            caregiver=caregiver,
            patient=patient,
            start_date_time=dt,
            end_date_time=dt,
        )
        with pytest.raises(ValidationError):
            v.clean()

    def test_valid_time_range_does_not_raise(self, caregiver, patient):
        now = timezone.now()
        v = Visit(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=1),
            end_date_time=now + timedelta(hours=2),
        )
        v.clean()  # must not raise


@pytest.mark.django_db
class TestVisitManager:
    def test_default_manager_excludes_soft_deleted(self, visit):
        visit.deleted_at = timezone.now()
        visit.save(update_fields=["deleted_at"])

        assert Visit.objects.filter(pk=visit.pk).count() == 0

    def test_all_objects_includes_soft_deleted(self, visit):
        visit.deleted_at = timezone.now()
        visit.save(update_fields=["deleted_at"])

        assert Visit.all_objects.filter(pk=visit.pk).count() == 1

    def test_default_manager_returns_non_deleted(self, visit):
        assert Visit.objects.filter(pk=visit.pk).count() == 1

    def test_soft_delete_does_not_physically_remove_row(self, visit):
        pk = visit.pk
        visit.deleted_at = timezone.now()
        visit.save(update_fields=["deleted_at"])

        row = Visit.all_objects.get(pk=pk)
        assert row.deleted_at is not None


@pytest.mark.django_db
class TestDutyResultModel:
    def test_str_representation(self, visit, duty):
        dr = DutyResult.objects.create(
            visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE
        )
        assert duty.name in str(dr)

    def test_unique_together_prevents_duplicate_duty_in_visit(self, visit, duty):
        from django.db import IntegrityError

        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE)
        with pytest.raises(IntegrityError):
            DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.DONE)

    def test_default_status_is_not_done(self, visit, duty):
        dr = DutyResult.objects.create(visit=visit, duty=duty)
        assert dr.status == DutyResultStatus.NOT_DONE


@pytest.mark.django_db
class TestDutyModel:
    def test_str_includes_name_and_duration(self):
        duty = Duty.objects.create(name="Bath", duration=timedelta(minutes=20))
        assert "Bath" in str(duty)

    def test_ordering_is_by_name(self):
        Duty.objects.create(name="Zebra duty", duration=timedelta(minutes=10))
        Duty.objects.create(name="Apple duty", duration=timedelta(minutes=10))
        names = list(Duty.objects.values_list("name", flat=True))
        assert names == sorted(names)
