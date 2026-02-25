"""Integration tests for VisitViewSet API endpoints."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.visits.models import (
    ALLOWED_STATUS_TRANSITIONS,
    Duty,
    DutyResult,
    DutyResultStatus,
    Visit,
    VisitStatus,
)

LIST_URL = "/api/v1/visits/"
STATS_URL = "/api/v1/visits/caregiver-stats/"


def detail_url(pk: int) -> str:
    return f"/api/v1/visits/{pk}/"


def _visit_payload(caregiver_user, patient_user, duty=None, **overrides):
    now = timezone.now()
    data = {
        "caregiver": caregiver_user.pk,
        "patient": patient_user.pk,
        "start_date_time": (now + timedelta(hours=1)).isoformat(),
        "end_date_time": (now + timedelta(hours=2)).isoformat(),
        "status": "scheduled",
        "duty_results": [{"duty": duty.pk, "status": "not_done"}] if duty else [],
        "description": "Test visit",
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------------------
# Authentication guard
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAuthGuard:
    def test_list_requires_auth(self, api_client):
        assert api_client.get(LIST_URL).status_code == 401

    def test_create_requires_auth(self, api_client):
        assert api_client.post(LIST_URL, {}).status_code == 401

    def test_retrieve_requires_auth(self, api_client, visit):
        assert api_client.get(detail_url(visit.pk)).status_code == 401

    def test_delete_requires_auth(self, api_client, visit):
        assert api_client.delete(detail_url(visit.pk)).status_code == 401

    def test_stats_requires_auth(self, api_client):
        assert api_client.get(STATS_URL).status_code == 401


# ---------------------------------------------------------------------------
# List & pagination
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVisitList:
    def test_returns_200_and_count(self, auth_client, visit):
        resp = auth_client.get(LIST_URL)
        assert resp.status_code == 200
        assert resp.data["count"] == 1

    def test_soft_deleted_visit_is_excluded(self, auth_client, visit):
        visit.deleted_at = timezone.now()
        visit.save(update_fields=["deleted_at"])

        resp = auth_client.get(LIST_URL)
        assert resp.data["count"] == 0

    def test_pagination_limit_offset(self, auth_client, caregiver, patient):
        now = timezone.now()
        for i in range(3):
            Visit.objects.create(
                caregiver=caregiver,
                patient=patient,
                start_date_time=now + timedelta(hours=i + 1),
                end_date_time=now + timedelta(hours=i + 2),
            )
        resp = auth_client.get(LIST_URL, {"limit": 2, "offset": 0})
        assert resp.status_code == 200
        assert len(resp.data["results"]) == 2
        assert resp.data["count"] == 3


# ---------------------------------------------------------------------------
# Filtering & ordering
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVisitFilters:
    def test_filter_by_status_match(self, auth_client, visit):
        resp = auth_client.get(LIST_URL, {"status": "scheduled"})
        assert resp.status_code == 200
        assert resp.data["count"] == 1

    def test_filter_by_status_no_match(self, auth_client, visit):
        resp = auth_client.get(LIST_URL, {"status": "completed"})
        assert resp.data["count"] == 0

    def test_filter_by_caregiver_match(self, auth_client, visit, caregiver):
        resp = auth_client.get(LIST_URL, {"caregiver": caregiver.pk})
        assert resp.data["count"] == 1

    def test_filter_by_caregiver_no_match(self, auth_client, visit, db):
        from django.contrib.auth import get_user_model
        from apps.users.models import UserRole

        other = get_user_model().objects.create_user(
            username="other_cg", password="pass", role=UserRole.CAREGIVER
        )
        resp = auth_client.get(LIST_URL, {"caregiver": other.pk})
        assert resp.data["count"] == 0

    def test_filter_by_start_date_from(self, auth_client, visit):
        # visit starts in 1 hour (today); filter from today — must match
        today = timezone.now().date().isoformat()
        resp = auth_client.get(LIST_URL, {"start_date_from": today})
        assert resp.data["count"] == 1

    def test_filter_by_start_date_from_excludes_past(self, auth_client, visit):
        next_week = (timezone.now() + timedelta(days=7)).date().isoformat()
        resp = auth_client.get(LIST_URL, {"start_date_from": next_week})
        assert resp.data["count"] == 0

    def test_filter_by_multiple_statuses(self, auth_client, visit, caregiver, patient):
        now = timezone.now()
        v_in_progress = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=3),
            end_date_time=now + timedelta(hours=4),
            status=VisitStatus.IN_PROGRESS,
        )
        resp = auth_client.get(
            LIST_URL, {"status": ["scheduled", "in_progress"]}
        )
        assert resp.status_code == 200
        assert resp.data["count"] == 2
        ids = {r["id"] for r in resp.data["results"]}
        assert v_in_progress.pk in ids

    def test_ordering_by_start_date_time(self, auth_client, caregiver, patient):
        now = timezone.now()
        v1 = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=3),
            end_date_time=now + timedelta(hours=4),
        )
        v2 = Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=1),
            end_date_time=now + timedelta(hours=2),
        )
        resp = auth_client.get(LIST_URL, {"ordering": "start_date_time"})
        ids = [r["id"] for r in resp.data["results"]]
        assert ids == [v2.pk, v1.pk]


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVisitCreate:
    def test_create_returns_201_with_number(self, auth_client, caregiver, patient, duty):
        resp = auth_client.post(
            LIST_URL, _visit_payload(caregiver, patient, duty), format="json"
        )
        assert resp.status_code == 201
        assert resp.data["number"] == "0001"

    def test_create_persists_duty_results(self, auth_client, caregiver, patient, duty):
        resp = auth_client.post(
            LIST_URL, _visit_payload(caregiver, patient, duty), format="json"
        )
        assert resp.status_code == 201
        assert len(resp.data["duty_results"]) == 1

    def test_create_rejects_end_before_start(self, auth_client, caregiver, patient):
        now = timezone.now()
        data = _visit_payload(
            caregiver,
            patient,
            start_date_time=(now + timedelta(hours=3)).isoformat(),
            end_date_time=(now + timedelta(hours=1)).isoformat(),
        )
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 400

    def test_create_rejects_more_than_5_duties(self, auth_client, caregiver, patient, db):
        duties = [
            Duty.objects.create(name=f"D{i}", duration=timedelta(minutes=10))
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
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 400
        assert "duty_results" in resp.data

    def test_create_rejects_wrong_caregiver_role(self, auth_client, caregiver, patient, duty):
        data = _visit_payload(caregiver, patient, duty, caregiver=patient.pk)
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 400

    def test_create_rejects_wrong_patient_role(self, auth_client, caregiver, patient, duty):
        data = _visit_payload(caregiver, patient, duty, patient=caregiver.pk)
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 400

    def test_create_rejects_non_scheduled_initial_status(
        self, auth_client, caregiver, patient
    ):
        data = _visit_payload(caregiver, patient, status="in_progress")
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 400
        assert "status" in resp.data

    def test_create_rejects_caregiver_same_as_patient(
        self, auth_client, caregiver, patient
    ):
        data = _visit_payload(caregiver, patient, caregiver=patient.pk, patient=patient.pk)
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# Retrieve
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVisitRetrieve:
    def test_retrieve_returns_full_detail(self, auth_client, visit, duty):
        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE)
        resp = auth_client.get(detail_url(visit.pk))
        assert resp.status_code == 200
        assert resp.data["id"] == visit.pk
        assert len(resp.data["duty_results"]) == 1

    def test_retrieve_soft_deleted_returns_404(self, auth_client, visit):
        visit.deleted_at = timezone.now()
        visit.save(update_fields=["deleted_at"])
        resp = auth_client.get(detail_url(visit.pk))
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVisitUpdate:
    def test_patch_description(self, auth_client, visit):
        resp = auth_client.patch(
            detail_url(visit.pk), {"description": "New description"}, format="json"
        )
        assert resp.status_code == 200
        visit.refresh_from_db()
        assert visit.description == "New description"

    def test_patch_status(self, auth_client, visit):
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "in_progress"}, format="json"
        )
        assert resp.status_code == 200
        visit.refresh_from_db()
        assert visit.status == VisitStatus.IN_PROGRESS

    def test_patch_replaces_duty_results(self, auth_client, visit, duty, duty2):
        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE)
        resp = auth_client.patch(
            detail_url(visit.pk),
            {"duty_results": [{"duty": duty2.pk, "status": "done"}]},
            format="json",
        )
        assert resp.status_code == 200
        assert visit.duty_results.count() == 1
        assert visit.duty_results.first().duty == duty2

    def test_patch_invalid_time_range_rejected(self, auth_client, visit):
        now = timezone.now()
        resp = auth_client.patch(
            detail_url(visit.pk),
            {
                "start_date_time": (now + timedelta(hours=5)).isoformat(),
                "end_date_time": (now + timedelta(hours=1)).isoformat(),
            },
            format="json",
        )
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVisitDelete:
    def test_hard_delete_for_scheduled_visit(self, auth_client, visit):
        pk = visit.pk
        resp = auth_client.delete(detail_url(pk))
        assert resp.status_code == 204
        assert Visit.all_objects.filter(pk=pk).count() == 0

    def test_hard_delete_for_in_progress_visit(self, auth_client, visit):
        visit.status = VisitStatus.IN_PROGRESS
        visit.save(update_fields=["status"])
        pk = visit.pk

        resp = auth_client.delete(detail_url(pk))
        assert resp.status_code == 204
        assert Visit.all_objects.filter(pk=pk).count() == 0

    def test_soft_delete_for_completed_visit(self, auth_client, visit):
        visit.status = VisitStatus.COMPLETED
        visit.save(update_fields=["status"])
        pk = visit.pk

        resp = auth_client.delete(detail_url(pk))
        assert resp.status_code == 204

        # Row must still exist in the database
        assert Visit.all_objects.filter(pk=pk).count() == 1
        assert Visit.all_objects.get(pk=pk).deleted_at is not None

    def test_soft_deleted_visit_is_hidden_after_deletion(self, auth_client, visit):
        visit.status = VisitStatus.COMPLETED
        visit.save(update_fields=["status"])

        auth_client.delete(detail_url(visit.pk))

        # The default manager must no longer surface it
        assert Visit.objects.filter(pk=visit.pk).count() == 0

    def test_delete_nonexistent_returns_404(self, auth_client):
        resp = auth_client.delete(detail_url(99999))
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Caregiver stats
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestCaregiverStats:
    def test_missing_caregiver_id_returns_400(self, auth_client):
        resp = auth_client.get(STATS_URL)
        assert resp.status_code == 400

    def test_counts_scheduled_and_in_progress_visits(
        self, auth_client, caregiver, patient
    ):
        now = timezone.now()
        Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=1),
            end_date_time=now + timedelta(hours=2),
            status=VisitStatus.SCHEDULED,
        )
        Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=3),
            end_date_time=now + timedelta(hours=4),
            status=VisitStatus.IN_PROGRESS,
        )
        resp = auth_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.status_code == 200
        assert resp.data["unfinished_visits"] == 2

    def test_completed_visit_not_in_unfinished_visits(
        self, auth_client, caregiver, visit
    ):
        visit.status = VisitStatus.COMPLETED
        visit.save(update_fields=["status"])

        resp = auth_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.data["unfinished_visits"] == 0

    def test_counts_not_done_duties(self, auth_client, caregiver, visit, duty):
        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE)

        resp = auth_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.data["unfinished_duties"] == 1

    def test_done_duties_not_counted(self, auth_client, caregiver, visit, duty):
        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.DONE)

        resp = auth_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.data["unfinished_duties"] == 0

    def test_soft_deleted_visit_excluded_from_stats(
        self, auth_client, caregiver, visit, duty
    ):
        DutyResult.objects.create(visit=visit, duty=duty, status=DutyResultStatus.NOT_DONE)
        visit.deleted_at = timezone.now()
        visit.save(update_fields=["deleted_at"])

        resp = auth_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.data["unfinished_visits"] == 0
        assert resp.data["unfinished_duties"] == 0

    def test_response_contains_caregiver_id(self, auth_client, caregiver, visit):
        resp = auth_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.data["caregiver_id"] == caregiver.pk


# ---------------------------------------------------------------------------
# Cross-user permissions
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestCrossUserPermissions:
    def test_patient_cannot_create_visit(self, patient_client, caregiver, patient, duty):
        resp = patient_client.post(
            LIST_URL, _visit_payload(caregiver, patient, duty), format="json"
        )
        assert resp.status_code == 403

    def test_patient_cannot_update_visit(self, patient_client, visit):
        resp = patient_client.patch(
            detail_url(visit.pk), {"description": "hack"}, format="json"
        )
        assert resp.status_code == 403

    def test_patient_cannot_delete_visit(self, patient_client, visit):
        resp = patient_client.delete(detail_url(visit.pk))
        assert resp.status_code == 403

    def test_caregiver_cannot_modify_another_caregivers_visit(
        self, api_client, caregiver2, visit
    ):
        """
        visit belongs to caregiver; caregiver2 is not in its queryset →
        get_object() returns 404 (resource hidden, not just forbidden).
        """
        api_client.force_authenticate(user=caregiver2)
        resp = api_client.patch(
            detail_url(visit.pk), {"description": "hack"}, format="json"
        )
        assert resp.status_code == 404

    def test_caregiver_cannot_delete_another_caregivers_visit(
        self, api_client, caregiver2, visit
    ):
        api_client.force_authenticate(user=caregiver2)
        resp = api_client.delete(detail_url(visit.pk))
        assert resp.status_code == 404

    def test_patient_cannot_view_other_caregivers_stats(
        self, patient_client, caregiver, visit
    ):
        resp = patient_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.status_code == 403

    def test_caregiver_can_view_own_stats(self, auth_client, caregiver, visit):
        resp = auth_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.status_code == 200

    def test_caregiver_cannot_view_other_caregivers_stats(
        self, api_client, caregiver2, caregiver, visit
    ):
        api_client.force_authenticate(user=caregiver2)
        resp = api_client.get(STATS_URL, {"caregiver_id": caregiver.pk})
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Status transitions
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestStatusTransitions:
    def test_scheduled_to_in_progress_allowed(self, auth_client, visit):
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "in_progress"}, format="json"
        )
        assert resp.status_code == 200

    def test_scheduled_to_canceled_allowed(self, auth_client, visit):
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "canceled"}, format="json"
        )
        assert resp.status_code == 200

    def test_in_progress_to_completed_allowed(self, auth_client, visit):
        visit.status = VisitStatus.IN_PROGRESS
        visit.save(update_fields=["status"])
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "completed"}, format="json"
        )
        assert resp.status_code == 200

    def test_in_progress_to_canceled_allowed(self, auth_client, visit):
        visit.status = VisitStatus.IN_PROGRESS
        visit.save(update_fields=["status"])
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "canceled"}, format="json"
        )
        assert resp.status_code == 200

    def test_scheduled_to_completed_rejected(self, auth_client, visit):
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "completed"}, format="json"
        )
        assert resp.status_code == 400

    def test_scheduled_to_missed_rejected(self, auth_client, visit):
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "missed"}, format="json"
        )
        assert resp.status_code == 400

    def test_completed_to_scheduled_rejected(self, auth_client, visit):
        visit.status = VisitStatus.COMPLETED
        visit.save(update_fields=["status"])
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "scheduled"}, format="json"
        )
        assert resp.status_code == 400

    def test_canceled_visit_cannot_be_reactivated(self, auth_client, visit):
        visit.status = VisitStatus.CANCELED
        visit.save(update_fields=["status"])
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "scheduled"}, format="json"
        )
        assert resp.status_code == 400

    def test_same_status_patch_is_a_no_op(self, auth_client, visit):
        """Sending the current status must not raise a transition error."""
        resp = auth_client.patch(
            detail_url(visit.pk), {"status": "scheduled"}, format="json"
        )
        assert resp.status_code == 200

    def test_allowed_transitions_map_is_exhaustive(self):
        """All VisitStatus values must appear as keys in ALLOWED_STATUS_TRANSITIONS."""
        assert set(ALLOWED_STATUS_TRANSITIONS.keys()) == set(VisitStatus.values)


# ---------------------------------------------------------------------------
# Schedule conflict validation
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestScheduleConflicts:
    def _make_visit(self, caregiver, patient, start_offset_h, end_offset_h):
        now = timezone.now()
        return Visit.objects.create(
            caregiver=caregiver,
            patient=patient,
            start_date_time=now + timedelta(hours=start_offset_h),
            end_date_time=now + timedelta(hours=end_offset_h),
        )

    def test_overlapping_visit_rejected(self, auth_client, caregiver, patient):
        self._make_visit(caregiver, patient, 1, 3)
        now = timezone.now()
        data = {
            "caregiver": caregiver.pk,
            "patient": patient.pk,
            "start_date_time": (now + timedelta(hours=2)).isoformat(),
            "end_date_time": (now + timedelta(hours=4)).isoformat(),
            "status": "scheduled",
            "duty_results": [],
            "description": "",
        }
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 400
        assert "start_date_time" in resp.data

    def test_adjacent_visits_not_rejected(self, auth_client, caregiver, patient):
        """A visit starting exactly when another ends does not overlap."""
        self._make_visit(caregiver, patient, 1, 2)
        now = timezone.now()
        data = {
            "caregiver": caregiver.pk,
            "patient": patient.pk,
            "start_date_time": (now + timedelta(hours=2)).isoformat(),
            "end_date_time": (now + timedelta(hours=3)).isoformat(),
            "status": "scheduled",
            "duty_results": [],
            "description": "",
        }
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 201

    def test_non_overlapping_visit_accepted(self, auth_client, caregiver, patient):
        self._make_visit(caregiver, patient, 1, 2)
        now = timezone.now()
        data = {
            "caregiver": caregiver.pk,
            "patient": patient.pk,
            "start_date_time": (now + timedelta(hours=3)).isoformat(),
            "end_date_time": (now + timedelta(hours=4)).isoformat(),
            "status": "scheduled",
            "duty_results": [],
            "description": "",
        }
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 201

    def test_canceled_visit_does_not_block_slot(self, auth_client, caregiver, patient):
        v = self._make_visit(caregiver, patient, 1, 3)
        v.status = VisitStatus.CANCELED
        v.save(update_fields=["status"])

        now = timezone.now()
        data = {
            "caregiver": caregiver.pk,
            "patient": patient.pk,
            "start_date_time": (now + timedelta(hours=2)).isoformat(),
            "end_date_time": (now + timedelta(hours=4)).isoformat(),
            "status": "scheduled",
            "duty_results": [],
            "description": "",
        }
        resp = auth_client.post(LIST_URL, data, format="json")
        assert resp.status_code == 201

    def test_updating_visit_does_not_conflict_with_itself(self, auth_client, visit):
        """Rescheduling a visit within the same slot must not raise a conflict."""
        now = timezone.now()
        resp = auth_client.patch(
            detail_url(visit.pk),
            {
                "start_date_time": (now + timedelta(hours=1, minutes=30)).isoformat(),
                "end_date_time": (now + timedelta(hours=2, minutes=30)).isoformat(),
            },
            format="json",
        )
        assert resp.status_code == 200
