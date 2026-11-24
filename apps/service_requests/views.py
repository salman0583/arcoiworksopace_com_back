import logging
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination

from .models import (
    ServiceRequest,
    ServiceRequestComment,
    ServiceRequestAttachment,
    RequestType,
    RequestPriority,
    RequestStatus,
    CommentType,
)
from .serializers import (
    ServiceRequestListSerializer,
    ServiceRequestDetailSerializer,
    ServiceRequestCreateSerializer,
    ServiceRequestCommentSerializer,
    ServiceRequestAttachmentSerializer,
)
from .permissions import (
    CanViewServiceRequest,
    CanManageServiceRequest,
    CanWorkOnServiceRequest,
)
from apps.accounts.models import Role, User
from apps.employees.models import Employee
from apps.tickets.models import Ticket
from apps.assets.models import Asset
from apps.software.models import Software
from apps.procurement.models import ProcurementRequest
from apps.core.services import record_audit, create_notification

logger = logging.getLogger('apps.service_requests')


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


def get_user_service_request_queryset(user):
    """
    Employees only see service requests they requested or were requested for them.
    IT Support, IT Admin, Super Admin can see all service requests.
    """
    qs = ServiceRequest.objects.select_related(
        'requester',
        'requested_for',
        'department',
        'assigned_to',
        'approved_by',
        'rejected_by',
        'completed_by',
        'linked_ticket',
        'linked_asset',
        'linked_software',
        'linked_procurement',
    ).prefetch_related('comments', 'attachments')

    if user.role == Role.EMPLOYEE:
        return qs.filter(Q(requester=user) | Q(requested_for__user=user))
    return qs


def get_service_request_or_none(pk, user=None):
    """
    Finds ServiceRequest by numeric pk OR human-readable request_id (e.g. SR-2026-0001).
    Applies user permission scoping if user is provided.
    """
    if user:
        qs = get_user_service_request_queryset(user)
    else:
        qs = ServiceRequest.objects.all()

    try:
        if str(pk).isdigit():
            return qs.get(pk=int(pk))
        return qs.get(request_id__iexact=str(pk).strip())
    except (ServiceRequest.DoesNotExist, ValueError):
        return None


