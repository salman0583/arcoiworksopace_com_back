from rest_framework import serializers
from django.utils import timezone
from .models import (
    Ticket, TicketCategory, TicketSubcategory,
    TicketComment, TicketHistory, TicketAttachment,
    CommentType, TicketStatus, ALLOWED_EXTENSIONS, MAX_UPLOAD_SIZE_MB,
)
from apps.accounts.serializers import UserSerializer
from apps.vendors.models import Vendor



# ──────────────────────────────────────────────
# CATEGORY
# ──────────────────────────────────────────────

class TicketSubcategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketSubcategory
        fields = ['id', 'name', 'is_active']


class TicketCategorySerializer(serializers.ModelSerializer):
    subcategories = TicketSubcategorySerializer(many=True, read_only=True)

    class Meta:
        model = TicketCategory
        fields = ['id', 'name', 'description', 'is_active', 'subcategories']


# ──────────────────────────────────────────────
# TICKET — LIST (lightweight, for tables)
# ──────────────────────────────────────────────

class TicketListSerializer(serializers.ModelSerializer):
    requester_name = serializers.CharField(source='requester.full_name', read_only=True)
    requester_email = serializers.EmailField(source='requester.email', read_only=True)
    assigned_to_name = serializers.SerializerMethodField()
    assigned_to_id = serializers.IntegerField(source='assigned_to.id', read_only=True, allow_null=True)
    category_name = serializers.CharField(source='category.name', read_only=True, allow_null=True)
    department_name = serializers.CharField(source='department.name', read_only=True, allow_null=True)
    is_overdue = serializers.BooleanField(read_only=True)
    asset_id = serializers.IntegerField(source='asset.id', read_only=True, allow_null=True)
    asset_tag = serializers.CharField(source='asset.asset_tag', read_only=True, allow_null=True)
    asset_name = serializers.CharField(source='asset.name', read_only=True, allow_null=True)
    software_id = serializers.IntegerField(source='software.id', read_only=True, allow_null=True)
    software_name = serializers.CharField(source='software.name', read_only=True, allow_null=True)
    vendor_id = serializers.IntegerField(source='vendor.id', read_only=True, allow_null=True)
    vendor_name = serializers.CharField(source='vendor.name', read_only=True, allow_null=True)
    vendor_case_number = serializers.CharField(read_only=True)

    class Meta:
        model = Ticket
        fields = [
            'id', 'ticket_number', 'subject', 'priority', 'status',
            'requester_name', 'requester_email', 'department_name',
            'category_name', 'assigned_to_name', 'assigned_to_id',
            'asset_id', 'asset_tag', 'asset_name',
            'software_id', 'software_name',
            'vendor_id', 'vendor_name', 'vendor_case_number',
            'created_at', 'updated_at', 'due_date', 'is_overdue',
        ]





    def get_assigned_to_name(self, obj):
        if obj.assigned_to:
            return obj.assigned_to.full_name
        return None


# ──────────────────────────────────────────────
# TICKET — DETAIL (full, for ticket page)
# ──────────────────────────────────────────────

