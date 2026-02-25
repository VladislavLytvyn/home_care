from django.contrib import admin
from django.urls import include, path
from drf_spectacular.utils import OpenApiExample, extend_schema
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

_JWT_EXAMPLE = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJ1c2VyX2lkIjoxLCJleHAiOjE3MDAwMDAwMDB9"
    ".SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
)
_JWT_REFRESH_EXAMPLE = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJ1c2VyX2lkIjoxLCJleHAiOjE3MDYwMDAwMDB9"
    ".dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
)


@extend_schema(
    tags=["Auth"],
    examples=[
        OpenApiExample(
            "Credentials",
            value={"username": "john_doe", "password": "SecurePass123!"},
            request_only=True,
        ),
        OpenApiExample(
            "Token pair",
            value={"access": _JWT_EXAMPLE, "refresh": _JWT_REFRESH_EXAMPLE},
            response_only=True,
        ),
    ],
)
class TaggedTokenObtainPairView(TokenObtainPairView):
    pass


@extend_schema(
    tags=["Auth"],
    examples=[
        OpenApiExample(
            "Refresh token",
            value={"refresh": _JWT_REFRESH_EXAMPLE},
            request_only=True,
        ),
        OpenApiExample(
            "New token pair",
            value={"access": _JWT_EXAMPLE, "refresh": _JWT_REFRESH_EXAMPLE},
            response_only=True,
        ),
    ],
)
class TaggedTokenRefreshView(TokenRefreshView):
    pass


urlpatterns = [
    path("admin/", admin.site.urls),

    # JWT auth
    path("api/v1/auth/token/", TaggedTokenObtainPairView.as_view(), name="token-obtain"),
    path("api/v1/auth/token/refresh/", TaggedTokenRefreshView.as_view(), name="token-refresh"),

    # Users
    path("api/v1/users/", include("apps.users.urls")),

    # Visits (includes DutyResult via nested serializer)
    path("api/v1/", include("apps.visits.urls")),

    # API schema & interactive docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/schema/swagger-ui/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/schema/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
