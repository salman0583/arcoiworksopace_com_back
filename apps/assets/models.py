import re
from django.db import models, transaction
from django.db.models import Case, When, Value, IntegerField, Q
from django.conf import settings
from django.utils import timezone
from datetime import timedelta


def get_asset_business_order_case():
    """
    Standard business display order for ARCO Workplace IT assets:
    1. Laptop (LAP-)
    2. Monitor (MON-)
    3. Keyboard (KEY-)
    4. Mouse (MOU-)
    5. Headphone / Headset (HP-)
    6. HDMI Cable (HDMI-)
    Other types fall back afterwards.
    """
    return Case(
        When(Q(asset_type__name__iexact='Laptop') | Q(asset_tag__startswith='LAP-'), then=Value(1)),
        When(Q(asset_type__name__iexact='Monitor') | Q(asset_tag__startswith='MON-'), then=Value(2)),
        When(Q(asset_type__name__iexact='Keyboard') | Q(asset_tag__startswith='KEY-'), then=Value(3)),
        When(Q(asset_type__name__iexact='Mouse') | Q(asset_tag__startswith='MOU-'), then=Value(4)),
        When(Q(asset_type__name__icontains='Headphone') | Q(asset_type__name__icontains='Headset') | Q(asset_tag__startswith='HP-'), then=Value(5)),
        When(Q(asset_type__name__icontains='HDMI') | Q(asset_tag__startswith='HDMI-'), then=Value(6)),
        default=Value(999),
        output_field=IntegerField(),
    )


def get_asset_type_order_case():
    """
    Standard business display order for AssetType records.
    """
    return Case(
        When(name__iexact='Laptop', then=Value(1)),
        When(name__iexact='Monitor', then=Value(2)),
        When(name__iexact='Keyboard', then=Value(3)),
        When(name__iexact='Mouse', then=Value(4)),
        When(Q(name__icontains='Headphone') | Q(name__icontains='Headset'), then=Value(5)),
        When(name__icontains='HDMI', then=Value(6)),
        When(name__icontains='Docking', then=Value(7)),
        When(name__icontains='Desktop', then=Value(8)),
        When(name__icontains='Printer', then=Value(9)),
        default=Value(999),
        output_field=IntegerField(),
    )


class AssetCategory(models.TextChoices):
    IT = 'it', 'IT'
    ADMIN_FACILITIES = 'admin_facilities', 'Admin & Facilities'


def get_prefix_for_asset_type(type_or_name) -> str:
    """
    Returns the standard prefix for a given asset type:
    - Laptop -> LAP-
    - Monitor -> MON-
    - Keyboard -> KEY-
    - Mouse -> MOU-
    - Headphone / Headset -> HP-
    - HDMI / HDMI Cable -> HDMI-
    - Docking Station -> DS-
    - Desktop -> DT-
    - Printer -> PRN-
    - UPS -> UPS-
    """
    if not type_or_name:
        return 'IT-'
    name_str = (type_or_name.name if hasattr(type_or_name, 'name') else str(type_or_name)).strip().lower()
    mapping = {
        'laptop': 'LAP-',
        'monitor': 'MON-',
        'keyboard': 'KEY-',
        'mouse': 'MOU-',
        'headphone': 'HP-',
        'headset': 'HP-',
        'hdmi': 'HDMI-',
        'hdmi cable': 'HDMI-',
        'docking station': 'DS-',
        'desktop': 'DT-',
        'printer': 'PRN-',
        'ups & power': 'UPS-',
        'mobile phone': 'MOB-',
        'tablet': 'TAB-',
        'office chair': 'AD-CHAIR-',
        'office desk / table': 'AD-DESK-',
        'air conditioner / hvac': 'AD-AC-',
    }
    return mapping.get(name_str, 'IT-')


def generate_next_asset_tag(type_or_category=None) -> str:
    """
    Generates unique, sequential, permanent Asset IDs:
    - Specific physical types: LAP-001, MON-001, KEY-001, MOU-001, HP-001, HDMI-001
    - Generic IT Category: ARCO-IT-0001
    - Generic Admin Category: ARCO-AD-0001
    """
    if type_or_category:
        if isinstance(type_or_category, AssetType):
            prefix = get_prefix_for_asset_type(type_or_category)
        elif str(type_or_category).lower() in ['admin_facilities', 'admin']:
            prefix = 'ARCO-AD-'
        elif str(type_or_category).lower() in ['it']:
            prefix = 'ARCO-IT-'
        else:
            prefix = get_prefix_for_asset_type(type_or_category)
    else:
        prefix = 'ARCO-IT-'

    is_legacy_4digit = prefix in ['ARCO-IT-', 'ARCO-AD-']
    tags = Asset.objects.filter(asset_tag__startswith=prefix).values_list('asset_tag', flat=True)
    max_seq = 0
    for tag in tags:
        match = re.search(rf'^{re.escape(prefix)}(\d+)$', tag)
        if match:
            try:
                seq = int(match.group(1))
                if seq > max_seq:
                    max_seq = seq
            except ValueError:
                pass
    next_seq = max_seq + 1
    if is_legacy_4digit:
        return f'{prefix}{next_seq:04d}'
    return f'{prefix}{next_seq:03d}'


