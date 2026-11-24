import logging
from datetime import date
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from apps.accounts.models import User
from apps.expenses.models import ExpenseCategory, ExpenseTransaction, TransactionType, PaymentMethod, RecordType
from apps.expenses.services import record_transaction, recalculate_ledger_balances_atomic

logger = logging.getLogger('apps.expenses')


class Command(BaseCommand):
    help = "Seed realistic demo/test office expenses and cash ledger transactions (Record Type: DEMO / TEST)."

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear existing DEMO records before seeding',
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Initializing ARCO Workplace Demo Office Expenses Seeder..."))

        # 1. Fetch authorized administrative user
        admin_user = (
            User.objects.filter(role='super_admin', is_active=True).first()
            or User.objects.filter(role='it_admin', is_active=True).first()
            or User.objects.filter(is_superuser=True, is_active=True).first()
            or User.objects.first()
        )

        if not admin_user:
            self.stdout.write(self.style.ERROR("Error: No active administrative user found in database."))
            return

        self.stdout.write(f"  ✓ Authorizing user: {admin_user.full_name} ({admin_user.email}, role: {admin_user.role})")

        # 2. Clear existing demo records if requested or if re-seeding
        if options.get('clear'):
            deleted_count, _ = ExpenseTransaction.objects.filter(record_type=RecordType.DEMO).delete()
            self.stdout.write(f"  ✓ Cleared {deleted_count} existing DEMO transactions.")
            with transaction.atomic():
                recalculate_ledger_balances_atomic()

        # If records already exist and --clear not specified, check count
        existing_demo_count = ExpenseTransaction.objects.filter(record_type=RecordType.DEMO).count()
        if existing_demo_count > 0 and not options.get('clear'):
            self.stdout.write(
                self.style.WARNING(f"  ! {existing_demo_count} DEMO transactions already exist. Use --clear to replace them.")
            )
            return

        # 3. Retrieve or create categories
        def get_cat(name, cat_type):
            cat, _ = ExpenseCategory.objects.get_or_create(
                name=name,
                defaults={'category_type': cat_type, 'is_active': True}
            )
            return cat

        cat_opening = get_cat("Opening Balance", "IN")
        cat_topup = get_cat("Cash Top-Up / Float Inflow", "IN")
        cat_stationery = get_cat("Office Supplies & Stationery", "EXPENSE")
        cat_utilities = get_cat("Utilities & Communications", "EXPENSE")
        cat_courier = get_cat("Courier, Shipping & Delivery", "EXPENSE")
        cat_pantry = get_cat("Pantry & Refreshments", "EXPENSE")
        cat_travel = get_cat("Local Travel & Conveyance", "EXPENSE")
        cat_maintenance = get_cat("Office Maintenance & Repairs", "EXPENSE")

        # 4. Define the 10 demo transactions strictly following user specifications
        demo_tx_specs = [
            {
                'transaction_type': TransactionType.CASH_IN,
                'transaction_date': date(2026, 9, 1),
                'amount': Decimal('150000.00'),
                'payee_or_source': 'Company Cash Allocation',
                'category': cat_opening,
                'description': 'Opening cash allocation for office operations',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 3),
                'amount': Decimal('3250.00'),
                'payee_or_source': 'Demo Stationery Supplier',
                'category': cat_stationery,
                'description': 'A4 paper, files, pens and office stationery',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 5),
                'amount': Decimal('4800.00'),
                'payee_or_source': 'Demo Internet Service Provider',
                'category': cat_utilities,
                'description': 'Office internet and network service expense',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 7),
                'amount': Decimal('1450.00'),
                'payee_or_source': 'Demo Courier Partner',
                'category': cat_courier,
                'description': 'Courier charges for sending company documents',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 9),
                'amount': Decimal('6200.00'),
                'payee_or_source': 'Demo Pantry Supplier',
                'category': cat_pantry,
                'description': 'Tea, coffee, drinking water and pantry supplies',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 11),
                'amount': Decimal('2750.00'),
                'payee_or_source': 'Demo Travel Service',
                'category': cat_travel,
                'description': 'Local transportation for company operational work',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_IN,
                'transaction_date': date(2026, 9, 15),
                'amount': Decimal('50000.00'),
                'payee_or_source': 'Company Cash Allocation',
                'category': cat_topup,
                'description': 'Additional cash allocation for upcoming office requirements',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 18),
                'amount': Decimal('7500.00'),
                'payee_or_source': 'Demo Printer Service',
                'category': cat_maintenance,
                'description': 'Printer maintenance and replacement consumables',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 21),
                'amount': Decimal('2100.00'),
                'payee_or_source': 'Demo Office Supplies Vendor',
                'category': cat_stationery,
                'description': 'Office folders, notebooks and administrative supplies',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
            {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 23),
                'amount': Decimal('3600.00'),
                'payee_or_source': 'Demo Electrical Maintenance',
                'category': cat_maintenance,
                'description': 'Minor office electrical maintenance and replacement items',
                'payment_method': PaymentMethod.CASH,
                'record_type': RecordType.DEMO,
            },
        ]

        created_txs = []
        for spec in demo_tx_specs:
            data = {
                'transaction_type': spec['transaction_type'],
                'transaction_date': spec['transaction_date'],
                'amount': spec['amount'],
                'payee_or_source': spec['payee_or_source'],
                'category': spec['category'],
                'description': spec['description'],
                'payment_method': spec['payment_method'],
                'authorized_by': admin_user,
                'record_type': spec['record_type'],
            }
            tx = record_transaction(data=data, recorded_by=admin_user)
            created_txs.append(tx)
            sign = '+' if tx.transaction_type == TransactionType.CASH_IN else '−'
            self.stdout.write(
                f"  ✓ [{tx.voucher_number}] {tx.transaction_date}: {sign}₹{tx.amount:,.2f} | Running Balance: ₹{tx.running_balance:,.2f} | {tx.payee_or_source} ({tx.category.name if tx.category else 'No Category'})"
            )

        # 5. Summary verification
        final_tx = created_txs[-1]
        self.stdout.write(self.style.SUCCESS(f"\nSuccessfully seeded {len(created_txs)} DEMO/TEST office expense transactions!"))
        self.stdout.write(f"  • Total Cash In: ₹200,000.00")
        self.stdout.write(f"  • Total Cash Out: ₹31,650.00")
        self.stdout.write(f"  • Expected Closing Cash Balance: ₹{final_tx.running_balance:,.2f}")
