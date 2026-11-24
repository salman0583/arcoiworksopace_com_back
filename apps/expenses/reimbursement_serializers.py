import json
from decimal import Decimal
from rest_framework import serializers
from apps.accounts.models import User
from .models import (
    Reimbursement,
    ReimbursementItem,
    ReimbursementStatus,
    PaymentMethod,
)
from .serializers import UserBriefSerializer
from .reimbursement_services import (
    submit_reimbursement,
    approve_reimbursement,
    reject_reimbursement,
    mark_reimbursement_paid,
)


class ReimbursementItemSerializer(serializers.ModelSerializer):
    """Serializer for individual itemized rows within a reimbursement form."""
    class Meta:
        model = ReimbursementItem
        fields = [
            'id',
            'item_date',
            'description',
            'expense_type',
            'amount',
            'order',
        ]
        read_only_fields = ['id']

    def validate_amount(self, value):
        if value is None or value <= Decimal('0.00'):
            raise serializers.ValidationError("Item amount must be greater than ₹0.00.")
        return value


class ReimbursementListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for table lists and directory views."""
    approved_by_name = serializers.CharField(source='approved_by.full_name', read_only=True, default=None)
    has_receipt = serializers.SerializerMethodField()
    items_count = serializers.SerializerMethodField()

    class Meta:
        model = Reimbursement
        fields = [
            'id',
            'reimbursement_number',
            'employee_name',
            'employee_id_code',
            'department_name',
            'manager_name',
            'application_date',
            'purpose',
            'total_amount',
            'status',
            'has_receipt',
            'receipt_attachment',
            'approver_name',
            'approved_by_name',
            'approved_at',
            'created_at',
            'items_count',
        ]
        read_only_fields = fields

    def get_has_receipt(self, obj):
        return bool(obj.receipt_attachment)

    def get_items_count(self, obj):
        return obj.items.count()


class ReimbursementDetailSerializer(serializers.ModelSerializer):
    """Comprehensive serializer for complete digital reimbursement sheet rendering."""
    items = ReimbursementItemSerializer(many=True, read_only=True)
    applicant_user = UserBriefSerializer(read_only=True)
    approved_by = UserBriefSerializer(read_only=True)
    rejected_by = UserBriefSerializer(read_only=True)
    paid_by = UserBriefSerializer(read_only=True)
    has_receipt = serializers.SerializerMethodField()
    expense_voucher_number = serializers.CharField(source='expense_transaction.voucher_number', read_only=True, default=None)

    class Meta:
        model = Reimbursement
        fields = [
            'id',
            'reimbursement_number',
            'applicant_user',
            'employee',
            'employee_name',
            'employee_id_code',
            'department_name',
            'manager_name',
            'application_date',
            'purpose',
            'total_amount',
            'status',
            'receipt_attachment',
            'has_receipt',
            'employee_signature',
            'employee_signature_date',
            'manager_signature',
            'approver_name',
            'approved_by',
            'approved_at',
            'rejected_by',
            'rejected_at',
            'rejection_reason',
            'paid_by',
            'paid_at',
            'payment_reference',
            'expense_transaction',
            'expense_voucher_number',
            'items',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_has_receipt(self, obj):
        return bool(obj.receipt_attachment)


class ReimbursementCreateSerializer(serializers.Serializer):
    """
    Serializer for submitting a new digital reimbursement form with line items.
    Accepts multipart/form-data with items as JSON string or raw nested list.
    """
    employee_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    employee_id_code = serializers.CharField(max_length=50, required=False, allow_blank=True)
    department_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    manager_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    application_date = serializers.DateField(required=False)
    purpose = serializers.CharField(max_length=500, required=True)
    employee_signature = serializers.CharField(required=False, allow_blank=True, default='')
    receipt_attachment = serializers.FileField(required=False, allow_null=True)
    items = serializers.CharField(
        help_text="JSON stringified array of line items: [{'item_date': 'YYYY-MM-DD', 'description': '...', 'expense_type': '...', 'amount': 100}]"
    )

    def validate_purpose(self, value):
        val = value.strip() if value else ''
        if not val:
            raise serializers.ValidationError("Purpose / business justification is required.")
        return val

    def validate_items(self, value):
        parsed = None
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except Exception as e:
                raise serializers.ValidationError(f"Invalid JSON for items: {str(e)}")
        elif isinstance(value, list):
            parsed = value
        else:
            raise serializers.ValidationError("Items must be a JSON array of line items.")

        if not isinstance(parsed, list) or len(parsed) == 0:
            raise serializers.ValidationError("At least one expense line item is required.")

        validated_items = []
        for idx, it in enumerate(parsed):
            if not isinstance(it, dict):
                raise serializers.ValidationError(f"Item #{idx+1} must be an object.")
            
            desc = str(it.get('description', '')).strip()
            if not desc:
                raise serializers.ValidationError(f"Item #{idx+1} description is required.")

            exp_type = str(it.get('expense_type', '')).strip() or 'General'

            try:
                amt = Decimal(str(it.get('amount', 0)))
                if amt <= Decimal('0.00'):
                    raise ValueError()
            except Exception:
                raise serializers.ValidationError(f"Item #{idx+1} amount must be a positive number greater than ₹0.00.")

            validated_items.append({
                'item_date': it.get('item_date'),
                'description': desc,
                'expense_type': exp_type,
                'amount': amt,
                'order': idx,
            })

        return validated_items

    def create(self, validated_data):
        request = self.context.get('request')
        user = request.user
        items_data = validated_data.pop('items')
        receipt_file = validated_data.pop('receipt_attachment', None)

        try:
            return submit_reimbursement(
                user=user,
                data=validated_data,
                items_data=items_data,
                receipt_file=receipt_file,
            )
        except Exception as exc:
            if hasattr(exc, 'message_dict'):
                raise serializers.ValidationError(exc.message_dict)
            elif hasattr(exc, 'messages'):
                raise serializers.ValidationError(exc.messages)
            raise serializers.ValidationError({'detail': str(exc)})


class ReimbursementApproveSerializer(serializers.Serializer):
    """Approval serializer with optional approver name, digital signature, and notes."""
    approver_name = serializers.CharField(required=False, allow_blank=True, default='')
    manager_signature = serializers.CharField(required=False, allow_blank=True, default='')
    approval_notes = serializers.CharField(required=False, allow_blank=True, default='')


class ReimbursementRejectSerializer(serializers.Serializer):
    """Rejection serializer with mandatory reason."""
    reason = serializers.CharField(
        required=True,
        min_length=3,
        max_length=1000,
        error_messages={
            'required': 'A rejection reason is mandatory.',
            'blank': 'Rejection reason cannot be blank.',
            'min_length': 'Rejection reason must be at least 3 characters.',
        }
    )


class ReimbursementMarkPaidSerializer(serializers.Serializer):
    """Payout serializer for marking claim as paid."""
    payment_method = serializers.ChoiceField(choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    payment_reference = serializers.CharField(required=False, allow_blank=True, default='')
    record_in_cash_ledger = serializers.BooleanField(default=True)
