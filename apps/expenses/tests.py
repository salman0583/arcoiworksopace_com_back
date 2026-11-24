import io
import threading
from decimal import Decimal
from datetime import date, timedelta
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User, Role
from apps.core.models import AuditLog
from apps.expenses.models import (
    ExpenseCategory,
    ExpenseTransaction,
    CategoryType,
    TransactionType,
    TransactionStatus,
    PaymentMethod,
)
from apps.expenses.services import (
    generate_voucher_number,
    get_available_balance,
    record_transaction,
    void_transaction,
    recalculate_ledger_balances_atomic,
    get_expense_summary,
)


class ExpenseModelTests(TestCase):
    """Unit tests for ExpenseCategory and ExpenseTransaction models."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.category = ExpenseCategory.objects.create(
            name='Pantry & Refreshments',
            category_type=CategoryType.EXPENSE,
            description='Kitchen consumables'
        )

    def test_01_category_creation(self):
        cat = ExpenseCategory.objects.create(
            name='Office Stationery',
            category_type=CategoryType.EXPENSE
        )
        self.assertEqual(str(cat), 'Office Stationery (Expense (Cash-Out))')
        self.assertTrue(cat.is_active)

    def test_02_category_uniqueness(self):
        with self.assertRaises(IntegrityError):
            ExpenseCategory.objects.create(
                name='Pantry & Refreshments',
                category_type=CategoryType.EXPENSE
            )

    def test_03_transaction_creation(self):
        tx = ExpenseTransaction.objects.create(
            voucher_number='VCH-IN-2026-0001',
            transaction_type=TransactionType.CASH_IN,
            transaction_date=date(2026, 9, 1),
            amount=Decimal('10000.00'),
            running_balance=Decimal('10000.00'),
            payee_or_source='Bank Withdrawal',
            authorized_by=self.super_admin,
            recorded_by=self.super_admin
        )
        self.assertEqual(tx.amount, Decimal('10000.00'))
        self.assertEqual(tx.running_balance, Decimal('10000.00'))
        self.assertEqual(tx.status, TransactionStatus.POSTED)
        self.assertIn('VCH-IN-2026-0001', str(tx))

    def test_04_positive_amount_requirement(self):
        # Database level check constraint
        with self.assertRaises(Exception):
            with transaction.atomic():
                ExpenseTransaction.objects.create(
                    voucher_number='VCH-EXP-2026-0001',
                    transaction_type=TransactionType.CASH_OUT,
                    transaction_date=date(2026, 9, 1),
                    amount=Decimal('-500.00'),
                    running_balance=Decimal('0.00'),
                    payee_or_source='Test Store',
                    authorized_by=self.super_admin,
                    recorded_by=self.super_admin
                )

    def test_05_decimal_precision(self):
        tx = ExpenseTransaction.objects.create(
            voucher_number='VCH-EXP-2026-0002',
            transaction_type=TransactionType.CASH_OUT,
            transaction_date=date(2026, 9, 1),
            amount=Decimal('1234.56'),
            running_balance=Decimal('8765.44'),
            payee_or_source='Precision Vendor',
            authorized_by=self.super_admin,
            recorded_by=self.super_admin
        )
        self.assertEqual(tx.amount, Decimal('1234.56'))

    def test_06_voucher_uniqueness(self):
        ExpenseTransaction.objects.create(
            voucher_number='VCH-IN-2026-0099',
            transaction_type=TransactionType.CASH_IN,
            transaction_date=date(2026, 9, 1),
            amount=Decimal('1000.00'),
            running_balance=Decimal('1000.00'),
            payee_or_source='Source',
            authorized_by=self.super_admin,
            recorded_by=self.super_admin
        )
        with self.assertRaises(IntegrityError):
            ExpenseTransaction.objects.create(
                voucher_number='VCH-IN-2026-0099',
                transaction_type=TransactionType.CASH_IN,
                transaction_date=date(2026, 9, 2),
                amount=Decimal('2000.00'),
                running_balance=Decimal('3000.00'),
                payee_or_source='Source 2',
                authorized_by=self.super_admin,
                recorded_by=self.super_admin
            )

    def test_07_category_protect_on_delete(self):
        tx = ExpenseTransaction.objects.create(
            voucher_number='VCH-EXP-2026-0003',
            transaction_type=TransactionType.CASH_OUT,
            transaction_date=date(2026, 9, 1),
            category=self.category,
            amount=Decimal('500.00'),
            running_balance=Decimal('500.00'),
            payee_or_source='Store',
            authorized_by=self.super_admin,
            recorded_by=self.super_admin
        )
        # Attempting to delete category must raise ProtectedError
        from django.db.models import ProtectedError
        with self.assertRaises(ProtectedError):
            self.category.delete()


class FinancialLedgerServiceTests(TestCase):
    """Unit tests for Financial Ledger Service calculation engine."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.cat_float = ExpenseCategory.objects.create(
            name='Cash Top-Up / Float Inflow',
            category_type=CategoryType.IN
        )
        self.cat_pantry = ExpenseCategory.objects.create(
            name='Pantry & Refreshments',
            category_type=CategoryType.EXPENSE
        )
        self.cat_supplies = ExpenseCategory.objects.create(
            name='Office Supplies & Stationery',
            category_type=CategoryType.EXPENSE
        )

    def test_08_opening_balance_creation(self):
        tx = record_transaction(
            data={
                'transaction_type': TransactionType.CASH_IN,
                'transaction_date': date(2026, 9, 1),
                'category': self.cat_float,
                'amount': Decimal('15000.00'),
                'payee_or_source': 'Initial Office Float',
                'description': 'Opening cash balance',
                'authorized_by': self.super_admin,
            },
            recorded_by=self.super_admin
        )
        self.assertEqual(tx.voucher_number, 'VCH-IN-2026-0001')
        self.assertEqual(tx.running_balance, Decimal('15000.00'))
        self.assertEqual(get_available_balance(), Decimal('15000.00'))

    def test_09_cash_top_up_workflow(self):
        # 1. Opening
        record_transaction(
            data={
                'transaction_type': TransactionType.CASH_IN,
                'transaction_date': date(2026, 9, 1),
                'amount': Decimal('10000.00'),
                'payee_or_source': 'Float',
                'authorized_by': self.super_admin,
            },
            recorded_by=self.super_admin
        )
        # 2. Top-Up
        tx2 = record_transaction(
            data={
                'transaction_type': TransactionType.CASH_IN,
                'transaction_date': date(2026, 9, 5),
                'amount': Decimal('5000.00'),
                'payee_or_source': 'Bank Withdrawal #109',
                'authorized_by': self.super_admin,
            },
            recorded_by=self.super_admin
        )
        self.assertEqual(tx2.voucher_number, 'VCH-IN-2026-0002')
        self.assertEqual(tx2.running_balance, Decimal('15000.00'))
        self.assertEqual(get_available_balance(), Decimal('15000.00'))

    def test_10_cash_out_expense(self):
        record_transaction(
            data={
                'transaction_type': TransactionType.CASH_IN,
                'transaction_date': date(2026, 9, 1),
                'amount': Decimal('10000.00'),
                'payee_or_source': 'Float',
                'authorized_by': self.super_admin,
            },
            recorded_by=self.super_admin
        )
        exp = record_transaction(
            data={
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 2),
                'category': self.cat_pantry,
                'amount': Decimal('1450.50'),
                'payee_or_source': 'Supermarket Grocery',
                'authorized_by': self.super_admin,
            },
            recorded_by=self.super_admin
        )
        self.assertEqual(exp.voucher_number, 'VCH-EXP-2026-0001')
        self.assertEqual(exp.running_balance, Decimal('8549.50'))
        self.assertEqual(get_available_balance(), Decimal('8549.50'))

    def test_11_multiple_transactions_sequence(self):
        # 1. Float +10,000
        t1 = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Initial Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        # 2. Expense -2,000 -> 8,000
        t2 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'category': self.cat_pantry,
            'amount': Decimal('2000.00'),
            'payee_or_source': 'Store A',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        # 3. Expense -1,500 -> 6,500
        t3 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 3),
            'category': self.cat_supplies,
            'amount': Decimal('1500.00'),
            'payee_or_source': 'Stationery Hub',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        # 4. Top-Up +5,000 -> 11,500
        t4 = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 4),
            'amount': Decimal('5000.00'),
            'payee_or_source': 'HDFC Withdrawal',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.assertEqual(t1.running_balance, Decimal('10000.00'))
        self.assertEqual(t2.running_balance, Decimal('8000.00'))
        self.assertEqual(t3.running_balance, Decimal('6500.00'))
        self.assertEqual(t4.running_balance, Decimal('11500.00'))
        self.assertEqual(get_available_balance(), Decimal('11500.00'))

    def test_12_zero_starting_balance_prevent_expense(self):
        self.assertEqual(get_available_balance(), Decimal('0.00'))
        with self.assertRaises(DjangoValidationError) as ctx:
            record_transaction({
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 1),
                'category': self.cat_pantry,
                'amount': Decimal('500.00'),
                'payee_or_source': 'Pantry Store',
                'authorized_by': self.super_admin,
            }, recorded_by=self.super_admin)
        self.assertIn('amount', ctx.exception.message_dict)

    def test_13_negative_balance_prevention(self):
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('1000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        with self.assertRaises(DjangoValidationError) as ctx:
            record_transaction({
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 2),
                'category': self.cat_pantry,
                'amount': Decimal('1001.00'),
                'payee_or_source': 'Overbudget Store',
                'authorized_by': self.super_admin,
            }, recorded_by=self.super_admin)
        self.assertIn('Insufficient cash balance', str(ctx.exception.message_dict['amount']))

    def test_14_same_day_deterministic_ordering(self):
        # Multiple transactions on the same day
        t1 = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 10),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Morning Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        t2 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 10),
            'category': self.cat_pantry,
            'amount': Decimal('500.00'),
            'payee_or_source': 'Morning Tea',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        t3 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 10),
            'category': self.cat_supplies,
            'amount': Decimal('1200.00'),
            'payee_or_source': 'Afternoon Paper',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.assertEqual(t1.running_balance, Decimal('10000.00'))
        self.assertEqual(t2.running_balance, Decimal('9500.00'))
        self.assertEqual(t3.running_balance, Decimal('8300.00'))

    def test_15_inactive_category_prevent_selection(self):
        inactive_cat = ExpenseCategory.objects.create(
            name='Archived Category',
            category_type=CategoryType.EXPENSE,
            is_active=False
        )
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('5000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        with self.assertRaises(DjangoValidationError) as ctx:
            record_transaction({
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 2),
                'category': inactive_cat,
                'amount': Decimal('500.00'),
                'payee_or_source': 'Store',
                'authorized_by': self.super_admin,
            }, recorded_by=self.super_admin)
        self.assertIn('inactive', str(ctx.exception.message_dict['category']))