class TicketDetailSerializer(serializers.ModelSerializer):
    requester = UserSerializer(read_only=True)
    assigned_to = UserSerializer(read_only=True)
    category = TicketCategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        source='category',
        queryset=TicketCategory.objects.filter(is_active=True),
        write_only=True, required=False, allow_null=True,
    )
    subcategory = TicketSubcategorySerializer(read_only=True)
    subcategory_id = serializers.PrimaryKeyRelatedField(
        source='subcategory',
        queryset=TicketSubcategory.objects.filter(is_active=True),
        write_only=True, required=False, allow_null=True,
    )
    assigned_to_id = serializers.IntegerField(
        write_only=True, required=False, allow_null=True,
    )
    department_name = serializers.CharField(source='department.name', read_only=True, allow_null=True)
    is_overdue = serializers.BooleanField(read_only=True)
    attachment_count = serializers.SerializerMethodField()
    asset = serializers.SerializerMethodField()
    software = serializers.SerializerMethodField()
    vendor = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            'id', 'ticket_number', 'subject', 'description',
            'requester', 'department', 'department_name',
            'category', 'category_id', 'subcategory', 'subcategory_id',
            'priority', 'status',
            'assigned_to', 'assigned_to_id',
            'asset', 'software',
            'vendor', 'vendor_case_number', 'vendor_notes',
            'created_at', 'updated_at', 'due_date',
            'resolved_at', 'closed_at', 'resolution_summary',
            'is_overdue', 'attachment_count',
        ]
        read_only_fields = ['ticket_number', 'created_at', 'updated_at', 'requester']

    def get_attachment_count(self, obj):
        return obj.attachments.count()

    def get_asset(self, obj):
        if not obj.asset:
            return None
        a = obj.asset
        return {
            'id': a.id,
            'asset_tag': a.asset_tag,
            'name': a.name,
            'asset_type_name': a.asset_type.name if a.asset_type else None,
            'manufacturer': a.manufacturer,
            'model': a.model,
            'serial_number': a.serial_number,
            'status': a.status,
            'condition': a.condition,
            'location': a.location,
            'warranty_status': a.warranty_status,
        }

    def get_software(self, obj):
        if not obj.software:
            return None
        s = obj.software
        return {
            'id': s.id,
            'software_id': s.software_id,
            'name': s.name,
            'publisher': s.publisher,
            'version': s.version,
            'category': s.category,
            'status': s.status,
        }

    def get_vendor(self, obj):
        if not obj.vendor:
            return None
        v = obj.vendor
        return {
            'id': v.id,
            'vendor_id': v.vendor_id,
            'name': v.name,
            'vendor_type': v.vendor_type,
            'support_email': v.support_email,
            'support_phone': v.support_phone,
            'primary_contact_name': v.primary_contact_name,
            'primary_contact_phone': v.primary_contact_phone,
        }


class TicketVendorSupportSerializer(serializers.ModelSerializer):
    vendor_id = serializers.PrimaryKeyRelatedField(
        source='vendor',
        queryset=Vendor.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Ticket
        fields = ['vendor_id', 'vendor_case_number', 'vendor_notes']



# ──────────────────────────────────────────────
# TICKET — CREATE
# ──────────────────────────────────────────────

class TicketCreateSerializer(serializers.ModelSerializer):
    description = serializers.CharField(min_length=10, error_messages={'min_length': 'Description must be at least 10 characters long.'})
    category_id = serializers.PrimaryKeyRelatedField(
        source='category',
        queryset=TicketCategory.objects.filter(is_active=True),
        required=False, allow_null=True,
    )
    subcategory_id = serializers.PrimaryKeyRelatedField(
        source='subcategory',
        queryset=TicketSubcategory.objects.filter(is_active=True),
        required=False, allow_null=True,
    )
    asset_id = serializers.IntegerField(required=False, allow_null=True)
    software_id = serializers.IntegerField(required=False, allow_null=True)
    vendor_id = serializers.IntegerField(required=False, allow_null=True)
    vendor_case_number = serializers.CharField(required=False, allow_blank=True, default='')
    vendor_notes = serializers.CharField(required=False, allow_blank=True, default='')

    class Meta:
        model = Ticket
        fields = [
            'subject', 'description', 'priority',
            'category_id', 'subcategory_id', 'asset_id', 'software_id',
            'vendor_id', 'vendor_case_number', 'vendor_notes',
        ]


    def validate_asset_id(self, value):
        if not value:
            return None
        from apps.assets.models import Asset
        try:
            asset = Asset.objects.select_related('assigned_to', 'assigned_to__user').get(pk=value)
        except Asset.DoesNotExist:
            raise serializers.ValidationError('Selected asset does not exist.')

        user = self.context['request'].user
        if user.role == 'employee':
            if not asset.assigned_to or (asset.assigned_to.user != user and asset.assigned_to.email != user.email):
                raise serializers.ValidationError('You can only link assets currently assigned to you.')
        return value

    def validate_software_id(self, value):
        if not value:
            return None
        from apps.software.models import Software
        if not Software.objects.filter(pk=value).exists():
            raise serializers.ValidationError('Selected software does not exist.')
        return value

    def create(self, validated_data):
        request = self.context['request']
        user = request.user

        asset = None
        asset_id = validated_data.pop('asset_id', None)
        if asset_id:
            from apps.assets.models import Asset
            asset = Asset.objects.filter(pk=asset_id).first()

        software = None
        software_id = validated_data.pop('software_id', None)
        if software_id:
            from apps.software.models import Software
            software = Software.objects.filter(pk=software_id).first()

        vendor = None
        vendor_id = validated_data.pop('vendor_id', None)
        if vendor_id:
            vendor = Vendor.objects.filter(pk=vendor_id).first()

        # Auto-fill requester and department from user's employee profile
        department = None
        try:
            if hasattr(user, 'employee_profile') and user.employee_profile:
                department = user.employee_profile.department
        except Exception:
            pass

        ticket = Ticket.objects.create(
            requester=user,
            created_by=user,
            updated_by=user,
            department=department,
            asset=asset,
            software=software,
            vendor=vendor,
            **validated_data,
        )
        return ticket





# ──────────────────────────────────────────────
# COMMENT
# ──────────────────────────────────────────────

class TicketCommentSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source='author.full_name', read_only=True)
    author_role = serializers.CharField(source='author.role', read_only=True)

    class Meta:
        model = TicketComment
        fields = [
            'id', 'ticket', 'author', 'author_name', 'author_role',
            'comment_type', 'message', 'created_at', 'updated_at',
        ]
        read_only_fields = ['author', 'ticket', 'created_at', 'updated_at']

    def validate_comment_type(self, value):
        """Employees can only post PUBLIC comments."""
        request = self.context.get('request')
        if request and hasattr(request, 'user'):
            from apps.accounts.models import Role
            if request.user.role == Role.EMPLOYEE and value == CommentType.INTERNAL:
                raise serializers.ValidationError(
                    'Employees cannot post internal notes.'
                )
        return value


class TicketCommentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketComment
        fields = ['message', 'comment_type']

    def validate_comment_type(self, value):
        request = self.context.get('request')
        if request and hasattr(request, 'user'):
            from apps.accounts.models import Role
            if request.user.role == Role.EMPLOYEE and value == CommentType.INTERNAL:
                raise serializers.ValidationError(
                    'Employees cannot post internal notes.'
                )
        return value


# ──────────────────────────────────────────────
# HISTORY
# ──────────────────────────────────────────────

class TicketHistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = TicketHistory
        fields = [
            'id', 'action', 'actor_name',
            'field_name', 'old_value', 'new_value', 'note',
            'created_at',
        ]

    def get_actor_name(self, obj):
        if obj.actor:
            return obj.actor.full_name
        return 'System'


# ──────────────────────────────────────────────
# ATTACHMENT
# ──────────────────────────────────────────────

class TicketAttachmentSerializer(serializers.ModelSerializer):
    uploader_name = serializers.CharField(source='uploaded_by.full_name', read_only=True)
    file_size_display = serializers.SerializerMethodField()

    class Meta:
        model = TicketAttachment
        fields = [
            'id', 'original_filename', 'file_size', 'file_size_display',
            'content_type', 'uploader_name', 'created_at', 'file',
        ]
        read_only_fields = ['file_size', 'original_filename', 'content_type', 'uploaded_by']

    def get_file_size_display(self, obj):
        size = obj.file_size
        if size < 1024:
            return f'{size} B'
        elif size < 1024 * 1024:
            return f'{size / 1024:.1f} KB'
        else:
            return f'{size / (1024 * 1024):.1f} MB'

    def validate_file(self, file):
        import os
        ext = os.path.splitext(file.name)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise serializers.ValidationError(
                f'File type not allowed. Allowed: {", ".join(sorted(ALLOWED_EXTENSIONS))}'
            )
        max_bytes = MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if file.size > max_bytes:
            raise serializers.ValidationError(
                f'File too large. Maximum size is {MAX_UPLOAD_SIZE_MB} MB.'
            )
        return file


# ──────────────────────────────────────────────
# ASSIGNMENT ACTION
# ──────────────────────────────────────────────

class AssignTicketSerializer(serializers.Serializer):
    assigned_to_id = serializers.IntegerField(allow_null=True, required=False)

    def validate_assigned_to_id(self, value):
        if value is None:
            return None
        from apps.accounts.models import User, Role
        try:
            user = User.objects.get(pk=value, is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError('User not found.')
        if user.role not in [Role.IT_SUPPORT, Role.IT_ADMIN, Role.SUPER_ADMIN]:
            raise serializers.ValidationError(
                'Tickets can only be assigned to IT Support or IT Admin users.'
            )
        return value


# ──────────────────────────────────────────────
# STATUS / RESOLVE / CLOSE ACTIONS
# ──────────────────────────────────────────────

class ChangeStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=TicketStatus.choices)


class ResolveTicketSerializer(serializers.Serializer):
    resolution_summary = serializers.CharField(min_length=5, max_length=2000)