class ServiceRequestListView(APIView):

    """
    GET /api/v1/service-requests/ — List service requests with search & filters.
    POST /api/v1/service-requests/ — Create a new service request.
    """
    permission_classes = [IsAuthenticated, CanViewServiceRequest]
    pagination_class = StandardPagination

    def get(self, request):
        qs = get_user_service_request_queryset(request.user)

        # Filters
        search = request.query_params.get('search')
        if search:
            search = search.strip()
            qs = qs.filter(
                Q(request_id__icontains=search) |
                Q(subject__icontains=search) |
                Q(description__icontains=search) |
                Q(requester__first_name__icontains=search) |
                Q(requester__last_name__icontains=search) |
                Q(requester__email__icontains=search)
            )

        status_param = request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)

        type_param = request.query_params.get('request_type')
        if type_param:
            qs = qs.filter(request_type=type_param)

        priority_param = request.query_params.get('priority')
        if priority_param:
            qs = qs.filter(priority=priority_param)

        assigned_param = request.query_params.get('assigned_to')
        if assigned_param:
            if assigned_param == 'unassigned':
                qs = qs.filter(assigned_to__isnull=True)
            else:
                qs = qs.filter(assigned_to_id=assigned_param)

        approval_param = request.query_params.get('approval_required')
        if approval_param in ['true', '1']:
            qs = qs.filter(approval_required=True)

        overdue_param = request.query_params.get('overdue')
        if overdue_param in ['true', '1']:
            today = timezone.now().date()
            qs = qs.filter(
                required_by_date__lt=today
            ).exclude(
                status__in=[RequestStatus.COMPLETED, RequestStatus.CANCELLED, RequestStatus.REJECTED]
            )

        start_date = request.query_params.get('start_date')
        if start_date:
            qs = qs.filter(created_at__date__gte=start_date)

        end_date = request.query_params.get('end_date')
        if end_date:
            qs = qs.filter(created_at__date__lte=end_date)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        serializer = ServiceRequestListSerializer(page, many=True, context={'request': request})
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        serializer = ServiceRequestCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        requested_for_id = data.pop('requested_for_id', None)

        requested_for = None
        department = None

        if requested_for_id:
            try:
                requested_for = Employee.objects.get(id=requested_for_id)
                department = requested_for.department
            except Employee.DoesNotExist:
                pass

        if not requested_for and hasattr(request.user, 'employee_profile'):
            requested_for = request.user.employee_profile
            department = requested_for.department

        service_request = ServiceRequest.objects.create(
            requester=request.user,
            requested_for=requested_for,
            department=department,
            **data
        )

        record_audit(
            actor=request.user,
            action='Service Request Created',
            target_type='ServiceRequest',
            target_id=service_request.request_id,
            description=f'Created request "{service_request.subject}" ({service_request.get_request_type_display()})',
        )

        # In-app notifications
        create_notification(
            recipient=request.user,
            title=f'Service Request Submitted: {service_request.request_id}',
            message=f'Your request "{service_request.subject}" has been received and is currently under review.',
        )

        it_admins = User.objects.filter(role__in=[Role.IT_ADMIN, Role.SUPER_ADMIN], is_active=True)
        for admin_user in it_admins:
            if admin_user != request.user:
                create_notification(
                    recipient=admin_user,
                    title=f'New Service Request: {service_request.request_id}',
                    message=f'{request.user.full_name} submitted a new {service_request.get_request_type_display()} request: "{service_request.subject}".',
                )

        detail_serializer = ServiceRequestDetailSerializer(service_request, context={'request': request})
        return Response(detail_serializer.data, status=status.HTTP_201_CREATED)


class ServiceRequestStatsView(APIView):
    """
    GET /api/v1/service-requests/stats/ — KPI metrics for summary filter cards.
    """
    permission_classes = [IsAuthenticated, CanViewServiceRequest]

    def get(self, request):
        qs = get_user_service_request_queryset(request.user)
        today = timezone.now().date()

        pending_approval = qs.filter(status__in=[RequestStatus.UNDER_REVIEW, RequestStatus.PENDING_APPROVAL]).count()
        submitted = qs.filter(status=RequestStatus.SUBMITTED).count()
        in_progress = qs.filter(status=RequestStatus.IN_PROGRESS).count()
        waiting_for_user = qs.filter(status=RequestStatus.WAITING_FOR_USER).count()
        completed = qs.filter(status=RequestStatus.COMPLETED).count()
        overdue = qs.filter(
            required_by_date__lt=today
        ).exclude(
            status__in=[RequestStatus.COMPLETED, RequestStatus.CANCELLED, RequestStatus.REJECTED]
        ).count()
        total = qs.count()

        return Response({
            'total': total,
            'pending_approval': pending_approval,
            'submitted': submitted,
            'in_progress': in_progress,
            'waiting_for_user': waiting_for_user,
            'completed': completed,
            'overdue': overdue,
        })


class ServiceRequestDetailView(APIView):
    """
    GET /api/v1/service-requests/{id}/ — Full details of a service request.
    PATCH /api/v1/service-requests/{id}/ — Update details (admin / technician).
    """
    permission_classes = [IsAuthenticated, CanViewServiceRequest]

    def get_object(self, pk, user):
        return get_service_request_or_none(pk, user)


    def get(self, request, pk):
        sr = self.get_object(pk, request.user)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)

    def patch(self, request, pk):
        sr = self.get_object(pk, request.user)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        is_it_staff = request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]
        if not is_it_staff and sr.requester != request.user:
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        allowed_fields = ['subject', 'description', 'business_justification', 'required_by_date']
        if is_it_staff:
            allowed_fields += ['priority', 'request_type', 'notes', 'approval_required']

        for field in allowed_fields:
            if field in request.data:
                setattr(sr, field, request.data[field])

        sr.save()
        record_audit(
            actor=request.user,
            action='Service Request Updated',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Updated details on request {sr.request_id}',
        )
        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)