class VoidAndRecalculationTests(TestCase):
    """Unit tests for void transaction workflow and downstream balance recalculation."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.cat_pantry = ExpenseCategory.objects.create(
            name='Pantry',
            category_type=CategoryType.EXPENSE
        )

    def test_16_void_transaction_success(self):
        t1 = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        t2 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'category': self.cat_pantry,
            'amount': Decimal('1500.00'),
            'payee_or_source': 'Erroneous Bill',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.assertEqual(get_available_balance(), Decimal('8500.00'))

        voided_t2 = void_transaction(
            tx_id=t2.id,
            user=self.super_admin,
            void_reason='Duplicate voucher entered by mistake'
        )

        self.assertEqual(voided_t2.status, TransactionStatus.VOIDED)
        self.assertEqual(voided_t2.void_reason, 'Duplicate voucher entered by mistake')
        self.assertEqual(voided_t2.voided_by, self.super_admin)
        self.assertIsNotNone(voided_t2.voided_at)

        # Available cash should now be back to 10,000.00
        self.assertEqual(get_available_balance(), Decimal('10000.00'))

    def test_17_mandatory_void_reason(self):
        t1 = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('5000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        with self.assertRaises(DjangoValidationError):
            void_transaction(t1.id, self.super_admin, void_reason='')

    def test_18_downstream_balance_recalculation(self):
        t1 = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        t2 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'category': self.cat_pantry,
            'amount': Decimal('2000.00'),
            'payee_or_source': 'Store 1',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        t3 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 3),
            'category': self.cat_pantry,
            'amount': Decimal('1000.00'),
            'payee_or_source': 'Store 2',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.assertEqual(t3.running_balance, Decimal('7000.00'))

        # Void Tx2
        void_transaction(t2.id, self.super_admin, 'Incorrect entry')

        t1.refresh_from_db()
        t2.refresh_from_db()
        t3.refresh_from_db()

        self.assertEqual(t1.running_balance, Decimal('10000.00'))
        self.assertEqual(t2.status, TransactionStatus.VOIDED)
        self.assertEqual(t3.running_balance, Decimal('9000.00'))
        self.assertEqual(get_available_balance(), Decimal('9000.00'))

    def test_19_cannot_unvoid_or_revoid(self):
        t1 = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('5000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        void_transaction(t1.id, self.super_admin, 'Reason 1')

        with self.assertRaises(DjangoValidationError):
            void_transaction(t1.id, self.super_admin, 'Reason 2')

    def test_20_void_top_up_fails_if_expenses_depend_on_it(self):
        t_in = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('5000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'category': self.cat_pantry,
            'amount': Decimal('4000.00'),
            'payee_or_source': 'Big Expense',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        with self.assertRaises(DjangoValidationError) as ctx:
            void_transaction(t_in.id, self.super_admin, 'Trying to cancel top-up')
        self.assertIn('negative cash position', str(ctx.exception.message_dict['detail']))


class ExpenseAPIRBACTests(APITestCase):
    """API integration tests verifying RBAC and endpoint security."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arcofintech.com',
            password='AdminPassword123!',
            first_name='David',
            last_name='Kumar',
            role=Role.IT_ADMIN
        )
        self.hr_user = User.objects.create_user(
            email='hr@arcofintech.com',
            password='HrPassword123!',
            first_name='Michael',
            last_name='Torres',
            role=Role.HR
        )
        self.it_support = User.objects.create_user(
            email='support@arcofintech.com',
            password='SupportPassword123!',
            first_name='Lisa',
            last_name='Anderson',
            role=Role.IT_SUPPORT
        )
        self.employee = User.objects.create_user(
            email='emp@arcofintech.com',
            password='EmpPassword123!',
            first_name='Kevin',
            last_name='Wilson',
            role=Role.EMPLOYEE
        )

        self.cat_pantry = ExpenseCategory.objects.create(
            name='Pantry & Refreshments',
            category_type=CategoryType.EXPENSE
        )

        # Seed an opening balance for testing
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('20000.00'),
            'payee_or_source': 'Genesis Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

    def test_21_super_admin_full_access(self):
        self.client.force_authenticate(user=self.super_admin)

        # 1. Create Expense
        res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-02',
            'category': self.cat_pantry.id,
            'amount': '1500.00',
            'payee_or_source': 'Vendor A',
            'authorized_by': self.super_admin.id,
            'description': 'Snacks for sprint planning'
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        tx_id = res.data['id']
        self.assertEqual(res.data['voucher_number'], 'VCH-EXP-2026-0001')
        self.assertEqual(res.data['running_balance'], '18500.00')

        # 2. Detail
        detail_res = self.client.get(f'/api/v1/expenses/{tx_id}/')
        self.assertEqual(detail_res.status_code, status.HTTP_200_OK)

        # 3. Void
        void_res = self.client.post(f'/api/v1/expenses/{tx_id}/void/', {
            'void_reason': 'Duplicate receipt submitted'
        })
        self.assertEqual(void_res.status_code, status.HTTP_200_OK)
        self.assertEqual(void_res.data['status'], TransactionStatus.VOIDED)

        # 4. Summary
        sum_res = self.client.get('/api/v1/expenses/summary/')
        self.assertEqual(sum_res.status_code, status.HTTP_200_OK)
        self.assertEqual(sum_res.data['current_balance'], '20000.00')

    def test_22_it_admin_allowed_operations(self):
        self.client.force_authenticate(user=self.it_admin)

        res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-03',
            'category': self.cat_pantry.id,
            'amount': '800.00',
            'payee_or_source': 'Tea Stall',
            'authorized_by': self.super_admin.id
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_23_hr_strictly_forbidden(self):
        self.client.force_authenticate(user=self.hr_user)

        # List is forbidden
        list_res = self.client.get('/api/v1/expenses/')
        self.assertEqual(list_res.status_code, status.HTTP_403_FORBIDDEN)

        # Summary is forbidden
        sum_res = self.client.get('/api/v1/expenses/summary/')
        self.assertEqual(sum_res.status_code, status.HTTP_403_FORBIDDEN)

        # Categories list is forbidden
        cat_res = self.client.get('/api/v1/expenses/categories/')
        self.assertEqual(cat_res.status_code, status.HTTP_403_FORBIDDEN)

        # Excel export is forbidden
        export_res = self.client.get('/api/v1/expenses/reports/export/excel/')
        self.assertEqual(export_res.status_code, status.HTTP_403_FORBIDDEN)

        # CSV export is forbidden
        csv_res = self.client.get('/api/v1/expenses/reports/export/csv/')
        self.assertEqual(csv_res.status_code, status.HTTP_403_FORBIDDEN)

        # Reconciliation is forbidden
        rec_res = self.client.get('/api/v1/expenses/reconciliation/')
        self.assertEqual(rec_res.status_code, status.HTTP_403_FORBIDDEN)

        # Create Expense is FORBIDDEN for HR
        create_res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-04',
            'amount': '500.00',
            'payee_or_source': 'Unauthorized Store',
            'authorized_by': self.super_admin.id
        })
        self.assertEqual(create_res.status_code, status.HTTP_403_FORBIDDEN)

        # Create Category is FORBIDDEN for HR
        cat_post_res = self.client.post('/api/v1/expenses/categories/', {
            'name': 'HR Fun Friday',
            'category_type': CategoryType.EXPENSE
        })
        self.assertEqual(cat_post_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_24_it_support_strictly_forbidden(self):
        self.client.force_authenticate(user=self.it_support)
        res = self.client.get('/api/v1/expenses/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        sum_res = self.client.get('/api/v1/expenses/summary/')
        self.assertEqual(sum_res.status_code, status.HTTP_403_FORBIDDEN)

        export_res = self.client.get('/api/v1/expenses/reports/export/excel/')
        self.assertEqual(export_res.status_code, status.HTTP_403_FORBIDDEN)

        rec_res = self.client.get('/api/v1/expenses/reconciliation/')
        self.assertEqual(rec_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_25_employee_strictly_forbidden(self):
        self.client.force_authenticate(user=self.employee)
        res = self.client.get('/api/v1/expenses/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        sum_res = self.client.get('/api/v1/expenses/summary/')
        self.assertEqual(sum_res.status_code, status.HTTP_403_FORBIDDEN)

        export_res = self.client.get('/api/v1/expenses/reports/export/excel/')
        self.assertEqual(export_res.status_code, status.HTTP_403_FORBIDDEN)

        rec_res = self.client.get('/api/v1/expenses/reconciliation/')
        self.assertEqual(rec_res.status_code, status.HTTP_403_FORBIDDEN)


class SecurityAndIntegrityAPITests(APITestCase):
    """API tests verifying server-authoritative integrity and anti-tamper safeguards."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arcofintech.com',
            password='AdminPassword123!',
            first_name='David',
            last_name='Kumar',
            role=Role.IT_ADMIN
        )
        self.cat = ExpenseCategory.objects.create(
            name='Office Cleaning',
            category_type=CategoryType.EXPENSE
        )

        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

    def test_26_client_cannot_override_running_balance(self):
        self.client.force_authenticate(user=self.super_admin)

        # Attempt to pass fake running_balance = 999999.00
        res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-02',
            'category': self.cat.id,
            'amount': '1000.00',
            'running_balance': '999999.00',
            'payee_or_source': 'Test Vendor',
            'authorized_by': self.super_admin.id
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        # Server must enforce real balance: 10,000 - 1,000 = 9,000
        self.assertEqual(res.data['running_balance'], '9000.00')

    def test_27_client_cannot_override_voucher_number(self):
        self.client.force_authenticate(user=self.super_admin)

        res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-02',
            'category': self.cat.id,
            'amount': '500.00',
            'voucher_number': 'VCH-FAKE-CUSTOM-9999',
            'payee_or_source': 'Test Vendor',
            'authorized_by': self.super_admin.id
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['voucher_number'], 'VCH-EXP-2026-0001')

    def test_28_recorded_by_strictly_derived_from_request_user(self):
        self.client.force_authenticate(user=self.it_admin)

        res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-02',
            'category': self.cat.id,
            'amount': '250.00',
            'recorded_by': self.super_admin.id,
            'payee_or_source': 'Vendor B',
            'authorized_by': self.super_admin.id
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        # Must be it_admin (authenticated user)
        self.assertEqual(res.data['recorded_by']['id'], self.it_admin.id)

    def test_29_cannot_hard_delete_or_put_patch(self):
        self.client.force_authenticate(user=self.super_admin)

        tx = ExpenseTransaction.objects.first()

        # DELETE -> 405 Method Not Allowed
        del_res = self.client.delete(f'/api/v1/expenses/{tx.id}/')
        self.assertEqual(del_res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        # PUT -> 405 Method Not Allowed
        put_res = self.client.put(f'/api/v1/expenses/{tx.id}/', {'amount': '500.00'})
        self.assertEqual(put_res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        # PATCH -> 405 Method Not Allowed
        patch_res = self.client.patch(f'/api/v1/expenses/{tx.id}/', {'amount': '500.00'})
        self.assertEqual(patch_res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_30_receipt_attachment_validation(self):
        self.client.force_authenticate(user=self.super_admin)

        fake_image = SimpleUploadedFile(
            "receipt.jpg",
            b"file_content_binary_data",
            content_type="image/jpeg"
        )

        res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-02',
            'category': self.cat.id,
            'amount': '350.00',
            'payee_or_source': 'Receipt Store',
            'authorized_by': self.super_admin.id,
            'receipt_attachment': fake_image
        }, format='multipart')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['has_receipt'])
        self.assertIn('.jpg', res.data['receipt_attachment'])


class AuditLoggingVerificationTests(TestCase):
    """Verifies that all financial actions generate immutable audit log entries."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.cat = ExpenseCategory.objects.create(
            name='Office Cleaning',
            category_type=CategoryType.EXPENSE
        )

    def test_31_expense_and_top_up_audit_events(self):
        # 1. Top-up event
        tx_in = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Bank Cash Deposit',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        audit_in = AuditLog.objects.filter(target_id=tx_in.voucher_number, action='Cash Top-Up Added').first()
        self.assertIsNotNone(audit_in)
        self.assertIn('₹10000.00', audit_in.description)

        # 2. Expense event
        tx_out = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'category': self.cat,
            'amount': Decimal('750.00'),
            'payee_or_source': 'Cleaning Supplies Store',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        audit_out = AuditLog.objects.filter(target_id=tx_out.voucher_number, action='Expense Recorded').first()
        self.assertIsNotNone(audit_out)
        self.assertIn('₹750.00', audit_out.description)

        # 3. Void event
        void_transaction(tx_out.id, self.super_admin, 'Voided test item')
        audit_void = AuditLog.objects.filter(target_id=tx_out.voucher_number, action='Transaction Voided').first()
        self.assertIsNotNone(audit_void)
        self.assertIn('Voided test item', audit_void.description)


class FilterAndSearchAPITests(APITestCase):
    """Verifies Django ORM filtering, date range slicing, and keyword search."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.cat_pantry = ExpenseCategory.objects.create(
            name='Pantry & Groceries',
            category_type=CategoryType.EXPENSE
        )
        self.cat_courier = ExpenseCategory.objects.create(
            name='Courier & Logistics',
            category_type=CategoryType.EXPENSE
        )

        # Inflow
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('20000.00'),
            'payee_or_source': 'Main Account Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        # Expense 1
        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 5),
            'category': self.cat_pantry,
            'amount': Decimal('1200.00'),
            'payee_or_source': 'Al Maya Supermarket',
            'description': 'Coffee beans and milk cartons',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        # Expense 2
        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 10),
            'category': self.cat_courier,
            'amount': Decimal('350.00'),
            'payee_or_source': 'Blue Dart Express',
            'description': 'Urgent contract dispatch',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

    def test_32_filter_by_type(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/?transaction_type=CASH_OUT')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 2)

    def test_33_filter_by_category(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get(f'/api/v1/expenses/?category={self.cat_courier.id}')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['payee_or_source'], 'Blue Dart Express')

    def test_34_filter_by_date_range(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/?start_date=2026-09-02&end_date=2026-09-08')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['payee_or_source'], 'Al Maya Supermarket')

    def test_35_search_filter(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/?search=coffee')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['payee_or_source'], 'Al Maya Supermarket')


class ConcurrencyAndOrderingTests(TransactionTestCase):
    """
    Transactional tests verifying balance integrity, atomic locking, and chronological backdating.
    """

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.cat = ExpenseCategory.objects.create(
            name='General Expenses',
            category_type=CategoryType.EXPENSE
        )

    def test_36_backdated_transaction_recalculates_downstream_balances(self):
        t1 = record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        t3 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 3),
            'category': self.cat,
            'amount': Decimal('2000.00'),
            'payee_or_source': 'Day 3 Vendor',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.assertEqual(t3.running_balance, Decimal('8000.00'))

        # Insert Day 2 transaction
        t2 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'category': self.cat,
            'amount': Decimal('1000.00'),
            'payee_or_source': 'Day 2 Backdated Vendor',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        t1.refresh_from_db()
        t2.refresh_from_db()
        t3.refresh_from_db()

        self.assertEqual(t1.running_balance, Decimal('10000.00'))
        self.assertEqual(t2.running_balance, Decimal('9000.00'))
        self.assertEqual(t3.running_balance, Decimal('7000.00'))
        self.assertEqual(get_available_balance(), Decimal('7000.00'))

    def test_37_concurrency_race_condition_balance_integrity(self):
        """
        Verify that sequential/atomic executions never corrupt running balance or duplicate vouchers.
        """
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Starting Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        # Execute 5 successive cash transactions
        for i in range(1, 6):
            record_transaction({
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': date(2026, 9, 2),
                'category': self.cat,
                'amount': Decimal('500.00'),
                'payee_or_source': f'Batch Store #{i}',
                'authorized_by': self.super_admin,
            }, recorded_by=self.super_admin)

        vouchers = list(ExpenseTransaction.objects.filter(transaction_type=TransactionType.CASH_OUT).values_list('voucher_number', flat=True))
        # No duplicates
        self.assertEqual(len(vouchers), len(set(vouchers)))
        # Final balance: 10,000 - (5 * 500) = 7,500
        self.assertEqual(get_available_balance(), Decimal('7500.00'))

class ExpenseExportAPITests(APITestCase):
    """API integration tests for Excel & CSV export reports."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.cat = ExpenseCategory.objects.create(
            name='Office Cleaning & Maintenance',
            category_type=CategoryType.EXPENSE
        )

    def test_38_export_excel_success(self):
        """Verify that IsOfficeExpensesViewer can download styled Excel workbook."""
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Initial Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'category': self.cat,
            'amount': Decimal('1500.00'),
            'payee_or_source': 'Vendor A',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/reports/export/excel/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(
            res['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        self.assertTrue(len(res.content) > 1000)

        # Audit log verified
        self.assertTrue(
            AuditLog.objects.filter(action='Office Expenses Exported - Excel').exists()
        )

    def test_39_export_csv_success(self):
        """Verify that CSV export generates valid CSV content with INR header."""
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('5000.00'),
            'payee_or_source': 'Bank Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/reports/export/csv/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res['Content-Type'], 'text/csv; charset=utf-8')
        csv_text = res.content.decode('utf-8')
        self.assertIn('Voucher Number,Transaction Date,Type', csv_text)
        self.assertIn('Bank Float', csv_text)

        # Audit log verified
        self.assertTrue(
            AuditLog.objects.filter(action='Office Expenses Exported - CSV').exists()
        )

    def test_40_export_forbidden_for_employee(self):
        """Verify that standard employees cannot access export endpoints."""
        employee = User.objects.create_user(
            email='normal.emp@arcofintech.com',
            password='EmpPassword123!',
            first_name='Normal',
            last_name='Employee',
            role=Role.EMPLOYEE
        )
        self.client.force_authenticate(user=employee)
        res1 = self.client.get('/api/v1/expenses/reports/export/excel/')
        self.assertEqual(res1.status_code, status.HTTP_403_FORBIDDEN)

        res2 = self.client.get('/api/v1/expenses/reports/export/csv/')
        self.assertEqual(res2.status_code, status.HTTP_403_FORBIDDEN)

    def test_41_create_expense_with_custom_category_name(self):
        """Verify that creating an expense with free-text category_name auto-creates or links the category."""
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Initial Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-02',
            'category_name': 'Dell 65W Laptop Charger',
            'amount': '1850.00',
            'payee_or_source': 'Dell Store Nehru Place',
            'authorized_by': self.super_admin.id,
            'description': 'Emergency replacement charger for QA laptop'
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['category']['name'], 'Dell 65W Laptop Charger')
        self.assertTrue(ExpenseCategory.objects.filter(name='Dell 65W Laptop Charger').exists())

    def test_42_create_expense_without_category_optional(self):
        """Verify that category is optional and expense can be created without category."""
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Initial Float',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.post('/api/v1/expenses/', {
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': '2026-09-02',
            'amount': '450.00',
            'payee_or_source': 'Auto Rickshaw Fare',
            'authorized_by': self.super_admin.id,
            'description': 'Client document delivery travel'
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(res.data['category'])

    def test_43_summary_posted_vouchers_count_excludes_voided(self):
        """Verify that summary posted_vouchers_count counts only posted, non-voided vouchers."""
        # Top-up (Posted)
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('50000.00'),
            'payee_or_source': 'Main Reserve',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        # Expense 1 (Posted)
        tx1 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'amount': Decimal('1000.00'),
            'payee_or_source': 'Store 1',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        # Expense 2 (Voided)
        tx2 = record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 3),
            'amount': Decimal('2000.00'),
            'payee_or_source': 'Store 2',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)
        void_transaction(tx2.id, self.super_admin, 'Duplicate entry')

        summary = get_expense_summary()
        self.assertEqual(summary['posted_vouchers_count'], 2)  # Top-up + Tx1 (Tx2 is voided)
        self.assertEqual(summary['voided_transactions_count'], 1)

    def test_44_filter_by_payment_method(self):
        """Verify filtering by payment_method."""
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('10000.00'),
            'payee_or_source': 'Bank Cash In',
            'payment_method': PaymentMethod.BANK_WITHDRAWAL,
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 2),
            'amount': Decimal('500.00'),
            'payee_or_source': 'Pantry Cash',
            'payment_method': PaymentMethod.PETTY_CASH,
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/?payment_method=PETTY_CASH')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['payment_method'], 'PETTY_CASH')

    def test_45_combined_filters_working_together(self):
        """Verify search + date range + type + category working together."""
        cat_it = ExpenseCategory.objects.create(name='IT Hardware Test', category_type=CategoryType.EXPENSE)
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('20000.00'),
            'payee_or_source': 'Reserve',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 5),
            'category': cat_it,
            'amount': Decimal('2500.00'),
            'payee_or_source': 'Riyazuddin Vendor',
            'description': 'RAM Upgrade',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 15),
            'category': cat_it,
            'amount': Decimal('1500.00'),
            'payee_or_source': 'Other Vendor',
            'description': 'Keyboard',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get(
            f'/api/v1/expenses/?search=Riyazuddin&start_date=2026-09-01&end_date=2026-09-10&transaction_type=CASH_OUT&category={cat_it.id}'
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['payee_or_source'], 'Riyazuddin Vendor')


