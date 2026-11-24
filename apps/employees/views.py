from rest_framework import generics, filters, status
from rest_framework.views import APIView
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.db import transaction

from .models import Department, Employee, EmployeeStatus
from .serializers import (
    DepartmentSerializer,
    EmployeeListSerializer,
    EmployeeDetailSerializer,
    generate_temp_password
)
from apps.accounts.models import User, Role
from apps.accounts.permissions import IsITSupportOrAbove, IsITAdminOrAbove, IsHROrAbove, IsOperationalStaff
from apps.core.pagination import StandardResultsSetPagination
from apps.core.services import record_audit

import logging

logger = logging.getLogger('apps.employees')


class DepartmentListView(generics.ListAPIView):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None


class EmployeeListView(generics.ListCreateAPIView):
    queryset = Employee.objects.select_related('department', 'manager', 'user').all()
    serializer_class = EmployeeListSerializer
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    search_fields = ['full_name', 'email', 'job_title', 'employee_id']
    filterset_fields = ['department', 'status']

    def get_queryset(self):
        qs = super().get_queryset()
        start_date = self.request.query_params.get('start_date') or self.request.query_params.get('date_from')
        if start_date:
            qs = qs.filter(joining_date__gte=start_date)
        end_date = self.request.query_params.get('end_date') or self.request.query_params.get('date_to')
        if end_date:
            qs = qs.filter(joining_date__lte=end_date)
        return qs

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return EmployeeDetailSerializer
        return EmployeeListSerializer

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), IsHROrAbove()]
        return [IsAuthenticated(), IsOperationalStaff()]

    def perform_create(self, serializer):
        emp = serializer.save()
        logger.info("Employee created: %s (%s) by %s", emp.employee_id, emp.full_name, self.request.user.email)
        user_info = f" with linked login account ({emp.user.email})" if emp.user else " (no login account)"
        record_audit(
            actor=self.request.user,
            action='Employee Created',
            target_type='Employee',
            target_id=emp.employee_id,
            description=f'Created employee {emp.full_name} ({emp.job_title}) in {emp.department.name}{user_info}',
        )


from django.db.models import ProtectedError

class EmployeeDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Employee.objects.select_related('department', 'manager', 'user').all()
    serializer_class = EmployeeDetailSerializer

    def get_permissions(self):
        if self.request.method in ['PATCH', 'PUT', 'DELETE']:
            return [IsAuthenticated(), IsHROrAbove()]
        return [IsAuthenticated(), IsOperationalStaff()]

    def perform_update(self, serializer):
        emp = serializer.save()

        # Synchronize linked User account active status with Employee lifecycle
        if emp.user:
            if emp.status in [EmployeeStatus.INACTIVE, EmployeeStatus.EXITED]:
                if emp.user.is_active:
                    emp.user.is_active = False
                    emp.user.save(update_fields=['is_active'])
                    logger.info("Deactivated linked login account (%s) for employee %s", emp.user.email, emp.employee_id)
            elif emp.status == EmployeeStatus.ACTIVE:
                if not emp.user.is_active:
                    emp.user.is_active = True
                    emp.user.save(update_fields=['is_active'])
                    logger.info("Re-activated linked login account (%s) for employee %s", emp.user.email, emp.employee_id)

        logger.info("Employee updated: %s (%s) by %s", emp.employee_id, emp.full_name, self.request.user.email)
        record_audit(
            actor=self.request.user,
            action='Employee Updated',
            target_type='Employee',
            target_id=emp.employee_id,
            description=f'Updated employee details for {emp.full_name} (Status: {emp.status})',
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        emp_id = instance.employee_id
        emp_name = instance.full_name

        # Enforce historical data integrity protection
        has_assets = (hasattr(instance, 'assigned_assets') and instance.assigned_assets.exists()) or (hasattr(instance, 'assets') and instance.assets.exists())
        has_software = hasattr(instance, 'software_assignments') and instance.software_assignments.exists()
        has_rewards = hasattr(instance, 'reward_distributions') and instance.reward_distributions.exists()
        has_sr = hasattr(instance, 'service_requests_for') and instance.service_requests_for.exists()
        has_reports = instance.direct_reports.exists()
        has_user_tickets = bool(instance.user and hasattr(instance.user, 'tickets_raised') and instance.user.tickets_raised.exists())
        has_user_procurement = bool(instance.user and hasattr(instance.user, 'procurement_requests') and instance.user.procurement_requests.exists())

        if has_assets or has_software or has_rewards or has_sr or has_reports or has_user_tickets or has_user_procurement:
            return Response(
                {
                    'detail': f"Cannot delete employee '{emp_name}' because historical records (tickets, assets, software licenses, or reward distributions) are permanently linked. Please set employment status to 'Inactive' or 'Exited' instead."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            self.perform_destroy(instance)
        except ProtectedError as e:
            return Response(
                {
                    'detail': f"Cannot delete employee '{emp_name}' because historical records (tickets, assets, software licenses, or reward distributions) are permanently linked. Please set employment status to 'Inactive' or 'Exited' instead."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        logger.info("Employee deleted: %s (%s) by %s", emp_id, emp_name, self.request.user.email)
        record_audit(
            actor=self.request.user,
            action='Employee Deleted',
            target_type='Employee',
            target_id=emp_id,
            description=f'Deleted employee {emp_name}',
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class EmployeeCreateUserView(APIView):
    permission_classes = [IsAuthenticated, IsHROrAbove]

    def post(self, request, pk, *args, **kwargs):
        employee = get_object_or_404(Employee, pk=pk)
        if employee.user_id:
            return Response(
                {
                    'message': 'Employee already has a linked login account.',
                    'user_id': employee.user_id,
                    'email': employee.user.email,
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        custom_password = request.data.get('temp_password')
        custom_role = request.data.get('role') or Role.EMPLOYEE

        if custom_role not in [Role.EMPLOYEE, Role.HR, Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]:
            custom_role = Role.EMPLOYEE

        password_used = custom_password.strip() if custom_password and custom_password.strip() else generate_temp_password()

        email = employee.email.strip().lower()
        names = employee.full_name.strip().split(maxsplit=1)
        first_name = names[0] if names else 'Employee'
        last_name = names[1] if len(names) > 1 else ''

        with transaction.atomic():
            existing_user = User.objects.filter(email__iexact=email).first()
            if existing_user:
                if hasattr(existing_user, 'employee_profile') and existing_user.employee_profile is not None and existing_user.employee_profile.pk != employee.pk:
                    return Response(
                        {'message': f'A user account with email {email} is already linked to another employee ({existing_user.employee_profile.employee_id}).'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                user = existing_user
                if custom_password:
                    user.set_password(password_used)
                    user.save(update_fields=['password'])
            else:
                user = User.objects.create_user(
                    email=email,
                    password=password_used,
                    first_name=first_name,
                    last_name=last_name,
                    role=custom_role,
                    is_active=True,
                )

            employee.user = user
            employee.save(update_fields=['user'])

        logger.info("Login account created and linked for employee %s (%s) by %s", employee.employee_id, employee.email, request.user.email)
        record_audit(
            actor=request.user,
            action='User Account Created',
            target_type='Employee',
            target_id=employee.employee_id,
            description=f'Created and linked login account for employee {employee.full_name} ({employee.email}) with role {user.role}',
        )

        return Response({
            'message': 'Login account created and linked successfully.',
            'employee_id': employee.employee_id,
            'full_name': employee.full_name,
            'email': user.email,
            'role': user.role,
            'user_id': user.id,
            'temporary_password': password_used,
        }, status=status.HTTP_201_CREATED)


class EmployeeResetPasswordView(APIView):
    permission_classes = [IsAuthenticated, IsHROrAbove]

    def post(self, request, pk, *args, **kwargs):
        employee = get_object_or_404(Employee, pk=pk)
        if not employee.user:
            return Response(
                {'message': 'Employee has no linked login account. Please create a login account first.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        custom_password = request.data.get('temp_password')
        password_used = custom_password.strip() if custom_password and custom_password.strip() else generate_temp_password()

        employee.user.set_password(password_used)
        employee.user.save(update_fields=['password'])

        logger.info("Password reset for employee %s (%s) by %s", employee.employee_id, employee.email, request.user.email)
        record_audit(
            actor=request.user,
            action='Password Reset by Admin',
            target_type='Employee',
            target_id=employee.employee_id,
            description=f'Admin reset temporary password for employee {employee.full_name} ({employee.email})',
        )

        return Response({
            'message': 'Password reset successfully.',
            'employee_id': employee.employee_id,
            'full_name': employee.full_name,
            'email': employee.user.email,
            'temporary_password': password_used,
        }, status=status.HTTP_200_OK)


from django.db.models import Q
from rest_framework.exceptions import PermissionDenied
from apps.assets.models import Asset, AssetAssignmentHistory
from apps.software.models import SoftwareAssignment
from apps.service_requests.models import ServiceRequest
from apps.tickets.models import Ticket
from apps.procurement.models import ProcurementRequest


class Employee360OverviewView(APIView):
    """
    GET /api/v1/employees/{id}/overview-360/
    Aggregates complete Employee 360 view:
    - Employee profile & department/manager details
    - Assigned Assets & Acknowledgement status
    - Software & Licenses
    - IT Incidents & Service Desk Requests
    - Connected Purchasing Requests
    - Activity and Asset Assignment History
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        employee = get_object_or_404(
            Employee.objects.select_related('department', 'manager', 'user'),
            pk=pk
        )
        user = request.user

        # RBAC Check:
        # Ordinary employees can only view their own 360 overview
        if user.role in [Role.EMPLOYEE]:
            is_self = bool(
                (employee.user_id and employee.user_id == user.id) or
                (employee.email and employee.email.lower() == user.email.lower())
            )
            if not is_self:
                raise PermissionDenied("You are only permitted to view your own Employee 360 profile.")

        # 1. Employee Detail Profile
        employee_data = EmployeeDetailSerializer(employee).data

        # 2. Assigned Assets
        assets_qs = Asset.objects.filter(assigned_to=employee).select_related('asset_type').order_by('-assigned_date')
        assets_data = []
        for a in assets_qs:
            assets_data.append({
                'id': a.id,
                'asset_tag': a.asset_tag,
                'name': a.name,
                'type_name': a.asset_type.name,
                'manufacturer': a.manufacturer,
                'model': a.model,
                'serial_number': a.serial_number or '—',
                'status': a.status,
                'condition': a.condition,
                'assigned_date': str(a.assigned_date) if a.assigned_date else None,
                'warranty_status': a.warranty_status,
                'warranty_end_date': str(a.warranty_end_date) if a.warranty_end_date else None,
                'is_acknowledged': a.is_acknowledged,
                'acknowledgement_status': a.acknowledgement_status,
                'acknowledgement_condition': a.acknowledgement_condition,
                'acknowledgement_notes': a.acknowledgement_notes,
                'acknowledged_at': a.acknowledged_at.isoformat() if a.acknowledged_at else None,
            })

        # 3. Software Licenses
        software_assignments_qs = SoftwareAssignment.objects.filter(
            employee=employee,
            is_active=True
        ).select_related('software', 'asset').order_by('-assigned_date')

        software_data = []
        for sa in software_assignments_qs:
            sw = sa.software
            software_data.append({
                'id': sw.id,
                'assignment_id': sa.id,
                'software_id': sw.software_id,
                'name': sw.name,
                'publisher': sw.publisher,
                'version': sw.version or 'Current',
                'category': sw.category,
                'license_type': sw.license_type,
                'status': sw.computed_status,
                'assigned_date': str(sa.assigned_date) if sa.assigned_date else None,
                'license_expiry_date': str(sw.license_expiry_date) if sw.license_expiry_date else None,
                'device_tag': sa.asset.asset_tag if sa.asset else None,
            })

        # 4. IT Service Requests
        sr_filters = Q(requested_for=employee)
        if employee.user:
            sr_filters |= Q(requester=employee.user)

        sr_qs = ServiceRequest.objects.filter(sr_filters).select_related(
            'requester', 'assigned_to', 'department'
        ).order_by('-created_at')[:20]

        service_requests_data = []
        for sr in sr_qs:
            service_requests_data.append({
                'id': sr.id,
                'rawId': sr.id,
                'request_id': sr.request_id,
                'type': 'service_request',
                'subject': sr.subject,
                'request_type': sr.request_type,
                'priority': sr.priority,
                'status': sr.status,
                'created_at': sr.created_at.isoformat(),
                'required_by_date': str(sr.required_by_date) if sr.required_by_date else None,
                'assigned_to_name': sr.assigned_to.full_name if sr.assigned_to else None,
            })

        # 5. Incident Tickets
        tickets_data = []
        if employee.user:
            t_qs = Ticket.objects.filter(requester=employee.user).select_related('category', 'assigned_to').order_by('-created_at')[:20]
            for t in t_qs:
                tickets_data.append({
                    'id': t.id,
                    'rawId': t.id,
                    'request_id': t.ticket_number,
                    'type': 'incident',
                    'subject': t.subject,
                    'category_name': t.category.name if t.category else 'General',
                    'priority': t.priority,
                    'status': t.status,
                    'created_at': t.created_at.isoformat(),
                    'due_date': t.due_date.isoformat() if t.due_date else None,
                    'assigned_to_name': t.assigned_to.full_name if t.assigned_to else None,
                })

        # 6. Purchasing / Procurement Requests
        pr_filters = Q(requested_for=employee)
        if employee.user:
            pr_filters |= Q(requester=employee.user)

        pr_qs = ProcurementRequest.objects.filter(pr_filters).select_related('preferred_vendor', 'actual_vendor').order_by('-created_at')[:20]
        procurement_data = []
        for pr in pr_qs:
            procurement_data.append({
                'id': pr.id,
                'request_id': pr.request_id,
                'item_name': pr.item_name,
                'request_type': pr.request_type,
                'quantity': pr.quantity,
                'received_quantity': pr.received_quantity,
                'estimated_total_cost': float(pr.estimated_total_cost) if pr.estimated_total_cost is not None else 0.0,
                'actual_total_cost': float(pr.actual_total_cost) if pr.actual_total_cost is not None else None,
                'priority': pr.priority,
                'status': pr.status,
                'created_at': pr.created_at.isoformat(),
                'vendor_name': pr.actual_vendor.name if pr.actual_vendor else (pr.preferred_vendor.name if pr.preferred_vendor else None),
            })

        # 7. Activity Timeline (Asset history & assignments)
        history_qs = AssetAssignmentHistory.objects.filter(employee=employee).select_related('asset', 'performed_by').order_by('-created_at')[:25]
        activity_data = []
        for h in history_qs:
            activity_data.append({
                'id': h.id,
                'action': f"Asset {h.action.capitalize()}: {h.asset.asset_tag}",
                'details': f"{h.asset.name} ({h.asset.manufacturer} {h.asset.model}). {h.notes}".strip(),
                'actor_name': h.performed_by.full_name if h.performed_by else 'System / Admin',
                'timestamp': h.created_at.isoformat(),
                'type': 'asset',
            })

        return Response({
            'employee': employee_data,
            'assets': assets_data,
            'software': software_data,
            'service_requests': service_requests_data,
            'tickets': tickets_data,
            'procurement_requests': procurement_data,
            'activity': activity_data,
        }, status=status.HTTP_200_OK)
