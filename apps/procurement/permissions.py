from rest_framework.permissions import BasePermission, SAFE_METHODS
from apps.accounts.models import Role


class CanViewProcurement(BasePermission):
    """
    IT Support, IT Admin, and Super Admin can view purchasing / procurement records.
    Employees and HR are strictly denied.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]


class CanManageProcurement(BasePermission):
    """
    Only IT Admin and Super Admin can manage full procurement operations:
    approve, reject, place order, record receipts, create assets, update software.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]


class CanCreateProcurement(BasePermission):
    """
    Only IT Admin and Super Admin can create purchase requests directly.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]


class CanApproveProcurement(BasePermission):
    """
    Only IT Admin and Super Admin can approve or reject procurement requests.
    """
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]
