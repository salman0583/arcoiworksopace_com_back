from datetime import datetime
from django.utils import timezone
from django.db.models import Count, Q
from rest_framework import generics, filters, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django_filters.rest_framework import DjangoFilterBackend

from apps.accounts.models import User, Role
from apps.accounts.permissions import IsITAdminOrAbove, IsITSupportOrAbove
from apps.tickets.models import Ticket, TicketStatus, Priority
from .models import AuditLog, Notification, CompanySetting
from .serializers import (
    AuditLogSerializer,
    NotificationSerializer,
    PublicBrandingSerializer,
    CompanySettingSerializer,
)
from .pagination import StandardResultsSetPagination


# ── Audit Log Views ────────────────────────────────────────────────────────────

class AuditLogListView(generics.ListAPIView):
    """
    GET /api/v1/audit-logs/ — List append-only system audit logs.
    Strictly restricted to IT Admin and Super Admin.
    """
    queryset = AuditLog.objects.select_related('actor').all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['actor_name', 'action', 'target_id', 'description']
    filterset_fields = ['action', 'target_type']
    ordering_fields = ['timestamp', 'action', 'actor_name']
    ordering = ['-timestamp']

    def get_queryset(self):
        qs = super().get_queryset()
        start_date = self.request.query_params.get('start_date')
        if start_date:
            qs = qs.filter(timestamp__date__gte=start_date)
        end_date = self.request.query_params.get('end_date')
        if end_date:
            qs = qs.filter(timestamp__date__lte=end_date)
        return qs


# ── Notification Views ─────────────────────────────────────────────────────────

class NotificationListView(generics.ListAPIView):
    """
    GET /api/v1/notifications/ — List current user's in-app notifications.
    Supports ?is_read=false or ?is_read=true query parameter filtering.
    Includes total unread_count in the response payload.
    """
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user).select_related('ticket')
        unread_only = self.request.query_params.get('unread_only')
        if unread_only is not None and unread_only.lower() in ['true', '1']:
            return qs.filter(is_read=False)

        is_read_param = self.request.query_params.get('is_read')
        if is_read_param is not None:
            if is_read_param.lower() in ['true', '1']:
                return qs.filter(is_read=True)
            elif is_read_param.lower() in ['false', '0']:
                return qs.filter(is_read=False)
        return qs


    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            paginated_resp = self.get_paginated_response(serializer.data)
            paginated_resp.data['unread_count'] = unread_count
            return paginated_resp

        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'count': queryset.count(),
            'unread_count': unread_count,
            'results': serializer.data,
        })


class NotificationMarkReadView(APIView):
    """
    POST /api/v1/notifications/<int:pk>/read/ — Mark a single notification as read.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            notification = Notification.objects.get(pk=pk, recipient=request.user)
        except Notification.DoesNotExist:
            return Response({'detail': 'Notification not found.'}, status=status.HTTP_404_NOT_FOUND)

        notification.is_read = True
        notification.save(update_fields=['is_read'])
        unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return Response({'success': True, 'id': pk, 'unread_count': unread_count})


class NotificationMarkAllReadView(APIView):
    """
    POST /api/v1/notifications/mark-all-read/ — Mark all notifications of current user as read.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        updated_count = Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
        return Response({'success': True, 'marked_count': updated_count, 'unread_count': 0})


