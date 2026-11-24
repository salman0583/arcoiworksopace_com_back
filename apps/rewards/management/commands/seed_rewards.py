"""
Management command: seed_rewards
Seeds realistic, interconnected demo data for Employee Engagement & Rewards:
- 3 Realistic Engagement Programs (Appreciation Day, Top Performer Recognition, Eid Festival)
- Varied dynamic reward items (Physical Item, Merchandise, Voucher, Gourmet Gift)
- Relational distribution records linked to existing demo employees
- Fully idempotent
"""
import datetime
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import User, Role
from apps.employees.models import Employee
from apps.rewards.models import (
    EngagementProgram,
    RewardItem,
    RewardDistribution,
    ProgramType,
    ProgramStatus,
    RewardCategory,
)
from apps.procurement.models import ProcurementRequest


class Command(BaseCommand):
    help = 'Seeds realistic demo programs, reward items, and distributions linked to demo employees.'

    def handle(self, *args, **options):
        self.stdout.write("Seeding Employee Engagement & Rewards demo dataset...")

        hr_user = User.objects.filter(role=Role.HR).first()
        admin_user = User.objects.filter(role__in=[Role.IT_ADMIN, Role.SUPER_ADMIN]).first()
        creator = hr_user or admin_user

        employees = list(Employee.objects.all().order_by('employee_id'))
        if not employees:
            self.stdout.write(self.style.ERROR("No employees found in database. Please seed employees first."))
            return

        emp_map = {e.employee_id: e for e in employees}
        today = timezone.now().date()

        # Link to sample procurement if exists
        sample_procurement = ProcurementRequest.objects.first()

        # =====================================================================
        # PROGRAM 1: Annual Employee Appreciation Day 2026 (Partially Distributed)
        # =====================================================================
        prg1, created1 = EngagementProgram.objects.get_or_create(
            program_id='PRG-2026-0001',
            defaults={
                'program_name': 'Annual Employee Appreciation Day 2026',
                'program_type': ProgramType.APPRECIATION,
                'description': 'Annual company-wide celebration recognizing dedication, teamwork, and cross-department collaboration across ARCO FinTech.',
                'program_date': today - datetime.timedelta(days=14),
                'status': ProgramStatus.PARTIALLY_DISTRIBUTED,
                'budget': Decimal('12000.00'),
                'notes': 'Procured through corporate branding partner with custom engraved logos.',
                'created_by': creator,
            }
        )

        item1_1, it_created1_1 = RewardItem.objects.get_or_create(
            item_id='RWD-2026-0001',
            defaults={
                'program': prg1,
                'reward_name': 'Executive Stainless Steel Thermal Bottle',
                'category': RewardCategory.PHYSICAL_ITEM,
                'description': 'Double-wall vacuum insulated 750ml matte navy thermal flask with laser-engraved company insignia.',
                'quantity_received': 40,
                'unit_cost': Decimal('65.00'),
                'procurement_reference': 'PO-2026-APP-01',
                'procurement_request': sample_procurement,
                'available_date': today - datetime.timedelta(days=16),
                'notes': 'Safe BPA-free food-grade stainless steel.',
                'created_by': creator,
            }
        )

        item1_2, it_created1_2 = RewardItem.objects.get_or_create(
            item_id='RWD-2026-0002',
            defaults={
                'program': prg1,
                'reward_name': 'ARCO Tech Laptop Sleeve & Accessories Pouch',
                'category': RewardCategory.MERCHANDISE,
                'description': 'Water-resistant shock-absorbing 14-16 inch laptop protective sleeve with cable organizer compartment.',
                'quantity_received': 40,
                'unit_cost': Decimal('85.00'),
                'procurement_reference': 'PO-2026-APP-02',
                'available_date': today - datetime.timedelta(days=16),
                'notes': 'Universal fit for all developer and executive laptops.',
                'created_by': creator,
            }
        )

        # Distribute item1_1 (32 distributed, 8 remaining)
        if it_created1_1 or RewardDistribution.objects.filter(item=item1_1).count() == 0:
            for i, emp in enumerate(employees):
                RewardDistribution.objects.get_or_create(
                    distribution_id=f'DST-2026-{1001 + i:04d}',
                    defaults={
                        'program': prg1,
                        'item': item1_1,
                        'employee': emp,
                        'quantity': 1,
                        'distribution_date': today - datetime.timedelta(days=12),
                        'distributed_by': creator,
                        'notes': 'Handed over during Annual Townhall meeting.',
                    }
                )

        # Distribute item1_2 (30 distributed, 10 remaining)
        if it_created1_2 or RewardDistribution.objects.filter(item=item1_2).count() == 0:
            for i, emp in enumerate(employees[:12]):
                RewardDistribution.objects.get_or_create(
                    distribution_id=f'DST-2026-{1051 + i:04d}',
                    defaults={
                        'program': prg1,
                        'item': item1_2,
                        'employee': emp,
                        'quantity': 1,
                        'distribution_date': today - datetime.timedelta(days=10),
                        'distributed_by': creator,
                        'notes': 'Distributed at workstation desks.',
                    }
                )

        # =====================================================================
        # PROGRAM 2: Q2 Top Performer Recognition (Completed)
        # =====================================================================
        prg2, created2 = EngagementProgram.objects.get_or_create(
            program_id='PRG-2026-0002',
            defaults={
                'program_name': 'Q2 High-Performance Leadership & Innovation Awards',
                'program_type': ProgramType.PERFORMANCE_RECOGNITION,
                'description': 'Quarterly milestone recognition recognizing exceptional sprint performance and customer satisfaction metrics.',
                'program_date': today - datetime.timedelta(days=30),
                'status': ProgramStatus.COMPLETED,
                'budget': Decimal('2500.00'),
                'notes': 'Approved by CEO and HR Director.',
                'created_by': creator,
            }
        )

        item2_1, it_created2_1 = RewardItem.objects.get_or_create(
            item_id='RWD-2026-0003',
            defaults={
                'program': prg2,
                'reward_name': 'AED 500 Premium Retail & Dining Gift Voucher',
                'category': RewardCategory.VOUCHER,
                'description': 'Digital e-voucher redeemable across major luxury retail, dining, and electronics stores.',
                'quantity_received': 5,
                'unit_cost': Decimal('500.00'),
                'procurement_reference': 'PO-2026-VCH-01',
                'available_date': today - datetime.timedelta(days=32),
                'notes': 'Delivered via secure corporate email voucher code.',
                'created_by': creator,
            }
        )

        # Distribute all 5 vouchers (0 remaining, 100% completed)
        if it_created2_1 or RewardDistribution.objects.filter(item=item2_1).count() == 0:
            top_emp_ids = ['EMP002', 'EMP005', 'EMP007', 'EMP009', 'EMP015']
            for i, emp_id in enumerate(top_emp_ids):
                if emp_id in emp_map:
                    RewardDistribution.objects.get_or_create(
                        distribution_id=f'DST-2026-{1101 + i:04d}',
                        defaults={
                            'program': prg2,
                            'item': item2_1,
                            'employee': emp_map[emp_id],
                            'quantity': 1,
                            'distribution_date': today - datetime.timedelta(days=28),
                            'distributed_by': creator,
                            'notes': 'Awarded for Q2 platform launch milestone.',
                        }
                    )

        # =====================================================================
        # PROGRAM 3: Eid Al-Adha Corporate Celebration (Active)
        # =====================================================================
        prg3, created3 = EngagementProgram.objects.get_or_create(
            program_id='PRG-2026-0003',
            defaults={
                'program_name': 'Eid Al-Adha Corporate Festive Celebration',
                'program_type': ProgramType.FESTIVAL,
                'description': 'Festive hampers and artisan gourmet gifts shared with all staff to celebrate the joyous occasion of Eid.',
                'program_date': today - datetime.timedelta(days=45),
                'status': ProgramStatus.ACTIVE,
                'budget': Decimal('9000.00'),
                'notes': 'Coordinated by People & Culture team.',
                'created_by': creator,
            }
        )

        item3_1, it_created3_1 = RewardItem.objects.get_or_create(
            item_id='RWD-2026-0004',
            defaults={
                'program': prg3,
                'reward_name': 'Luxury Artisan Dates & Gourmet Sweets Hamper',
                'category': RewardCategory.GIFT,
                'description': 'Handcrafted gift box with assortment of organic stuffed dates, Arabian sweets, specialty roasted nuts, and brass coffee pot.',
                'quantity_received': 50,
                'unit_cost': Decimal('180.00'),
                'procurement_reference': 'PO-2026-EID-01',
                'available_date': today - datetime.timedelta(days=48),
                'notes': 'Premium gift-wrapped box.',
                'created_by': creator,
            }
        )

        # Distribute 10 hampers (15 distributed in total, remaining 35)
        if it_created3_1 or RewardDistribution.objects.filter(item=item3_1).count() == 0:
            for i, emp in enumerate(employees[:10]):
                RewardDistribution.objects.get_or_create(
                    distribution_id=f'DST-2026-{1201 + i:04d}',
                    defaults={
                        'program': prg3,
                        'item': item3_1,
                        'employee': emp,
                        'quantity': 1,
                        'distribution_date': today - datetime.timedelta(days=42),
                        'distributed_by': creator,
                        'notes': 'Delivered to office reception desk.',
                    }
                )

        # Sync all program statuses
        prg1.sync_program_status()
        prg2.sync_program_status()
        prg3.sync_program_status()

        self.stdout.write(self.style.SUCCESS(f"✓ Seeded {EngagementProgram.objects.count()} Engagement Programs"))
        self.stdout.write(self.style.SUCCESS(f"✓ Seeded {RewardItem.objects.count()} Dynamic Reward Items"))
        self.stdout.write(self.style.SUCCESS(f"✓ Seeded {RewardDistribution.objects.count()} Employee Distribution Records"))
        self.stdout.write(self.style.SUCCESS("Employee Engagement & Rewards demo dataset ready!"))
