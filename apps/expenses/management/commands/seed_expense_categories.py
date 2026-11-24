from django.core.management.base import BaseCommand
from apps.expenses.models import ExpenseCategory, CategoryType


class Command(BaseCommand):
    help = 'Seed standard controlled categories for Office Expenses'

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE('Seeding standard Office Expense categories...'))

        categories = [
            {
                'name': 'Pantry & Refreshments',
                'category_type': CategoryType.EXPENSE,
                'description': 'Tea, coffee, milk, water dispensers, snacks, and kitchen groceries.'
            },
            {
                'name': 'Office Supplies & Stationery',
                'category_type': CategoryType.EXPENSE,
                'description': 'Printing paper, pens, notebooks, folders, and desk consumables.'
            },
            {
                'name': 'Housekeeping & Cleaning',
                'category_type': CategoryType.EXPENSE,
                'description': 'Detergents, disinfectants, sanitizers, trash bags, and cleaning supplies.'
            },
            {
                'name': 'Office Maintenance & Repairs',
                'category_type': CategoryType.EXPENSE,
                'description': 'AC servicing, plumbing, lighting, minor office fixtures and hardware repairs.'
            },
            {
                'name': 'Courier, Shipping & Delivery',
                'category_type': CategoryType.EXPENSE,
                'description': 'Blue Dart, DTDC, courier packages, and local errand deliveries.'
            },
            {
                'name': 'Local Travel & Conveyance',
                'category_type': CategoryType.EXPENSE,
                'description': 'Client visits, official field errands, and auto/cab/fuel reimbursements.'
            },
            {
                'name': 'Utilities & Communications',
                'category_type': CategoryType.EXPENSE,
                'description': 'Emergency mobile data, petty communication fees, and utility recharges.'
            },
            {
                'name': 'Team Welfare & Hospitality',
                'category_type': CategoryType.EXPENSE,
                'description': 'Meeting refreshments, guest hospitality, team lunches, and event consumables.'
            },
            {
                'name': 'Government & Municipal Fees',
                'category_type': CategoryType.EXPENSE,
                'description': 'Document attestations, parking permits, and official municipal petty fees.'
            },
            {
                'name': 'Cash Top-Up / Float Inflow',
                'category_type': CategoryType.IN,
                'description': 'Cash replenishment from bank withdrawal or operational float allocation.'
            },
            {
                'name': 'Opening Balance',
                'category_type': CategoryType.IN,
                'description': 'Initial auditable opening petty cash reserve at system inception.'
            },
        ]

        created_count = 0
        existing_count = 0

        for item in categories:
            cat, created = ExpenseCategory.objects.get_or_create(
                name=item['name'],
                defaults={
                    'category_type': item['category_type'],
                    'description': item['description'],
                    'is_active': True,
                }
            )
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f"  + Created category: {cat.name} ({cat.get_category_type_display()})"))
            else:
                existing_count += 1
                self.stdout.write(f"  - Existing category: {cat.name}")

        self.stdout.write(
            self.style.SUCCESS(f"\nDone. {created_count} categories created, {existing_count} already existed.")
        )
