from rest_framework.permissions import BasePermission
from .models import Role

class IsITSupportOrAbove(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]

class IsITAdminOrAbove(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]

class IsHROrAbove(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in [Role.HR, Role.IT_ADMIN, Role.SUPER_ADMIN]

class IsOperationalStaff(BasePermission):
    """IT Support, IT Admin, Super Admin, and HR for operational visibility."""
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN, Role.HR]

class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == Role.SUPER_ADMIN
