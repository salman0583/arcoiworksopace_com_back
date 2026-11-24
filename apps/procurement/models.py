import os
from decimal import Decimal
from django.db import models
from django.conf import settings
from django.utils import timezone
from django.core.exceptions import ValidationError


def validate_quotation_file(value):
    ext = os.path.splitext(value.name)[1].lower()
    valid_extensions = ['.pdf', '.xlsx', '.xls', '.csv', '.docx', '.doc', '.jpg', '.jpeg', '.png']
    if ext not in valid_extensions:
        raise ValidationError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(valid_extensions)}"
        )
    max_size = 15 * 1024 * 1024  # 15 MB
    if value.size > max_size:
        raise ValidationError("File size must be 15MB or less.")


def procurement_quotation_path(instance, filename):
    req_id = instance.procurement.request_id if instance.procurement else 'general'
    return f"procurement/{req_id}/quotations/{filename}"


def procurement_order_path(instance, filename):
    return f"procurement/{instance.request_id}/orders/{filename}"


def procurement_receiving_path(instance, filename):
    req_id = instance.procurement.request_id if instance.procurement else 'general'
    return f"procurement/{req_id}/receiving/{filename}"


class RequestType(models.TextChoices):
    HARDWARE = 'hardware', 'Hardware'
    SOFTWARE = 'software', 'Software'
    LICENSE = 'license', 'License / Subscription'
    IT_SERVICE = 'it_service', 'IT Service'
    NETWORK = 'network', 'Network / Internet'
    ACCESSORIES = 'accessories', 'Accessories & Peripherals'
    OFFICE_SUPPLIES = 'office_supplies', 'Office Supplies'
    OTHER = 'other', 'Other'


class ProcurementPriority(models.TextChoices):
    LOW = 'low', 'Low'
    MEDIUM = 'medium', 'Medium'
    HIGH = 'high', 'High'
    URGENT = 'urgent', 'Urgent'


class ProcurementStatus(models.TextChoices):
    DRAFT = 'draft', 'Draft'
    SUBMITTED = 'submitted', 'Submitted'
    UNDER_REVIEW = 'under_review', 'Under Review'
    QUOTATIONS_RECEIVED = 'quotations_received', 'Quotations Received'
    PENDING_APPROVAL = 'pending_approval', 'Pending Approval'
    APPROVED = 'approved', 'Approved'
    REJECTED = 'rejected', 'Rejected'
    ORDERED = 'ordered', 'Order Placed'
    PARTIALLY_RECEIVED = 'partially_received', 'Partially Received'
    RECEIVED = 'received', 'Received'
    COMPLETED = 'completed', 'Completed'
    CANCELLED = 'cancelled', 'Cancelled'


class ReceivingCondition(models.TextChoices):
    GOOD = 'good', 'Good Condition'
    DAMAGED = 'damaged', 'Damaged'
    ACCEPTABLE = 'acceptable', 'Acceptable / Minor Blemish'


