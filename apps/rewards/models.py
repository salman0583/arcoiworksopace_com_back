from django.db import models
from django.conf import settings
from django.utils import timezone
from decimal import Decimal


class ProgramType(models.TextChoices):
    FESTIVAL = 'festival', 'Festival'
    EMPLOYEE_RECOGNITION = 'recognition', 'Employee Recognition'
    PERFORMANCE_RECOGNITION = 'performance', 'Performance Recognition'
    APPRECIATION = 'appreciation', 'Appreciation'
    COMPANY_EVENT = 'company_event', 'Company Event'
    EMPLOYEE_ENGAGEMENT = 'engagement', 'Employee Engagement'
    OTHER = 'other', 'Other'


class ProgramStatus(models.TextChoices):
    PLANNED = 'planned', 'Planned'
    ACTIVE = 'active', 'Active'
    PARTIALLY_DISTRIBUTED = 'partially_distributed', 'Partially Distributed'
    COMPLETED = 'completed', 'Completed'
    CANCELLED = 'cancelled', 'Cancelled'


class RewardCategory(models.TextChoices):
    PHYSICAL_ITEM = 'physical', 'Physical Item'
    VOUCHER = 'voucher', 'Voucher'
    DIGITAL_REWARD = 'digital', 'Digital Reward'
    MERCHANDISE = 'merchandise', 'Merchandise'
    GIFT = 'gift', 'Gift'
    OTHER = 'other', 'Other'


