from rest_framework.permissions import BasePermission
from apps.accounts.models import Role


class CanViewServiceRequest(BasePermission):
    """
    All authenticated users can view their permitted requests.
    Employees: only their own requests (or requested for them).
    IT Staff & HR (IT Support, IT Admin, Super Admin, HR): can view all requests.
    """
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN, Role.HR]:
            return True
        return obj.requester == request.user or (obj.requested_for and obj.requested_for.user == request.user)


class CanManageServiceRequest(BasePermission):
    """
    Only IT Admin and Super Admin can assign/reassign, approve, reject,
    or perform administrative overrides.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]
        )


class CanWorkOnServiceRequest(BasePermission):
    """
    IT Staff (IT Support, IT Admin, Super Admin) can work on, update progress,
    or complete service requests.
    """
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]
        )