class AssetType(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, blank=True, default='laptop')
    default_category = models.CharField(
        max_length=30,
        choices=AssetCategory.choices,
        default=AssetCategory.IT,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Asset Type'
        verbose_name_plural = 'Asset Types'

    def __str__(self):
        return self.name


class AssetStatus(models.TextChoices):
    AVAILABLE = 'available', 'Available'
    ASSIGNED = 'assigned', 'Assigned'
    IN_REPAIR = 'in_repair', 'In Repair'
    LOST = 'lost', 'Lost'
    DAMAGED = 'damaged', 'Damaged'
    RETIRED = 'retired', 'Retired'
    DISPOSED = 'disposed', 'Disposed'


class AssetCondition(models.TextChoices):
    NEW = 'new', 'New'
    GOOD = 'good', 'Good'
    FAIR = 'fair', 'Fair'
    DAMAGED = 'damaged', 'Damaged'


class AssetAcknowledgementStatus(models.TextChoices):
    NOT_APPLICABLE = 'not_applicable', 'Not Applicable'
    PENDING = 'pending', 'Pending Acknowledgement'
    ACKNOWLEDGED = 'acknowledged', 'Acknowledged'
    ISSUE_REPORTED = 'issue_reported', 'Issue Reported'
    RETURNED = 'returned', 'Returned'


class Asset(models.Model):
    # Unique tag / barcode identifier
    asset_tag = models.CharField(max_length=50, unique=True, db_index=True)
    category = models.CharField(
        max_length=30,
        choices=AssetCategory.choices,
        default=AssetCategory.IT,
        db_index=True,
    )
    asset_type = models.ForeignKey(
        AssetType,
        on_delete=models.PROTECT,
        related_name='assets',
    )
    name = models.CharField(max_length=200)
    manufacturer = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    serial_number = models.CharField(max_length=100, blank=True, db_index=True)

    # Lifecycle & status
    status = models.CharField(
        max_length=20,
        choices=AssetStatus.choices,
        default=AssetStatus.AVAILABLE,
        db_index=True,
    )
    condition = models.CharField(
        max_length=20,
        choices=AssetCondition.choices,
        default=AssetCondition.NEW,
    )

    # Current Assignment
    assigned_to = models.ForeignKey(
        'employees.Employee',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_assets',
    )
    assigned_date = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=200, default='Hyderabad, Telangana, India')

    # Purchase & Financial
    purchase_date = models.DateField(null=True, blank=True)
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    vendor = models.CharField(max_length=200, blank=True)
    vendor_supplier = models.ForeignKey(
        'vendors.Vendor',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='supplied_assets',
    )
    procurement_request = models.ForeignKey(
        'procurement.ProcurementRequest',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='created_assets',
        help_text='Procurement request that originated this asset',
    )



    # Warranty
    warranty_start_date = models.DateField(null=True, blank=True)
    warranty_end_date = models.DateField(null=True, blank=True)
    warranty_provider_type = models.CharField(
        max_length=50,
        blank=True,
        help_text='Warranty or maintenance arrangement, e.g. oem_dell, hello_amc, third_party',
    )

    # Workstation Accessories Kit Checklist (Monitor, Keyboard, Mouse, Headphone, HDMI, etc.)
    accessories_issued = models.JSONField(
        default=dict,
        blank=True,
        help_text='JSON dictionary of issued peripherals: {"monitor": true, "keyboard": true, "mouse": true, "headphone": true, "hdmi": true}',
    )

    # Notes & Acknowledgement
    notes = models.TextField(blank=True)
    is_acknowledged = models.BooleanField(default=False)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledgement_status = models.CharField(
        max_length=30,
        choices=AssetAcknowledgementStatus.choices,
        default=AssetAcknowledgementStatus.NOT_APPLICABLE,
        db_index=True,
    )
    acknowledgement_condition = models.CharField(max_length=20, blank=True)
    acknowledgement_notes = models.TextField(blank=True)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['asset_tag']
        verbose_name = 'Asset'
        verbose_name_plural = 'Assets'

    @property
    def qr_code_url(self) -> str:
        """Stable asset URL for QR code identification."""
        return f'/assets/{self.asset_tag}'

    def save(self, *args, **kwargs):
        if not self.asset_tag:
            self.asset_tag = generate_next_asset_tag(getattr(self, 'asset_type', None) or self.category)
        super().save(*args, **kwargs)

    @property
    def warranty_status(self) -> str:
        """Calculate dynamic warranty status based on current date."""
        if not self.warranty_end_date:
            return 'no_warranty'
        today = timezone.now().date()
        if self.warranty_end_date < today:
            return 'expired'
        if self.warranty_end_date <= today + timedelta(days=30):
            return 'expiring_soon'
        return 'active'


class AssetAssignmentHistory(models.Model):
    """
    Permanent historical audit trail for asset assignments and returns.
    """
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name='assignment_history',
    )
    employee = models.ForeignKey(
        'employees.Employee',
        on_delete=models.PROTECT,
        related_name='asset_assignment_history',
    )
    action = models.CharField(max_length=50)  # 'assigned', 'returned', 'reassigned'
    reason = models.CharField(
        max_length=100,
        blank=True,
        help_text='Reason for assignment/transfer: initial_issue, redistribution, replacement, upgrade, employee_transfer',
    )
    assigned_date = models.DateTimeField(default=timezone.now)
    return_date = models.DateTimeField(null=True, blank=True)
    condition_on_assignment = models.CharField(max_length=20, blank=True)
    condition_on_return = models.CharField(max_length=20, blank=True)
    accessories_issued = models.JSONField(default=dict, blank=True)
    accessories_returned = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.asset.asset_tag} {self.action} to/from {self.employee.full_name}'


class AssetActivityLog(models.Model):
    """
    General activity and lifecycle log for an asset (repairs, condition changes, retirement).
    """
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name='activity_logs',
    )
    action = models.CharField(max_length=100)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.asset.asset_tag}: {self.action}'
