from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction


class Duty(models.Model):
    """A specific task or responsibility performed during a visit. Managed only via Admin Panel."""

    name = models.CharField(max_length=255, unique=True)
    # Duration stored as seconds in DurationField (e.g. timedelta(minutes=30))
    duration = models.DurationField(help_text="e.g. '00:30:00' for 30 minutes")

    class Meta:
        verbose_name = "Duty"
        verbose_name_plural = "Duties"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.duration})"


class VisitStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED = "completed", "Completed"
    CANCELED = "canceled", "Canceled"
    MISSED = "missed", "Missed"


# Allowed status transitions for non-staff users.
# The Celery task uses queryset .update() which bypasses this validation,
# so MISSED is intentionally excluded from user-facing transitions.
ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    VisitStatus.SCHEDULED:   {VisitStatus.IN_PROGRESS, VisitStatus.CANCELED},
    VisitStatus.IN_PROGRESS: {VisitStatus.COMPLETED,   VisitStatus.CANCELED},
    VisitStatus.COMPLETED:   set(),
    VisitStatus.CANCELED:    set(),
    VisitStatus.MISSED:      set(),
}

# Statuses from which no further transitions are allowed.
# Derived automatically so this never drifts out of sync with the map above.
TERMINAL_STATUSES: frozenset[str] = frozenset(
    s for s, transitions in ALLOWED_STATUS_TRANSITIONS.items() if not transitions
)


class VisitCounter(models.Model):
    """
    Single-row table that acts as an atomic sequence for visit numbers.

    Only this one row is ever locked during number generation — as opposed to
    locking the entire visits table — which keeps concurrent inserts fast.
    The row with pk=1 is created automatically on first use via get_or_create.
    """

    value = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Visit Counter"


class VisitManager(models.Manager):
    """Returns only non-deleted visits."""

    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class Visit(models.Model):
    """A scheduled period during which a caregiver provides services to a patient."""

    number = models.CharField(max_length=10, unique=True, editable=False)
    caregiver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="caregiver_visits",
        limit_choices_to={"role": "caregiver"},
    )
    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="patient_visits",
        limit_choices_to={"role": "patient"},
    )
    start_date_time = models.DateTimeField()
    end_date_time = models.DateTimeField()
    status = models.CharField(
        max_length=20,
        choices=VisitStatus.choices,
        default=VisitStatus.SCHEDULED,
    )
    # Accessed via DutyResult through-model; duties M2M for convenience queries
    duties = models.ManyToManyField(
        Duty,
        through="DutyResult",
        blank=True,
    )
    description = models.TextField(max_length=500, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    # Default manager excludes soft-deleted records
    objects = VisitManager()
    # Unfiltered manager for internal use (number generation, admin, etc.)
    all_objects = models.Manager()

    class Meta:
        verbose_name = "Visit"
        verbose_name_plural = "Visits"
        ordering = ["-start_date_time"]
        indexes = [
            # Used by _check_overlap: filter by caregiver + time window + status
            models.Index(fields=["caregiver", "start_date_time", "end_date_time"]),
            # Used by caregiver_stats and mark_missed_visits: filter by caregiver + status
            models.Index(fields=["caregiver", "status"]),
            # VisitManager filters deleted_at__isnull=True on every query
            models.Index(fields=["deleted_at"]),
        ]

    def __str__(self):
        return f"Visit #{self.number} ({self.get_status_display()})"

    def clean(self):
        if self.start_date_time and self.end_date_time:
            if self.start_date_time >= self.end_date_time:
                raise ValidationError("end_date_time must be after start_date_time.")
        # Note: the max-5-duties constraint is enforced in VisitDetailSerializer
        # because it requires validated nested data that doesn't yet exist at
        # model-clean time (duties are saved after the Visit row is created).

    def save(self, *args, **kwargs):
        if not self.number:
            self._generate_number()
        # Call clean() to enforce time-range invariants even when saving
        # programmatically (e.g. via shell or management commands).
        # Skip when a partial update that doesn't touch time fields is performed
        # to avoid redundant validation on unrelated field saves.
        update_fields = kwargs.get("update_fields")
        time_fields = {"start_date_time", "end_date_time"}
        if not update_fields or time_fields.intersection(update_fields):
            self.clean()
        super().save(*args, **kwargs)

    def can_transition_to(self, new_status: str) -> bool:
        """Return True when transitioning from the current status to new_status is allowed."""
        if new_status == self.status:
            return True
        return new_status in ALLOWED_STATUS_TRANSITIONS.get(self.status, set())

    def _generate_number(self):
        """
        Generate a unique zero-padded visit number (e.g. '0001').

        Locks a single row in VisitCounter instead of the entire visits table,
        so concurrent inserts only block each other for the instant it takes to
        increment one integer — not for the duration of a full-table scan.
        """
        with transaction.atomic():
            counter, _ = VisitCounter.objects.select_for_update().get_or_create(pk=1)
            counter.value += 1
            counter.save(update_fields=["value"])
            self.number = str(counter.value).zfill(4)


class DutyResultStatus(models.TextChoices):
    DONE = "done", "Done"
    NOT_DONE = "not_done", "Not Done"


class DutyResult(models.Model):
    """The completion status of a specific duty performed during a visit."""

    visit = models.ForeignKey(Visit, on_delete=models.CASCADE, related_name="duty_results")
    duty = models.ForeignKey(Duty, on_delete=models.PROTECT, related_name="duty_results")
    status = models.CharField(
        max_length=20,
        choices=DutyResultStatus.choices,
        default=DutyResultStatus.NOT_DONE,
    )

    class Meta:
        verbose_name = "Duty Result"
        verbose_name_plural = "Duty Results"
        unique_together = ("visit", "duty")

    def __str__(self):
        return f"{self.duty.name} → {self.get_status_display()}"
