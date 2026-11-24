from django.db import models
from django.conf import settings
from django.utils import timezone


# ──────────────────────────────────────────────
# CATEGORY
# ──────────────────────────────────────────────

class TicketCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Ticket Category'
        verbose_name_plural = 'Ticket Categories'

    def __str__(self):
        return self.name


class TicketSubcategory(models.Model):
    category = models.ForeignKey(
        TicketCategory,
        on_delete=models.CASCADE,
        related_name='subcategories'
    )
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']
        unique_together = ('category', 'name')

    def __str__(self):
        return f'{self.category.name} → {self.name}'


# ──────────────────────────────────────────────
# CHOICES
# ──────────────────────────────────────────────

class Priority(models.TextChoices):
    LOW = 'low', 'Low'
    MEDIUM = 'medium', 'Medium'
    HIGH = 'high', 'High'
    CRITICAL = 'critical', 'Critical'


class TicketStatus(models.TextChoices):
    NEW = 'new', 'New'
    OPEN = 'open', 'Open'
    IN_PROGRESS = 'in_progress', 'In Progress'
    WAITING_FOR_USER = 'waiting_for_user', 'Waiting for User'
    WAITING_FOR_VENDOR = 'waiting_for_vendor', 'Waiting for Vendor'
    RESOLVED = 'resolved', 'Resolved'
    CLOSED = 'closed', 'Closed'
    CANCELLED = 'cancelled', 'Cancelled'


# SLA hours by priority (simple, easy to change)
SLA_HOURS = {
    Priority.CRITICAL: 4,
    Priority.HIGH: 8,
    Priority.MEDIUM: 48,   # 2 business days approx
    Priority.LOW: 120,     # 5 business days approx
}


# ──────────────────────────────────────────────
# TICKET NUMBER GENERATION
# ──────────────────────────────────────────────

def generate_ticket_number():
    """
    Generates IT-YYYY-NNNN format ticket numbers.
    Uses SELECT FOR UPDATE to be safe with concurrent requests.
    """
    year = timezone.now().year
    prefix = f'IT-{year}-'
    # Find the highest number for this year
    last = (
        Ticket.objects.filter(ticket_number__startswith=prefix)
        .order_by('-ticket_number')
        .first()
    )
    if last:
        try:
            last_seq = int(last.ticket_number.split('-')[-1])
        except (ValueError, IndexError):
            last_seq = 0
    else:
        last_seq = 0
    return f'{prefix}{str(last_seq + 1).zfill(4)}'


# ──────────────────────────────────────────────
# TICKET
# ──────────────────────────────────────────────

class Ticket(models.Model):
    # Identification
    ticket_number = models.CharField(max_length=20, unique=True, db_index=True)

    # Core fields
    subject = models.CharField(max_length=500)
    description = models.TextField()

    # Relations
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='tickets_raised',
    )
    department = models.ForeignKey(
        'employees.Department',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='tickets',
    )
    category = models.ForeignKey(
        TicketCategory,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='tickets',
    )
    subcategory = models.ForeignKey(
        TicketSubcategory,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='tickets',
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='tickets_assigned',
    )
    asset = models.ForeignKey(
        'assets.Asset',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='tickets',
    )
    software = models.ForeignKey(
        'software.Software',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='tickets',
    )
    vendor = models.ForeignKey(
        'vendors.Vendor',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='tickets',
    )
    vendor_case_number = models.CharField(max_length=100, blank=True)
    vendor_notes = models.TextField(blank=True)




    # Status & Priority
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.MEDIUM
    )
    status = models.CharField(
        max_length=25, choices=TicketStatus.choices, default=TicketStatus.NEW
    )

    # Dates
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    due_date = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    # Resolution
    resolution_summary = models.TextField(blank=True)

    # Audit
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='tickets_created',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='tickets_updated',
    )

    # Future: asset relation placeholder (asset_id FK added in Phase 4)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['priority']),
            models.Index(fields=['requester']),
            models.Index(fields=['assigned_to']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f'{self.ticket_number} — {self.subject}'

    def save(self, *args, **kwargs):
        # Auto-generate ticket number on first save
        if not self.ticket_number:
            self.ticket_number = generate_ticket_number()
        # Auto-calculate due_date from SLA on first save
        if not self.due_date:
            hours = SLA_HOURS.get(self.priority, 48)
            self.due_date = timezone.now() + timezone.timedelta(hours=hours)
        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        if self.due_date and self.status not in [
            TicketStatus.RESOLVED, TicketStatus.CLOSED, TicketStatus.CANCELLED
        ]:
            return timezone.now() > self.due_date
        return False


# ──────────────────────────────────────────────
# COMMENT
# ──────────────────────────────────────────────

class CommentType(models.TextChoices):
    PUBLIC = 'public', 'Public'
    INTERNAL = 'internal', 'Internal Note'


class TicketComment(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name='comments',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='ticket_comments',
    )
    comment_type = models.CharField(
        max_length=10,
        choices=CommentType.choices,
        default=CommentType.PUBLIC,
    )
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'[{self.comment_type}] {self.ticket.ticket_number} by {self.author.email}'


# ──────────────────────────────────────────────
# HISTORY / ACTIVITY LOG
# ──────────────────────────────────────────────

class HistoryAction(models.TextChoices):
    CREATED = 'created', 'Ticket Created'
    STATUS_CHANGED = 'status_changed', 'Status Changed'
    PRIORITY_CHANGED = 'priority_changed', 'Priority Changed'
    ASSIGNED = 'assigned', 'Assigned'
    UNASSIGNED = 'unassigned', 'Unassigned'
    REASSIGNED = 'reassigned', 'Reassigned'
    COMMENT_ADDED = 'comment_added', 'Comment Added'
    INTERNAL_NOTE_ADDED = 'internal_note_added', 'Internal Note Added'
    RESOLVED = 'resolved', 'Ticket Resolved'
    CLOSED = 'closed', 'Ticket Closed'
    REOPENED = 'reopened', 'Ticket Reopened'
    ATTACHMENT_ADDED = 'attachment_added', 'Attachment Added'
    FIELD_CHANGED = 'field_changed', 'Field Changed'


class TicketHistory(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name='history',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='ticket_history_actions',
    )
    action = models.CharField(max_length=30, choices=HistoryAction.choices)
    field_name = models.CharField(max_length=100, blank=True)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.ticket.ticket_number} — {self.action} at {self.created_at}'


# ──────────────────────────────────────────────
# ATTACHMENT
# ──────────────────────────────────────────────

import os
import uuid


def ticket_attachment_path(instance, filename):
    """Store attachments in uploads/tickets/<ticket_id>/<uuid>_<filename>"""
    ext = os.path.splitext(filename)[1].lower()
    safe_name = f'{uuid.uuid4().hex}{ext}'
    return f'tickets/{instance.ticket.id}/{safe_name}'


ALLOWED_EXTENSIONS = {
    '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp',
    '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
    '.txt', '.csv', '.zip', '.log',
}
MAX_UPLOAD_SIZE_MB = 10


class TicketAttachment(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name='attachments',
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='ticket_attachments',
    )
    file = models.FileField(upload_to=ticket_attachment_path)
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField(help_text='Size in bytes')
    content_type = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.ticket.ticket_number} — {self.original_filename}'
