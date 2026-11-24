import os
import re
import uuid
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class CategoryType(models.TextChoices):
    EXPENSE = 'EXPENSE', 'Expense (Cash-Out)'
    IN = 'IN', 'Top-Up (Cash-In)'


class ExpenseCategory(models.Model):
    """
    Standardized categorization for office expenditures and cash inflows.
    """
    name = models.CharField(max_length=100, unique=True)
    category_type = models.CharField(
        max_length=20,
        choices=CategoryType.choices,
        default=CategoryType.EXPENSE
    )
    description = models.CharField(max_length=255, blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Expense Category'
        verbose_name_plural = 'Expense Categories'

    def __str__(self):
        return f"{self.name} ({self.get_category_type_display()})"


class TransactionType(models.TextChoices):
    CASH_IN = 'CASH_IN', 'Cash In / Top-Up'
    CASH_OUT = 'CASH_OUT', 'Cash Out / Expense'


class TransactionStatus(models.TextChoices):
    POSTED = 'POSTED', 'Posted'
    VOIDED = 'VOIDED', 'Voided'


class PaymentMethod(models.TextChoices):
    CASH = 'CASH', 'Physical Cash'
    BANK_WITHDRAWAL = 'BANK_WITHDRAWAL', 'Bank Withdrawal to Cash'
    PETTY_CASH = 'PETTY_CASH', 'Petty Cash Reserve'
    OTHER = 'OTHER', 'Other'


class RecordType(models.TextChoices):
    REAL = 'REAL', 'Real / Production'
    DEMO = 'DEMO', 'Demo / Test'


def validate_receipt_file(file):
    """Validate uploaded receipt file format and maximum size (10 MB)."""
    max_size = 10 * 1024 * 1024  # 10 MB
    if file.size > max_size:
        raise ValidationError(f"Receipt file size cannot exceed 10 MB. Current size is {file.size / (1024 * 1024):.1f} MB.")

    allowed_exts = ['.jpg', '.jpeg', '.png', '.webp', '.pdf']
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in allowed_exts:
        raise ValidationError(
            f"Unsupported file format '{ext}'. Allowed receipt file types: {', '.join(allowed_exts)}."
        )


def expense_receipt_path(instance, filename):
    """
    Generate clean, collision-free upload path for receipts:
    expenses/YYYY/MM/<voucher>_<uuid>.<ext>
    """
    ext = os.path.splitext(filename)[1].lower()
    clean_voucher = re.sub(r'[^a-zA-Z0-9_-]', '_', instance.voucher_number or 'voucher')
    date_str = (instance.transaction_date or timezone.now().date()).strftime('%Y/%m')
    safe_uuid = uuid.uuid4().hex[:8]
    return f"expenses/{date_str}/{clean_voucher}_{safe_uuid}{ext}"


class ExpenseTransaction(models.Model):
    """
    Authoritative single-table ledger for all office cash operations.
    Captures cash inflows (top-ups, opening float) and cash outflows (office expenses).
    Running balance is strictly server-computed and immutable once posted.
    """
    voucher_number = models.CharField(max_length=50, unique=True, db_index=True)
    transaction_type = models.CharField(
        max_length=20,
        choices=TransactionType.choices,
        db_index=True
    )
    transaction_date = models.DateField(db_index=True)
    category = models.ForeignKey(
        ExpenseCategory,
        on_delete=models.PROTECT,
        related_name='transactions',
        null=True,
        blank=True
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        help_text="Exact transaction amount in INR (₹)"
    )
    running_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        editable=False,
        help_text="Server-calculated running balance immediately following this transaction"
    )
    payee_or_source = models.CharField(
        max_length=200,
        help_text="Paid To (Vendor/Employee) for Expenses, or Received From (Bank/Source) for Inflows"
    )
    payment_method = models.CharField(
        max_length=30,
        choices=PaymentMethod.choices,
        default=PaymentMethod.CASH
    )
    description = models.TextField(
        blank=True,
        default='',
        help_text="Operational justification and itemized purchase details"
    )
    authorized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='authorized_expenses',
        help_text="Manager or Executive who sanctioned the transaction"
    )
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recorded_expenses',
        help_text="System user who entered the transaction into the ledger"
    )
    receipt_attachment = models.FileField(
        upload_to=expense_receipt_path,
        null=True,
        blank=True,
        validators=[validate_receipt_file],
        help_text="Scanned receipt, bill, or bank withdrawal voucher"
    )
    status = models.CharField(
        max_length=20,
        choices=TransactionStatus.choices,
        default=TransactionStatus.POSTED,
        db_index=True
    )
    record_type = models.CharField(
        max_length=20,
        choices=RecordType.choices,
        default=RecordType.REAL,
        db_index=True,
        help_text="Distinguishes real production financial records from demo/test records"
    )
    void_reason = models.TextField(
        blank=True,
        default='',
        help_text="Mandatory justification recorded when a transaction is voided"
    )
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='voided_expenses'
    )
    voided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-transaction_date', '-created_at', '-id']
        indexes = [
            models.Index(fields=['transaction_date', 'status']),
            models.Index(fields=['transaction_type', 'status']),
            models.Index(fields=['category', 'transaction_date']),
            models.Index(fields=['status']),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(amount__gt=0),
                name='expense_amount_positive'
            )
        ]

    def __str__(self):
        return f"[{self.voucher_number}] {self.transaction_date} - {self.get_transaction_type_display()}: ₹{self.amount}"


