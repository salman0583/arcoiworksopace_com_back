from rest_framework.permissions import BasePermission
from apps.accounts.models import Role


class IsITStaff(BasePermission):
    """IT Support, IT Admin, or Super Admin."""
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated and
            request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]
        )


class IsITAdminOrAbove(BasePermission):
    """IT Admin or Super Admin."""
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated and
            request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]
        )


class CanViewTicket(BasePermission):
    """
    Object-level: employee and HR can only view their own tickets.
    IT staff can view all.
    """
    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]:
            return True
        return obj.requester == user


class CanModifyTicket(BasePermission):
    """Only IT staff can modify tickets."""
    def has_object_permission(self, request, view, obj):
        return request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]
