from rest_framework import generics, status, filters
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.accounts.models import Role
from .models import (
    Ticket, TicketCategory, TicketComment, TicketHistory,
    TicketAttachment, TicketStatus, CommentType,
)
from .serializers import (
    TicketListSerializer, TicketDetailSerializer, TicketCreateSerializer,
    TicketCategorySerializer, TicketCommentSerializer, TicketCommentCreateSerializer,
    TicketHistorySerializer, TicketAttachmentSerializer,
    AssignTicketSerializer, ChangeStatusSerializer, ResolveTicketSerializer,
    TicketVendorSupportSerializer,
)
from .permissions import IsITStaff, IsITAdminOrAbove, CanViewTicket
from apps.core.services import record_audit
from . import services

import logging


logger = logging.getLogger('apps.tickets')



# ──────────────────────────────────────────────
# CATEGORY VIEWS
# ──────────────────────────────────────────────

class TicketCategoryListView(generics.ListAPIView):
    """GET /api/v1/tickets/categories/ — all active categories with subcategories."""
    queryset = TicketCategory.objects.filter(is_active=True).prefetch_related('subcategories')
    serializer_class = TicketCategorySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None



# ──────────────────────────────────────────────
# TICKET LIST + CREATE
# ──────────────────────────────────────────────

class TicketListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/v1/tickets/  — list tickets (role-filtered)
    POST /api/v1/tickets/  — create a new ticket
    """
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'priority', 'category', 'assigned_to', 'requester']
    search_fields = ['ticket_number', 'subject', 'description',
                     'requester__first_name', 'requester__last_name', 'requester__email']
    ordering_fields = ['created_at', 'updated_at', 'priority', 'due_date', 'status']
    ordering = ['-created_at']

    def get_queryset(self):
        user = self.request.user
        qs = Ticket.objects.select_related(
            'requester', 'assigned_to', 'category', 'department', 'asset', 'software'
        )

        # Employees and HR only see their own tickets
        if user.role in [Role.EMPLOYEE, Role.HR]:
            qs = qs.filter(requester=user)
        else:
            # Query param filters for IT Staff
            unassigned = self.request.query_params.get('unassigned')
            assigned_to = self.request.query_params.get('assigned_to')
            if unassigned == 'true' or assigned_to == 'unassigned':
                qs = qs.filter(assigned_to__isnull=True)
            elif self.request.query_params.get('my_work') == 'true':
                qs = qs.filter(assigned_to=user)

            # Active tickets filter (matches dashboard Open Tickets metric)
            if self.request.query_params.get('active_only') == 'true':
                active_statuses = [
                    TicketStatus.NEW, TicketStatus.OPEN, TicketStatus.IN_PROGRESS,
                    TicketStatus.WAITING_FOR_USER, TicketStatus.WAITING_FOR_VENDOR,
                ]
                qs = qs.filter(status__in=active_statuses)

            # Overdue tickets filter (matches dashboard Overdue metric)
            if self.request.query_params.get('overdue') == 'true':
                now = timezone.now()
                active_statuses = [
                    TicketStatus.NEW, TicketStatus.OPEN, TicketStatus.IN_PROGRESS,
                    TicketStatus.WAITING_FOR_USER, TicketStatus.WAITING_FOR_VENDOR,
                ]
                qs = qs.filter(status__in=active_statuses, due_date__lt=now)

            # Resolved this month filter (matches dashboard Resolved This Month metric)
            if self.request.query_params.get('resolved_month') == 'true':
                now = timezone.now()
                start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                qs = qs.filter(
                    status__in=[TicketStatus.RESOLVED, TicketStatus.CLOSED],
                    updated_at__gte=start_of_month,
                )

        # Date range filtering
        start_date = self.request.query_params.get('start_date')
        end_date = self.request.query_params.get('end_date')
        if start_date:
            qs = qs.filter(created_at__date__gte=start_date)
        if end_date:
            qs = qs.filter(created_at__date__lte=end_date)

        return qs



    def get_serializer_class(self):
        if self.request.method == 'POST':
            return TicketCreateSerializer
        return TicketListSerializer

    def perform_create(self, serializer):
        ticket = serializer.save()
        # Record history + fire notification stub
        services.record_ticket_created(ticket, self.request.user)
        services.notify_ticket_created(ticket)
        logger.info("Ticket created: %s (Priority: %s, Requester: %s)", ticket.ticket_number, ticket.priority, self.request.user.email)


    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        # Return the full detail view of the created ticket
        detail = TicketDetailSerializer(serializer.instance, context={'request': request})
        headers = self.get_success_headers(detail.data)
        return Response(detail.data, status=status.HTTP_201_CREATED, headers=headers)


# ──────────────────────────────────────────────
# TICKET DETAIL + UPDATE
# ──────────────────────────────────────────────

class TicketDetailView(generics.RetrieveUpdateAPIView):
    """
    GET   /api/v1/tickets/{id}/ — ticket detail
    PATCH /api/v1/tickets/{id}/ — update ticket (IT staff only)
    """
    serializer_class = TicketDetailSerializer
    permission_classes = [IsAuthenticated, CanViewTicket]

    def get_queryset(self):
        return Ticket.objects.select_related(
            'requester', 'assigned_to', 'category', 'subcategory', 'department',
            'created_by', 'updated_by', 'asset', 'software'
        )


    def get_permissions(self):
        if self.request.method in ['PATCH', 'PUT']:
            return [IsAuthenticated(), IsITStaff()]
        return [IsAuthenticated(), CanViewTicket()]

    def perform_update(self, serializer):
        old_instance = self.get_object()
        old_status = old_instance.status
        old_priority = old_instance.priority

        instance = serializer.save(updated_by=self.request.user)

        # Record field changes
        if old_status != instance.status:
            services.record_status_change(instance, self.request.user, old_status, instance.status)
            services.notify_status_changed(instance, old_status, actor=self.request.user)

        if old_priority != instance.priority:
            services.record_priority_change(instance, self.request.user, old_priority, instance.priority)
            # Recalculate due date when priority changes
            instance.due_date = services.calculate_due_date(instance.priority)
            instance.save(update_fields=['due_date'])


# ──────────────────────────────────────────────
# ASSIGN ACTION
# ──────────────────────────────────────────────

class AssignTicketView(APIView):
    """POST /api/v1/tickets/{id}/assign/ — assign/reassign/unassign a ticket (IT Admin & Super Admin only)."""
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk):
        ticket = get_object_or_404(Ticket, pk=pk)
        serializer = AssignTicketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        old_assignee = ticket.assigned_to
        new_user_id = serializer.validated_data.get('assigned_to_id')

        from apps.accounts.models import User
        if new_user_id:
            try:
                new_assignee = User.objects.get(pk=new_user_id)
            except User.DoesNotExist:
                return Response({'detail': 'Technician user does not exist.'}, status=status.HTTP_400_BAD_REQUEST)

            if not new_assignee.is_active:
                return Response({'detail': 'Cannot assign an inactive user.'}, status=status.HTTP_400_BAD_REQUEST)

            if new_assignee.role not in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]:
                return Response(
                    {'detail': 'Only IT staff members (IT Support, IT Admin, Super Admin) can be assigned to tickets.'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            new_assignee = None

        ticket.assigned_to = new_assignee
        if new_assignee and ticket.status == TicketStatus.NEW:
            ticket.status = TicketStatus.OPEN
        ticket.updated_by = request.user
        ticket.save(update_fields=['assigned_to', 'status', 'updated_by', 'updated_at'])

        services.record_assignment(ticket, request.user, old_assignee, new_assignee)
        services.notify_ticket_assigned(ticket)

        logger.info(
            "Ticket %s %s: %s → %s by %s",
            ticket.ticket_number,
            'assigned' if old_assignee is None else ('unassigned' if new_assignee is None else 'reassigned'),
            old_assignee.email if old_assignee else 'Unassigned',
            new_assignee.email if new_assignee else 'Unassigned',
            request.user.email,
        )

        return Response(TicketDetailSerializer(ticket, context={'request': request}).data)


class TechniciansListView(APIView):
    """
    GET /api/v1/tickets/technicians/ — list eligible IT technicians with workload count.
    Accessible to IT Staff (IT Support, IT Admin, Super Admin).
    """
    permission_classes = [IsAuthenticated, IsITStaff]

    def get(self, request):
        from apps.accounts.models import User
        from django.db.models import Count, Q

        open_statuses = [
            TicketStatus.NEW,
            TicketStatus.OPEN,
            TicketStatus.IN_PROGRESS,
            TicketStatus.WAITING_FOR_USER,
            TicketStatus.WAITING_FOR_VENDOR,
        ]

        technicians = (
            User.objects.filter(
                is_active=True,
                role__in=[Role.IT_SUPPORT, Role.IT_ADMIN],
            )
            .annotate(
                open_tickets_count=Count(
                    'tickets_assigned',
                    filter=Q(tickets_assigned__status__in=open_statuses),
                    distinct=True,
                )
            )
            .order_by('first_name', 'last_name', 'id')
            .distinct()
        )


        data = [
            {
                'id': tech.id,
                'email': tech.email,
                'full_name': tech.full_name,
                'role': tech.role,
                'open_tickets_count': tech.open_tickets_count,
            }
            for tech in technicians
        ]
        return Response(data)



# ──────────────────────────────────────────────
# STATUS CHANGE ACTION
# ──────────────────────────────────────────────

class ChangeStatusView(APIView):
    """POST /api/v1/tickets/{id}/status/ — change ticket status."""
    permission_classes = [IsAuthenticated, IsITStaff]

    def post(self, request, pk):
        ticket = get_object_or_404(Ticket, pk=pk)
        serializer = ChangeStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        old_status = ticket.status
        new_status = serializer.validated_data['status']

        if old_status == new_status:
            return Response({'detail': 'Ticket already has this status.'}, status=400)

        # Handle special timestamps
        if new_status == TicketStatus.RESOLVED:
            ticket.resolved_at = timezone.now()
        elif new_status == TicketStatus.CLOSED:
            ticket.closed_at = timezone.now()
        elif new_status in [TicketStatus.OPEN, TicketStatus.IN_PROGRESS]:
            # Reopening
            if old_status in [TicketStatus.RESOLVED, TicketStatus.CLOSED]:
                services.record_reopened(ticket, request.user)

        ticket.status = new_status
        ticket.updated_by = request.user
        ticket.save(update_fields=['status', 'resolved_at', 'closed_at', 'updated_by', 'updated_at'])

        services.record_status_change(ticket, request.user, old_status, new_status)
        services.notify_status_changed(ticket, old_status, actor=request.user)

        return Response(TicketDetailSerializer(ticket, context={'request': request}).data)


# ──────────────────────────────────────────────
# RESOLVE ACTION
# ──────────────────────────────────────────────

class ResolveTicketView(APIView):
    """POST /api/v1/tickets/{id}/resolve/ — resolve with summary."""
    permission_classes = [IsAuthenticated, IsITStaff]

    def post(self, request, pk):
        ticket = get_object_or_404(Ticket, pk=pk)
        serializer = ResolveTicketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        old_status = ticket.status
        ticket.status = TicketStatus.RESOLVED
        ticket.resolved_at = timezone.now()
        ticket.resolution_summary = serializer.validated_data['resolution_summary']
        ticket.updated_by = request.user
        ticket.save(update_fields=[
            'status', 'resolved_at', 'resolution_summary', 'updated_by', 'updated_at'
        ])

        services.record_status_change(ticket, request.user, old_status, TicketStatus.RESOLVED)
        services.record_resolved(ticket, request.user)
        services.notify_ticket_resolved(ticket, actor=request.user)

        return Response(TicketDetailSerializer(ticket, context={'request': request}).data)


# ──────────────────────────────────────────────
# CLOSE ACTION
# ──────────────────────────────────────────────

class CloseTicketView(APIView):
    """POST /api/v1/tickets/{id}/close/"""
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk):
        ticket = get_object_or_404(Ticket, pk=pk)
        if ticket.status not in [TicketStatus.RESOLVED]:
            return Response(
                {'detail': 'Only resolved tickets can be closed.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        old_status = ticket.status
        ticket.status = TicketStatus.CLOSED
        ticket.closed_at = timezone.now()
        ticket.updated_by = request.user
        ticket.save(update_fields=['status', 'closed_at', 'updated_by', 'updated_at'])

        services.record_status_change(ticket, request.user, old_status, TicketStatus.CLOSED)
        services.record_closed(ticket, request.user)
        services.notify_ticket_closed(ticket, actor=request.user)

        return Response(TicketDetailSerializer(ticket, context={'request': request}).data)



# ──────────────────────────────────────────────
# COMMENTS
# ──────────────────────────────────────────────

class TicketCommentListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/v1/tickets/{id}/comments/ — list comments (employees see only public)
    POST /api/v1/tickets/{id}/comments/ — add comment
    """
    permission_classes = [IsAuthenticated]

    def get_ticket(self):
        ticket = get_object_or_404(Ticket, pk=self.kwargs['pk'])
        # Employees can only access their own ticket's comments
        user = self.request.user
        if user.role == Role.EMPLOYEE and ticket.requester != user:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('You do not have access to this ticket.')
        return ticket

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return TicketCommentCreateSerializer
        return TicketCommentSerializer

    def get_queryset(self):
        ticket = self.get_ticket()
        qs = ticket.comments.select_related('author')
        # !! Critical: employees NEVER see internal notes — enforced at backend !!
        if self.request.user.role == Role.EMPLOYEE:
            qs = qs.filter(comment_type=CommentType.PUBLIC)
        return qs

    def perform_create(self, serializer):
        ticket = self.get_ticket()
        comment = serializer.save(ticket=ticket, author=self.request.user)
        services.record_comment_added(ticket, self.request.user, comment.comment_type)
        services.notify_comment_added(ticket, comment)


