from rest_framework import serializers
from django.utils import timezone
from .models import Software, SoftwareAssignment, SoftwareHistory, SoftwareCategory, LicenseType, SoftwareStatus, AllocationScope
from apps.employees.models import Employee
from apps.assets.models import Asset
from apps.accounts.models import Role
from apps.vendors.models import Vendor



class SoftwareAssignmentSerializer(serializers.ModelSerializer):
    employee_id = serializers.IntegerField(source='employee.id', read_only=True, allow_null=True)
    employee_code = serializers.CharField(source='employee.employee_id', read_only=True, allow_null=True)
    employee_name = serializers.CharField(source='employee.full_name', read_only=True, allow_null=True)
    employee_email = serializers.CharField(source='employee.email', read_only=True, allow_null=True)
    employee_department = serializers.CharField(source='employee.department.name', read_only=True, allow_null=True)
    
    asset_id = serializers.IntegerField(source='asset.id', read_only=True, allow_null=True)
    asset_tag = serializers.CharField(source='asset.asset_tag', read_only=True, allow_null=True)
    asset_name = serializers.CharField(source='asset.name', read_only=True, allow_null=True)
    
    assigned_by_name = serializers.CharField(source='assigned_by.full_name', read_only=True, allow_null=True)

    class Meta:
        model = SoftwareAssignment
        fields = [
            'id', 'software', 'employee_id', 'employee_code', 'employee_name', 'employee_email',
            'employee_department', 'asset_id', 'asset_tag', 'asset_name', 'assigned_date',
            'revoked_date', 'is_active', 'assigned_by_name', 'notes', 'created_at',
        ]
        read_only_fields = ['id', 'software', 'created_at']


class SoftwareHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = SoftwareHistory
        fields = ['id', 'action', 'actor_name', 'details', 'timestamp']


class SoftwareListSerializer(serializers.ModelSerializer):
    available_licenses = serializers.ReadOnlyField()
    utilization_percentage = serializers.ReadOnlyField()
    computed_status = serializers.ReadOnlyField()
    active_assignment_count = serializers.SerializerMethodField()
    vendor_name = serializers.CharField(source='vendor.name', read_only=True, allow_null=True)

    class Meta:
        model = Software
        fields = [
            'id', 'software_id', 'name', 'publisher', 'vendor', 'vendor_name', 'version', 'category',
            'allocation_scope', 'license_type', 'total_licenses', 'used_licenses', 'available_licenses',
            'utilization_percentage', 'purchase_date', 'license_start_date',
            'license_expiry_date', 'status', 'computed_status', 'active_assignment_count',
            'display_order', 'created_at', 'updated_at',
        ]


    def get_active_assignment_count(self, obj):
        return getattr(obj, 'active_count', obj.used_licenses)


class SoftwareDetailSerializer(serializers.ModelSerializer):
    available_licenses = serializers.ReadOnlyField()
    utilization_percentage = serializers.ReadOnlyField()
    computed_status = serializers.ReadOnlyField()
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, allow_null=True)
    
    # Sensitive fields protected by role
    license_key = serializers.SerializerMethodField()
    cost = serializers.SerializerMethodField()
    vendor_name = serializers.CharField(source='vendor.name', read_only=True, allow_null=True)
    
    assignments = serializers.SerializerMethodField()
    history = SoftwareHistorySerializer(many=True, read_only=True)

    class Meta:
        model = Software
        fields = [
            'id', 'software_id', 'name', 'publisher', 'vendor', 'vendor_name', 'version', 'category',
            'allocation_scope', 'license_type', 'license_key', 'total_licenses', 'used_licenses',
            'available_licenses', 'utilization_percentage', 'purchase_date',
            'license_start_date', 'license_expiry_date', 'cost', 'status',
            'computed_status', 'display_order', 'notes', 'created_by_name', 'created_at',
            'updated_at', 'assignments', 'history',
        ]

    def get_license_key(self, obj):
        request = self.context.get('request')
        if request and request.user and request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]:
            return obj.license_key
        return None  # Masked for employees and support

    def get_cost(self, obj):
        request = self.context.get('request')
        if request and request.user and request.user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]:
            return obj.cost
        return None  # Masked for employees and support

    def get_assignments(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None) if request else None

        assignments_qs = obj.assignments.select_related('employee', 'employee__department', 'asset').all()
        # If normal employee, only return their own assignment
        if user and user.role == Role.EMPLOYEE:
            if hasattr(user, 'employee_profile') and user.employee_profile:
                assignments_qs = assignments_qs.filter(employee=user.employee_profile, is_active=True)
            else:
                return []

        return SoftwareAssignmentSerializer(assignments_qs, many=True).data


