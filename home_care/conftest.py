from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.users.models import UserRole
from apps.visits.models import Duty, DutyResult, DutyResultStatus, Visit, VisitStatus

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def caregiver(db):
    return User.objects.create_user(
        username="caregiver1",
        password="testpass123",
        role=UserRole.CAREGIVER,
        first_name="Care",
        last_name="Giver",
        email="caregiver@example.com",
    )


@pytest.fixture
def patient(db):
    return User.objects.create_user(
        username="patient1",
        password="testpass123",
        role=UserRole.PATIENT,
        first_name="John",
        last_name="Doe",
        email="patient@example.com",
    )


@pytest.fixture
def auth_client(api_client, caregiver):
    """APIClient authenticated as a caregiver."""
    api_client.force_authenticate(user=caregiver)
    return api_client


@pytest.fixture
def duty(db):
    return Duty.objects.create(name="Medication", duration=timedelta(minutes=30))


@pytest.fixture
def duty2(db):
    return Duty.objects.create(name="Exercise", duration=timedelta(minutes=45))


@pytest.fixture
def visit(db, caregiver, patient):
    now = timezone.now()
    return Visit.objects.create(
        caregiver=caregiver,
        patient=patient,
        start_date_time=now + timedelta(hours=1),
        end_date_time=now + timedelta(hours=2),
        status=VisitStatus.SCHEDULED,
        description="",
    )


@pytest.fixture
def caregiver2(db):
    return User.objects.create_user(
        username="caregiver2",
        password="testpass123",
        role=UserRole.CAREGIVER,
        first_name="Second",
        last_name="Caregiver",
        email="caregiver2@example.com",
    )


@pytest.fixture
def patient_client(api_client, patient):
    """APIClient authenticated as a patient."""
    api_client.force_authenticate(user=patient)
    return api_client


@pytest.fixture
def past_scheduled_visit(db, caregiver, patient):
    """A SCHEDULED visit whose end_date_time has already passed."""
    now = timezone.now()
    return Visit.objects.create(
        caregiver=caregiver,
        patient=patient,
        start_date_time=now - timedelta(hours=2),
        end_date_time=now - timedelta(hours=1),
        status=VisitStatus.SCHEDULED,
        description="",
    )