# ──────────────────────────────────────────────
# HISTORY
# ──────────────────────────────────────────────

class TicketHistoryView(generics.ListAPIView):
    """GET /api/v1/tickets/{id}/history/ — activity log."""
    serializer_class = TicketHistorySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        ticket = get_object_or_404(Ticket, pk=self.kwargs['pk'])
        user = self.request.user
        if user.role == Role.EMPLOYEE and ticket.requester != user:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('You do not have access to this ticket.')
        return ticket.history.select_related('actor').all()


# ──────────────────────────────────────────────
# ATTACHMENTS
# ──────────────────────────────────────────────

class TicketAttachmentListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/v1/tickets/{id}/attachments/
    POST /api/v1/tickets/{id}/attachments/ — upload file
    """
    serializer_class = TicketAttachmentSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    pagination_class = None


    def get_ticket(self):
        ticket = get_object_or_404(Ticket, pk=self.kwargs['pk'])
        user = self.request.user
        if user.role == Role.EMPLOYEE and ticket.requester != user:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('You do not have access to this ticket.')
        return ticket

    def get_queryset(self):
        ticket = self.get_ticket()
        return ticket.attachments.select_related('uploaded_by')

    def perform_create(self, serializer):
        ticket = self.get_ticket()
        file = self.request.FILES.get('file')
        attachment = serializer.save(
            ticket=ticket,
            uploaded_by=self.request.user,
            original_filename=file.name,
            file_size=file.size,
            content_type=file.content_type or '',
        )
        services.record_attachment_added(ticket, self.request.user, file.name)


class TicketAttachmentDownloadView(APIView):
    """GET /api/v1/tickets/{id}/attachments/{att_id}/ — serve attachment to authorized users."""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk, att_id):
        ticket = get_object_or_404(Ticket, pk=pk)
        user = request.user
        # Authorization check: employee can only access their own ticket attachments
        if user.role == Role.EMPLOYEE and ticket.requester != user:
            logger.warning(
                "Unauthorized attachment download attempt by %s for ticket %s",
                user.email, ticket.ticket_number
            )
            return Response(
                {'detail': 'You do not have permission to download attachments for this ticket.'},
                status=status.HTTP_403_FORBIDDEN
            )

        attachment = get_object_or_404(TicketAttachment, pk=att_id, ticket=ticket)
        from django.http import FileResponse
        try:
            return FileResponse(
                attachment.file.open('rb'),
                filename=attachment.original_filename,
                as_attachment=True,
                content_type=attachment.content_type or 'application/octet-stream',
            )
        except Exception as e:
            logger.error("Failed to read attachment file %s: %s", attachment.id, str(e))
            return Response(
                {'detail': 'Attachment file could not be read or does not exist.'},
                status=status.HTTP_404_NOT_FOUND
            )


class TicketVendorSupportView(APIView):
    """
    PATCH /api/v1/tickets/{id}/vendor-support/
    Update external vendor reference, external case number, and vendor notes.
    Accessible to IT Support, IT Admin, and Super Admin.
    """
    permission_classes = [IsAuthenticated, IsITStaff]

    def patch(self, request, pk):
        ticket = get_object_or_404(Ticket, pk=pk)
        serializer = TicketVendorSupportSerializer(ticket, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated_ticket = serializer.save()

        # If set_status_waiting is passed as True, transition ticket status to waiting_for_vendor
        if request.data.get('set_waiting_for_vendor') and updated_ticket.vendor:
            if updated_ticket.status not in [TicketStatus.RESOLVED, TicketStatus.CLOSED, TicketStatus.CANCELLED]:
                old_status = updated_ticket.status
                updated_ticket.status = TicketStatus.WAITING_FOR_VENDOR
                updated_ticket.save(update_fields=['status', 'updated_at'])
                services.record_status_change(updated_ticket, request.user, old_status, TicketStatus.WAITING_FOR_VENDOR)

        vendor_name = updated_ticket.vendor.name if updated_ticket.vendor else 'None'
        record_audit(
            actor=request.user,
            action='Vendor Support Updated',
            target_type='Ticket',
            target_id=ticket.ticket_number,
            description=f'Updated vendor reference to {vendor_name} (Case: {updated_ticket.vendor_case_number or "None"})',
        )

        return Response(TicketDetailSerializer(updated_ticket, context={'request': request}).data)