class SoftwareCreateUpdateSerializer(serializers.ModelSerializer):
    vendor = serializers.PrimaryKeyRelatedField(queryset=Vendor.objects.all(), required=False, allow_null=True)

    class Meta:
        model = Software
        fields = [
            'id', 'software_id',
            'name', 'publisher', 'vendor', 'version', 'category', 'allocation_scope', 'license_type',
            'license_key', 'total_licenses', 'purchase_date',
            'license_start_date', 'license_expiry_date', 'cost', 'status', 'display_order', 'notes',
        ]
        read_only_fields = ['id', 'software_id']



    def validate_name(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError('Software name cannot be blank.')
        return value.strip()

    def validate_publisher(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError('Publisher cannot be blank.')
        return value.strip()

    def validate_total_licenses(self, value):
        if value < 1:
            raise serializers.ValidationError('Total licenses must be at least 1.')
        return value

    def validate_cost(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError('Cost cannot be negative.')
        return value

    def validate(self, data):
        start = data.get('license_start_date')
        expiry = data.get('license_expiry_date')
        if start and expiry and expiry < start:
            raise serializers.ValidationError({
                'license_expiry_date': 'License expiry date cannot be earlier than start date.'
            })
        return data

    def create(self, validated_data):
        request = self.context.get('request')
        user = request.user if request else None
        
        # Auto-generate software_id: SW-0001, SW-0002...
        last_software = Software.objects.all().order_by('-id').first()
        next_num = (last_software.id + 1) if last_software else 1
        software_id = f'SW-{str(next_num).zfill(4)}'

        # If software_id collision exists, increment
        while Software.objects.filter(software_id=software_id).exists():
            next_num += 1
            software_id = f'SW-{str(next_num).zfill(4)}'

        software = Software.objects.create(
            software_id=software_id,
            created_by=user,
            **validated_data,
        )
        software.sync_status_and_counts()
        return software

    def update(self, instance, validated_data):
        # Prevent setting total_licenses below currently used licenses
        new_total = validated_data.get('total_licenses')
        if new_total is not None and new_total < instance.used_licenses:
            raise serializers.ValidationError({
                'total_licenses': f'Cannot reduce total licenses ({new_total}) below current active assignments ({instance.used_licenses}).'
            })

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.sync_status_and_counts(save=True)
        return instance


class SoftwareAssignRequestSerializer(serializers.Serializer):
    employee_id = serializers.IntegerField(required=False, allow_null=True)
    asset_id = serializers.IntegerField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default='')

    def validate(self, data):
        emp_id = data.get('employee_id')
        asset_id = data.get('asset_id')
        if not emp_id and not asset_id:
            raise serializers.ValidationError('Must provide either an employee or an asset to assign.')

        if emp_id and not Employee.objects.filter(pk=emp_id).exists():
            raise serializers.ValidationError({'employee_id': 'Selected employee does not exist.'})

        if asset_id and not Asset.objects.filter(pk=asset_id).exists():
            raise serializers.ValidationError({'asset_id': 'Selected asset does not exist.'})

        return data


class SoftwareReassignRequestSerializer(serializers.Serializer):
    from_employee_id = serializers.IntegerField(required=True)
    to_employee_id = serializers.IntegerField(required=True)
    notes = serializers.CharField(required=False, allow_blank=True, default='')

    def validate(self, data):
        from_id = data.get('from_employee_id')
        to_id = data.get('to_employee_id')

        if from_id == to_id:
            raise serializers.ValidationError('Cannot reassign to the same employee.')

        if not Employee.objects.filter(pk=from_id).exists():
            raise serializers.ValidationError({'from_employee_id': 'Source employee does not exist.'})

        if not Employee.objects.filter(pk=to_id).exists():
            raise serializers.ValidationError({'to_employee_id': 'Target employee does not exist.'})

        return data


class SoftwareRevokeRequestSerializer(serializers.Serializer):
    assignment_id = serializers.IntegerField(required=False, allow_null=True)
    employee_id = serializers.IntegerField(required=False, allow_null=True)
    asset_id = serializers.IntegerField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default='')

    def validate(self, data):
        if not data.get('assignment_id') and not data.get('employee_id') and not data.get('asset_id'):
            raise serializers.ValidationError('Must provide assignment_id, employee_id, or asset_id.')
        return data


class MySoftwareSerializer(serializers.ModelSerializer):
    """Clean view for normal employees to see software assigned to them."""
    software_id = serializers.CharField(source='software.software_id', read_only=True)
    name = serializers.CharField(source='software.name', read_only=True)
    publisher = serializers.CharField(source='software.publisher', read_only=True)
    version = serializers.CharField(source='software.version', read_only=True)
    category = serializers.CharField(source='software.category', read_only=True)
    allocation_scope = serializers.CharField(source='software.allocation_scope', read_only=True)
    license_type = serializers.CharField(source='software.license_type', read_only=True)
    status = serializers.CharField(source='software.status', read_only=True)
    license_expiry_date = serializers.DateField(source='software.license_expiry_date', read_only=True)
    asset_tag = serializers.CharField(source='asset.asset_tag', read_only=True, allow_null=True)
    asset_name = serializers.CharField(source='asset.name', read_only=True, allow_null=True)

    class Meta:
        model = SoftwareAssignment
        fields = [
            'id', 'software_id', 'name', 'publisher', 'version', 'category',
            'allocation_scope', 'license_type', 'status', 'license_expiry_date', 'assigned_date',
            'asset_tag', 'asset_name', 'notes',
        ]
