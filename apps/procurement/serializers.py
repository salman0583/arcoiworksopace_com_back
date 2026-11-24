from rest_framework import serializers
from decimal import Decimal
from django.utils import timezone
from .models import (
    ProcurementRequest,
    ProcurementQuotation,
    ProcurementQuotationItem,
    ProcurementReceivingLog,
    RequestType,
    ProcurementStatus,
    ProcurementPriority,
    ReceivingCondition,
)
from apps.accounts.serializers import UserSerializer
from apps.vendors.serializers import VendorListSerializer
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition
from apps.software.models import Software


class ProcurementQuotationItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProcurementQuotationItem
        fields = [
            'id',
            'quotation',
            'item_name',
            'normalized_name',
            'description',
            'quantity',
            'unit_price',
            'line_total',
            'row_number',
            'match_key',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']


class ProcurementQuotationSerializer(serializers.ModelSerializer):
    vendor_detail = VendorListSerializer(source='vendor', read_only=True)
    vendor_name = serializers.CharField(read_only=True)
    selected_by_name = serializers.CharField(source='selected_by.full_name', read_only=True, default='')
    uploaded_by_name = serializers.CharField(source='uploaded_by.full_name', read_only=True, default='')
    attachment_url = serializers.SerializerMethodField()
    items = ProcurementQuotationItemSerializer(many=True, read_only=True)
    items_count = serializers.IntegerField(source='items.count', read_only=True)

    class Meta:
        model = ProcurementQuotation
        fields = [
            'id',
            'procurement',
            'quotation_number',
            'vendor',
            'vendor_name',
            'vendor_detail',
            'quotation_date',
            'valid_until',
            'currency',
            'subtotal',
            'tax_amount',
            'total_amount',
            'unit_price',
            'delivery_timeline',
            'payment_terms',
            'warranty_terms',
            'notes',
            'attachment',
            'attachment_url',
            'is_selected',
            'selection_notes',
            'selected_by',
            'selected_by_name',
            'selected_at',
            'uploaded_by',
            'uploaded_by_name',
            'items',
            'items_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'is_selected', 'selected_by', 'selected_at', 'uploaded_by', 'items', 'items_count', 'created_at', 'updated_at']

    def get_attachment_url(self, obj):
        if obj.attachment:
            return obj.attachment.url
        return None


class ProcurementQuotationCreateSerializer(serializers.ModelSerializer):
    quotation_number = serializers.CharField(required=False, allow_blank=True, default='')

    class Meta:
        model = ProcurementQuotation
        fields = [
            'quotation_number',
            'vendor',
            'quotation_date',
            'valid_until',
            'currency',
            'subtotal',
            'tax_amount',
            'total_amount',
            'unit_price',
            'delivery_timeline',
            'payment_terms',
            'warranty_terms',
            'notes',
            'attachment',
        ]

    def validate_total_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError('Total quotation amount must be greater than zero.')
        return value


class ProcurementReceivingLogSerializer(serializers.ModelSerializer):
    received_by_name = serializers.CharField(source='received_by.full_name', read_only=True, default='')
    receiving_document_url = serializers.SerializerMethodField()

    class Meta:
        model = ProcurementReceivingLog
        fields = [
            'id',
            'procurement',
            'received_date',
            'quantity_received',
            'condition',
            'notes',
            'receiving_document',
            'receiving_document_url',
            'received_by',
            'received_by_name',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def get_receiving_document_url(self, obj):
        if obj.receiving_document:
            return obj.receiving_document.url
        return None


class ProcurementAssetSummarySerializer(serializers.ModelSerializer):
    assigned_to_name = serializers.CharField(source='assigned_to.full_name', read_only=True, default='')

    class Meta:
        model = Asset
        fields = [
            'id',
            'asset_tag',
            'name',
            'manufacturer',
            'model',
            'serial_number',
            'status',
            'condition',
            'assigned_to',
            'assigned_to_name',
            'is_acknowledged',
        ]


class ProcurementListSerializer(serializers.ModelSerializer):
    requester_name = serializers.CharField(source='requester.full_name', read_only=True)
    requester_email = serializers.CharField(source='requester.email', read_only=True)
    requested_for_name = serializers.CharField(source='requested_for.full_name', read_only=True, default='')
    department_name = serializers.CharField(source='department.name', read_only=True, default='')
    vendor_name = serializers.SerializerMethodField()
    pending_quantity = serializers.IntegerField(read_only=True)
    quotations_count = serializers.SerializerMethodField()
    selected_quotation_number = serializers.CharField(source='selected_quotation.quotation_number', read_only=True, default='')

    class Meta:
        model = ProcurementRequest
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
            'item_name',
            'quantity',
            'received_quantity',
            'pending_quantity',
            'estimated_unit_cost',
            'estimated_total_cost',
            'actual_unit_cost',
            'actual_total_cost',
            'priority',
            'status',
            'vendor_name',
            'preferred_vendor',
            'actual_vendor',
            'selected_quotation',
            'selected_quotation_number',
            'quotations_count',
            'order_number',
            'order_date',
            'expected_delivery_date',
            'required_by_date',
            'created_at',
        ]

    def get_vendor_name(self, obj) -> str:
        if obj.actual_vendor:
            return obj.actual_vendor.name
        if obj.preferred_vendor:
            return obj.preferred_vendor.name
        return ''

    def get_quotations_count(self, obj) -> int:
        return obj.quotations.count()


class ProcurementDetailSerializer(serializers.ModelSerializer):
    requester_name = serializers.CharField(source='requester.full_name', read_only=True)
    requester_email = serializers.CharField(source='requester.email', read_only=True)
    requested_for_name = serializers.CharField(source='requested_for.full_name', read_only=True, default='')
    department_name = serializers.CharField(source='department.name', read_only=True, default='')
    preferred_vendor_detail = VendorListSerializer(source='preferred_vendor', read_only=True)
    actual_vendor_detail = VendorListSerializer(source='actual_vendor', read_only=True)
    selected_quotation_detail = ProcurementQuotationSerializer(source='selected_quotation', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.full_name', read_only=True, default='')
    rejected_by_name = serializers.CharField(source='rejected_by.full_name', read_only=True, default='')
    selected_by_name = serializers.CharField(source='selected_by.full_name', read_only=True, default='')
    pending_quantity = serializers.IntegerField(read_only=True)
    is_fully_received = serializers.BooleanField(read_only=True)
    cost_variance = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    quotations = ProcurementQuotationSerializer(many=True, read_only=True)
    receiving_logs = ProcurementReceivingLogSerializer(many=True, read_only=True)
    created_assets = ProcurementAssetSummarySerializer(many=True, read_only=True)
    order_document_url = serializers.SerializerMethodField()

    # Linked items
    linked_ticket_number = serializers.CharField(source='linked_ticket.ticket_number', read_only=True, default='')
    linked_ticket_subject = serializers.CharField(source='linked_ticket.subject', read_only=True, default='')
    linked_software_name = serializers.CharField(source='linked_software.name', read_only=True, default='')
    linked_software_code = serializers.CharField(source='linked_software.software_id', read_only=True, default='')
    linked_software_licenses = serializers.IntegerField(source='linked_software.total_licenses', read_only=True, default=0)

    class Meta:
        model = ProcurementRequest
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
            'item_name',
            'description',
            'quantity',
            'received_quantity',
            'pending_quantity',
            'is_fully_received',
            'estimated_unit_cost',
            'estimated_total_cost',
            'actual_unit_cost',
            'actual_total_cost',
            'cost_variance',
            'priority',
            'business_justification',
            'preferred_vendor',
            'preferred_vendor_detail',
            'actual_vendor',
            'actual_vendor_detail',
            'selected_quotation',
            'selected_quotation_detail',
            'selection_reason',
            'selection_date',
            'selected_by',
            'selected_by_name',
            'required_by_date',
            'status',
            'order_number',
            'order_date',
            'expected_delivery_date',
            'actual_delivery_date',
            'payment_terms',
            'delivery_address',
            'order_document',
            'order_document_url',
            'order_notes',
            'approved_by',
            'approved_by_name',
            'approved_date',
            'rejected_by',
            'rejected_by_name',
            'rejected_date',
            'approval_comment',
            'linked_ticket',
            'linked_ticket_number',
            'linked_ticket_subject',
            'linked_software',
            'linked_software_name',
            'linked_software_code',
            'linked_software_licenses',
            'quotations',
            'receiving_logs',
            'created_assets',
            'notes',
            'created_at',
            'updated_at',
        ]

    def get_order_document_url(self, obj):
        if obj.order_document:
            return obj.order_document.url
        return None


class ProcurementCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProcurementRequest
        fields = [
            'requested_for',
            'department',
            'request_type',
            'item_name',
            'description',
            'quantity',
            'estimated_unit_cost',
            'priority',
            'business_justification',
            'preferred_vendor',
            'required_by_date',
            'linked_ticket',
            'linked_software',
            'notes',
        ]

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError('Quantity must be greater than 0.')
        return value

    def validate_estimated_unit_cost(self, value):
        if value < 0:
            raise serializers.ValidationError('Estimated unit cost cannot be negative.')
        return value

    def create(self, validated_data):
        user = self.context['request'].user
        validated_data['requester'] = user

        # Default department from user's employee profile if not specified
        if not validated_data.get('department') and hasattr(user, 'employee_profile') and user.employee_profile:
            validated_data['department'] = user.employee_profile.department

        # Default initial status is SUBMITTED
        validated_data['status'] = ProcurementStatus.SUBMITTED
        return super().create(validated_data)


class ProcurementOrderSerializer(serializers.Serializer):
    order_number = serializers.CharField(max_length=100, required=True)
    order_date = serializers.DateField(required=True)
    actual_vendor_id = serializers.IntegerField(required=True)
    expected_delivery_date = serializers.DateField(required=False, allow_null=True)
    actual_unit_cost = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    payment_terms = serializers.CharField(max_length=100, required=False, allow_blank=True)
    delivery_address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    order_notes = serializers.CharField(required=False, allow_blank=True)


class ProcurementReceivingSerializer(serializers.Serializer):
    received_date = serializers.DateField(required=False, default=timezone.localdate)
    quantity_received = serializers.IntegerField(min_value=1, required=True)
    condition = serializers.ChoiceField(choices=ReceivingCondition.choices, default=ReceivingCondition.GOOD)
    notes = serializers.CharField(required=False, allow_blank=True)
    receiving_document = serializers.FileField(required=False, allow_null=True)


class AssetCreateFromProcurementSerializer(serializers.Serializer):
    asset_tag = serializers.CharField(max_length=50, required=True)
    asset_type_id = serializers.IntegerField(required=True)
    name = serializers.CharField(max_length=200, required=True)
    manufacturer = serializers.CharField(max_length=100, required=True)
    model = serializers.CharField(max_length=100, required=True)
    serial_number = serializers.CharField(max_length=100, required=False, allow_blank=True)
    purchase_date = serializers.DateField(required=False, allow_null=True)
    purchase_price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    vendor = serializers.CharField(max_length=200, required=False, allow_blank=True)
    vendor_supplier_id = serializers.IntegerField(required=False, allow_null=True)
    warranty_start_date = serializers.DateField(required=False, allow_null=True)
    warranty_end_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class SoftwareUpdateFromProcurementSerializer(serializers.Serializer):
    software_id = serializers.IntegerField(required=True)
    additional_licenses = serializers.IntegerField(min_value=1, required=True)
    notes = serializers.CharField(required=False, allow_blank=True)
