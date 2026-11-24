from rest_framework import serializers
from apps.accounts.models import User, Role
from apps.employees.models import Employee, Department
from apps.tickets.models import Ticket
from apps.assets.models import Asset
from apps.software.models import Software
from apps.procurement.models import ProcurementRequest
from .models import (
    ServiceRequest,
    ServiceRequestComment,
    ServiceRequestAttachment,
    RequestType,
    RequestPriority,
    RequestStatus,
    CommentType,
)


class UserBasicSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'full_name', 'role']


class ServiceRequestCommentSerializer(serializers.ModelSerializer):
    author = UserBasicSerializer(read_only=True)

    class Meta:
        model = ServiceRequestComment
        fields = [
            'id',
            'service_request',
            'author',
            'comment_type',
            'message',
            'created_at',
        ]
        read_only_fields = ['id', 'author', 'created_at']


class ServiceRequestAttachmentSerializer(serializers.ModelSerializer):
    uploaded_by = UserBasicSerializer(read_only=True)
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = ServiceRequestAttachment
        fields = [
            'id',
            'service_request',
            'uploaded_by',
            'file',
            'file_url',
            'original_filename',
            'file_size',
            'content_type',
            'created_at',
        ]
        read_only_fields = ['id', 'uploaded_by', 'file_size', 'content_type', 'created_at']

    def get_file_url(self, obj):
        if obj.file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.file.url)
            return obj.file.url
        return None


class LinkedTicketSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ticket
        fields = ['id', 'ticket_number', 'subject', 'status', 'priority']



class LinkedAssetSerializer(serializers.ModelSerializer):
    type_name = serializers.CharField(source='asset_type.name', read_only=True)

    class Meta:
        model = Asset
        fields = ['id', 'asset_tag', 'model', 'serial_number', 'status', 'type_name']


class LinkedSoftwareSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='get_category_display', read_only=True)

    class Meta:
        model = Software
        fields = ['id', 'software_id', 'name', 'version', 'status', 'category_name']



class LinkedProcurementSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProcurementRequest
        fields = ['id', 'request_id', 'item_name', 'status', 'estimated_total_cost']


class ServiceRequestListSerializer(serializers.ModelSerializer):
    requester = UserBasicSerializer(read_only=True)
    requester_name = serializers.CharField(source='requester.full_name', read_only=True)
    requester_email = serializers.CharField(source='requester.email', read_only=True)
    requested_for_name = serializers.CharField(source='requested_for.full_name', read_only=True, default='')
    department_name = serializers.CharField(source='department.name', read_only=True, default='')
    assigned_to_name = serializers.CharField(source='assigned_to.full_name', read_only=True, default='')
    assigned_to = UserBasicSerializer(read_only=True)
    request_type_display = serializers.CharField(source='get_request_type_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.full_name', read_only=True, default='')

    class Meta:
        model = ServiceRequest
        fields = [
            'id',
            'request_id',
            'requester',
            'requester_name',
            'requester_email',
            'requested_for',
            'requested_for_name',
            'department',
            'department_name',
            'request_type',
            'request_type_display',
            'subject',
            'priority',
            'priority_display',
            'status',
            'status_display',
            'assigned_to',
            'assigned_to_name',
            'approval_required',
            'approved_by',
            'approved_by_name',
            'is_overdue',
            'required_by_date',
            'created_at',
            'updated_at',
        ]


class ServiceRequestDetailSerializer(serializers.ModelSerializer):
    requester = UserBasicSerializer(read_only=True)
    requested_for = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    assigned_to = UserBasicSerializer(read_only=True)
    approved_by = UserBasicSerializer(read_only=True)
    rejected_by = UserBasicSerializer(read_only=True)
    completed_by = UserBasicSerializer(read_only=True)

    request_type_display = serializers.CharField(source='get_request_type_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    linked_ticket = LinkedTicketSerializer(read_only=True)
    linked_asset = LinkedAssetSerializer(read_only=True)
    linked_software = LinkedSoftwareSerializer(read_only=True)
    linked_procurement = LinkedProcurementSerializer(read_only=True)

    comments = serializers.SerializerMethodField()
    attachments = ServiceRequestAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = ServiceRequest
        fields = [
            'id',
            'request_id',
            'requester',
            'requested_for',
            'department',
            'request_type',
            'request_type_display',
            'subject',
            'description',
            'priority',
            'priority_display',
            'business_justification',
            'required_by_date',
            'status',
            'status_display',
            'assigned_to',
            'assigned_date',
            'approval_required',
            'approved_by',
            'approved_date',
            'approval_comment',
            'rejected_by',
            'rejected_date',
            'rejection_reason',
            'completed_by',
            'completed_date',
            'cancelled_date',
            'cancellation_reason',
            'notes',
            'linked_ticket',
            'linked_asset',
            'linked_software',
            'linked_procurement',
            'is_overdue',
            'comments',
            'attachments',
            'created_at',
            'updated_at',
        ]

    def get_requested_for(self, obj):
        if obj.requested_for:
            return {
                'id': obj.requested_for.id,
                'full_name': obj.requested_for.full_name,
                'email': obj.requested_for.email,
                'job_title': obj.requested_for.job_title,
            }
        return None

    def get_department(self, obj):
        if obj.department:
            return {
                'id': obj.department.id,
                'name': obj.department.name,
            }
        return None

    def get_comments(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        comments_qs = obj.comments.all()

        # If user is a normal employee, hide internal notes
        if user and user.role == Role.EMPLOYEE:
            comments_qs = comments_qs.filter(comment_type=CommentType.PUBLIC)

        return ServiceRequestCommentSerializer(comments_qs, many=True, context=self.context).data


class ServiceRequestCreateSerializer(serializers.ModelSerializer):
    requested_for_id = serializers.IntegerField(required=False, allow_null=True)

    class Meta:
        model = ServiceRequest
        fields = [
            'request_type',
            'subject',
            'description',
            'priority',
            'business_justification',
            'required_by_date',
            'requested_for_id',
        ]

    def validate_subject(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Subject cannot be empty.")
        return value.strip()

    def validate_description(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Description cannot be empty.")
        return value.strip()