class EngagementProgram(models.Model):
    """
    Represents an employee engagement program, company event, appreciation day, or festival initiative.
    """
    program_id = models.CharField(max_length=30, unique=True, db_index=True)  # PRG-2026-0001
    program_name = models.CharField(max_length=200)
    program_type = models.CharField(
        max_length=50,
        choices=ProgramType.choices,
        default=ProgramType.EMPLOYEE_ENGAGEMENT,
        db_index=True,
    )
    description = models.TextField(blank=True)
    program_date = models.DateField(default=timezone.localdate)
    status = models.CharField(
        max_length=30,
        choices=ProgramStatus.choices,
        default=ProgramStatus.PLANNED,
        db_index=True,
    )
    budget = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_engagement_programs',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-program_date', '-created_at']
        verbose_name = 'Engagement Program'
        verbose_name_plural = 'Engagement Programs'

    def __str__(self):
        return f'{self.program_id} — {self.program_name} ({self.get_status_display()})'

    def save(self, *args, **kwargs):
        if not self.program_id:
            year = timezone.now().year
            last_prg = EngagementProgram.objects.filter(
                program_id__startswith=f'PRG-{year}-'
            ).order_by('id').last()
            if last_prg and last_prg.program_id:
                try:
                    seq = int(last_prg.program_id.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    seq = 1
            else:
                seq = 1
            self.program_id = f'PRG-{year}-{seq:04d}'
        super().save(*args, **kwargs)

    @property
    def total_items_count(self) -> int:
        return self.items.count()

    @property
    def total_quantity_received(self) -> int:
        return self.items.aggregate(t=models.Sum('quantity_received'))['t'] or 0

    @property
    def total_quantity_distributed(self) -> int:
        return self.distributions.aggregate(t=models.Sum('quantity'))['t'] or 0

    @property
    def total_quantity_remaining(self) -> int:
        return max(0, self.total_quantity_received - self.total_quantity_distributed)

    def sync_program_status(self, save=True):
        """
        Dynamically updates program status based on items and distributions (unless manually cancelled).
        """
        if self.status == ProgramStatus.CANCELLED:
            return self.status

        received = self.total_quantity_received
        distributed = self.total_quantity_distributed

        if received > 0 and distributed >= received:
            self.status = ProgramStatus.COMPLETED
        elif distributed > 0:
            self.status = ProgramStatus.PARTIALLY_DISTRIBUTED
        elif self.items.exists():
            self.status = ProgramStatus.ACTIVE
        else:
            self.status = ProgramStatus.PLANNED

        if save:
            self.save(update_fields=['status', 'updated_at'])
        return self.status


class RewardItem(models.Model):
    """
    Represents an item or reward arranged under an Engagement Program.
    The reward_name is a dynamic, free-text field allowing any product or award.
    """
    item_id = models.CharField(max_length=30, unique=True, db_index=True)  # RWD-2026-0001
    program = models.ForeignKey(
        EngagementProgram,
        on_delete=models.CASCADE,
        related_name='items',
    )
    reward_name = models.CharField(max_length=200, help_text='Free-text item or reward name (e.g. Stainless Steel Bottle, Gift Card)')
    category = models.CharField(
        max_length=50,
        choices=RewardCategory.choices,
        default=RewardCategory.PHYSICAL_ITEM,
        db_index=True,
    )
    description = models.TextField(blank=True)
    quantity_received = models.PositiveIntegerField(default=1)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    procurement_reference = models.CharField(max_length=100, blank=True, help_text='External invoice, PO, or order reference')
    procurement_request = models.ForeignKey(
        'procurement.ProcurementRequest',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='engagement_reward_items',
        help_text='Optional link to Procurement Order',
    )
    available_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_reward_items',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['program', 'created_at']
        verbose_name = 'Reward Item'
        verbose_name_plural = 'Reward Items'

    def __str__(self):
        return f'{self.item_id} — {self.reward_name} ({self.program.program_name})'

    def save(self, *args, **kwargs):
        if not self.item_id:
            year = timezone.now().year
            last_item = RewardItem.objects.filter(
                item_id__startswith=f'RWD-{year}-'
            ).order_by('id').last()
            if last_item and last_item.item_id:
                try:
                    seq = int(last_item.item_id.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    seq = 1
            else:
                seq = 1
            self.item_id = f'RWD-{year}-{seq:04d}'
        super().save(*args, **kwargs)

    @property
    def distributed_quantity(self) -> int:
        return self.distributions.aggregate(t=models.Sum('quantity'))['t'] or 0

    @property
    def remaining_quantity(self) -> int:
        return max(0, self.quantity_received - self.distributed_quantity)

    @property
    def is_exhausted(self) -> bool:
        return self.remaining_quantity <= 0

    @property
    def total_cost(self):
        if self.unit_cost is not None and self.quantity_received:
            return self.unit_cost * self.quantity_received
        return None


class RewardDistribution(models.Model):
    """
    Represents the distribution/disbursement of a reward item to an employee.
    """
    distribution_id = models.CharField(max_length=30, unique=True, db_index=True)  # DST-2026-0001
    program = models.ForeignKey(
        EngagementProgram,
        on_delete=models.PROTECT,
        related_name='distributions',
    )
    item = models.ForeignKey(
        RewardItem,
        on_delete=models.PROTECT,
        related_name='distributions',
    )
    employee = models.ForeignKey(
        'employees.Employee',
        on_delete=models.PROTECT,
        related_name='reward_distributions',
    )
    quantity = models.PositiveIntegerField(default=1)
    distribution_date = models.DateField(default=timezone.localdate)
    distributed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='distributions_performed',
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-distribution_date', '-created_at']
        verbose_name = 'Reward Distribution'
        verbose_name_plural = 'Reward Distributions'

    def __str__(self):
        return f'{self.distribution_id}: {self.item.reward_name} (Qty: {self.quantity}) → {self.employee.full_name}'

    def save(self, *args, **kwargs):
        if not self.distribution_id:
            year = timezone.now().year
            last_dist = RewardDistribution.objects.filter(
                distribution_id__startswith=f'DST-{year}-'
            ).order_by('id').last()
            if last_dist and last_dist.distribution_id:
                try:
                    seq = int(last_dist.distribution_id.split('-')[-1]) + 1
                except (ValueError, IndexError):
                    seq = 1
            else:
                seq = 1
            self.distribution_id = f'DST-{year}-{seq:04d}'

        # Ensure program reference matches item.program
        if self.item and not self.program_id:
            self.program = self.item.program

        super().save(*args, **kwargs)
