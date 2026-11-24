from django.contrib import admin
from .models import ExpenseCategory, ExpenseTransaction, CashReconciliation, Reimbursement, ReimbursementItem


@admin.register(ExpenseCategory)
class ExpenseCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'category_type', 'is_active', 'created_at']
    list_filter = ['category_type', 'is_active']
    search_fields = ['name', 'description']
    ordering = ['name']


@admin.register(ExpenseTransaction)
class ExpenseTransactionAdmin(admin.ModelAdmin):
    list_display = [
        'voucher_number',
        'transaction_date',
        'transaction_type',
        'category',
        'amount',
        'running_balance',
        'payee_or_source',
        'status',
        'authorized_by',
        'recorded_by',
    ]
    list_filter = ['transaction_type', 'status', 'category', 'transaction_date']
    search_fields = ['voucher_number', 'payee_or_source', 'description']
    readonly_fields = [
        'voucher_number',
        'running_balance',
        'recorded_by',
        'void_reason',
        'voided_by',
        'voided_at',
        'created_at',
        'updated_at',
    ]
    ordering = ['-transaction_date', '-created_at', '-id']

    def has_delete_permission(self, request, obj=None):
        return False


class ReimbursementItemInline(admin.TabularInline):
    model = ReimbursementItem
    extra = 1
    fields = ['item_date', 'description', 'expense_type', 'amount', 'order']


@admin.register(Reimbursement)
class ReimbursementAdmin(admin.ModelAdmin):
    list_display = [
        'reimbursement_number',
        'employee_name',
        'department_name',
        'application_date',
        'total_amount',
        'status',
        'approver_name',
        'approved_by',
        'created_at',
    ]
    list_filter = ['status', 'application_date', 'department_name']
    search_fields = ['reimbursement_number', 'employee_name', 'employee_id_code', 'purpose']
    readonly_fields = ['reimbursement_number', 'created_at', 'updated_at']
    inlines = [ReimbursementItemInline]
    ordering = ['-application_date', '-created_at']


@admin.register(CashReconciliation)
class CashReconciliationAdmin(admin.ModelAdmin):
    list_display = ['reconciliation_date', 'expected_closing_balance', 'physical_cash_count', 'discrepancy', 'status', 'reconciled_by']
    list_filter = ['status', 'reconciliation_date']
    ordering = ['-reconciliation_date']
