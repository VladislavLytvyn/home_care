from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.users.models import UserRole


class IsCaregiver(BasePermission):
    """Allows access only to users with the caregiver role (or staff)."""

    message = "Only caregivers are allowed to perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or request.user.role == UserRole.CAREGIVER)
        )


class IsVisitParticipantPermission(BasePermission):
    """
    Object-level permission for Visit instances:

    - Staff:              full access.
    - Visit caregiver:    full access (read + write).
    - Visit patient:      read-only (safe methods only).
    - Anyone else:        no access.
    """

    message = "You do not have permission to modify this visit."

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        if obj.caregiver == request.user:
            return True
        if obj.patient == request.user and request.method in SAFE_METHODS:
            return True
        return False
