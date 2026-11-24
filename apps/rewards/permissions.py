from rest_framework.permissions import BasePermission, SAFE_METHODS
from apps.accounts.models import Role


class CanManageRewards(BasePermission):
    """
    Super Admin, IT Admin, and HR can create, update, delete programs, items, and distributions.
    IT Support has read-only access (GET/HEAD/OPTIONS).
    Employees are denied access to management endpoints.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False

        if request.user.role in [Role.SUPER_ADMIN, Role.IT_ADMIN, Role.HR]:
            return True

        if request.user.role == Role.IT_SUPPORT and request.method in SAFE_METHODS:
            return True

        return False


class CanViewRewards(BasePermission):
    """
    Super Admin, IT Admin, HR, and IT Support can view all engagement programs and inventory.
    Employees are restricted to self-service reward history.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.user.role in [Role.SUPER_ADMIN, Role.IT_ADMIN, Role.HR, Role.IT_SUPPORT]


class IsHROrAdmin(BasePermission):
    """
    HR, IT Admin, and Super Admin.
    """
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            request.user.role in [Role.HR, Role.IT_ADMIN, Role.SUPER_ADMIN]
        )