class ProcurementRequest(models.Model):
    """
    Core Procurement Request tracking IT purchases from request through quotation,
    vendor selection, order, receiving, and asset creation / software license updating.
    """
    request_id = models.CharField(max_length=30, unique=True, db_index=True)  # PR-2026-0001
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='procurement_requests',
    )
    requested_for = models.ForeignKey(
        'employees.Employee',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='procurement_requests_for',
        help_text='Intended recipient/beneficiary of this procurement',
    )
    department = models.ForeignKey(
        'employees.Department',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='procurements',
    )
    request_type = models.CharField(
        max_length=30,
        choices=RequestType.choices,
        default=RequestType.HARDWARE,
        db_index=True,
    )
    item_name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    quantity = models.PositiveIntegerField(default=1)
    received_quantity = models.PositiveIntegerField(default=0)

    # Financial tracking
    estimated_unit_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    estimated_total_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    actual_unit_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    actual_total_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    priority = models.CharField(
        max_length=20,
        choices=ProcurementPriority.choices,
        default=ProcurementPriority.MEDIUM,
        db_index=True,
    )
    business_justification = models.TextField()

    # Vendor integration
    preferred_vendor = models.ForeignKey(
        'vendors.Vendor',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='preferred_procurements',
    )
    actual_vendor = models.ForeignKey(
        'vendors.Vendor',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='procurements',
    )

    # Quotation & Vendor Selection
    selected_quotation = models.ForeignKey(
        'ProcurementQuotation',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='selected_for_procurements',
    )
    selection_reason = models.TextField(blank=True)
    selection_date = models.DateTimeField(null=True, blank=True)
    selected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='procurements_vendor_selected',
    )

    required_by_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=30,
        choices=ProcurementStatus.choices,
        default=ProcurementStatus.DRAFT,
        db_index=True,
    )

    # Order tracking
    order_number = models.CharField(max_length=100, blank=True)  # PO-2026-001
    order_date = models.DateField(null=True, blank=True)
    expected_delivery_date = models.DateField(null=True, blank=True)
    actual_delivery_date = models.DateField(null=True, blank=True)
    payment_terms = models.CharField(max_length=100, blank=True)
    delivery_address = models.CharField(max_length=300, blank=True)
    order_document = models.FileField(
        upload_to=procurement_order_path,
        null=True,
        blank=True,
        validators=[validate_quotation_file],
    )
    order_notes = models.TextField(blank=True)

    # Approval tracking
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='procurements_approved',
    )
    approved_date = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='procurements_rejected',
    )
    rejected_date = models.DateTimeField(null=True, blank=True)
    approval_comment = models.TextField(blank=True)

    # Module Linkages
    linked_ticket = models.ForeignKey(
        'tickets.Ticket',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='procurements',
        help_text='Optional ticket that prompted this procurement',
    )
    linked_software = models.ForeignKey(
        'software.Software',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='procurements',
        help_text='Associated software record if purchasing software/licenses',
    )

    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Procurement Request'
        verbose_name_plural = 'Procurement Requests'

    def __str__(self):
        return f'{self.request_id} — {self.item_name} ({self.get_status_display()})'

    def save(self, *args, **kwargs):
        if not self.request_id:
            year = timezone.now().year
            last_req = ProcurementRequest.objects.filter(
                request_id__startswith=f'PR-{year}-'
            ).order_by('id').last()
            if last_req and last_req.request_id:
                try:
                    seq = int(last_req.request_id.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    seq = 1
            else:
                seq = 1
            self.request_id = f'PR-{year}-{seq:04d}'

        # Compute estimated total if missing or updated
        if self.estimated_unit_cost is not None and self.quantity:
            self.estimated_total_cost = self.estimated_unit_cost * self.quantity

        # Compute actual total if actual unit cost provided
        if self.actual_unit_cost is not None and self.quantity:
            self.actual_total_cost = self.actual_unit_cost * self.quantity

        super().save(*args, **kwargs)

    @property
    def pending_quantity(self) -> int:
        return max(0, self.quantity - self.received_quantity)

    @property
    def is_fully_received(self) -> bool:
        return self.received_quantity >= self.quantity

    @property
    def cost_variance(self):
        if self.actual_total_cost is not None and self.estimated_total_cost is not None:
            return self.actual_total_cost - self.estimated_total_cost
        return None


class ProcurementQuotation(models.Model):
    """
    Multiple vendor quotations attached to a single ProcurementRequest.
    Preserves all alternative proposals for auditing, comparison, and vendor selection.
    """
    procurement = models.ForeignKey(
        ProcurementRequest,
        on_delete=models.CASCADE,
        related_name='quotations',
    )
    quotation_number = models.CharField(max_length=100)  # e.g. Q-101, QUOT-2026-DELL-01
    vendor = models.ForeignKey(
        'vendors.Vendor',
        on_delete=models.CASCADE,
        related_name='procurement_quotations',
    )
    vendor_name = models.CharField(max_length=200, blank=True)
    quotation_date = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=10, default='INR')

    subtotal = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    delivery_timeline = models.CharField(max_length=100, blank=True, help_text="e.g. 5-7 business days, 2 weeks")
    payment_terms = models.CharField(max_length=100, blank=True, help_text="e.g. Net 30 days, 100% advance")
    warranty_terms = models.CharField(max_length=200, blank=True, help_text="e.g. 3 Years OEM on-site warranty")
    notes = models.TextField(blank=True)

    attachment = models.FileField(
        upload_to=procurement_quotation_path,
        null=True,
        blank=True,
        validators=[validate_quotation_file],
    )

    is_selected = models.BooleanField(default=False)
    selection_notes = models.TextField(blank=True)
    selected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='selected_procurement_quotations',
    )
    selected_at = models.DateTimeField(null=True, blank=True)

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='uploaded_procurement_quotations',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['total_amount', '-created_at']
        verbose_name = 'Procurement Quotation'
        verbose_name_plural = 'Procurement Quotations'

    def __str__(self):
        return f"{self.quotation_number} - {self.vendor.name} ({self.total_amount} {self.currency})"

    def save(self, *args, **kwargs):
        if not self.vendor_name and self.vendor:
            self.vendor_name = self.vendor.name
        if not self.subtotal:
            self.subtotal = self.total_amount - (self.tax_amount or Decimal('0.00'))
        if not self.unit_price and self.procurement and self.procurement.quantity:
            self.unit_price = self.total_amount / Decimal(str(self.procurement.quantity))
        super().save(*args, **kwargs)


