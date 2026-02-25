from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


class UserRole(models.TextChoices):
    CAREGIVER = "caregiver", "Caregiver"
    PATIENT = "patient", "Patient"


class User(AbstractUser):
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        blank=True,
    )

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display() or 'No role'})"

    def clean(self):
        if not self.is_staff and not self.role:
            raise ValidationError({"role": "Role is required for non-staff users."})

    @property
    def is_caregiver(self):
        return self.role == UserRole.CAREGIVER

    @property
    def is_patient(self):
        return self.role == UserRole.PATIENT
