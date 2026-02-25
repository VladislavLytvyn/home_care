from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view

_VISIT_REQUEST_EXAMPLE = {
    "caregiver": 1,
    "patient": 2,
    "start_date_time": "2025-03-15T09:00:00Z",
    "end_date_time": "2025-03-15T10:30:00Z",
    "status": "scheduled",
    "description": "Morning care visit",
    "duty_results": [
        {"duty": 1, "status": "not_done"},
        {"duty": 2, "status": "not_done"},
    ],
}

_VISIT_RESPONSE_EXAMPLE = {
    "id": 1,
    "number": 1001,
    "caregiver": 1,
    "caregiver_name": "John Doe",
    "patient": 2,
    "patient_name": "Jane Smith",
    "start_date_time": "2025-03-15T09:00:00Z",
    "end_date_time": "2025-03-15T10:30:00Z",
    "status": "scheduled",
    "description": "Morning care visit",
    "duty_results": [
        {"id": 1, "duty": 1, "duty_name": "Medication", "status": "not_done"},
        {"id": 2, "duty": 2, "duty_name": "Blood pressure check", "status": "not_done"},
    ],
}

_VISIT_LIST_ITEM_EXAMPLE = {
    "id": 1,
    "number": 1001,
    "caregiver": 1,
    "caregiver_name": "John Doe",
    "patient": 2,
    "patient_name": "Jane Smith",
    "start_date_time": "2025-03-15T09:00:00Z",
    "end_date_time": "2025-03-15T10:30:00Z",
    "status": "scheduled",
    "description": "Morning care visit",
}

visit_viewset_schema = extend_schema_view(
    list=extend_schema(
        tags=["Visits"],
        summary="List visits",
        description=(
            "Returns a paginated list of visits visible to the authenticated user. "
            "Staff see all visits; caregivers see their own visits; patients see visits they are assigned to."
        ),
        examples=[
            OpenApiExample(
                "Visit list",
                value={
                    "count": 1,
                    "next": None,
                    "previous": None,
                    "results": [_VISIT_LIST_ITEM_EXAMPLE],
                },
                response_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        tags=["Visits"],
        summary="Retrieve a visit",
        description="Returns full details of a single visit including duty results.",
        examples=[
            OpenApiExample(
                "Visit detail",
                value=_VISIT_RESPONSE_EXAMPLE,
                response_only=True,
            ),
        ],
    ),
    create=extend_schema(
        tags=["Visits"],
        summary="Create a visit",
        description="Creates a new visit. Only caregivers may create visits. Initial status must be 'Scheduled'.",
        examples=[
            OpenApiExample(
                "New visit",
                value=_VISIT_REQUEST_EXAMPLE,
                request_only=True,
            ),
            OpenApiExample(
                "Created visit",
                value=_VISIT_RESPONSE_EXAMPLE,
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    update=extend_schema(
        tags=["Visits"],
        summary="Update a visit (full)",
        description=(
            "Replaces all editable fields of a visit. "
            "Only the assigned caregiver or staff may update a visit."
        ),
        examples=[
            OpenApiExample(
                "Full update",
                value={**_VISIT_REQUEST_EXAMPLE, "status": "in_progress"},
                request_only=True,
            ),
            OpenApiExample(
                "Updated visit",
                value={**_VISIT_RESPONSE_EXAMPLE, "status": "in_progress"},
                response_only=True,
            ),
        ],
    ),
    partial_update=extend_schema(
        tags=["Visits"],
        summary="Update a visit (partial)",
        description=(
            "Updates one or more fields of a visit. "
            "If `duty_results` is provided it replaces all existing duty results; "
            "if omitted the existing duty results are preserved."
        ),
        examples=[
            OpenApiExample(
                "Status change",
                value={"status": "in_progress"},
                request_only=True,
            ),
            OpenApiExample(
                "Updated visit",
                value={**_VISIT_RESPONSE_EXAMPLE, "status": "in_progress"},
                response_only=True,
            ),
        ],
    ),
    destroy=extend_schema(
        tags=["Visits"],
        summary="Delete a visit",
        description=(
            "Deletes a visit. "
            "**Completed** visits are soft-deleted (row is retained with `deleted_at` set). "
            "All other visits are hard-deleted."
        ),
        responses={204: OpenApiResponse(description="Visit deleted.")},
    ),
)

caregiver_stats_schema = extend_schema(
    tags=["Visits"],
    summary="Caregiver unfinished stats",
    description=(
        "Returns the number of unfinished visits (Scheduled or In Progress) "
        "and unfinished duty results (Not Done) for the specified caregiver. "
        "Only the caregiver themselves or staff may access this endpoint."
    ),
    parameters=[
        OpenApiParameter(
            name="caregiver_id",
            type=int,
            location=OpenApiParameter.QUERY,
            required=True,
            description="ID of the caregiver whose stats to retrieve.",
        ),
    ],
    responses={
        200: OpenApiResponse(description="Stats returned successfully."),
        400: OpenApiResponse(description="Missing or invalid `caregiver_id`."),
        403: OpenApiResponse(description="Not allowed to view another caregiver's stats."),
        404: OpenApiResponse(description="Caregiver not found."),
    },
    examples=[
        OpenApiExample(
            "Stats response",
            value={
                "caregiver_id": 1,
                "unfinished_visits": 3,
                "unfinished_duties": 7,
            },
            response_only=True,
        ),
    ],
)
