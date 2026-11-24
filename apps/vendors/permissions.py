from rest_framework.permissions import BasePermission, SAFE_METHODS
from apps.accounts.models import Role


class CanViewVendors(BasePermission):
    """
    IT Support, IT Admin, and Super Admin can view vendors and contracts.
    HR and Regular Employees are strictly forbidden from IT vendor directory.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]


class CanManageVendors(BasePermission):
    """
    IT Admin and Super Admin can create, edit, and update vendors and contracts.
    IT Support has read-only access (SAFE_METHODS).
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        if request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]:
            return True

        if request.user.role == Role.IT_SUPPORT and request.method in SAFE_METHODS:
            return True

        return False


class CanDeleteVendors(BasePermission):
    """
    Only Super Admin can delete vendor records.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.role == Role.SUPER_ADMIN