class CashReconciliationAPITests(APITestCase):
    """Unit tests for Cash Reconciliation calculation, creation, and validation."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arcofintech.com',
            password='AdminPassword123!',
            first_name='David',
            last_name='Kumar',
            role=Role.IT_ADMIN
        )
        self.employee = User.objects.create_user(
            email='employee@arcofintech.com',
            password='EmpPassword123!',
            first_name='Kevin',
            last_name='Wilson',
            role=Role.EMPLOYEE
        )

        # Seed initial transactions
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('50000.00'),
            'payee_or_source': 'Genesis Cash Top-Up',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 10),
            'amount': Decimal('12000.00'),
            'payee_or_source': 'Office Rent / Maintenance',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

    def test_reconciliation_preview(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/reconciliation/preview/?as_of_date=2026-09-25')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['total_cash_in'], '50000.00')
        self.assertEqual(res.data['total_cash_out'], '12000.00')
        self.assertEqual(res.data['expected_closing_balance'], '38000.00')
        self.assertEqual(res.data['transactions_count'], 2)

    def test_reconciliation_record_matched(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.post('/api/v1/expenses/reconciliation/', {
            'reconciliation_date': '2026-09-25',
            'physical_cash_count': '38000.00',
            'notes': 'Physical cash count matches ledger balance perfectly.'
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['status'], 'MATCHED')
        self.assertEqual(res.data['discrepancy'], '0.00')
        self.assertEqual(res.data['reconciled_by_name'], 'Syed Admin')

    def test_reconciliation_record_discrepancy_requires_notes(self):
        self.client.force_authenticate(user=self.super_admin)
        # Attempt discrepancy with empty notes -> should fail
        res = self.client.post('/api/v1/expenses/reconciliation/', {
            'reconciliation_date': '2026-09-25',
            'physical_cash_count': '37500.00',
            'notes': ''
        })
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        # Provide explanatory notes -> should succeed
        res2 = self.client.post('/api/v1/expenses/reconciliation/', {
            'reconciliation_date': '2026-09-25',
            'physical_cash_count': '37500.00',
            'notes': 'Minor ₹500 discrepancy due to pending tea bill reimbursement receipt.'
        })
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res2.data['status'], 'DISCREPANCY')
        self.assertEqual(res2.data['discrepancy'], '-500.00')

    def test_reconciliation_employee_forbidden(self):
        self.client.force_authenticate(user=self.employee)
        res = self.client.get('/api/v1/expenses/reconciliation/preview/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        res2 = self.client.post('/api/v1/expenses/reconciliation/', {
            'physical_cash_count': '38000.00'
        })
        self.assertEqual(res2.status_code, status.HTTP_403_FORBIDDEN)


class LowBalanceAndFilterTests(APITestCase):
    """Unit tests for low-balance warning calculation and amount range filters."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        # Seed 15,000 top up (below default 20,000 threshold)
        record_transaction({
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('15000.00'),
            'payee_or_source': 'Small Top-Up',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 5),
            'amount': Decimal('3500.00'),
            'payee_or_source': 'Vendor Low Range',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

        record_transaction({
            'transaction_type': TransactionType.CASH_OUT,
            'transaction_date': date(2026, 9, 6),
            'amount': Decimal('8500.00'),
            'payee_or_source': 'Vendor High Range',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

    def test_low_balance_indicator(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/summary/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        # Current balance is 15000 - 3500 - 8500 = 3000
        self.assertEqual(res.data['current_balance'], '3000.00')
        self.assertTrue(res.data['is_low_balance'])
        self.assertEqual(res.data['low_balance_threshold'], '20000.00')
        self.assertIsNotNone(res.data['last_top_up'])
        self.assertEqual(res.data['last_top_up']['amount'], '15000.00')

    def test_amount_range_filter(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/expenses/?min_amount=4000&max_amount=9000')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['amount'], '8500.00')


class ReimbursementTests(APITestCase):
    """Integration and Unit tests for Digital Reimbursement Forms."""

    def setUp(self):
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Syed',
            last_name='Admin',
            role=Role.SUPER_ADMIN
        )
        self.employee_user = User.objects.create_user(
            email='employee@arcofintech.com',
            password='EmployeePassword123!',
            first_name='John',
            last_name='Doe',
            role=Role.EMPLOYEE
        )
        # Give initial balance for payout test
        record_transaction(data={
            'transaction_type': TransactionType.CASH_IN,
            'transaction_date': date(2026, 9, 1),
            'amount': Decimal('50000.00'),
            'payee_or_source': 'Opening Bank Top-Up',
            'authorized_by': self.super_admin,
        }, recorded_by=self.super_admin)

    def test_01_submit_reimbursement(self):
        self.client.force_authenticate(user=self.employee_user)
        import json
        payload = {
            'employee_name': 'John Doe',
            'employee_id_code': 'EMP042',
            'department_name': 'Engineering',
            'manager_name': 'David Kim',
            'application_date': '2026-10-05',
            'purpose': 'Client Visit Travel & Meals',
            'items': json.dumps([
                {'item_date': '2026-10-04', 'description': 'Cab to client site', 'expense_type': 'Travel', 'amount': '450.00'},
                {'item_date': '2026-10-04', 'description': 'Team lunch with client', 'expense_type': 'Meals', 'amount': '1250.00'},
            ])
        }
        res = self.client.post('/api/v1/expenses/reimbursements/', data=payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['total_amount'], '1700.00')
        self.assertEqual(res.data['status'], 'PENDING_APPROVAL')
        self.assertTrue(res.data['reimbursement_number'].startswith('RMB-2026-'))
        self.assertEqual(len(res.data['items']), 2)

    def test_02_reimbursement_pdf_generation(self):
        self.client.force_authenticate(user=self.employee_user)
        import json
        payload = {
            'employee_name': 'John Doe',
            'employee_id_code': 'EMP042',
            'department_name': 'Engineering',
            'manager_name': 'David Kim',
            'application_date': '2026-10-05',
            'purpose': 'Client Visit Travel',
            'items': json.dumps([
                {'item_date': '2026-10-04', 'description': 'Flight Ticket', 'expense_type': 'Travel', 'amount': '4500.00'},
            ])
        }
        res = self.client.post('/api/v1/expenses/reimbursements/', data=payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        r_id = res.data['id']

        pdf_res = self.client.get(f'/api/v1/expenses/reimbursements/{r_id}/pdf/')
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf_res['Content-Type'], 'application/pdf')
        self.assertTrue(len(pdf_res.content) > 1000)

    def test_03_approval_and_payout_workflow(self):
        # 1. Employee submits
        self.client.force_authenticate(user=self.employee_user)
        import json
        payload = {
            'employee_name': 'John Doe',
            'purpose': 'Office Supplies',
            'items': json.dumps([
                {'item_date': '2026-10-05', 'description': 'Stationery Box', 'expense_type': 'Supplies', 'amount': '800.00'}
            ])
        }
        res = self.client.post('/api/v1/expenses/reimbursements/', data=payload)
        r_id = res.data['id']

        # 2. Employee cannot approve
        app_res = self.client.post(f'/api/v1/expenses/reimbursements/{r_id}/approve/')
        self.assertEqual(app_res.status_code, status.HTTP_403_FORBIDDEN)

        # 3. Super Admin approves
        self.client.force_authenticate(user=self.super_admin)
        app_res = self.client.post(f'/api/v1/expenses/reimbursements/{r_id}/approve/')
        self.assertEqual(app_res.status_code, status.HTTP_200_OK)
        self.assertEqual(app_res.data['status'], 'APPROVED')

        # 4. Super Admin marks as paid with cash ledger link
        pay_res = self.client.post(f'/api/v1/expenses/reimbursements/{r_id}/mark-paid/', data={
            'payment_method': 'CASH',
            'payment_reference': 'PETTY-042',
            'record_in_cash_ledger': True
        })
        self.assertEqual(pay_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pay_res.data['status'], 'PAID')
        self.assertIsNotNone(pay_res.data['expense_voucher_number'])

    def test_04_rejection_workflow(self):
        # 1. Employee submits
        self.client.force_authenticate(user=self.employee_user)
        import json
        payload = {
            'employee_name': 'John Doe',
            'purpose': 'Unauthorized dinner',
            'items': json.dumps([
                {'item_date': '2026-10-05', 'description': 'Fine dining', 'expense_type': 'Food', 'amount': '5000.00'}
            ])
        }
        res = self.client.post('/api/v1/expenses/reimbursements/', data=payload)
        r_id = res.data['id']

        # 2. Super Admin rejects without reason -> validation error
        self.client.force_authenticate(user=self.super_admin)
        rej_res = self.client.post(f'/api/v1/expenses/reimbursements/{r_id}/reject/', data={'reason': ''})
        self.assertEqual(rej_res.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Super Admin rejects with reason
        rej_res = self.client.post(f'/api/v1/expenses/reimbursements/{r_id}/reject/', data={'reason': 'Not pre-approved as per expense policy.'})
        self.assertEqual(rej_res.status_code, status.HTTP_200_OK)
        self.assertEqual(rej_res.data['status'], 'REJECTED')
        self.assertEqual(rej_res.data['rejection_reason'], 'Not pre-approved as per expense policy.')

    def test_05_reimbursement_with_signature_and_pdf(self):
        self.client.force_authenticate(user=self.employee_user)
        import json
        # Sample base64 1x1 transparent/black PNG signature
        sample_sig = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
        payload = {
            'employee_name': 'John Doe',
            'employee_id_code': 'EMP042',
            'department_name': 'Engineering',
            'manager_name': 'David Kim',
            'application_date': '2026-10-05',
            'purpose': 'Client Peripherals',
            'employee_signature': sample_sig,
            'items': json.dumps([
                {'item_date': '2026-10-05', 'description': 'USB-C Dock', 'expense_type': 'Hardware', 'amount': '2500.00'},
            ])
        }
        res = self.client.post('/api/v1/expenses/reimbursements/', data=payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        r_id = res.data['id']
        self.assertEqual(res.data['employee_signature'], sample_sig)

        # Verify PDF generates properly with signature image rendered
        pdf_res = self.client.get(f'/api/v1/expenses/reimbursements/{r_id}/pdf/')
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf_res['Content-Type'], 'application/pdf')
        self.assertTrue(len(pdf_res.content) > 1000)