class ProcurementReceivingLog(models.Model):
    """
    Records physical or electronic delivery events against a procurement request.
    Supports incremental partial deliveries and full delivery.
    """
    procurement = models.ForeignKey(
        ProcurementRequest,
        on_delete=models.CASCADE,
        related_name='receiving_logs',
    )
    received_date = models.DateField(default=timezone.localdate)
    quantity_received = models.PositiveIntegerField()

    condition = models.CharField(
        max_length=20,
        choices=ReceivingCondition.choices,
        default=ReceivingCondition.GOOD,
    )
    notes = models.TextField(blank=True)
    receiving_document = models.FileField(
        upload_to=procurement_receiving_path,
        null=True,
        blank=True,
        validators=[validate_quotation_file],
    )
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='received_procurements',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-received_date', '-created_at']

    def __str__(self):
        return f'{self.procurement.request_id} received {self.quantity_received} on {self.received_date}'


class ProcurementQuotationItem(models.Model):
    """
    Normalized line items extracted from vendor quotation spreadsheets (.xlsx / .csv).
    Enables item-by-item multi-vendor pricing, quantity, and spec comparisons.
    """
    quotation = models.ForeignKey(
        ProcurementQuotation,
        on_delete=models.CASCADE,
        related_name='items',
    )
    item_name = models.CharField(max_length=255)
    normalized_name = models.CharField(max_length=255, db_index=True)
    description = models.TextField(blank=True)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    line_total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    row_number = models.PositiveIntegerField(default=1)
    match_key = models.CharField(max_length=255, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['row_number', 'id']
        verbose_name = 'Procurement Quotation Item'
        verbose_name_plural = 'Procurement Quotation Items'

    def __str__(self):
        return f"{self.item_name} (Qty: {self.quantity}, Rate: {self.unit_price})"

    def save(self, *args, **kwargs):
        if not self.normalized_name and self.item_name:
            from .services import normalize_item_name
            self.normalized_name = normalize_item_name(self.item_name)
        if not self.match_key and self.normalized_name:
            self.match_key = self.normalized_name
        if self.line_total is None or self.line_total == Decimal('0.00'):
            self.line_total = self.unit_price * Decimal(str(self.quantity))
        super().save(*args, **kwargs)