class CashReconciliation(models.Model):
    """
    Records periodic cash count verifications against the ledger balance.
    Never modifies historical transactions; records opening, period cash-in, cash-out,
    expected closing balance vs physically counted amount, and notes any discrepancy.
    """
    reconciliation_date = models.DateField(default=timezone.localdate, db_index=True)
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    opening_balance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_cash_in = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_cash_out = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    expected_closing_balance = models.DecimalField(max_digits=12, decimal_places=2)
    physical_cash_count = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Physically counted cash in drawer/petty cash box"
    )
    discrepancy = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text="Physical Count minus Expected Balance (positive = surplus, negative = deficit)"
    )
    status = models.CharField(
        max_length=20,
        choices=[('MATCHED', 'Balanced / Matched'), ('DISCREPANCY', 'Discrepancy / Variance')],
        default='MATCHED'
    )
    reconciled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='cash_reconciliations'
    )
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-reconciliation_date', '-created_at']
        verbose_name = 'Cash Reconciliation'
        verbose_name_plural = 'Cash Reconciliations'

    def __str__(self):
        return f"Reconciliation {self.reconciliation_date}: Expected ₹{self.expected_closing_balance} vs Actual ₹{self.physical_cash_count} ({self.status})"

    def save(self, *args, **kwargs):
        self.discrepancy = self.physical_cash_count - self.expected_closing_balance
        if self.discrepancy == Decimal('0.00'):
            self.status = 'MATCHED'
        else:
            self.status = 'DISCREPANCY'
        super().save(*args, **kwargs)


class ReimbursementStatus(models.TextChoices):
    DRAFT = 'DRAFT', 'Draft'
    PENDING_APPROVAL = 'PENDING_APPROVAL', 'Pending Approval'
    APPROVED = 'APPROVED', 'Approved'
    REJECTED = 'REJECTED', 'Rejected'
    PAID = 'PAID', 'Paid'
    CANCELLED = 'CANCELLED', 'Cancelled'


def reimbursement_receipt_path(instance, filename):
    """
    Generate clean, collision-free upload path for reimbursement receipts:
    reimbursements/YYYY/MM/<reimbursement_num>_<uuid>.<ext>
    """
    ext = os.path.splitext(filename)[1].lower()
    clean_num = re.sub(r'[^a-zA-Z0-9_-]', '_', instance.reimbursement_number or 'reimbursement')
    date_str = (instance.application_date or timezone.now().date()).strftime('%Y/%m')
    safe_uuid = uuid.uuid4().hex[:8]
    return f"reimbursements/{date_str}/{clean_num}_{safe_uuid}{ext}"


class Reimbursement(models.Model):
    """
    Digital implementation of the company's physical Reimbursement Form.
    Matches the official Arco physical reimbursement voucher template with
    line items, manager approval workflow, PDF export, and optional cash ledger link.
    """
    reimbursement_number = models.CharField(max_length=50, unique=True, db_index=True)
    applicant_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='reimbursements',
        help_text="User account that submitted the reimbursement"
    )
    employee = models.ForeignKey(
        'employees.Employee',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reimbursements',
        help_text="Linked employee profile if available"
    )
    employee_name = models.CharField(max_length=200, help_text="Full Name on form")
    employee_id_code = models.CharField(max_length=50, blank=True, default='', help_text="Employee ID (e.g. EMP001)")
    department_name = models.CharField(max_length=150, blank=True, default='', help_text="Department name")
    manager_name = models.CharField(max_length=200, blank=True, default='', help_text="Manager / Supervisor name")
    application_date = models.DateField(default=timezone.localdate, db_index=True)
    purpose = models.CharField(max_length=500, help_text="Business justification/purpose for the expenses")
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Sum total of all line items in INR (₹)"
    )
    status = models.CharField(
        max_length=30,
        choices=ReimbursementStatus.choices,
        default=ReimbursementStatus.PENDING_APPROVAL,
        db_index=True
    )
    receipt_attachment = models.FileField(
        upload_to=reimbursement_receipt_path,
        null=True,
        blank=True,
        validators=[validate_receipt_file],
        help_text="Supporting bills, invoices, receipts (PDF, PNG, JPG, WEBP)"
    )
    employee_signature = models.TextField(
        blank=True,
        default='',
        help_text="Base64 PNG signature or data URL of employee"
    )
    employee_signature_date = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when employee digitally acknowledged and submitted the form"
    )
    manager_signature = models.TextField(
        blank=True,
        default='',
        help_text="Base64 PNG signature or data URL of approver/manager"
    )
    approver_name = models.CharField(
        max_length=200,
        default='David Kim',
        help_text="Designated authority name (defaults to existing dummy manager David Kim)"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_reimbursements'
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rejected_reimbursements'
    )
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default='', help_text="Reason provided if rejected")
    expense_transaction = models.ForeignKey(
        'ExpenseTransaction',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reimbursements',
        help_text="Linked petty cash ledger transaction when paid"
    )
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='paid_reimbursements'
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_reference = models.CharField(max_length=100, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-application_date', '-created_at', '-id']
        indexes = [
            models.Index(fields=['application_date', 'status']),
            models.Index(fields=['status']),
            models.Index(fields=['applicant_user', 'status']),
        ]

    def __str__(self):
        return f"[{self.reimbursement_number}] {self.employee_name} - ₹{self.total_amount} ({self.get_status_display()})"


class ReimbursementItem(models.Model):
    """
    Itemized expense row within a Reimbursement Form.
    Matches table columns: Date, Description, Expensive Type, Amount.
    """
    reimbursement = models.ForeignKey(
        Reimbursement,
        on_delete=models.CASCADE,
        related_name='items'
    )
    item_date = models.DateField(help_text="Date the expense was incurred")
    description = models.CharField(max_length=500, help_text="Detailed item description")
    expense_type = models.CharField(
        max_length=150,
        help_text="Type/category of expense (e.g. Travel, Food, Supplies). Labeled 'Expensive Type' on template."
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        help_text="Line item amount in INR (₹)"
    )
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.item_date} | {self.description[:30]} | ₹{self.amount}"