class ServiceRequestApproveView(APIView):
    """
    POST /api/v1/service-requests/{id}/approve/ — Approve service request (IT Admin/Super Admin).
    """
    permission_classes = [IsAuthenticated, CanManageServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        if sr.status in [RequestStatus.COMPLETED, RequestStatus.CANCELLED, RequestStatus.REJECTED]:
            return Response({'detail': f'Cannot approve request in status "{sr.status}".'}, status=status.HTTP_400_BAD_REQUEST)

        comment = request.data.get('comment', '').strip()
        sr.status = RequestStatus.APPROVED
        sr.approved_by = request.user
        sr.approved_date = timezone.now()
        sr.approval_comment = comment
        sr.save()

        record_audit(
            actor=request.user,
            action='Service Request Approved',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Approved request {sr.request_id}. Comment: {comment or "None"}',
        )

        create_notification(
            recipient=sr.requester,
            title=f'Service Request Approved: {sr.request_id}',
            message=f'Your request "{sr.subject}" has been approved by {request.user.full_name}.',
        )

        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)


class ServiceRequestRejectView(APIView):
    """
    POST /api/v1/service-requests/{id}/reject/ — Reject service request with reason.
    """
    permission_classes = [IsAuthenticated, CanManageServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        if sr.status in [RequestStatus.COMPLETED, RequestStatus.CANCELLED]:
            return Response({'detail': f'Cannot reject request in status "{sr.status}".'}, status=status.HTTP_400_BAD_REQUEST)

        reason = request.data.get('reason', '').strip()
        if not reason:
            return Response({'reason': ['Rejection reason is required.']}, status=status.HTTP_400_BAD_REQUEST)

        sr.status = RequestStatus.REJECTED
        sr.rejected_by = request.user
        sr.rejected_date = timezone.now()
        sr.rejection_reason = reason
        sr.save()

        record_audit(
            actor=request.user,
            action='Service Request Rejected',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Rejected request {sr.request_id}. Reason: {reason}',
        )

        create_notification(
            recipient=sr.requester,
            title=f'Service Request Rejected: {sr.request_id}',
            message=f'Your request "{sr.subject}" was rejected by {request.user.full_name}. Reason: {reason}',
        )

        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)


class ServiceRequestAssignView(APIView):
    """
    POST /api/v1/service-requests/{id}/assign/ — Assign / reassign request to technician.
    """
    permission_classes = [IsAuthenticated, CanManageServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)


        assigned_to_id = request.data.get('assigned_to')
        if assigned_to_id is None or assigned_to_id == 0 or assigned_to_id == '' or assigned_to_id == '0':
            prev_assignee = sr.assigned_to
            sr.assigned_to = None
            sr.assigned_date = None
            sr.save()
            record_audit(
                actor=request.user,
                action='Service Request Unassigned',
                target_type='ServiceRequest',
                target_id=sr.request_id,
                description=f'Unassigned technician from {sr.request_id}' + (f' (previously {prev_assignee.full_name})' if prev_assignee else ''),
            )
            serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
            return Response(serializer.data)

        try:
            assignee = User.objects.get(pk=assigned_to_id, is_active=True)
            if assignee.role not in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]:
                return Response({'assigned_to': ['Assigned user must be IT staff.']}, status=status.HTTP_400_BAD_REQUEST)
        except User.DoesNotExist:
            return Response({'assigned_to': ['User not found.']}, status=status.HTTP_400_BAD_REQUEST)

        prev_assignee = sr.assigned_to
        sr.assigned_to = assignee
        sr.assigned_date = timezone.now()

        # If previously approved or submitted (and no approval required), move to in_progress
        if sr.status in [RequestStatus.APPROVED, RequestStatus.SUBMITTED]:
            sr.status = RequestStatus.IN_PROGRESS

        sr.save()

        action_name = 'Service Request Reassigned' if prev_assignee else 'Service Request Assigned'
        desc = f'{action_name} {sr.request_id} to {assignee.full_name}'
        if prev_assignee:
            desc += f' (previously {prev_assignee.full_name})'

        record_audit(
            actor=request.user,
            action=action_name,
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=desc,
        )

        # Notify assignee
        if assignee != request.user:
            create_notification(
                recipient=assignee,
                title=f'Service Request Assigned: {sr.request_id}',
                message=f'You have been assigned to service request "{sr.subject}".',
            )

        # Notify requester
        create_notification(
            recipient=sr.requester,
            title=f'Service Request Update: {sr.request_id}',
            message=f'Your request "{sr.subject}" is now assigned to {assignee.full_name}.',
        )

        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)


