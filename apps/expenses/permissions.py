from rest_framework.permissions import BasePermission
from apps.accounts.models import Role


class IsOfficeExpensesViewer(BasePermission):
    """
    Allows read-only access to Office Expenses ledger, summaries, and exports.
    Permitted Roles: Super Admin, IT Admin.
    HR, IT Support, and Standard Employees are strictly forbidden (403).
    """
    message = "You do not have authorization to view Office Expenses / Cash Ledger data. Contact a Super Administrator."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role in [Role.SUPER_ADMIN, Role.IT_ADMIN]
        )


class IsOfficeExpensesOperator(BasePermission):
    """
    Allows financial management operations:
    - Creating expenses & cash top-ups
    - Voiding transactions
    - Managing expense categories
    - Performing cash reconciliations

    Permitted Roles: Super Admin, IT Admin.
    HR, IT Support, and Standard Employees are strictly forbidden (403).
    """
    message = "You do not have authorization to execute financial transactions or reconciliations in Office Expenses."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role in [Role.SUPER_ADMIN, Role.IT_ADMIN]
        )


class IsSuperAdminOnly(BasePermission):
    """
    Strict Super Admin only authorization.
    """
    message = "This operation is restricted to Super Administrators only."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == Role.SUPER_ADMIN
        )

