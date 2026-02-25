from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers

from apps.users.models import UserRole
from .models import (
    ALLOWED_STATUS_TRANSITIONS,
    TERMINAL_STATUSES,
    Duty,
    DutyResult,
    DutyResultStatus,
    Visit,
    VisitStatus,
)


class DutySerializer(serializers.ModelSerializer):
    class Meta:
        model = Duty
        fields = ("id", "name", "duration")


class DutyResultSerializer(serializers.ModelSerializer):
    duty_name = serializers.CharField(source="duty.name", read_only=True)

    class Meta:
        model = DutyResult
        fields = ("id", "duty", "duty_name", "status")


class VisitParticipantNamesMixin(serializers.Serializer):
    """Adds read-only caregiver_name and patient_name fields to any Visit serializer."""

    caregiver_name = serializers.SerializerMethodField()
    patient_name = serializers.SerializerMethodField()

    def get_caregiver_name(self, obj) -> str:
        return obj.caregiver.get_full_name() or obj.caregiver.username

    def get_patient_name(self, obj) -> str:
        return obj.patient.get_full_name() or obj.patient.username


class VisitListSerializer(VisitParticipantNamesMixin, serializers.ModelSerializer):
    """Lightweight serializer used for list views."""

    class Meta:
        model = Visit
        fields = (
            "id", "number", "caregiver", "caregiver_name",
            "patient", "patient_name", "start_date_time",
            "end_date_time", "status", "description",
        )


class VisitDetailSerializer(VisitParticipantNamesMixin, serializers.ModelSerializer):
    """Full serializer with nested duty_results, used for create/retrieve/update."""

    duty_results = DutyResultSerializer(many=True, required=False)

    class Meta:
        model = Visit
        fields = (
            "id", "number", "caregiver", "caregiver_name",
            "patient", "patient_name", "start_date_time",
            "end_date_time", "status", "duty_results", "description",
        )
        read_only_fields = ("number",)

    # ------------------------------------------------------------------
    # Field-level validation
    # ------------------------------------------------------------------

    def validate_caregiver(self, value):
        if value.role != UserRole.CAREGIVER:
            raise serializers.ValidationError("The selected user is not a caregiver.")
        return value

    def validate_patient(self, value):
        if value.role != UserRole.PATIENT:
            raise serializers.ValidationError("The selected user is not a patient.")
        return value

    def validate_duty_results(self, value):
        if len(value) > 5:
            raise serializers.ValidationError("A visit cannot have more than 5 duties.")
        duty_ids = [dr["duty"].pk for dr in value]
        if len(duty_ids) != len(set(duty_ids)):
            raise serializers.ValidationError("Duplicate duties are not allowed in a single visit.")
        return value

    def validate_status(self, value):
        """
        On create: only SCHEDULED is a valid initial status (staff may bypass).
        On update: enforce allowed transitions; staff bypass this check.
        """
        if not self.instance:
            request = self.context.get("request")
            if value != VisitStatus.SCHEDULED and not (request and request.user.is_staff):
                raise serializers.ValidationError(
                    "New visits must be created with 'Scheduled' status."
                )
            return value

        if value == self.instance.status:
            return value

        request = self.context.get("request")
        if request and request.user.is_staff:
            return value

        if not self.instance.can_transition_to(value):
            current_label = self.instance.get_status_display()
            new_label = dict(VisitStatus.choices)[value]
            raise serializers.ValidationError(
                f"Cannot transition from '{current_label}' to '{new_label}'."
            )
        return value

    # ------------------------------------------------------------------
    # Cross-field validation
    # ------------------------------------------------------------------

    def validate(self, attrs):
        if self.instance and self.instance.status in TERMINAL_STATUSES:
            request = self.context.get("request")
            if not (request and request.user.is_staff):
                raise serializers.ValidationError(
                    f"Cannot modify a visit with status '{self.instance.get_status_display()}'."
                )

        start = attrs.get("start_date_time", getattr(self.instance, "start_date_time", None))
        end = attrs.get("end_date_time", getattr(self.instance, "end_date_time", None))
        caregiver = attrs.get("caregiver", getattr(self.instance, "caregiver", None))
        patient = attrs.get("patient", getattr(self.instance, "patient", None))

        if start and end and start >= end:
            raise serializers.ValidationError(
                {"end_date_time": "end_date_time must be after start_date_time."}
            )

        if caregiver and patient and caregiver == patient:
            raise serializers.ValidationError(
                "Caregiver and patient cannot be the same person."
            )

        # Fast-path overlap check (no lock); the locked re-check happens inside
        # create() / update() to guard against race conditions.
        if start and end and caregiver:
            self._check_overlap(
                start, end, caregiver,
                exclude_pk=getattr(self.instance, "pk", None),
            )

        return attrs

    # ------------------------------------------------------------------
    # Create / Update with nested duty_results
    # ------------------------------------------------------------------

    def create(self, validated_data):
        duty_results_data = validated_data.pop("duty_results", [])
        caregiver = validated_data["caregiver"]
        with transaction.atomic():
            # Lock the caregiver row to serialize concurrent creates for the same
            # caregiver, then re-validate schedule overlap inside the transaction.
            get_user_model().objects.select_for_update().get(pk=caregiver.pk)
            self._check_overlap(
                validated_data["start_date_time"],
                validated_data["end_date_time"],
                caregiver,
            )
            visit = Visit.objects.create(**validated_data)
            self._save_duty_results(visit, duty_results_data)
        return visit

    def update(self, instance, validated_data):
        duty_results_data = validated_data.pop("duty_results", None)
        caregiver = validated_data.get("caregiver", instance.caregiver)
        with transaction.atomic():
            # Re-check overlap under lock only when time or caregiver changed.
            if any(k in validated_data for k in ("start_date_time", "end_date_time", "caregiver")):
                get_user_model().objects.select_for_update().get(pk=caregiver.pk)
                self._check_overlap(
                    validated_data.get("start_date_time", instance.start_date_time),
                    validated_data.get("end_date_time", instance.end_date_time),
                    caregiver,
                    exclude_pk=instance.pk,
                )

            if validated_data:
                for attr, value in validated_data.items():
                    setattr(instance, attr, value)
                # Save only the changed columns instead of all fields
                instance.save(update_fields=list(validated_data.keys()))

            # Replace duty results only when the field is explicitly provided
            if duty_results_data is not None:
                instance.duty_results.all().delete()
                self._save_duty_results(instance, duty_results_data)

        return instance

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _check_overlap(start, end, caregiver, exclude_pk=None):
        """Raise ValidationError if the caregiver has a conflicting active visit."""
        qs = (
            Visit.objects.filter(
                caregiver=caregiver,
                start_date_time__lt=end,
                end_date_time__gt=start,
            )
            .exclude(status__in=[VisitStatus.CANCELED, VisitStatus.MISSED])
        )
        if exclude_pk is not None:
            qs = qs.exclude(pk=exclude_pk)
        if qs.exists():
            raise serializers.ValidationError(
                {"start_date_time": "Caregiver already has a visit scheduled during this time."}
            )

    @staticmethod
    def _save_duty_results(visit, duty_results_data):
        DutyResult.objects.bulk_create([
            DutyResult(visit=visit, **dr_data)
            for dr_data in duty_results_data
        ])


class CaregiverStatsQuerySerializer(serializers.Serializer):
    """Validates query parameters for the caregiver-stats endpoint."""

    caregiver_id = serializers.IntegerField(min_value=1)
