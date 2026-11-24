from rest_framework import serializers
from django.utils import timezone
from decimal import Decimal

from .models import (
    EngagementProgram,
    RewardItem,
    RewardDistribution,
    ProgramType,
    ProgramStatus,
    RewardCategory,
)
from apps.employees.models import Employee
from apps.procurement.models import ProcurementRequest


class RewardItemSerializer(serializers.ModelSerializer):
    program_id_code = serializers.CharField(source='program.program_id', read_only=True)
    program_name = serializers.CharField(source='program.program_name', read_only=True)
    procurement_request_id = serializers.CharField(source='procurement_request.request_id', read_only=True, allow_null=True)
    distributed_quantity = serializers.IntegerField(read_only=True)
    remaining_quantity = serializers.IntegerField(read_only=True)
    is_exhausted = serializers.BooleanField(read_only=True)
    total_cost = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True, allow_null=True)
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, allow_null=True)

    class Meta:
        model = RewardItem
        fields = [
            'id', 'item_id', 'program', 'program_id_code', 'program_name',
            'reward_name', 'category', 'description',
            'quantity_received', 'unit_cost', 'total_cost',
            'procurement_reference', 'procurement_request', 'procurement_request_id',
            'available_date', 'notes',
            'distributed_quantity', 'remaining_quantity', 'is_exhausted',
            'created_by', 'created_by_name',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['item_id', 'created_at', 'updated_at', 'created_by']


class RewardItemCreateUpdateSerializer(serializers.ModelSerializer):
    reward_name = serializers.CharField(max_length=200, required=True, allow_blank=False)
    quantity_received = serializers.IntegerField(min_value=1, required=True)
    distributed_quantity = serializers.IntegerField(read_only=True)
    remaining_quantity = serializers.IntegerField(read_only=True)
    is_exhausted = serializers.BooleanField(read_only=True)

    class Meta:
        model = RewardItem
        fields = [
            'id', 'item_id', 'program', 'reward_name', 'category', 'description',
            'quantity_received', 'unit_cost',
            'procurement_reference', 'procurement_request',
            'available_date', 'notes',
            'distributed_quantity', 'remaining_quantity', 'is_exhausted',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'item_id', 'created_at', 'updated_at']

    def validate_quantity_received(self, value):
        if value < 1:
            raise serializers.ValidationError('Quantity received must be at least 1.')
        if self.instance:
            distributed = self.instance.distributed_quantity
            if value < distributed:
                raise serializers.ValidationError(
                    f'Cannot reduce quantity received to {value}. {distributed} unit(s) have already been distributed.'
                )
        return value

    def validate(self, attrs):
        program = attrs.get('program') or (self.instance.program if self.instance else None)
        if program and program.status == ProgramStatus.CANCELLED:
            raise serializers.ValidationError('Cannot add or modify items for a cancelled program.')
        return attrs


class EngagementProgramListSerializer(serializers.ModelSerializer):
    total_items_count = serializers.IntegerField(read_only=True)
    total_quantity_received = serializers.IntegerField(read_only=True)
    total_quantity_distributed = serializers.IntegerField(read_only=True)
    total_quantity_remaining = serializers.IntegerField(read_only=True)
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, allow_null=True)

    class Meta:
        model = EngagementProgram
        fields = [
            'id', 'program_id', 'program_name', 'program_type',
            'description', 'program_date', 'status', 'budget', 'notes',
            'total_items_count', 'total_quantity_received',
            'total_quantity_distributed', 'total_quantity_remaining',
            'created_by', 'created_by_name',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['program_id', 'created_at', 'updated_at', 'created_by']


class EngagementProgramDetailSerializer(serializers.ModelSerializer):
    items = RewardItemSerializer(many=True, read_only=True)
    total_items_count = serializers.IntegerField(read_only=True)
    total_quantity_received = serializers.IntegerField(read_only=True)
    total_quantity_distributed = serializers.IntegerField(read_only=True)
    total_quantity_remaining = serializers.IntegerField(read_only=True)
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, allow_null=True)

    class Meta:
        model = EngagementProgram
        fields = [
            'id', 'program_id', 'program_name', 'program_type',
            'description', 'program_date', 'status', 'budget', 'notes',
            'total_items_count', 'total_quantity_received',
            'total_quantity_distributed', 'total_quantity_remaining',
            'items',
            'created_by', 'created_by_name',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['program_id', 'created_at', 'updated_at', 'created_by']


class EngagementProgramCreateUpdateSerializer(serializers.ModelSerializer):
    program_name = serializers.CharField(max_length=200, required=True, allow_blank=False)
    total_items_count = serializers.IntegerField(read_only=True)
    total_quantity_received = serializers.IntegerField(read_only=True)
    total_quantity_distributed = serializers.IntegerField(read_only=True)
    total_quantity_remaining = serializers.IntegerField(read_only=True)

    class Meta:
        model = EngagementProgram
        fields = [
            'id', 'program_id', 'program_name', 'program_type', 'description',
            'program_date', 'status', 'budget', 'notes',
            'total_items_count', 'total_quantity_received',
            'total_quantity_distributed', 'total_quantity_remaining',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'program_id', 'created_at', 'updated_at']


class RewardDistributionSerializer(serializers.ModelSerializer):
    program_id_code = serializers.CharField(source='program.program_id', read_only=True)
    program_name = serializers.CharField(source='program.program_name', read_only=True)
    item_id_code = serializers.CharField(source='item.item_id', read_only=True)
    item_name = serializers.CharField(source='item.reward_name', read_only=True)
    item_category = serializers.CharField(source='item.category', read_only=True)
    employee_id_code = serializers.CharField(source='employee.employee_id', read_only=True)
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    employee_email = serializers.CharField(source='employee.email', read_only=True)
    employee_department = serializers.CharField(source='employee.department.name', read_only=True, allow_null=True)
    distributed_by_name = serializers.CharField(source='distributed_by.full_name', read_only=True, allow_null=True)

    class Meta:
        model = RewardDistribution
        fields = [
            'id', 'distribution_id',
            'program', 'program_id_code', 'program_name',
            'item', 'item_id_code', 'item_name', 'item_category',
            'employee', 'employee_id_code', 'employee_name', 'employee_email', 'employee_department',
            'quantity', 'distribution_date',
            'distributed_by', 'distributed_by_name', 'notes',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['distribution_id', 'created_at', 'updated_at', 'distributed_by']


class RewardDistributionCreateSerializer(serializers.Serializer):
    item_id = serializers.PrimaryKeyRelatedField(
        queryset=RewardItem.objects.select_related('program'),
        source='item',
    )
    employee_id = serializers.PrimaryKeyRelatedField(
        queryset=Employee.objects.select_related('department'),
        source='employee',
    )
    quantity = serializers.IntegerField(default=1, min_value=1)
    distribution_date = serializers.DateField(required=False, default=timezone.localdate)
    notes = serializers.CharField(required=False, allow_blank=True, default='')
    override_duplicate = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        item = attrs['item']
        employee = attrs['employee']
        qty = attrs.get('quantity', 1)
        override_duplicate = attrs.get('override_duplicate', False)

        # 1. Program cancellation check
        if item.program.status == ProgramStatus.CANCELLED:
            raise serializers.ValidationError(
                {'item_id': f'Cannot distribute items from cancelled program "{item.program.program_name}".'}
            )

        # 2. Over-distribution check
        remaining = item.remaining_quantity
        if qty > remaining:
            raise serializers.ValidationError(
                {'quantity': f'Cannot distribute {qty} unit(s). Only {remaining} unit(s) remaining for "{item.reward_name}".'}
            )

        # 3. Duplicate distribution check
        already_distributed = RewardDistribution.objects.filter(item=item, employee=employee).exists()
        if already_distributed and not override_duplicate:
            raise serializers.ValidationError({
                'duplicate_warning': True,
                'detail': f'{employee.full_name} has already received "{item.reward_name}". Set override_duplicate=true to confirm multiple distribution.',
            })

        return attrs


class BulkRewardDistributionSerializer(serializers.Serializer):
    item_id = serializers.PrimaryKeyRelatedField(
        queryset=RewardItem.objects.select_related('program'),
        source='item',
    )
    employee_ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=False,
    )
    quantity_per_employee = serializers.IntegerField(default=1, min_value=1)
    distribution_date = serializers.DateField(required=False, default=timezone.localdate)
    notes = serializers.CharField(required=False, allow_blank=True, default='')
    skip_existing = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        item = attrs['item']
        emp_ids = attrs['employee_ids']
        qty_per_emp = attrs.get('quantity_per_employee', 1)
        skip_existing = attrs.get('skip_existing', False)

        if not emp_ids:
            raise serializers.ValidationError({'employee_ids': 'Please select at least one employee.'})

        # 1. Program cancellation check
        if item.program.status == ProgramStatus.CANCELLED:
            raise serializers.ValidationError(
                {'item_id': f'Cannot distribute items from cancelled program "{item.program.program_name}".'}
            )

        # Validate employees exist
        valid_employees = list(Employee.objects.filter(id__in=emp_ids))
        if len(valid_employees) != len(set(emp_ids)):
            found_ids = {e.id for e in valid_employees}
            missing = set(emp_ids) - found_ids
            raise serializers.ValidationError({'employee_ids': f'Invalid employee IDs: {list(missing)}'})

        # Filter out existing if requested
        if skip_existing:
            already_received_ids = set(
                RewardDistribution.objects.filter(item=item, employee__in=valid_employees)
                .values_list('employee_id', flat=True)
            )
            target_employees = [e for e in valid_employees if e.id not in already_received_ids]
        else:
            target_employees = valid_employees

        if not target_employees:
            raise serializers.ValidationError({
                'detail': 'All selected employees have already received this reward item.'
            })

        total_required = len(target_employees) * qty_per_emp
        remaining = item.remaining_quantity

        # 2. Over-distribution check for bulk
        if total_required > remaining:
            raise serializers.ValidationError({
                'detail': f'Cannot distribute {total_required} total units ({len(target_employees)} employees × {qty_per_emp}). Only {remaining} unit(s) remaining for "{item.reward_name}".'
            })

        attrs['target_employees'] = target_employees
        attrs['total_units'] = total_required
        return attrs


class MyRewardHistorySerializer(serializers.ModelSerializer):
    """
    Self-service serializer for an employee viewing their own reward history.
    """
    program_name = serializers.CharField(source='program.program_name', read_only=True)
    program_type = serializers.CharField(source='program.program_type', read_only=True)
    reward_name = serializers.CharField(source='item.reward_name', read_only=True)
    category = serializers.CharField(source='item.category', read_only=True)
    description = serializers.CharField(source='item.description', read_only=True)

    class Meta:
        model = RewardDistribution
        fields = [
            'id', 'distribution_id', 'program_name', 'program_type',
            'reward_name', 'category', 'description',
            'quantity', 'distribution_date', 'notes',
        ]
