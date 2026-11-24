import os
import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone


def generate_service_request_id():
    """
    Generates SR-YYYY-NNNN format service request numbers.
    E.g. SR-2026-0001
    """
    year = timezone.now().year
    prefix = f'SR-{year}-'
    last = (
        ServiceRequest.objects.filter(request_id__startswith=prefix)
        .order_by('-request_id')
        .first()
    )
    if last:
        try:
            last_seq = int(last.request_id.split('-')[-1])
        except (ValueError, IndexError):
            last_seq = 0
    else:
        last_seq = 0
    return f'{prefix}{str(last_seq + 1).zfill(4)}'


def service_request_attachment_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    safe_name = f'{uuid.uuid4().hex}{ext}'
    return f'service_requests/{instance.service_request.id}/{safe_name}'


class RequestType(models.TextChoices):
    SOFTWARE_ACCESS = 'software_access', 'Software Access'
    HARDWARE_REQUEST = 'hardware_request', 'Hardware Request'
    ACCESS_REQUEST = 'access_request', 'Access Request'
    VPN_REQUEST = 'vpn_request', 'VPN Request'
    ACCOUNT_PERMISSION = 'account_permission', 'Account / Permission Request'
    EQUIPMENT_REPLACEMENT = 'equipment_replacement', 'Equipment Replacement'
    NEW_EQUIPMENT = 'new_equipment', 'New Equipment'
    PERIPHERAL_REQUEST = 'peripheral_request', 'Peripheral Request'
    IT_SERVICE = 'it_service', 'IT Service'
    OTHER = 'other', 'Other'


class RequestPriority(models.TextChoices):
    LOW = 'low', 'Low'
    MEDIUM = 'medium', 'Medium'
    HIGH = 'high', 'High'
    URGENT = 'urgent', 'Urgent'


class RequestStatus(models.TextChoices):
    DRAFT = 'draft', 'Draft'
    SUBMITTED = 'submitted', 'Submitted'
    UNDER_REVIEW = 'under_review', 'Under Review'
    PENDING_APPROVAL = 'pending_approval', 'Pending Approval'
    APPROVED = 'approved', 'Approved'
    REJECTED = 'rejected', 'Rejected'
    IN_PROGRESS = 'in_progress', 'In Progress'
    WAITING_FOR_USER = 'waiting_for_user', 'Waiting for User'
    COMPLETED = 'completed', 'Completed'
    CANCELLED = 'cancelled', 'Cancelled'


class CommentType(models.TextChoices):
    PUBLIC = 'public', 'Public Comment'
    INTERNAL = 'internal', 'Internal Note'


class ServiceRequest(models.Model):
    request_id = models.CharField(max_length=30, unique=True, db_index=True)
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='service_requests',
    )
    requested_for = models.ForeignKey(
        'employees.Employee',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='service_requests_for',
        help_text='Intended recipient/employee of this service request',
    )
    department = models.ForeignKey(
        'employees.Department',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='service_requests',
    )
    request_type = models.CharField(
        max_length=40,
        choices=RequestType.choices,
        default=RequestType.SOFTWARE_ACCESS,
        db_index=True,
    )
    subject = models.CharField(max_length=200)
    description = models.TextField()
    priority = models.CharField(
        max_length=20,
        choices=RequestPriority.choices,
        default=RequestPriority.MEDIUM,
        db_index=True,
    )
    business_justification = models.TextField(blank=True)
    required_by_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=30,
        choices=RequestStatus.choices,
        default=RequestStatus.SUBMITTED,
        db_index=True,
    )

    # Assignment
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_service_requests',
    )
    assigned_date = models.DateTimeField(null=True, blank=True)

    # Approval
    approval_required = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='approved_service_requests',
    )
    approved_date = models.DateTimeField(null=True, blank=True)
    approval_comment = models.TextField(blank=True)

    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='rejected_service_requests',
    )
    rejected_date = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    # Completion
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='completed_service_requests',
    )
    completed_date = models.DateTimeField(null=True, blank=True)

    # Cancellation
    cancelled_date = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)

    # Notes
    notes = models.TextField(blank=True)

    # Cross-module relationships (Single source of truth)
    linked_ticket = models.ForeignKey(
        'tickets.Ticket',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='service_requests',
        help_text='Optional ticket that handles technical resolution for this request',
    )
    linked_asset = models.ForeignKey(
        'assets.Asset',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='service_requests',
        help_text='Associated hardware asset assigned for this request',
    )
    linked_software = models.ForeignKey(
        'software.Software',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='service_requests',
        help_text='Associated software package requested/assigned',
    )
    linked_procurement = models.ForeignKey(
        'procurement.ProcurementRequest',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='service_requests',
        help_text='Optional procurement order created if new purchase is required',
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.request_id} - {self.subject} ({self.get_status_display()})'

    def save(self, *args, **kwargs):
        if not self.request_id:
            self.request_id = generate_service_request_id()
        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        if not self.required_by_date:
            return False
        if self.status in [RequestStatus.COMPLETED, RequestStatus.CANCELLED, RequestStatus.REJECTED]:
            return False
        return self.required_by_date < timezone.now().date()


class ServiceRequestComment(models.Model):
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name='comments',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='service_request_comments',
    )
    comment_type = models.CharField(
        max_length=20,
        choices=CommentType.choices,
        default=CommentType.PUBLIC,
    )
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'[{self.comment_type}] on {self.service_request.request_id} by {self.author.email}'


class ServiceRequestAttachment(models.Model):
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name='attachments',
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='service_request_attachments',
    )
    file = models.FileField(upload_to=service_request_attachment_path)
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField(help_text='Size in bytes')
    content_type = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.service_request.request_id} — {self.original_filename}'
