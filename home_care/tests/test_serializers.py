"""Unit tests for VisitDetailSerializer validation and create/update logic."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.visits.models import Duty, DutyResult, DutyResultStatus, Visit
from apps.visits.serializers import VisitDetailSerializer


def _make_visit_data(caregiver_user, patient_user, duty, **overrides):
    """Return a valid payload dict for VisitDetailSerializer."""
    now = timezone.now()
    data = {
        "caregiver": caregiver_user.pk,
        "patient": patient_user.pk,
        "start_date_time": (now + timedelta(hours=1)).isoformat(),
        "end_date_time": (now + timedelta(hours=2)).isoformat(),
        "status": "scheduled",
        "duty_results": [{"duty": duty.pk, "status": "not_done"}],
        "description": "",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
class TestVisitDetailSerializerValidation:
    def test_valid_payload_passes(self, caregiver, patient, duty):
        s = VisitDetailSerializer(data=_make_visit_data(caregiver, patient, duty))
        assert s.is_valid(), s.errors

    # --- role validation ---

    def test_patient_as_caregiver_is_rejected(self, caregiver, patient, duty):
        data = _make_visit_data(caregiver, patient, duty, caregiver=patient.pk)
        s = VisitDetailSerializer(data=data)
        assert not s.is_valid()
        assert "caregiver" in s.errors

    def test_caregiver_as_patient_is_rejected(self, caregiver, patient, duty):
        data = _make_visit_data(caregiver, patient, duty, patient=caregiver.pk)
        s = VisitDetailSerializer(data=data)
        assert not s.is_valid()
        assert "patient" in s.errors

    # --- time validation ---

    def test_end_before_start_is_rejected(self, caregiver, patient, duty):
        now = timezone.now()
        data = _make_visit_data(
            caregiver,
            patient,
            duty,
            start_date_time=(now + timedelta(hours=3)).isoformat(),
            end_date_time=(now + timedelta(hours=1)).isoformat(),
        )
        s = VisitDetailSerializer(data=data)
        assert not s.is_valid()
        assert "end_date_time" in s.errors

    def test_start_equals_end_is_rejected(self, caregiver, patient, duty):
        dt = (timezone.now() + timedelta(hours=1)).isoformat()
        data = _make_visit_data(
            caregiver, patient, duty,
            start_date_time=dt,
            end_date_time=dt,
        )
        s = VisitDetailSerializer(data=data)
        assert not s.is_valid()

    # --- duties count validation ---

    def test_more_than_5_duties_is_rejected(self, caregiver, patient, db):
        duties = [
            Duty.objects.create(name=f"Duty{i}", duration=timedelta(minutes=10))
            for i in range(6)
        ]
        now = timezone.now()
        data = {
            "caregiver": caregiver.pk,
            "patient": patient.pk,
            "start_date_time": (now + timedelta(hours=1)).isoformat(),
            "end_date_time": (now + timedelta(hours=2)).isoformat(),
            "status": "scheduled",
            "duty_results": [{"duty": d.pk, "status": "not_done"} for d in duties],
            "description": "",
        }
        s = VisitDetailSerializer(data=data)
        assert not s.is_valid()
        assert "duty_results" in s.errors

    def test_exactly_5_duties_is_accepted(self, caregiver, patient, db):
        duties = [
            Duty.objects.create(name=f"Duty{i}", duration=timedelta(minutes=10))
            for i in range(5)
        ]
        now = timezone.now()
        data = {
            "caregiver": caregiver.pk,
            "patient": patient.pk,
            "start_date_time": (now + timedelta(hours=1)).isoformat(),
            "end_date_time": (now + timedelta(hours=2)).isoformat(),
            "status": "scheduled",
            "duty_results": [{"duty": d.pk, "status": "not_done"} for d in duties],
            "description": "",
        }
        s = VisitDetailSerializer(data=data)
        assert s.is_valid(), s.errors

    def test_zero_duties_is_accepted(self, caregiver, patient, duty):
        data = _make_visit_data(caregiver, patient, duty, duty_results=[])
        s = VisitDetailSerializer(data=data)
        assert s.is_valid(), s.errors


@pytest.mark.django_db
class TestVisitDetailSerializerCreate:
    def test_create_persists_visit_and_duty_results(self, caregiver, patient, duty):
        data = _make_visit_data(caregiver, patient, duty)
        s = VisitDetailSerializer(data=data)
        assert s.is_valid(), s.errors
        visit = s.save()

        assert Visit.objects.filter(pk=visit.pk).exists()
        assert visit.duty_results.count() == 1
        dr = visit.duty_results.first()
        assert dr.duty == duty
        assert dr.status == DutyResultStatus.NOT_DONE

    def test_create_without_duties_creates_visit_with_no_duty_results(
        self, caregiver, patient, duty
    ):
        data = _make_visit_data(caregiver, patient, duty, duty_results=[])
        s = VisitDetailSerializer(data=data)
        assert s.is_valid(), s.errors
        visit = s.save()
        assert visit.duty_results.count() == 0

    def test_created_visit_has_auto_generated_number(self, caregiver, patient, duty):
        data = _make_visit_data(caregiver, patient, duty)
        s = VisitDetailSerializer(data=data)
        s.is_valid()
        visit = s.save()
        assert visit.number == "0001"


@pytest.mark.django_db
class TestVisitDetailSerializerUpdate:
    def test_full_update_replaces_duty_results(self, visit, duty, duty2):
        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE)

        data = {
            "caregiver": visit.caregiver.pk,
            "patient": visit.patient.pk,
            "start_date_time": visit.start_date_time.isoformat(),
            "end_date_time": visit.end_date_time.isoformat(),
            "status": visit.status,
            "duty_results": [{"duty": duty2.pk, "status": "done"}],
            "description": "Updated",
        }
        s = VisitDetailSerializer(instance=visit, data=data)
        assert s.is_valid(), s.errors
        s.save()

        assert visit.duty_results.count() == 1
        assert visit.duty_results.first().duty == duty2
        assert visit.duty_results.first().status == DutyResultStatus.DONE

    def test_partial_update_without_duty_results_preserves_existing(self, visit, duty):
        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE)

        s = VisitDetailSerializer(
            instance=visit,
            data={"description": "Partial update"},
            partial=True,
        )
        assert s.is_valid(), s.errors
        s.save()

        assert visit.duty_results.count() == 1
        visit.refresh_from_db()
        assert visit.description == "Partial update"

    def test_partial_update_with_empty_duty_results_clears_them(self, visit, duty):
        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE)

        s = VisitDetailSerializer(
            instance=visit,
            data={"duty_results": []},
            partial=True,
        )
        assert s.is_valid(), s.errors
        s.save()

        assert visit.duty_results.count() == 0

    def test_partial_update_validates_time_range(self, visit):
        now = timezone.now()
        s = VisitDetailSerializer(
            instance=visit,
            data={
                "start_date_time": (now + timedelta(hours=5)).isoformat(),
                "end_date_time": (now + timedelta(hours=1)).isoformat(),
            },
            partial=True,
        )
        assert not s.is_valid()
        assert "end_date_time" in s.errors
