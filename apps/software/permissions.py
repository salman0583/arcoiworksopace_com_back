from rest_framework.permissions import BasePermission
from apps.accounts.models import Role


class IsITAdminOrAbove(BasePermission):
    """Allows access only to IT Admin or Super Admin."""
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]
        )


class IsITSupportOrAbove(BasePermission):
    """Allows access to IT Support, IT Admin, or Super Admin."""
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]
        )


class CanManageSoftware(BasePermission):
    """Write/Admin access restricted to IT Admin or Super Admin. Read access for IT Staff."""
    def has_permission(self, request, view):
        if request.method in ['GET', 'HEAD', 'OPTIONS']:
            return bool(
                request.user and
                request.user.is_authenticated and
                request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]
            )
        return bool(
            request.user and
            request.user.is_authenticated and
            request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]
        )
