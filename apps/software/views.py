import logging
from rest_framework import generics, status, filters
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.shortcuts import get_object_or_404
from django.db.models import Sum, Count, Q
from datetime import timedelta

from .models import Software, SoftwareAssignment, SoftwareHistory, SoftwareStatus, SoftwareCategory, LicenseType
from .serializers import (
    SoftwareListSerializer,
    SoftwareDetailSerializer,
    SoftwareCreateUpdateSerializer,
    SoftwareAssignmentSerializer,
    SoftwareAssignRequestSerializer,
    SoftwareReassignRequestSerializer,
    SoftwareRevokeRequestSerializer,
    MySoftwareSerializer,
)
from .permissions import IsITAdminOrAbove, IsITSupportOrAbove, CanManageSoftware
from apps.employees.models import Employee
from apps.assets.models import Asset
from apps.accounts.models import Role
from apps.core.pagination import StandardResultsSetPagination
from apps.core.services import record_audit, create_notification

logger = logging.getLogger('apps.software')


class SoftwareListView(generics.ListCreateAPIView):
    """
    GET  /api/v1/software/ — List software records with search, filters, pagination.
    POST /api/v1/software/ — Create a new software record (IT Admin & Super Admin only).
    """
    permission_classes = [IsAuthenticated, CanManageSoftware]
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'publisher', 'software_id', 'version', 'notes']
    filterset_fields = ['category', 'status', 'license_type', 'allocation_scope']
    ordering_fields = ['display_order', 'name', 'software_id', 'license_expiry_date', 'total_licenses', 'used_licenses', 'allocation_scope', 'created_at']
    ordering = ['display_order', 'name']

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return SoftwareCreateUpdateSerializer
        return SoftwareListSerializer

    def get_queryset(self):
        qs = Software.objects.all()

        # Update dynamic expiration states on query
        today = timezone.now().date()
        expiring_threshold = today + timedelta(days=30)

        # 1. Expiry preset filtering
        expiry_preset = self.request.query_params.get('expiry_preset')
        if expiry_preset == 'this_week':
            start_of_week = today - timedelta(days=today.weekday())
            end_of_week = start_of_week + timedelta(days=6)
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__gte=start_of_week,
                license_expiry_date__lte=end_of_week,
            )
        elif expiry_preset == 'this_month':
            import calendar
            start_of_month = today.replace(day=1)
            _, last_day = calendar.monthrange(today.year, today.month)
            end_of_month = today.replace(day=last_day)
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__gte=start_of_month,
                license_expiry_date__lte=end_of_month,
            )
        elif expiry_preset == 'next_30_days':
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__gte=today,
                license_expiry_date__lte=today + timedelta(days=30),
            )
        elif expiry_preset == 'next_90_days':
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__gte=today,
                license_expiry_date__lte=today + timedelta(days=90),
            )
        elif expiry_preset == 'expired':
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__lt=today,
            )

        # 2. Expiry date range (custom or explicit from/to)
        expiry_from = (
            self.request.query_params.get('expiry_date_from') or
            self.request.query_params.get('expiry_start_date') or
            self.request.query_params.get('date_from') or
            self.request.query_params.get('start_date')
        )
        if expiry_from and expiry_preset not in ['this_week', 'this_month', 'next_30_days', 'next_90_days', 'expired']:
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__gte=expiry_from,
            )

        expiry_to = (
            self.request.query_params.get('expiry_date_to') or
            self.request.query_params.get('expiry_end_date') or
            self.request.query_params.get('date_to') or
            self.request.query_params.get('end_date')
        )
        if expiry_to and expiry_preset not in ['this_week', 'this_month', 'next_30_days', 'next_90_days', 'expired']:
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__lte=expiry_to,
            )

        # 3. Tab queries / flags (expiring_soon, expired) when no explicit expiry_preset
        expiring_soon = self.request.query_params.get('expiring_soon')
        if expiring_soon is not None and expiring_soon.lower() in ['true', '1'] and not expiry_preset:
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__gte=today,
                license_expiry_date__lte=expiring_threshold,
            ).exclude(status__in=[SoftwareStatus.SUSPENDED, SoftwareStatus.RETIRED])

        expired = self.request.query_params.get('expired')
        if expired is not None and expired.lower() in ['true', '1'] and not expiry_preset:
            qs = qs.filter(
                license_expiry_date__isnull=False,
                license_expiry_date__lt=today,
            ).exclude(status__in=[SoftwareStatus.SUSPENDED, SoftwareStatus.RETIRED])

        return qs

    def perform_create(self, serializer):
        software = serializer.save()
        SoftwareHistory.objects.create(
            software=software,
            action='Created',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=f'Created software record {software.software_id} ({software.name}) with {software.total_licenses} licenses.',
        )
        record_audit(
            actor=self.request.user,
            action='Software Created',
            target_type='Software',
            target_id=software.software_id,
            description=f'Created software {software.name} ({software.software_id})',
        )
        logger.info("Software created: %s (%s) by %s", software.software_id, software.name, self.request.user.email)


class SoftwareDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/v1/software/{id}/ — Full software details.
    PATCH  /api/v1/software/{id}/ — Update software (IT Admin & Super Admin only).
    DELETE /api/v1/software/{id}/ — Retire/delete software (IT Admin & Super Admin only).
    """
    queryset = Software.objects.all()
    permission_classes = [IsAuthenticated, CanManageSoftware]

    def get_serializer_class(self):
        if self.request.method in ['PATCH', 'PUT']:
            return SoftwareCreateUpdateSerializer
        return SoftwareDetailSerializer

    def perform_update(self, serializer):
        old_instance = self.get_object()
        old_total = old_instance.total_licenses
        old_status = old_instance.status
        old_expiry = old_instance.license_expiry_date

        software = serializer.save()
        changes = []
        if old_total != software.total_licenses:
            changes.append(f'Licenses: {old_total} → {software.total_licenses}')
        if old_status != software.status:
            changes.append(f'Status: {old_status} → {software.status}')
        if old_expiry != software.license_expiry_date:
            changes.append(f'Expiry: {old_expiry or "None"} → {software.license_expiry_date or "None"}')

        details_str = '; '.join(changes) if changes else 'Updated specifications/notes.'
        SoftwareHistory.objects.create(
            software=software,
            action='Updated',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=details_str,
        )
        record_audit(
            actor=self.request.user,
            action='Software Updated',
            target_type='Software',
            target_id=software.software_id,
            description=f'Updated software {software.name}: {details_str}',
        )
        logger.info("Software updated: %s by %s", software.software_id, self.request.user.email)

    def perform_destroy(self, instance):
        # Soft-retire rather than hard delete if active assignments exist
        active_count = instance.assignments.filter(is_active=True).count()
        if active_count > 0:
            instance.status = SoftwareStatus.RETIRED
            instance.save(update_fields=['status', 'updated_at'])
            action_desc = f'Retired software {instance.name} ({active_count} active assignments preserved).'
        else:
            action_desc = f'Deleted software {instance.name}.'
            instance.delete()

        record_audit(
            actor=self.request.user,
            action='Software Retired/Deleted',
            target_type='Software',
            target_id=instance.software_id,
            description=action_desc,
        )


class SoftwareAssignView(APIView):
    """
    POST /api/v1/software/{id}/assign/ — Assign a software license to an employee and/or asset.
    """
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk):
        software = get_object_or_404(Software, pk=pk)
        serializer = SoftwareAssignRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # 1. Check license availability
        software.sync_status_and_counts(save=False)
        if software.available_licenses <= 0:
            return Response(
                {'detail': f'No licenses available for {software.name}. ({software.used_licenses}/{software.total_licenses} used)'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        emp_id = serializer.validated_data.get('employee_id')
        asset_id = serializer.validated_data.get('asset_id')
        notes = serializer.validated_data.get('notes', '')

        employee = Employee.objects.get(pk=emp_id) if emp_id else None
        asset = Asset.objects.get(pk=asset_id) if asset_id else None

        # 2. Check for duplicate active assignment
        if employee:
            existing = SoftwareAssignment.objects.filter(
                software=software,
                employee=employee,
                is_active=True,
            ).first()
            if existing:
                return Response(
                    {'detail': f'{employee.full_name} already has an active license for {software.name}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if asset:
            existing_asset = SoftwareAssignment.objects.filter(
                software=software,
                asset=asset,
                is_active=True,
            ).first()
            if existing_asset:
                return Response(
                    {'detail': f'Asset {asset.asset_tag} already has an active installation of {software.name}.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # 3. Create assignment
        assignment = SoftwareAssignment.objects.create(
            software=software,
            employee=employee,
            asset=asset,
            assigned_by=request.user,
            notes=notes,
            is_active=True,
        )

        # 4. Update counts
        software.sync_status_and_counts(save=True)

        target_desc = employee.full_name if employee else asset.asset_tag
        if employee and asset:
            target_desc = f'{employee.full_name} on device {asset.asset_tag}'

        # 5. History & Audit
        SoftwareHistory.objects.create(
            software=software,
            action='Assigned',
            actor=request.user,
            actor_name=request.user.full_name,
            details=f'Assigned license to {target_desc}.',
        )
        record_audit(
            actor=request.user,
            action='Software Assigned',
            target_type='Software',
            target_id=software.software_id,
            description=f'Assigned {software.name} to {target_desc}',
        )

        # 6. Notify Employee if user account linked
        if employee and employee.user:
            create_notification(
                recipient=employee.user,
                title=f'Software Assigned: {software.name}',
                message=f'You have been granted a license for {software.name} ({software.version or "Current"}).',
            )

        logger.info("Assigned %s to %s by %s", software.software_id, target_desc, request.user.email)
        detail = SoftwareDetailSerializer(software, context={'request': request}).data
        return Response(detail, status=status.HTTP_201_CREATED)


class SoftwareRevokeView(APIView):
    """
    POST /api/v1/software/{id}/revoke/ — Revoke a software license from an employee or asset.
    """
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk):
        software = get_object_or_404(Software, pk=pk)
        serializer = SoftwareRevokeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        assignment_id = serializer.validated_data.get('assignment_id')
        emp_id = serializer.validated_data.get('employee_id')
        asset_id = serializer.validated_data.get('asset_id')
        notes = serializer.validated_data.get('notes', '')

        assignment = None
        if assignment_id:
            assignment = SoftwareAssignment.objects.filter(pk=assignment_id, software=software, is_active=True).first()
        elif emp_id:
            assignment = SoftwareAssignment.objects.filter(software=software, employee_id=emp_id, is_active=True).first()
        elif asset_id:
            assignment = SoftwareAssignment.objects.filter(software=software, asset_id=asset_id, is_active=True).first()

        if not assignment:
            return Response(
                {'detail': 'Active software assignment not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        target_desc = assignment.employee.full_name if assignment.employee else assignment.asset.asset_tag

        assignment.is_active = False
        assignment.revoked_date = timezone.now().date()
        if notes:
            assignment.notes = f'{assignment.notes}\n[Revocation]: {notes}'.strip()
        assignment.save(update_fields=['is_active', 'revoked_date', 'notes', 'updated_at'])

        software.sync_status_and_counts(save=True)

        SoftwareHistory.objects.create(
            software=software,
            action='Assignment Revoked',
            actor=request.user,
            actor_name=request.user.full_name,
            details=f'Revoked license from {target_desc}. Reason: {notes or "None provided"}',
        )
        record_audit(
            actor=request.user,
            action='Software License Revoked',
            target_type='Software',
            target_id=software.software_id,
            description=f'Revoked {software.name} license from {target_desc}',
        )

        logger.info("Revoked %s from %s by %s", software.software_id, target_desc, request.user.email)
        detail = SoftwareDetailSerializer(software, context={'request': request}).data
        return Response(detail)


class SoftwareReassignView(APIView):
    """
    POST /api/v1/software/{id}/reassign/ — Transfer a license from Employee A to Employee B.
    """
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk):
        software = get_object_or_404(Software, pk=pk)
        serializer = SoftwareReassignRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from_id = serializer.validated_data['from_employee_id']
        to_id = serializer.validated_data['to_employee_id']
        notes = serializer.validated_data.get('notes', '')

        from_emp = get_object_or_404(Employee, pk=from_id)
        to_emp = get_object_or_404(Employee, pk=to_id)

        # 1. Find active assignment for from_emp
        current_assignment = SoftwareAssignment.objects.filter(
            software=software,
            employee=from_emp,
            is_active=True,
        ).first()
        if not current_assignment:
            return Response(
                {'detail': f'{from_emp.full_name} does not have an active license for {software.name}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Check if to_emp already has license
        existing_target = SoftwareAssignment.objects.filter(
            software=software,
            employee=to_emp,
            is_active=True,
        ).first()
        if existing_target:
            return Response(
                {'detail': f'{to_emp.full_name} already has an active license for {software.name}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 3. Revoke from_emp
        current_assignment.is_active = False
        current_assignment.revoked_date = timezone.now().date()
        current_assignment.notes = f'{current_assignment.notes}\n[Reassigned to {to_emp.full_name}]: {notes}'.strip()
        current_assignment.save(update_fields=['is_active', 'revoked_date', 'notes', 'updated_at'])

        # 4. Create new assignment for to_emp
        new_assignment = SoftwareAssignment.objects.create(
            software=software,
            employee=to_emp,
            assigned_by=request.user,
            notes=f'[Reassigned from {from_emp.full_name}]: {notes}'.strip(),
            is_active=True,
        )

        software.sync_status_and_counts(save=True)

        # 5. History & Audit
        SoftwareHistory.objects.create(
            software=software,
            action='Reassigned',
            actor=request.user,
            actor_name=request.user.full_name,
            details=f'Transferred license from {from_emp.full_name} to {to_emp.full_name}. Reason: {notes or "None provided"}',
        )
        record_audit(
            actor=request.user,
            action='Software Reassigned',
            target_type='Software',
            target_id=software.software_id,
            description=f'Reassigned {software.name} from {from_emp.full_name} to {to_emp.full_name}',
        )

        # 6. Notify new assignee
        if to_emp.user:
            create_notification(
                recipient=to_emp.user,
                title=f'Software Assigned: {software.name}',
                message=f'You have been assigned a license for {software.name} (reassigned from {from_emp.full_name}).',
            )

        logger.info("Reassigned %s from %s to %s", software.software_id, from_emp.full_name, to_emp.full_name)
        detail = SoftwareDetailSerializer(software, context={'request': request}).data
        return Response(detail)


class MySoftwareListView(generics.ListAPIView):
    """
    GET /api/v1/software/my-software/ — Employee self-service view.
    Returns software currently assigned to the authenticated user's employee profile.
    """
    serializer_class = MySoftwareSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        if not hasattr(user, 'employee_profile') or not user.employee_profile:
            return SoftwareAssignment.objects.none()

        return SoftwareAssignment.objects.filter(
            employee=user.employee_profile,
            is_active=True,
        ).select_related('software', 'asset')


class SoftwareStatsView(APIView):
    """
    GET /api/v1/software/stats/ — High-level summary metrics for dashboard and software directory.
    """
    permission_classes = [IsAuthenticated, IsITSupportOrAbove]

    def get(self, request):
        today = timezone.now().date()
        expiring_threshold = today + timedelta(days=30)

        all_software = Software.objects.exclude(status=SoftwareStatus.RETIRED)
        total_count = all_software.count()

        active_count = 0
        expiring_soon_count = 0
        expired_count = 0
        total_licenses = 0
        used_licenses = 0

        for sw in all_software:
            total_licenses += sw.total_licenses
            used_licenses += sw.used_licenses
            st = sw.computed_status
            if st == SoftwareStatus.ACTIVE:
                active_count += 1
            elif st == SoftwareStatus.EXPIRING_SOON:
                expiring_soon_count += 1
            elif st == SoftwareStatus.EXPIRED:
                expired_count += 1

        available_licenses = max(0, total_licenses - used_licenses)
        utilization_rate = round((used_licenses / total_licenses) * 100, 1) if total_licenses > 0 else 0.0

        return Response({
            'total_software': total_count,
            'active_software': active_count,
            'expiring_soon': expiring_soon_count,
            'expired': expired_count,
            'total_licenses': total_licenses,
            'used_licenses': used_licenses,
            'available_licenses': available_licenses,
            'utilization_rate': utilization_rate,
        })
