from django.db import models
from django.conf import settings


class AuditLog(models.Model):
    """
    Append-only audit trail recording critical actions across the system.
    Strictly read-only for administrators; users cannot edit or delete records.
    """
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    actor_name = models.CharField(max_length=200, blank=True)
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=50, db_index=True)
    target_id = models.CharField(max_length=100, blank=True, db_index=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f'[{self.timestamp:%Y-%m-%d %H:%M}] {self.actor_name} — {self.action}: {self.target_id}'


class Notification(models.Model):
    """
    In-app notifications for users regarding ticket lifecycle events.
    """
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        db_index=True,
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    ticket = models.ForeignKey(
        'tickets.Ticket',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
    )
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Notification for {self.recipient.email}: {self.title}'


import os
import uuid
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator


def validate_logo_file(file):
    max_size = 2 * 1024 * 1024  # 2 MB
    if file.size > max_size:
        raise ValidationError(f"Logo image file cannot exceed 2 MB. Current size: {file.size / (1024 * 1024):.2f} MB.")
    allowed_exts = ['.png', '.jpg', '.jpeg', '.svg', '.webp']
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in allowed_exts:
        raise ValidationError(f"Unsupported format '{ext}'. Allowed logo formats: {', '.join(allowed_exts)}.")


def company_logo_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"company/branding/logo_{uuid.uuid4().hex[:8]}{ext}"


hex_color_validator = RegexValidator(
    regex=r'^#([A-Fa-f0-9]{6})$',
    message='Enter a valid 6-character hex color code (e.g. #2563EB).'
)


class CompanySetting(models.Model):
    """
    Singleton configuration storing organization profile and white-label branding.
    Configurable by IT Administrator and Super Administrator.
    """
    company_name = models.CharField(max_length=150, default='ARCO Workplace')
    tagline = models.CharField(max_length=255, default='Operations & Workplace Management Platform', blank=True)
    logo = models.FileField(
        upload_to=company_logo_path,
        null=True,
        blank=True,
        validators=[validate_logo_file],
        help_text="Company brand logo (PNG, JPG, SVG, WEBP - max 2MB)"
    )
    primary_color = models.CharField(
        max_length=7,
        default='#2563EB',
        validators=[hex_color_validator],
        help_text="Primary theme hex color (e.g. #2563EB)"
    )
    company_email = models.EmailField(default='support@example.com', blank=True)
    phone_number = models.CharField(max_length=50, default='+1 (555) 019-2834', blank=True)
    website = models.URLField(default='https://workplace.example.com', blank=True)
    address = models.TextField(default='100 Innovation Way, Suite 400, Tech City', blank=True)
    currency_symbol = models.CharField(max_length=5, default='₹')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Company Setting'
        verbose_name_plural = 'Company Settings'

    def __str__(self):
        return f"{self.company_name} Settings (id={self.id})"

    @classmethod
    def get_settings(cls):
        setting = cls.objects.first()
        if not setting:
            setting = cls.objects.create(id=1)
        return setting

