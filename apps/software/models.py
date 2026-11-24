from django.db import models
from django.conf import settings
from django.utils import timezone
from datetime import timedelta


class SoftwareCategory(models.TextChoices):
    OPERATING_SYSTEM = 'operating_system', 'Operating System'
    PRODUCTIVITY = 'productivity', 'Productivity'
    SECURITY = 'security', 'Security'
    DEVELOPMENT = 'development', 'Development'
    COMMUNICATION = 'communication', 'Communication'
    DESIGN = 'design', 'Design'
    DATABASE = 'database', 'Database'
    VPN_REMOTE = 'vpn_remote', 'VPN / Remote Access'
    HOSTING_INFRASTRUCTURE = 'hosting_infrastructure', 'Hosting / Infrastructure'
    OTHER = 'other', 'Other'


class LicenseType(models.TextChoices):
    SUBSCRIPTION = 'subscription', 'Subscription'
    PER_USER = 'per_user', 'Per User'
    PER_DEVICE = 'per_device', 'Per Device'
    PERPETUAL = 'perpetual', 'Perpetual'
    TRIAL = 'trial', 'Trial'
    OPEN_SOURCE = 'open_source', 'Free / Open Source'
    OTHER = 'other', 'Other'


class SoftwareStatus(models.TextChoices):
    ACTIVE = 'active', 'Active'
    EXPIRING_SOON = 'expiring_soon', 'Expiring Soon'
    EXPIRED = 'expired', 'Expired'
    SUSPENDED = 'suspended', 'Suspended'
    RETIRED = 'retired', 'Retired'


class AllocationScope(models.TextChoices):
    COMPANY_WIDE = 'company_wide', 'Company-wide'
    USER_SPECIFIC = 'user_specific', 'User-specific'
    INFRASTRUCTURE = 'infrastructure', 'Infrastructure'
    DEVICE_SPECIFIC = 'device_specific', 'Device-specific'


class Software(models.Model):
    """
    Software and license record for company software assets.
    """
    software_id = models.CharField(max_length=20, unique=True, db_index=True)  # SW-0001
    name = models.CharField(max_length=200, db_index=True)
    publisher = models.CharField(max_length=200, db_index=True)  # Original Publisher / Maker
    vendor = models.ForeignKey(
        'vendors.Vendor',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='software_licenses',
    )
    version = models.CharField(max_length=50, blank=True)

    category = models.CharField(
        max_length=40,
        choices=SoftwareCategory.choices,
        default=SoftwareCategory.PRODUCTIVITY,
        db_index=True,
    )
    allocation_scope = models.CharField(
        max_length=30,
        choices=AllocationScope.choices,
        default=AllocationScope.USER_SPECIFIC,
        db_index=True,
    )
    license_type = models.CharField(
        max_length=30,
        choices=LicenseType.choices,
        default=LicenseType.SUBSCRIPTION,
        db_index=True,
    )
    license_key = models.TextField(blank=True)  # Protected: Admin/IT Support only, hidden from employees
    total_licenses = models.PositiveIntegerField(default=1)
    used_licenses = models.PositiveIntegerField(default=0)
    purchase_date = models.DateField(null=True, blank=True)
    license_start_date = models.DateField(null=True, blank=True)
    license_expiry_date = models.DateField(null=True, blank=True, db_index=True)
    cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)  # Protected
    status = models.CharField(
        max_length=25,
        choices=SoftwareStatus.choices,
        default=SoftwareStatus.ACTIVE,
        db_index=True,
    )
    display_order = models.PositiveIntegerField(default=100, db_index=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='software_created',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'name']
        verbose_name_plural = 'Software'

    def __str__(self):
        return f'{self.name} ({self.software_id})'

    @property
    def available_licenses(self) -> int:
        return max(0, self.total_licenses - self.used_licenses)

    @property
    def utilization_percentage(self) -> float:
        if self.total_licenses == 0:
            return 0.0
        return round((self.used_licenses / self.total_licenses) * 100, 1)

    @property
    def computed_status(self) -> str:
        """
        Dynamically calculates status based on expiration dates
        unless explicitly retired or suspended.
        """
        if self.status in [SoftwareStatus.SUSPENDED, SoftwareStatus.RETIRED]:
            return self.status

        if self.license_expiry_date:
            today = timezone.now().date()
            if self.license_expiry_date < today:
                return SoftwareStatus.EXPIRED
            if self.license_expiry_date <= today + timedelta(days=30):
                return SoftwareStatus.EXPIRING_SOON

        return SoftwareStatus.ACTIVE

    def sync_status_and_counts(self, save: bool = True):
        """
        Recalculates used licenses from active assignments and checks expiration.
        """
        self.used_licenses = self.assignments.filter(is_active=True).count()
        new_status = self.computed_status
        if self.status not in [SoftwareStatus.SUSPENDED, SoftwareStatus.RETIRED]:
            self.status = new_status
        if save:
            self.save(update_fields=['used_licenses', 'status', 'updated_at'])


class SoftwareAssignment(models.Model):
    """
    Tracks which employee and/or device asset is using a software license.
    Preserves complete historical custody/revocation logs.
    """
    software = models.ForeignKey(
        Software,
        on_delete=models.CASCADE,
        related_name='assignments',
        db_index=True,
    )
    employee = models.ForeignKey(
        'employees.Employee',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='software_assignments',
        db_index=True,
    )
    asset = models.ForeignKey(
        'assets.Asset',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='software_assignments',
        db_index=True,
    )
    assigned_date = models.DateField(default=timezone.now)
    revoked_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='software_assignments_granted',
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-assigned_date', '-created_at']

    def __str__(self):
        target = self.employee.full_name if self.employee else (self.asset.name if self.asset else 'Unknown')
        state = 'Active' if self.is_active else 'Revoked'
        return f'{self.software.name} → {target} ({state})'


class SoftwareHistory(models.Model):
    """
    Append-only audit trail for all software lifecycle and license actions.
    """
    software = models.ForeignKey(
        Software,
        on_delete=models.CASCADE,
        related_name='history',
        db_index=True,
    )
    action = models.CharField(max_length=100, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    actor_name = models.CharField(max_length=200, blank=True)
    details = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f'[{self.timestamp:%Y-%m-%d %H:%M}] {self.software.software_id} - {self.action} by {self.actor_name}'
