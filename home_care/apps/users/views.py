from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import generics, permissions

from .serializers import UserRegistrationSerializer, UserSerializer

_USER_PROFILE_EXAMPLE = {
    "id": 1,
    "username": "john_doe",
    "email": "john@example.com",
    "first_name": "John",
    "last_name": "Doe",
    "role": "caregiver",
}


@extend_schema(
    tags=["Users"],
    examples=[
        OpenApiExample(
            "Register caregiver",
            value={
                "username": "john_doe",
                "email": "john@example.com",
                "first_name": "John",
                "last_name": "Doe",
                "role": "caregiver",
                "password": "SecurePass123!",
                "password_confirm": "SecurePass123!",
            },
            request_only=True,
        ),
        OpenApiExample(
            "Register patient",
            value={
                "username": "jane_smith",
                "email": "jane@example.com",
                "first_name": "Jane",
                "last_name": "Smith",
                "role": "patient",
                "password": "SecurePass123!",
                "password_confirm": "SecurePass123!",
            },
            request_only=True,
        ),
        OpenApiExample(
            "Created user",
            value=_USER_PROFILE_EXAMPLE,
            response_only=True,
            status_codes=["201"],
        ),
    ],
)
class RegisterView(generics.CreateAPIView):
    """Register a new user (caregiver or patient)."""

    serializer_class = UserRegistrationSerializer
    permission_classes = [permissions.AllowAny]


@extend_schema_view(
    get=extend_schema(
        tags=["Users"],
        examples=[
            OpenApiExample(
                "Current user",
                value=_USER_PROFILE_EXAMPLE,
                response_only=True,
            ),
        ],
    ),
    put=extend_schema(
        tags=["Users"],
        examples=[
            OpenApiExample(
                "Full profile update",
                value={
                    "username": "john_doe",
                    "email": "john@example.com",
                    "first_name": "John",
                    "last_name": "Doe",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Updated user",
                value=_USER_PROFILE_EXAMPLE,
                response_only=True,
            ),
        ],
    ),
    patch=extend_schema(
        tags=["Users"],
        examples=[
            OpenApiExample(
                "Partial update",
                value={"email": "newemail@example.com", "first_name": "Johnny"},
                request_only=True,
            ),
            OpenApiExample(
                "Updated user",
                value=_USER_PROFILE_EXAMPLE,
                response_only=True,
            ),
        ],
    ),
)
class MeView(generics.RetrieveUpdateAPIView):
    """Retrieve or update the currently authenticated user's profile."""

    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user
