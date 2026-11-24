from django.http import HttpResponse
from .reports import (
    REPORT_TYPES,
    get_reward_report_queryset,
    get_reward_reports_summary,
    generate_reward_excel_report,
    generate_reward_word_report,
)
import logging
from django.db import transaction, models
from django.db.models import Q, Sum, Count
from django.utils import timezone
from rest_framework import generics, status, filters
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.shortcuts import get_object_or_404

from .models import (
    EngagementProgram,
    RewardItem,
    RewardDistribution,
    ProgramType,
    ProgramStatus,
    RewardCategory,
)
from .serializers import (
    EngagementProgramListSerializer,
    EngagementProgramDetailSerializer,
    EngagementProgramCreateUpdateSerializer,
    RewardItemSerializer,
    RewardItemCreateUpdateSerializer,
    RewardDistributionSerializer,
    RewardDistributionCreateSerializer,
    BulkRewardDistributionSerializer,
    MyRewardHistorySerializer,
)
from .permissions import CanManageRewards, CanViewRewards
from apps.employees.models import Employee
from apps.core.pagination import StandardResultsSetPagination
from apps.core.services import record_audit, create_notification

logger = logging.getLogger('apps.rewards')


# ── 1. PROGRAM VIEWS ─────────────────────────────────────────────────────────

class EngagementProgramListView(generics.ListCreateAPIView):
    """
    GET  /api/v1/rewards/programs/ — List engagement programs with search & filters.
    POST /api/v1/rewards/programs/ — Create a new engagement program (HR, IT Admin, Super Admin).
    """
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['program_name', 'program_id', 'description', 'notes']
    filterset_fields = ['program_type']
    ordering_fields = ['program_date', 'created_at', 'program_name', 'budget', 'status']
    ordering = ['-program_date', '-created_at']

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), CanManageRewards()]
        return [IsAuthenticated(), CanViewRewards()]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return EngagementProgramCreateUpdateSerializer
        return EngagementProgramListSerializer

    def get_queryset(self):
        qs = EngagementProgram.objects.select_related('created_by').prefetch_related('items', 'distributions').all()

        date_from = self.request.query_params.get('date_from') or self.request.query_params.get('start_date')
        if date_from:
            qs = qs.filter(program_date__gte=date_from)

        date_to = self.request.query_params.get('date_to') or self.request.query_params.get('end_date')
        if date_to:
            qs = qs.filter(program_date__lte=date_to)

        status_param = self.request.query_params.get('status')
        filter_card = self.request.query_params.get('filter_card') or self.request.query_params.get('filter')

        if status_param:
            qs = qs.filter(status=status_param)
        elif filter_card == 'active':
            qs = qs.filter(status__in=[ProgramStatus.ACTIVE, ProgramStatus.PARTIALLY_DISTRIBUTED])
        elif filter_card == 'items':
            qs = qs.filter(items__isnull=False).distinct()
        elif filter_card == 'distributed':
            qs = qs.filter(distributions__isnull=False).distinct()
        elif filter_card == 'stock':
            qs = qs.filter(status__in=[ProgramStatus.ACTIVE, ProgramStatus.PARTIALLY_DISTRIBUTED, ProgramStatus.PLANNED]).distinct()

        return qs

    def perform_create(self, serializer):
        program = serializer.save(created_by=self.request.user)
        record_audit(
            actor=self.request.user,
            action='Engagement Program Created',
            target_type='EngagementProgram',
            target_id=program.program_id,
            description=f'Created program "{program.program_name}" ({program.get_program_type_display()})',
        )
        logger.info("Engagement Program created: %s by %s", program.program_id, self.request.user.email)


class EngagementProgramDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/v1/rewards/programs/{id}/ — Full program details with items and distribution metrics.
    PATCH  /api/v1/rewards/programs/{id}/ — Update program details or status.
    DELETE /api/v1/rewards/programs/{id}/ — Delete program (blocked if active distributions exist).
    """
    queryset = EngagementProgram.objects.select_related('created_by').prefetch_related('items', 'distributions')

    def get_permissions(self):
        if self.request.method in ['PATCH', 'PUT', 'DELETE']:
            return [IsAuthenticated(), CanManageRewards()]
        return [IsAuthenticated(), CanViewRewards()]

    def get_serializer_class(self):
        if self.request.method in ['PATCH', 'PUT']:
            return EngagementProgramCreateUpdateSerializer
        return EngagementProgramDetailSerializer

    def perform_update(self, serializer):
        old_status = self.get_object().status
        program = serializer.save()

        status_note = f' (Status changed to {program.status})' if old_status != program.status else ''
        record_audit(
            actor=self.request.user,
            action='Engagement Program Updated',
            target_type='EngagementProgram',
            target_id=program.program_id,
            description=f'Updated program "{program.program_name}"{status_note}',
        )
        logger.info("Engagement Program updated: %s by %s", program.program_id, self.request.user.email)

    def destroy(self, request, *args, **kwargs):
        program = self.get_object()
        dist_count = program.distributions.count()
        if dist_count > 0:
            return Response(
                {
                    'detail': f'Cannot delete program "{program.program_name}". It has {dist_count} existing distribution record(s). Set status to "Cancelled" instead.'
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        program_id = program.program_id
        program_name = program.program_name
        self.perform_destroy(program)

        record_audit(
            actor=request.user,
            action='Engagement Program Deleted',
            target_type='EngagementProgram',
            target_id=program_id,
            description=f'Deleted program "{program_name}" ({program_id})',
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── 2. REWARD ITEM VIEWS ─────────────────────────────────────────────────────

class RewardItemListView(generics.ListCreateAPIView):
    """
    GET  /api/v1/rewards/items/ — List items/rewards across programs with remaining quantities.
    POST /api/v1/rewards/items/ — Create a new item under a program.
    """
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['reward_name', 'item_id', 'description', 'procurement_reference', 'program__program_name']
    filterset_fields = ['program', 'category']
    ordering_fields = ['reward_name', 'quantity_received', 'created_at', 'available_date']
    ordering = ['-created_at']

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), CanManageRewards()]
        return [IsAuthenticated(), CanViewRewards()]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return RewardItemCreateUpdateSerializer
        return RewardItemSerializer

    def get_queryset(self):
        qs = RewardItem.objects.select_related('program', 'procurement_request', 'created_by').all()

        program_id = self.request.query_params.get('program')
        if program_id:
            qs = qs.filter(program_id=program_id)

        exhausted = self.request.query_params.get('is_exhausted')
        if exhausted is not None:
            if exhausted.lower() in ['true', '1']:
                # remaining == 0
                item_ids = [item.id for item in qs if item.remaining_quantity <= 0]
                qs = qs.filter(id__in=item_ids)
            elif exhausted.lower() in ['false', '0']:
                # remaining > 0
                item_ids = [item.id for item in qs if item.remaining_quantity > 0]
                qs = qs.filter(id__in=item_ids)

        return qs

    def perform_create(self, serializer):
        item = serializer.save(created_by=self.request.user)
        # Refresh program status
        item.program.sync_program_status()

        record_audit(
            actor=self.request.user,
            action='Reward Item Created',
            target_type='RewardItem',
            target_id=item.item_id,
            description=f'Created reward item "{item.reward_name}" ({item.quantity_received} units) in program "{item.program.program_name}"',
        )
        logger.info("Reward Item created: %s (%s) by %s", item.item_id, item.reward_name, self.request.user.email)


class RewardItemDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/v1/rewards/items/{id}/ — Detailed view of an item with remaining stock.
    PATCH  /api/v1/rewards/items/{id}/ — Update item details or quantity received.
    DELETE /api/v1/rewards/items/{id}/ — Delete item (rejected if distributions exist).
    """
    queryset = RewardItem.objects.select_related('program', 'procurement_request', 'created_by')

    def get_permissions(self):
        if self.request.method in ['PATCH', 'PUT', 'DELETE']:
            return [IsAuthenticated(), CanManageRewards()]
        return [IsAuthenticated(), CanViewRewards()]

    def get_serializer_class(self):
        if self.request.method in ['PATCH', 'PUT']:
            return RewardItemCreateUpdateSerializer
        return RewardItemSerializer

    def perform_update(self, serializer):
        item = serializer.save()
        item.program.sync_program_status()

        record_audit(
            actor=self.request.user,
            action='Reward Item Updated',
            target_type='RewardItem',
            target_id=item.item_id,
            description=f'Updated reward item "{item.reward_name}" (Received: {item.quantity_received})',
        )
        logger.info("Reward Item updated: %s by %s", item.item_id, self.request.user.email)

    def destroy(self, request, *args, **kwargs):
        item = self.get_object()
        dist_count = item.distributions.count()
        if dist_count > 0:
            return Response(
                {
                    'detail': f'Cannot delete reward item "{item.reward_name}". {dist_count} distribution record(s) are linked to this item.'
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        item_id = item.item_id
        reward_name = item.reward_name
        program = item.program
        self.perform_destroy(item)
        program.sync_program_status()

        record_audit(
            actor=request.user,
            action='Reward Item Deleted',
            target_type='RewardItem',
            target_id=item_id,
            description=f'Deleted reward item "{reward_name}" ({item_id})',
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── 3. REWARD DISTRIBUTION VIEWS ────────────────────────────────────────────

class RewardDistributionListView(generics.ListCreateAPIView):
    """
    GET  /api/v1/rewards/distributions/ — List all reward distribution records.
    POST /api/v1/rewards/distributions/ — Create a single distribution record.
    """
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = [
        'distribution_id',
        'item__reward_name',
        'program__program_name',
        'employee__full_name',
        'employee__employee_id',
        'employee__email',
    ]
    filterset_fields = ['program', 'item', 'employee', 'employee__department']
    ordering_fields = ['distribution_date', 'created_at', 'quantity']
    ordering = ['-distribution_date', '-created_at']

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), CanManageRewards()]
        return [IsAuthenticated(), CanViewRewards()]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return RewardDistributionCreateSerializer
        return RewardDistributionSerializer

    def get_queryset(self):
        qs = RewardDistribution.objects.select_related(
            'program', 'item', 'employee', 'employee__department', 'distributed_by'
        ).all()

        date_from = self.request.query_params.get('date_from') or self.request.query_params.get('start_date')
        if date_from:
            qs = qs.filter(distribution_date__gte=date_from)

        date_to = self.request.query_params.get('date_to') or self.request.query_params.get('end_date')
        if date_to:
            qs = qs.filter(distribution_date__lte=date_to)

        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        item = data['item']
        employee = data['employee']
        qty = data.get('quantity', 1)
        dist_date = data.get('distribution_date') or timezone.localdate()
        notes = data.get('notes', '')

        with transaction.atomic():
            # Create distribution
            distribution = RewardDistribution.objects.create(
                program=item.program,
                item=item,
                employee=employee,
                quantity=qty,
                distribution_date=dist_date,
                distributed_by=request.user,
                notes=notes,
            )

            # Auto-update program status
            item.program.sync_program_status()

            record_audit(
                actor=request.user,
                action='Reward Distributed',
                target_type='RewardDistribution',
                target_id=distribution.distribution_id,
                description=f'Distributed {qty}x "{item.reward_name}" to {employee.full_name} ({employee.employee_id}) under "{item.program.program_name}"',
            )

            # Notify employee if user account linked
            if employee.user:
                create_notification(
                    recipient=employee.user,
                    title=f'Reward Received: {item.reward_name}',
                    message=f'You have been presented with {qty}x {item.reward_name} as part of the {item.program.program_name} initiative.',
                )

        detail_serializer = RewardDistributionSerializer(distribution)
        return Response(detail_serializer.data, status=status.HTTP_201_CREATED)


class BulkRewardDistributionView(APIView):
    """
    POST /api/v1/rewards/distributions/bulk/
    Atomic bulk distribution to multiple employees with transaction rollback if total required > remaining.
    """
    permission_classes = [IsAuthenticated, CanManageRewards]

    def post(self, request):
        serializer = BulkRewardDistributionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        item = data['item']
        target_employees = data['target_employees']
        qty_per_emp = data.get('quantity_per_employee', 1)
        dist_date = data.get('distribution_date') or timezone.localdate()
        notes = data.get('notes', '')

        created_distributions = []

        with transaction.atomic():
            for emp in target_employees:
                dist = RewardDistribution.objects.create(
                    program=item.program,
                    item=item,
                    employee=emp,
                    quantity=qty_per_emp,
                    distribution_date=dist_date,
                    distributed_by=request.user,
                    notes=notes,
                )
                created_distributions.append(dist)

                if emp.user:
                    create_notification(
                        recipient=emp.user,
                        title=f'Reward Received: {item.reward_name}',
                        message=f'You have received {qty_per_emp}x {item.reward_name} under the {item.program.program_name} program.',
                    )

            # Update program status
            item.program.sync_program_status()

            total_distributed_now = len(created_distributions) * qty_per_emp
            record_audit(
                actor=request.user,
                action='Bulk Reward Distributed',
                target_type='RewardItem',
                target_id=item.item_id,
                description=f'Bulk distributed {total_distributed_now} units of "{item.reward_name}" to {len(created_distributions)} employees under "{item.program.program_name}"',
            )

        return Response({
            'success': True,
            'item_id': item.id,
            'reward_name': item.reward_name,
            'program_name': item.program.program_name,
            'distributed_count': len(created_distributions),
            'total_quantity_distributed': len(created_distributions) * qty_per_emp,
            'remaining_quantity': item.remaining_quantity,
        }, status=status.HTTP_201_CREATED)


class RewardDuplicateCheckView(APIView):
    """
    GET /api/v1/rewards/check-duplicate/
    Checks if an employee has already received a specific reward item to give warning feedback in UI.
    """
    permission_classes = [IsAuthenticated, CanViewRewards]

    def get(self, request):
        item_id = request.query_params.get('item_id')
        employee_id = request.query_params.get('employee_id')

        if not item_id or not employee_id:
            return Response(
                {'detail': 'Both item_id and employee_id query parameters are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        item = get_object_or_404(RewardItem, pk=item_id)
        employee = get_object_or_404(Employee, pk=employee_id)

        distributions = RewardDistribution.objects.filter(item=item, employee=employee)
        already_received = distributions.exists()
        total_quantity_received = distributions.aggregate(t=Sum('quantity'))['t'] or 0

        return Response({
            'item_id': item.id,
            'reward_name': item.reward_name,
            'employee_id': employee.id,
            'employee_name': employee.full_name,
            'already_received': already_received,
            'total_quantity_received': total_quantity_received,
            'previous_distribution_dates': list(distributions.values_list('distribution_date', flat=True)),
        })


# ── 4. EMPLOYEE SELF-SERVICE REWARD HISTORY ──────────────────────────────────

class MyRewardHistoryView(generics.ListAPIView):
    """
    GET /api/v1/rewards/my-rewards/ — Employee self-service view.
    Returns strictly the authenticated user's own reward history with backend data isolation.
    """
    serializer_class = MyRewardHistorySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        # Find employee profile
        try:
            employee = user.employee_profile
        except Employee.DoesNotExist:
            employee = Employee.objects.filter(email=user.email).first()

        if not employee:
            return RewardDistribution.objects.none()

        return RewardDistribution.objects.filter(employee=employee).select_related('program', 'item')


# ── 5. DASHBOARD & KPI STATISTICS ────────────────────────────────────────────

class RewardStatsView(APIView):
    """
    GET /api/v1/rewards/stats/ — High-level KPI summary for Engagement & Rewards dashboard.
    """
    permission_classes = [IsAuthenticated, CanViewRewards]

    def get(self, request):
        all_programs = EngagementProgram.objects.all()
        all_items = RewardItem.objects.all()
        all_distributions = RewardDistribution.objects.all()

        total_programs = all_programs.count()
        active_programs = all_programs.filter(status__in=[ProgramStatus.ACTIVE, ProgramStatus.PARTIALLY_DISTRIBUTED]).count()
        completed_programs = all_programs.filter(status=ProgramStatus.COMPLETED).count()
        planned_programs = all_programs.filter(status=ProgramStatus.PLANNED).count()

        total_items = all_items.count()
        total_units_received = all_items.aggregate(t=Sum('quantity_received'))['t'] or 0
        total_units_distributed = all_distributions.aggregate(t=Sum('quantity'))['t'] or 0
        total_units_remaining = max(0, total_units_received - total_units_distributed)

        # Category breakdown
        category_counts = all_items.values('category').annotate(
            items_count=Count('id'),
            total_received=Sum('quantity_received')
        ).order_by('-total_received')

        return Response({
            'total_programs': total_programs,
            'active_programs': active_programs,
            'completed_programs': completed_programs,
            'planned_programs': planned_programs,
            'total_items': total_items,
            'total_units_received': total_units_received,
            'total_units_distributed': total_units_distributed,
            'total_units_remaining': total_units_remaining,
            'category_breakdown': category_counts,
        })


# ── 6. REPORTS & EXPORTS ───────────────────────────────────────────────────

class RewardReportsSummaryView(APIView):
    """
    GET /api/v1/rewards/reports/summary/ — Aggregated portfolio metrics & charts data.
    """
    permission_classes = [IsAuthenticated, CanViewRewards]

    def get(self, request):
        data = get_reward_reports_summary()
        return Response(data)


class RewardReportsDataView(generics.ListAPIView):
    """
    GET /api/v1/rewards/reports/data/ — Filtered tabular report data for UI preview.
    """
    serializer_class = RewardDistributionSerializer
    permission_classes = [IsAuthenticated, CanViewRewards]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return get_reward_report_queryset(self.request.query_params)


class RewardExportExcelView(APIView):
    """
    GET /api/v1/rewards/reports/export/excel/ — Stream formatted .xlsx workbook.
    """
    permission_classes = [IsAuthenticated, CanViewRewards]

    def get(self, request):
        qs = get_reward_report_queryset(request.query_params)
        report_type = request.query_params.get('report_type', 'master_distribution')
        filters_meta = request.query_params.get('filters_meta', '')
        user_name = request.user.full_name or request.user.email

        stream = generate_reward_excel_report(
            qs,
            report_type=report_type,
            filters_meta=filters_meta,
            generated_by=user_name,
        )

        record_audit(
            actor=request.user,
            action='Reward Report Exported - Excel',
            target_type='RewardReport',
            target_id=report_type,
            description=f'Exported {report_type} report to Excel ({qs.count()} records)',
        )

        filename = f"ARCO_Rewards_Report_{report_type}_{timezone.now().strftime('%Y%m%d_%H%M')}.xlsx"
        response = HttpResponse(
            stream.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response


class RewardExportWordView(APIView):
    """
    GET /api/v1/rewards/reports/export/word/ — Stream executive .docx report document.
    """
    permission_classes = [IsAuthenticated, CanViewRewards]

    def get(self, request):
        qs = get_reward_report_queryset(request.query_params)
        report_type = request.query_params.get('report_type', 'master_distribution')
        filters_meta = request.query_params.get('filters_meta', '')
        user_name = request.user.full_name or request.user.email

        stream = generate_reward_word_report(
            qs,
            report_type=report_type,
            filters_meta=filters_meta,
            generated_by=user_name,
        )

        record_audit(
            actor=request.user,
            action='Reward Report Exported - Word',
            target_type='RewardReport',
            target_id=report_type,
            description=f'Exported {report_type} report to Word ({qs.count()} records)',
        )

        filename = f"ARCO_Rewards_Report_{report_type}_{timezone.now().strftime('%Y%m%d_%H%M')}.docx"
        response = HttpResponse(
            stream.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response