class ServiceRequestStatusView(APIView):
    """
    POST /api/v1/service-requests/{id}/status/ — Transition status.
    """
    permission_classes = [IsAuthenticated, CanWorkOnServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        target_status = request.data.get('status')
        valid_statuses = [
            RequestStatus.SUBMITTED,
            RequestStatus.UNDER_REVIEW,
            RequestStatus.PENDING_APPROVAL,
            RequestStatus.IN_PROGRESS,
            RequestStatus.WAITING_FOR_USER,
            RequestStatus.COMPLETED,
            RequestStatus.CANCELLED,
        ]
        if target_status not in valid_statuses:
            return Response({'status': [f'Invalid status. Allowed: {valid_statuses}']}, status=status.HTTP_400_BAD_REQUEST)

        old_status = sr.status
        sr.status = target_status
        if target_status == RequestStatus.COMPLETED:
            sr.completed_by = request.user
            sr.completed_date = timezone.now()
        elif target_status == RequestStatus.CANCELLED:
            sr.cancelled_date = timezone.now()

        sr.save()

        record_audit(
            actor=request.user,
            action='Service Request Status Changed',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Status changed from {old_status} to {target_status} on {sr.request_id}',
        )

        if target_status == RequestStatus.WAITING_FOR_USER:
            create_notification(
                recipient=sr.requester,
                title=f'Action Required: {sr.request_id}',
                message=f'IT needs more information on your service request "{sr.subject}". Please view and respond.',
            )

        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)


class ServiceRequestCompleteView(APIView):
    """
    POST /api/v1/service-requests/{id}/complete/ — Mark request completed with confirmation.
    """
    permission_classes = [IsAuthenticated, CanWorkOnServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        if sr.status in [RequestStatus.COMPLETED, RequestStatus.CANCELLED, RequestStatus.REJECTED]:
            return Response({'detail': f'Cannot complete request in status "{sr.status}".'}, status=status.HTTP_400_BAD_REQUEST)

        sr.status = RequestStatus.COMPLETED
        sr.completed_by = request.user
        sr.completed_date = timezone.now()
        sr.save(update_fields=['status', 'completed_by', 'completed_date', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Service Request Completed',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Marked service request {sr.request_id} as completed by {request.user.full_name}',
        )

        create_notification(
            recipient=sr.requester,
            title=f'Service Request Completed: {sr.request_id}',
            message=f'Your service request "{sr.subject}" has been successfully completed.',
        )

        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)


class ServiceRequestCancelView(APIView):
    """
    POST /api/v1/service-requests/{id}/cancel/ — Cancel service request with reason.
    """
    permission_classes = [IsAuthenticated, CanViewServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk, request.user)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        is_it_staff = request.user.role in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]

        # Employee can only cancel own requests and cannot cancel if completed/cancelled
        if not is_it_staff:
            if sr.requester != request.user:
                return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
            if sr.status in [RequestStatus.COMPLETED, RequestStatus.CANCELLED]:
                return Response({'detail': f'Cannot cancel request in status "{sr.status}".'}, status=status.HTTP_400_BAD_REQUEST)

        # If linked to active procurement or assigned asset, prevent silent cancellation
        if sr.linked_procurement and sr.linked_procurement.status not in ['cancelled', 'completed']:
            return Response({
                'detail': f'Cannot cancel request: an active Procurement order ({sr.linked_procurement.request_id}) is currently in progress.'
            }, status=status.HTTP_400_BAD_REQUEST)

        reason = request.data.get('reason', '').strip()
        sr.status = RequestStatus.CANCELLED
        sr.cancelled_date = timezone.now()
        sr.cancellation_reason = reason
        sr.save(update_fields=['status', 'cancelled_date', 'cancellation_reason', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Service Request Cancelled',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Cancelled request {sr.request_id}. Reason: {reason or "None"}',
        )

        # Notification
        if is_it_staff and sr.requester != request.user:
            create_notification(
                recipient=sr.requester,
                title=f'Service Request Cancelled: {sr.request_id}',
                message=f'Your request "{sr.subject}" has been cancelled by IT. Reason: {reason or "None"}',
            )

        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)


