from rest_framework import serializers
from .models import Asset, AssetType, AssetStatus, AssetCondition, AssetCategory, AssetAssignmentHistory, AssetActivityLog, generate_next_asset_tag
from apps.employees.models import Employee
from apps.vendors.models import Vendor



class AssetTypeSerializer(serializers.ModelSerializer):
    asset_count = serializers.SerializerMethodField()

    class Meta:
        model = AssetType
        fields = ['id', 'name', 'description', 'icon', 'default_category', 'is_active', 'asset_count', 'created_at']

    def get_asset_count(self, obj):
        return obj.assets.count()


class AssetAssignmentHistorySerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    employee_code = serializers.CharField(source='employee.employee_id', read_only=True)
    performed_by_name = serializers.CharField(source='performed_by.full_name', read_only=True, allow_null=True)

    class Meta:
        model = AssetAssignmentHistory
        fields = [
            'id',
            'action',
            'reason',
            'employee',
            'employee_name',
            'employee_code',
            'assigned_date',
            'return_date',
            'condition_on_assignment',
            'condition_on_return',
            'accessories_issued',
            'accessories_returned',
            'notes',
            'performed_by_name',
            'created_at',
        ]


class AssetListSerializer(serializers.ModelSerializer):
    asset_type_name = serializers.CharField(source='asset_type.name', read_only=True)
    assigned_to_name = serializers.CharField(source='assigned_to.full_name', read_only=True, allow_null=True)
    assigned_to_code = serializers.CharField(source='assigned_to.employee_id', read_only=True, allow_null=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    warranty_status = serializers.CharField(read_only=True)
    qr_code_url = serializers.CharField(read_only=True)

    class Meta:
        model = Asset
        fields = [
            'id',
            'asset_tag',
            'category',
            'category_display',
            'asset_type',
            'asset_type_name',
            'name',
            'manufacturer',
            'model',
            'serial_number',
            'status',
            'condition',
            'assigned_to',
            'assigned_to_name',
            'assigned_to_code',
            'assigned_date',
            'location',
            'accessories_issued',
            'warranty_provider_type',
            'warranty_end_date',
            'warranty_status',
            'qr_code_url',
            'is_acknowledged',
            'acknowledgement_status',
            'acknowledgement_condition',
            'acknowledgement_notes',
            'acknowledged_at',
            'created_at',
        ]


class AssetDetailSerializer(serializers.ModelSerializer):
    asset_type_name = serializers.CharField(source='asset_type.name', read_only=True)
    assigned_to_name = serializers.CharField(source='assigned_to.full_name', read_only=True, allow_null=True)
    assigned_to_code = serializers.CharField(source='assigned_to.employee_id', read_only=True, allow_null=True)
    assigned_to_email = serializers.CharField(source='assigned_to.email', read_only=True, allow_null=True)
    assigned_to_department = serializers.CharField(source='assigned_to.department.name', read_only=True, allow_null=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    warranty_status = serializers.CharField(read_only=True)
    qr_code_url = serializers.CharField(read_only=True)
    assignment_history = AssetAssignmentHistorySerializer(many=True, read_only=True)
    linked_tickets = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = [
            'id',
            'asset_tag',
            'category',
            'category_display',
            'asset_type',
            'asset_type_name',
            'name',
            'manufacturer',
            'model',
            'serial_number',
            'status',
            'condition',
            'assigned_to',
            'assigned_to_name',
            'assigned_to_code',
            'assigned_to_email',
            'assigned_to_department',
            'assigned_date',
            'location',
            'purchase_date',
            'purchase_price',
            'vendor',
            'vendor_supplier',
            'vendor_supplier_name',
            'warranty_start_date',
            'warranty_end_date',
            'warranty_status',
            'warranty_provider_type',
            'accessories_issued',
            'qr_code_url',
            'notes',
            'is_acknowledged',
            'acknowledgement_status',
            'acknowledgement_condition',
            'acknowledgement_notes',
            'acknowledged_at',
            'created_at',
            'updated_at',
            'assignment_history',
            'linked_tickets',
        ]

    vendor_supplier_name = serializers.CharField(source='vendor_supplier.name', read_only=True, allow_null=True)


    def get_linked_tickets(self, obj):
        tickets = obj.tickets.select_related('requester').order_by('-created_at')[:5]
        return [
            {
                'id': t.id,
                'ticket_number': t.ticket_number,
                'subject': t.subject,
                'status': t.status,
                'priority': t.priority,
                'requester_name': t.requester.full_name,
                'created_at': t.created_at.isoformat(),
            }
            for t in tickets
        ]


class AssetCreateUpdateSerializer(serializers.ModelSerializer):
    asset_tag = serializers.CharField(required=False, allow_blank=True)
    category = serializers.ChoiceField(choices=AssetCategory.choices, required=False)
    vendor_supplier = serializers.PrimaryKeyRelatedField(queryset=Vendor.objects.all(), required=False, allow_null=True)
    qr_code_url = serializers.CharField(read_only=True)

    class Meta:
        model = Asset
        fields = [
            'id',
            'asset_tag',
            'category',
            'asset_type',
            'name',
            'manufacturer',
            'model',
            'serial_number',
            'status',
            'condition',
            'location',
            'purchase_date',
            'purchase_price',
            'vendor',
            'vendor_supplier',
            'warranty_start_date',
            'warranty_end_date',
            'notes',
            'qr_code_url',
        ]

    def validate_asset_tag(self, value):
        if not value:
            return value
        tag = value.strip().upper()
        qs = Asset.objects.filter(asset_tag__iexact=tag)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(f'Asset Tag "{tag}" is already in use.')
        return tag

    def validate(self, attrs):
        # Auto-resolve category if not provided
        category = attrs.get('category')
        asset_type = attrs.get('asset_type') or (self.instance.asset_type if self.instance else None)
        if not category and asset_type and hasattr(asset_type, 'default_category'):
            attrs['category'] = asset_type.default_category
        elif not category:
            attrs['category'] = AssetCategory.IT

        # Auto-generate asset_tag if omitted during creation
        if not self.instance and not attrs.get('asset_tag'):
            attrs['asset_tag'] = generate_next_asset_tag(attrs['category'])

        start = attrs.get('warranty_start_date') or (self.instance.warranty_start_date if self.instance else None)
        end = attrs.get('warranty_end_date') or (self.instance.warranty_end_date if self.instance else None)
        if start and end and end < start:
            raise serializers.ValidationError({'warranty_end_date': 'Warranty end date cannot be earlier than start date.'})

        # Auto-sync vendor name and vendor_supplier
        vendor_supplier = attrs.get('vendor_supplier')
        vendor_name = attrs.get('vendor')

        if vendor_supplier and not vendor_name:
            attrs['vendor'] = vendor_supplier.name
        elif vendor_name and not vendor_supplier:
            matched_vendor = Vendor.objects.filter(name__iexact=vendor_name.strip()).first()
            if matched_vendor:
                attrs['vendor_supplier'] = matched_vendor

        return attrs


class AssetAssignSerializer(serializers.Serializer):
    employee_id = serializers.IntegerField(required=True)
    condition = serializers.ChoiceField(choices=AssetCondition.choices, required=False)
    accessories = serializers.DictField(required=False, default=dict)
    reason = serializers.CharField(required=False, allow_blank=True, default='initial_issue')
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate_employee_id(self, value):
        try:
            emp = Employee.objects.get(pk=value)
        except Employee.DoesNotExist:
            raise serializers.ValidationError('Employee not found.')
        if emp.status != 'active':
            raise serializers.ValidationError(f'Cannot assign asset to employee with status: {emp.status}.')
        return value


class AssetReturnSerializer(serializers.Serializer):
    condition = serializers.ChoiceField(choices=AssetCondition.choices, required=True)
    destination_status = serializers.ChoiceField(
        choices=[
            (AssetStatus.AVAILABLE, 'Available'),
            (AssetStatus.IN_REPAIR, 'In Repair'),
            (AssetStatus.DAMAGED, 'Damaged'),
            (AssetStatus.RETIRED, 'Retired'),
        ],
        default=AssetStatus.AVAILABLE,
    )
    accessories_returned = serializers.DictField(required=False, default=dict)
    notes = serializers.CharField(required=False, allow_blank=True)


class AssetReassignSerializer(serializers.Serializer):
    """
    Controlled redistribution / reassignment:
    Atomically closes previous custodian assignment and creates new custodian assignment.
    """
    new_employee_id = serializers.IntegerField(required=True)
    assigned_date = serializers.DateField(required=False, allow_null=True)
    condition_on_return = serializers.ChoiceField(choices=AssetCondition.choices, required=False, default=AssetCondition.GOOD)
    condition_on_assignment = serializers.ChoiceField(choices=AssetCondition.choices, required=False, default=AssetCondition.GOOD)
    reason = serializers.CharField(required=False, allow_blank=True, default='redistribution')
    accessories_returned = serializers.DictField(required=False, default=dict)
    accessories_issued = serializers.DictField(required=False, default=dict)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate_new_employee_id(self, value):
        try:
            emp = Employee.objects.get(pk=value)
        except Employee.DoesNotExist:
            raise serializers.ValidationError('New assignee employee record not found.')
        if emp.status != 'active':
            raise serializers.ValidationError(f'Cannot assign asset to employee with status: {emp.status}.')
        return value


class AssetStatusChangeSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=AssetStatus.choices, required=True)
    condition = serializers.ChoiceField(choices=AssetCondition.choices, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class MyAssetSerializer(serializers.ModelSerializer):
    asset_type_name = serializers.CharField(source='asset_type.name', read_only=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    warranty_status = serializers.CharField(read_only=True)
    qr_code_url = serializers.CharField(read_only=True)

    class Meta:
        model = Asset
        fields = [
            'id',
            'asset_tag',
            'category',
            'category_display',
            'asset_type_name',
            'name',
            'manufacturer',
            'model',
            'serial_number',
            'status',
            'condition',
            'location',
            'assigned_date',
            'warranty_end_date',
            'warranty_status',
            'qr_code_url',
            'is_acknowledged',
            'acknowledgement_status',
            'acknowledgement_condition',
            'acknowledgement_notes',
            'acknowledged_at',
            'notes',
        ]
