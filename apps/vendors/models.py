from django.db import models
from django.conf import settings
from django.utils import timezone
from datetime import timedelta


class VendorType(models.TextChoices):
    HARDWARE_SUPPLIER = 'hardware_supplier', 'Hardware Supplier'
    SOFTWARE_VENDOR = 'software_vendor', 'Software Vendor'
    INTERNET_NETWORK = 'internet_network', 'Internet/Network Provider'
    IT_SUPPORT = 'it_support', 'IT Support Provider'
    PRINTER_AMC = 'printer_amc', 'Printer/AMC Provider'
    TELECOM = 'telecom', 'Telecom Provider'
    CLOUD_HOSTING = 'cloud_hosting', 'Cloud/Hosting Provider'
    SECURITY = 'security', 'Security Provider'
    OFFICE_TECH = 'office_tech', 'Office Technology Supplier'
    OTHER = 'other', 'Other'


class VendorStatus(models.TextChoices):
    ACTIVE = 'active', 'Active'
    INACTIVE = 'inactive', 'Inactive'
    ON_HOLD = 'on_hold', 'On Hold'
    BLOCKED = 'blocked', 'Blacklisted/Blocked'


class ContactType(models.TextChoices):
    PRIMARY = 'primary', 'Primary Contact'
    SALES = 'sales', 'Sales Contact'
    SUPPORT = 'support', 'Support Contact'
    BILLING = 'billing', 'Accounts / Billing'
    TECHNICAL = 'technical', 'Technical Account Manager'
    OTHER = 'other', 'Other'


class ContractType(models.TextChoices):
    AMC = 'amc', 'Annual Maintenance Contract (AMC)'
    SUPPORT = 'support', 'Support Agreement'
    SOFTWARE_SUB = 'software_sub', 'Software Subscription'
    INTERNET = 'internet', 'Internet / Telecom Service'
    HARDWARE_MAINT = 'hardware_maint', 'Hardware Maintenance'
    CLOUD = 'cloud', 'Cloud / Hosting Service'
    OTHER = 'other', 'Other'


class ContractStatus(models.TextChoices):
    ACTIVE = 'active', 'Active'
    EXPIRING_SOON = 'expiring_soon', 'Expiring Soon'
    EXPIRED = 'expired', 'Expired'
    TERMINATED = 'terminated', 'Terminated'
    DRAFT = 'draft', 'Draft'


class Vendor(models.Model):
    """
    Core Vendor model tracking technology providers, suppliers, and service partners.
    """
    vendor_id = models.CharField(max_length=20, unique=True, db_index=True)  # VND-0001
    name = models.CharField(max_length=200, db_index=True)
    vendor_type = models.CharField(
        max_length=40,
        choices=VendorType.choices,
        default=VendorType.HARDWARE_SUPPLIER,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=VendorStatus.choices,
        default=VendorStatus.ACTIVE,
        db_index=True,
    )

    # Primary Contact Info
    primary_contact_name = models.CharField(max_length=200, blank=True)
    primary_contact_email = models.EmailField(blank=True)
    primary_contact_phone = models.CharField(max_length=50, blank=True)
    alternate_contact = models.CharField(max_length=200, blank=True)

    # Support & Escalation
    support_email = models.EmailField(blank=True)
    support_phone = models.CharField(max_length=50, blank=True)

    # Online & Location
    website = models.URLField(max_length=300, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True, default='Hyderabad')
    country = models.CharField(max_length=100, blank=True, default='India')
    tax_id = models.CharField(max_length=100, blank=True)  # VAT / TRN

    # Operational notes
    notes = models.TextField(blank=True)

    # Metadata
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='vendors_created',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Vendor'
        verbose_name_plural = 'Vendors'

    def __str__(self):
        return f'{self.name} ({self.vendor_id})'

    @property
    def active_contracts_count(self) -> int:
        return self.contracts.exclude(status=ContractStatus.TERMINATED).count()

    @property
    def assets_count(self) -> int:
        return self.supplied_assets.count()

    @property
    def software_count(self) -> int:
        return self.software_licenses.count()


class VendorContact(models.Model):
    """
    Multiple contact persons associated with a vendor (sales, support, billing, etc.).
    """
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.CASCADE,
        related_name='contacts',
    )
    name = models.CharField(max_length=200)
    role_title = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    contact_type = models.CharField(
        max_length=30,
        choices=ContactType.choices,
        default=ContactType.SUPPORT,
    )
    is_primary = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_primary', 'name']
        verbose_name = 'Vendor Contact'
        verbose_name_plural = 'Vendor Contacts'

    def __str__(self):
        return f'{self.name} - {self.vendor.name}'


class Contract(models.Model):
    """
    Lightweight contract and service level agreement tracking.
    """
    contract_id = models.CharField(max_length=20, unique=True, db_index=True)  # CTR-0001
    name = models.CharField(max_length=200, db_index=True)
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.CASCADE,
        related_name='contracts',
    )
    contract_type = models.CharField(
        max_length=30,
        choices=ContractType.choices,
        default=ContractType.AMC,
        db_index=True,
    )
    start_date = models.DateField()
    end_date = models.DateField(db_index=True)
    renewal_date = models.DateField(null=True, blank=True)
    contract_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=10, default='AED')
    status = models.CharField(
        max_length=25,
        choices=ContractStatus.choices,
        default=ContractStatus.ACTIVE,
        db_index=True,
    )
    support_notes = models.TextField(blank=True)  # SLA terms, coverage hours
    notes = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='contracts_created',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['end_date']
        verbose_name = 'Contract'
        verbose_name_plural = 'Contracts'

    def __str__(self):
        return f'{self.name} ({self.contract_id})'

    @property
    def computed_status(self) -> str:
        """
        Dynamically calculate status based on current date.
        """
        if self.status in [ContractStatus.TERMINATED, ContractStatus.DRAFT]:
            return self.status

        today = timezone.now().date()
        if self.end_date < today:
            return ContractStatus.EXPIRED
        elif self.end_date <= today + timedelta(days=30):
            return ContractStatus.EXPIRING_SOON
        return ContractStatus.ACTIVE

    @property
    def days_remaining(self) -> int:
        today = timezone.now().date()
        return (self.end_date - today).days


class VendorHistory(models.Model):
    """
    Immutable audit history log of vendor activities.
    """
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.CASCADE,
        related_name='history',
    )
    action = models.CharField(max_length=100)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='vendor_actions',
    )
    actor_name = models.CharField(max_length=200, blank=True)
    details = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name = 'Vendor History'
        verbose_name_plural = 'Vendor History'

    def __str__(self):
        return f'[{self.timestamp:%Y-%m-%d %H:%M}] {self.action} on {self.vendor.vendor_id}'