class NotificationClearReadView(APIView):
    """
    POST /api/v1/notifications/clear-read/ — Purge all read notifications for current user.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        deleted_count, _ = Notification.objects.filter(recipient=request.user, is_read=True).delete()
        unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return Response({'success': True, 'cleared_count': deleted_count, 'unread_count': unread_count})



# ── Dashboard Statistics View ──────────────────────────────────────────────────

def _format_overdue_duration(due_date):
    if not due_date:
        return 'Overdue'
    now = timezone.now()
    diff = now - due_date
    if diff.total_seconds() <= 0:
        return 'Due soon'

    days = diff.days
    hours = int(diff.seconds // 3600)
    if days > 0:
        return f'{days}d {hours}h overdue'
    return f'{hours}h overdue'


class DashboardStatsView(APIView):
    """
    GET /api/v1/dashboard/stats/ — Real database statistics tailored per user role.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        now = timezone.now()
        start_of_month = datetime(now.year, now.month, 1, tzinfo=timezone.utc)

        active_statuses = [
            TicketStatus.NEW,
            TicketStatus.OPEN,
            TicketStatus.IN_PROGRESS,
            TicketStatus.WAITING_FOR_USER,
            TicketStatus.WAITING_FOR_VENDOR,
        ]

        # ── 1. IT Admin & Super Admin ──────────────────────────────────────
        if user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]:
            # Real metrics
            open_tickets_count = Ticket.objects.filter(status__in=active_statuses).count()
            unassigned_count = Ticket.objects.filter(
                status__in=active_statuses,
                assigned_to__isnull=True,
            ).count()
            overdue_count = Ticket.objects.filter(
                status__in=active_statuses,
                due_date__lt=now,
            ).count()
            critical_count = Ticket.objects.filter(
                status__in=active_statuses,
                priority=Priority.CRITICAL,
            ).count()
            resolved_month_count = Ticket.objects.filter(
                status__in=[TicketStatus.RESOLVED, TicketStatus.CLOSED],
                updated_at__gte=start_of_month,
            ).count()

            # Recent Unassigned Tickets (top 5)
            unassigned_qs = (
                Ticket.objects.filter(status__in=active_statuses, assigned_to__isnull=True)
                .select_related('requester', 'category')
                .order_by('-created_at')[:5]
            )
            unassigned_list = [
                {
                    'id': t.id,
                    'ticket_number': t.ticket_number,
                    'subject': t.subject,
                    'category_name': t.category.name if t.category else 'General',
                    'priority': t.priority,
                    'requester_name': t.requester.full_name,
                    'created_at': t.created_at.isoformat(),
                }
                for t in unassigned_qs
            ]

            # Recent Overdue / Attention Tickets (top 5)
            overdue_qs = (
                Ticket.objects.filter(status__in=active_statuses, due_date__lt=now)
                .select_related('requester', 'assigned_to')
                .order_by('due_date')[:5]
            )
            overdue_list = [
                {
                    'id': t.id,
                    'ticket_number': t.ticket_number,
                    'subject': t.subject,
                    'requester_name': t.requester.full_name,
                    'priority': t.priority,
                    'assigned_to_name': t.assigned_to.full_name if t.assigned_to else 'Unassigned',
                    'due_date': t.due_date.isoformat() if t.due_date else None,
                    'overdue_duration': _format_overdue_duration(t.due_date),
                }
                for t in overdue_qs
            ]

            # Technician Workload
            eligible_roles = [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]
            techs = (
                User.objects.filter(is_active=True, role__in=eligible_roles)
                .annotate(
                    open_count=Count(
                        'tickets_assigned',
                        filter=Q(tickets_assigned__status__in=active_statuses),
                        distinct=True,
                    ),
                    in_progress_count=Count(
                        'tickets_assigned',
                        filter=Q(tickets_assigned__status=TicketStatus.IN_PROGRESS),
                        distinct=True,
                    ),
                    overdue_count=Count(
                        'tickets_assigned',
                        filter=Q(tickets_assigned__status__in=active_statuses, tickets_assigned__due_date__lt=now),
                        distinct=True,
                    ),
                )
                .order_by('first_name', 'last_name', 'id')
            )
            technician_workload = [
                {
                    'id': tech.id,
                    'name': tech.full_name,
                    'email': tech.email,
                    'role': tech.role,
                    'open_count': tech.open_count,
                    'in_progress_count': tech.in_progress_count,
                    'overdue_count': tech.overdue_count,
                }
                for tech in techs
            ]

            # Recent Activity (Audit Log)
            recent_audit = (
                AuditLog.objects.select_related('actor')
                .order_by('-timestamp')[:8]
            )
            recent_activity = [
                {
                    'id': item.id,
                    'timestamp': item.timestamp.isoformat(),
                    'actor_name': item.actor_name,
                    'action': item.action,
                    'target_type': item.target_type,
                    'target_id': item.target_id,
                    'description': item.description,
                }
                for item in recent_audit
            ]

            return Response({
                'role': user.role,
                'metrics': {
                    'open_tickets': open_tickets_count,
                    'unassigned_tickets': unassigned_count,
                    'overdue_tickets': overdue_count,
                    'critical_tickets': critical_count,
                    'resolved_this_month': resolved_month_count,
                },
                'unassigned_tickets': unassigned_list,
                'overdue_tickets': overdue_list,
                'technician_workload': technician_workload,
                'recent_activity': recent_activity,
            })

        # ── 2. IT Support ──────────────────────────────────────────────────────
        elif user.role == Role.IT_SUPPORT:
            assigned_qs = Ticket.objects.filter(assigned_to=user)
            assigned_open = assigned_qs.filter(status__in=active_statuses).count()
            in_progress = assigned_qs.filter(status=TicketStatus.IN_PROGRESS).count()
            overdue = assigned_qs.filter(status__in=active_statuses, due_date__lt=now).count()
            resolved_month = assigned_qs.filter(
                status__in=[TicketStatus.RESOLVED, TicketStatus.CLOSED],
                updated_at__gte=start_of_month,
            ).count()

            recent_assigned = (
                assigned_qs.filter(status__in=active_statuses)
                .select_related('requester', 'category')
                .order_by('-updated_at')[:6]
            )
            recent_list = [
                {
                    'id': t.id,
                    'ticket_number': t.ticket_number,
                    'subject': t.subject,
                    'priority': t.priority,
                    'status': t.status,
                    'requester_name': t.requester.full_name,
                    'due_date': t.due_date.isoformat() if t.due_date else None,
                    'is_overdue': bool(t.due_date and t.due_date < now),
                }
                for t in recent_assigned
            ]

            return Response({
                'role': user.role,
                'metrics': {
                    'assigned_to_me': assigned_open,
                    'in_progress': in_progress,
                    'overdue': overdue,
                    'resolved_this_month': resolved_month,
                },
                'recent_assigned_tickets': recent_list,
            })

        # ── 3. Employee ────────────────────────────────────────────────────────
        else:
            my_qs = Ticket.objects.filter(requester=user)
            my_open = my_qs.filter(status__in=[TicketStatus.NEW, TicketStatus.OPEN]).count()
            my_in_progress = my_qs.filter(
                status__in=[TicketStatus.IN_PROGRESS, TicketStatus.WAITING_FOR_USER, TicketStatus.WAITING_FOR_VENDOR]
            ).count()
            my_resolved = my_qs.filter(status__in=[TicketStatus.RESOLVED, TicketStatus.CLOSED]).count()

            recent_qs = my_qs.select_related('category', 'assigned_to').order_by('-created_at')[:5]
            recent_tickets = [
                {
                    'id': t.id,
                    'ticket_number': t.ticket_number,
                    'subject': t.subject,
                    'priority': t.priority,
                    'status': t.status,
                    'category_name': t.category.name if t.category else 'General',
                    'assigned_to_name': t.assigned_to.full_name if t.assigned_to else 'Pending Assignment',
                    'created_at': t.created_at.isoformat(),
                }
                for t in recent_qs
            ]

            return Response({
                'role': user.role,
                'metrics': {
                    'my_open_tickets': my_open,
                    'my_in_progress_tickets': my_in_progress,
                    'my_resolved_tickets': my_resolved,
                },
                'recent_tickets': recent_tickets,
            })


