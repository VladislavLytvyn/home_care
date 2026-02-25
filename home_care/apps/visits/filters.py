import django_filters

from .models import Visit, VisitStatus


class VisitFilter(django_filters.FilterSet):
    caregiver = django_filters.NumberFilter(field_name="caregiver_id")
    patient = django_filters.NumberFilter(field_name="patient_id")
    status = django_filters.MultipleChoiceFilter(field_name="status", choices=VisitStatus.choices)
    start_date_from = django_filters.DateFilter(field_name="start_date_time", lookup_expr="date__gte")
    start_date_to = django_filters.DateFilter(field_name="start_date_time", lookup_expr="date__lte")

    class Meta:
        model = Visit
        fields = ("caregiver", "patient", "status", "start_date_from", "start_date_to")
