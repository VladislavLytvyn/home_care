from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils.timezone import now
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter
from rest_framework.generics import get_object_or_404
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.users.models import UserRole
from .docs import caregiver_stats_schema, visit_viewset_schema
from .filters import VisitFilter
from .models import DutyResultStatus, Visit, VisitStatus
from .permissions import IsCaregiver, IsVisitParticipantPermission
from .serializers import CaregiverStatsQuerySerializer, VisitDetailSerializer, VisitListSerializer

User = get_user_model()


@visit_viewset_schema
class VisitViewSet(viewsets.ModelViewSet):
    """
    CRUD for visits with LimitOffset pagination, filtering, and ordering.

    Permission rules:
      - list / retrieve:        authenticated user who is a caregiver or patient of the visit.
      - create:                 caregivers only.
      - update / partial_update / destroy: caregiver of the visit (or staff).
      - caregiver-stats:        the caregiver themselves or staff.

    Endpoints:
      GET    /api/v1/visits/                       - list
      POST   /api/v1/visits/                       - create
      GET    /api/v1/visits/{id}/                  - retrieve
      PUT    /api/v1/visits/{id}/                  - update
      PATCH  /api/v1/visits/{id}/                  - partial update
      DELETE /api/v1/visits/{id}/                  - delete (soft for Completed, hard otherwise)
      GET    /api/v1/visits/caregiver-stats/       - unfinished count for a caregiver
    """

    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = VisitFilter
    ordering_fields = ["number", "start_date_time", "end_date_time", "status"]
    ordering = ["-start_date_time"]
    pagination_class = LimitOffsetPagination

    def get_queryset(self):
        """
        Staff sees all visits.
        Caregivers see visits where they are the assigned caregiver.
        Patients see visits where they are the patient.
        """
        user = self.request.user
        qs = Visit.objects.select_related("caregiver", "patient")
        # duty_results are only serialized in the detail view, not the list view
        if self.action != "list":
            qs = qs.prefetch_related("duty_results__duty")
        if user.is_staff:
            return qs
        return qs.filter(Q(caregiver=user) | Q(patient=user))

    def get_permissions(self):
        """
        - create               → must be a caregiver
        - update / destroy     → must be a caregiver AND the visit's assigned caregiver
        - list / retrieve      → any authenticated participant (queryset already scopes access)
        - caregiver-stats      → any authenticated user (response scoped to caregiver_id)
        """
        if self.action == "create":
            return [IsAuthenticated(), IsCaregiver()]
        if self.action in ("update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsCaregiver(), IsVisitParticipantPermission()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == "list":
            return VisitListSerializer
        return VisitDetailSerializer

    # ------------------------------------------------------------------
    # Delete: soft-delete for Completed, hard delete for others
    # ------------------------------------------------------------------

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status == VisitStatus.COMPLETED:
            instance.deleted_at = now()
            instance.save(update_fields=["deleted_at"])
        else:
            instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ------------------------------------------------------------------
    # Caregiver statistics
    # ------------------------------------------------------------------

    @caregiver_stats_schema
    @action(detail=False, methods=["get"], url_path="caregiver-stats")
    def caregiver_stats(self, request):
        """
        Return the number of unfinished visits and unfinished duty results for a caregiver.

        Query param: caregiver_id (required)
        Only the caregiver themselves or staff may access this endpoint.
        """
        query_serializer = CaregiverStatsQuerySerializer(data=request.query_params)
        if not query_serializer.is_valid():
            return Response(query_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        caregiver_id = query_serializer.validated_data["caregiver_id"]

        if not request.user.is_staff and request.user.pk != caregiver_id:
            return Response(
                {"error": "You can only view your own stats."},
                status=status.HTTP_403_FORBIDDEN,
            )

        get_object_or_404(User, pk=caregiver_id, role=UserRole.CAREGIVER)

        stats = Visit.objects.filter(
            caregiver_id=caregiver_id,
            status__in=[VisitStatus.SCHEDULED, VisitStatus.IN_PROGRESS],
        ).aggregate(
            unfinished_visits=Count("id", distinct=True),
            unfinished_duties=Count(
                "duty_results",
                filter=Q(duty_results__status=DutyResultStatus.NOT_DONE),
            ),
        )

        return Response(
            {
                "caregiver_id": caregiver_id,
                "unfinished_visits": stats["unfinished_visits"],
                "unfinished_duties": stats["unfinished_duties"],
            }
        )