# ── Company Branding & Settings Views ─────────────────────────────────────────

class PublicBrandingView(APIView):
    """
    GET /api/v1/branding/ — Public endpoint returning company branding and demo status.
    Accessible without authentication for the login screen and application bootstrap.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        setting = CompanySetting.get_settings()
        serializer = PublicBrandingSerializer(setting, context={'request': request})
        return Response(serializer.data)


class CompanySettingView(APIView):
    """
    GET, PATCH /api/v1/company-settings/ — Organization profile and customization settings.
    GET: Authenticated users.
    PATCH / PUT: Restricted to IT Admin and Super Admin.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        setting = CompanySetting.get_settings()
        serializer = CompanySettingSerializer(setting, context={'request': request})
        return Response(serializer.data)

    def patch(self, request):
        if not IsITAdminOrAbove().has_permission(request, self):
            return Response(
                {'detail': 'Only IT Administrators and Super Administrators can modify company settings.'},
                status=status.HTTP_403_FORBIDDEN
            )

        setting = CompanySetting.get_settings()
        serializer = CompanySettingSerializer(
            setting,
            data=request.data,
            partial=True,
            context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        updated_setting = serializer.save()

        # Audit log entry
        AuditLog.objects.create(
            actor=request.user,
            actor_name=request.user.full_name or request.user.email,
            action='Company Branding Updated',
            target_type='CompanySetting',
            target_id=str(updated_setting.id),
            description=f"Updated company profile and visual identity for '{updated_setting.company_name}'."
        )

        return Response(serializer.data)

    def put(self, request):
        return self.patch(request)