class ServiceRequestRespondView(APIView):
    """
    POST /api/v1/service-requests/{id}/respond/ — Employee response to waiting_for_user.
    """
    permission_classes = [IsAuthenticated, CanViewServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk, request.user)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)


        if sr.requester != request.user and request.user.role == Role.EMPLOYEE:
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        message = request.data.get('message', '').strip()
        if not message:
            return Response({'message': ['Response message cannot be empty.']}, status=status.HTTP_400_BAD_REQUEST)

        # Create public comment
        ServiceRequestComment.objects.create(
            service_request=sr,
            author=request.user,
            comment_type=CommentType.PUBLIC,
            message=message,
        )

        # Switch status back to in_progress
        sr.status = RequestStatus.IN_PROGRESS
        sr.save(update_fields=['status', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Service Request Responded',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'{request.user.full_name} provided requested information on {sr.request_id}',
        )

        # Notify assigned technician or IT admins
        recipients = []
        if sr.assigned_to and sr.assigned_to != request.user:
            recipients.append(sr.assigned_to)
        else:
            recipients = list(User.objects.filter(role__in=[Role.IT_ADMIN, Role.SUPER_ADMIN], is_active=True))

        for recipient in recipients:
            create_notification(
                recipient=recipient,
                title=f'User Responded: {sr.request_id}',
                message=f'{request.user.full_name} provided information for request "{sr.subject}": "{message[:80]}..."',
            )

        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)


