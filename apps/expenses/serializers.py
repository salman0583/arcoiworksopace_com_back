from decimal import Decimal
from rest_framework import serializers
from apps.accounts.models import User
from .models import (
    ExpenseCategory,
    ExpenseTransaction,
    CashReconciliation,
    CategoryType,
    TransactionType,
    TransactionStatus,
    PaymentMethod,
)
from .services import record_transaction, record_reconciliation


class ExpenseCategorySerializer(serializers.ModelSerializer):
    """Serializer for controlled expense categories."""
    class Meta:
        model = ExpenseCategory
        fields = [
            'id',
            'name',
            'category_type',
            'description',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Category name cannot be empty.")
        # Check uniqueness case-insensitively
        qs = ExpenseCategory.objects.filter(name__iexact=name)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(f"Category '{name}' already exists.")
        return name


class UserBriefSerializer(serializers.ModelSerializer):
    """Minimal user serializer for audit and attribution references."""
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'full_name', 'role']
        read_only_fields = ['id', 'email', 'first_name', 'last_name', 'full_name', 'role']


class ExpenseTransactionListSerializer(serializers.ModelSerializer):
    """Lightweight flat serializer for high-performance ledger table rendering."""
    category_name = serializers.CharField(source='category.name', read_only=True, default='')
    authorized_by_name = serializers.CharField(source='authorized_by.full_name', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.full_name', read_only=True)
    has_receipt = serializers.SerializerMethodField()

    class Meta:
        model = ExpenseTransaction
        fields = [
            'id',
            'voucher_number',
            'transaction_type',
            'transaction_date',
            'category',
            'category_name',
            'amount',
            'running_balance',
            'payee_or_source',
            'payment_method',
            'status',
            'record_type',
            'authorized_by',
            'authorized_by_name',
            'recorded_by',
            'recorded_by_name',
            'has_receipt',
            'receipt_attachment',
            'created_at',
        ]
        read_only_fields = fields

    def get_has_receipt(self, obj):
        return bool(obj.receipt_attachment)


class ExpenseTransactionDetailSerializer(serializers.ModelSerializer):
    """Comprehensive detail serializer for single voucher inspection."""
    category = ExpenseCategorySerializer(read_only=True)
    authorized_by = UserBriefSerializer(read_only=True)
    recorded_by = UserBriefSerializer(read_only=True)
    voided_by = UserBriefSerializer(read_only=True)
    has_receipt = serializers.SerializerMethodField()

    class Meta:
        model = ExpenseTransaction
        fields = [
            'id',
            'voucher_number',
            'transaction_type',
            'transaction_date',
            'category',
            'amount',
            'running_balance',
            'payee_or_source',
            'payment_method',
            'description',
            'authorized_by',
            'recorded_by',
            'receipt_attachment',
            'has_receipt',
            'status',
            'record_type',
            'void_reason',
            'voided_by',
            'voided_at',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_has_receipt(self, obj):
        return bool(obj.receipt_attachment)


class ExpenseTransactionCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating a new Cash Top-Up or Office Expense.
    Enforces server-authoritative balance, voucher numbering, and user attribution.
    Supports optional category and custom/free-text category entry via category_name.
    """
    category = serializers.PrimaryKeyRelatedField(
        queryset=ExpenseCategory.objects.all(),
        required=False,
        allow_null=True
    )
    category_name = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True
    )
    authorized_by = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True)
    )

    class Meta:
        model = ExpenseTransaction
        fields = [
            'id',
            'transaction_type',
            'transaction_date',
            'category',
            'category_name',
            'amount',
            'payee_or_source',
            'payment_method',
            'description',
            'authorized_by',
            'receipt_attachment',
            'voucher_number',
            'running_balance',
            'status',
            'record_type',
            'created_at',
        ]
        read_only_fields = [
            'id',
            'voucher_number',
            'running_balance',
            'status',
            'created_at',
        ]

    def validate_amount(self, value):
        if value is None or value <= Decimal('0.00'):
            raise serializers.ValidationError("Transaction amount must be greater than ₹0.00.")
        return value

    def validate_category(self, value):
        if value and not value.is_active:
            raise serializers.ValidationError(f"Category '{value.name}' is inactive and cannot be selected.")
        return value

    def validate_payee_or_source(self, value):
        val = value.strip() if value else ''
        if not val:
            raise serializers.ValidationError("Payee or Inflow Source is required.")
        return val

    def validate(self, attrs):
        category_name = attrs.pop('category_name', None)
        if category_name and not attrs.get('category'):
            name = category_name.strip()
            if name:
                tx_type = attrs.get('transaction_type', TransactionType.CASH_OUT)
                cat_type = CategoryType.EXPENSE if tx_type == TransactionType.CASH_OUT else CategoryType.IN
                existing = ExpenseCategory.objects.filter(name__iexact=name).first()
                if existing:
                    attrs['category'] = existing
                else:
                    cat = ExpenseCategory.objects.create(
                        name=name,
                        category_type=cat_type,
                        is_active=True
                    )
                    attrs['category'] = cat
        return attrs

    def create(self, validated_data):
        request = self.context.get('request')
        recorded_by = request.user if request else validated_data.get('authorized_by')
        receipt_file = validated_data.pop('receipt_attachment', None)

        try:
            return record_transaction(
                data=validated_data,
                recorded_by=recorded_by,
                receipt_file=receipt_file
            )
        except Exception as exc:
            # Propagate Django ValidationErrors directly to DRF
            if hasattr(exc, 'message_dict'):
                raise serializers.ValidationError(exc.message_dict)
            elif hasattr(exc, 'messages'):
                raise serializers.ValidationError(exc.messages)
            raise serializers.ValidationError({'detail': str(exc)})


class VoidTransactionSerializer(serializers.Serializer):
    """Serializer for voiding an existing transaction with mandatory reason."""
    void_reason = serializers.CharField(
        required=True,
        min_length=3,
        max_length=1000,
        error_messages={
            'required': 'A void reason is required.',
            'blank': 'Void reason cannot be blank.',
            'min_length': 'Void reason must be at least 3 characters long.'
        }
    )


class CashReconciliationSerializer(serializers.ModelSerializer):
    """Serializer for cash verification & reconciliation records."""
    reconciled_by_name = serializers.CharField(source='reconciled_by.full_name', read_only=True, default='')

    class Meta:
        model = CashReconciliation
        fields = [
            'id',
            'reconciliation_date',
            'period_start',
            'period_end',
            'opening_balance',
            'total_cash_in',
            'total_cash_out',
            'expected_closing_balance',
            'physical_cash_count',
            'discrepancy',
            'status',
            'reconciled_by',
            'reconciled_by_name',
            'notes',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'opening_balance',
            'total_cash_in',
            'total_cash_out',
            'expected_closing_balance',
            'discrepancy',
            'status',
            'reconciled_by',
            'created_at',
            'updated_at',
        ]


class ReconciliationCreateSerializer(serializers.Serializer):
    """Serializer for submitting a physical cash count reconciliation."""
    reconciliation_date = serializers.DateField(required=False)
    period_start = serializers.DateField(required=False, allow_null=True)
    period_end = serializers.DateField(required=False, allow_null=True)
    physical_cash_count = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0.00'), required=True)
    notes = serializers.CharField(required=False, allow_blank=True, default='')

    def create(self, validated_data):
        user = self.context['request'].user
        try:
            return record_reconciliation(validated_data, user)
        except Exception as exc:
            if hasattr(exc, 'message_dict'):
                raise serializers.ValidationError(exc.message_dict)
            elif hasattr(exc, 'messages'):
                raise serializers.ValidationError(exc.messages)
            raise serializers.ValidationError({'detail': str(exc)})