class ServiceRequestCommentListView(APIView):
    """
    GET /api/v1/service-requests/{id}/comments/ — List comments for a request.
    POST /api/v1/service-requests/{id}/comments/ — Add public comment or internal note.
    """
    permission_classes = [IsAuthenticated, CanViewServiceRequest]

    def get(self, request, pk):
        sr = get_service_request_or_none(pk, request.user)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        comments = sr.comments.all()
        if request.user.role == Role.EMPLOYEE:
            comments = comments.filter(comment_type=CommentType.PUBLIC)

        serializer = ServiceRequestCommentSerializer(comments, many=True, context={'request': request})
        return Response(serializer.data)

    def post(self, request, pk):
        sr = get_service_request_or_none(pk, request.user)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        message = request.data.get('message', '').strip()
        if not message:
            return Response({'message': ['Message cannot be empty.']}, status=status.HTTP_400_BAD_REQUEST)

        comment_type = request.data.get('comment_type', CommentType.PUBLIC)
        # Normal employees can NEVER post internal notes
        if request.user.role == Role.EMPLOYEE:
            comment_type = CommentType.PUBLIC

        comment = ServiceRequestComment.objects.create(
            service_request=sr,
            author=request.user,
            comment_type=comment_type,
            message=message,
        )

        record_audit(
            actor=request.user,
            action='Service Request Comment Added',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Added {comment_type} comment to {sr.request_id}',
        )

        # Notify relevant party (only for public comments)
        if comment_type == CommentType.PUBLIC:
            if request.user == sr.requester:
                if sr.assigned_to:
                    create_notification(
                        recipient=sr.assigned_to,
                        title=f'New Comment: {sr.request_id}',
                        message=f'{request.user.full_name} commented on "{sr.subject}".',
                    )
            else:
                create_notification(
                    recipient=sr.requester,
                    title=f'New IT Comment: {sr.request_id}',
                    message=f'{request.user.full_name} commented on your request "{sr.subject}".',
                )

        serializer = ServiceRequestCommentSerializer(comment, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ServiceRequestAttachmentView(APIView):
    """
    POST /api/v1/service-requests/{id}/attachments/ — Upload file attachment.
    """
    permission_classes = [IsAuthenticated, CanViewServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk, request.user)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)

        file_obj = request.FILES.get('file')
        if not file_obj:
            return Response({'file': ['No file was submitted.']}, status=status.HTTP_400_BAD_REQUEST)

        # Check max size 10MB
        if file_obj.size > 10 * 1024 * 1024:
            return Response({'file': ['File size cannot exceed 10MB.']}, status=status.HTTP_400_BAD_REQUEST)

        attachment = ServiceRequestAttachment.objects.create(
            service_request=sr,
            uploaded_by=request.user,
            file=file_obj,
            original_filename=file_obj.name,
            file_size=file_obj.size,
            content_type=file_obj.content_type or '',
        )

        record_audit(
            actor=request.user,
            action='Service Request Attachment Added',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Uploaded attachment "{attachment.original_filename}" to {sr.request_id}',
        )

        serializer = ServiceRequestAttachmentSerializer(attachment, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ServiceRequestLinkView(APIView):
    """
    POST /api/v1/service-requests/{id}/link/ — Link/unlink Ticket, Asset, Software, Procurement.
    """
    permission_classes = [IsAuthenticated, CanWorkOnServiceRequest]

    def post(self, request, pk):
        sr = get_service_request_or_none(pk)
        if not sr:
            return Response({'detail': 'Service request not found.'}, status=status.HTTP_404_NOT_FOUND)


        # Link Ticket
        if 'ticket_id' in request.data:
            tid = request.data['ticket_id']
            if tid:
                try:
                    sr.linked_ticket = Ticket.objects.get(pk=tid)
                except Ticket.DoesNotExist:
                    return Response({'ticket_id': ['Ticket not found.']}, status=status.HTTP_400_BAD_REQUEST)
            else:
                sr.linked_ticket = None

        # Link Asset
        if 'asset_id' in request.data:
            aid = request.data['asset_id']
            if aid:
                try:
                    sr.linked_asset = Asset.objects.get(pk=aid)
                except Asset.DoesNotExist:
                    return Response({'asset_id': ['Asset not found.']}, status=status.HTTP_400_BAD_REQUEST)
            else:
                sr.linked_asset = None

        # Link Software
        if 'software_id' in request.data:
            swid = request.data['software_id']
            if swid:
                try:
                    sr.linked_software = Software.objects.get(pk=swid)
                except Software.DoesNotExist:
                    return Response({'software_id': ['Software not found.']}, status=status.HTTP_400_BAD_REQUEST)
            else:
                sr.linked_software = None

        # Link Procurement
        if 'procurement_id' in request.data:
            pid = request.data['procurement_id']
            if pid:
                try:
                    sr.linked_procurement = ProcurementRequest.objects.get(pk=pid)
                except ProcurementRequest.DoesNotExist:
                    return Response({'procurement_id': ['Procurement request not found.']}, status=status.HTTP_400_BAD_REQUEST)
            else:
                sr.linked_procurement = None

        sr.save()
        record_audit(
            actor=request.user,
            action='Service Request Cross-Module Link',
            target_type='ServiceRequest',
            target_id=sr.request_id,
            description=f'Updated cross-module fulfillment links on {sr.request_id}',
        )

        serializer = ServiceRequestDetailSerializer(sr, context={'request': request})
        return Response(serializer.data)
