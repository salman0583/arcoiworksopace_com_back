from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee, EmployeeStatus
from apps.tickets.models import Ticket, TicketCategory, TicketStatus, Priority
from apps.service_requests.models import ServiceRequest, RequestType, RequestStatus, RequestPriority
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition
from apps.software.models import Software, SoftwareCategory, LicenseType, SoftwareStatus
from apps.vendors.models import Vendor, VendorType, VendorStatus, Contract, ContractType, ContractStatus
from apps.procurement.models import ProcurementRequest, ProcurementStatus, RequestType as ProcRequestType, ProcurementPriority
from apps.expenses.models import ExpenseCategory, ExpenseTransaction, CategoryType, TransactionType
from apps.rewards.models import EngagementProgram, ProgramType, ProgramStatus
from apps.core.models import AuditLog, Notification


class EnterpriseSecurityRBACTests(TestCase):
    """
    Comprehensive Security and RBAC Test Suite for ARCO Workplace.
    Verifies permission boundaries, data isolation, employee lifecycle deactivation,
    and audit trail immutability across all 5 official roles:
      1. super_admin
      2. hr
      3. it_admin
      4. it_support
      5. employee
    """

    def setUp(self):
        self.client = APIClient()

        # ── 1. Create Users for all 5 roles ──────────────────────────────────
        self.super_admin = User.objects.create_superuser(
            email='superadmin@arcofintech.com',
            password='Admin@123!',
            first_name='Super',
            last_name='Admin',
            role=Role.SUPER_ADMIN,
        )
        self.hr_user = User.objects.create_user(
            email='hr@arcofintech.com',
            password='Hr@123!',
            first_name='Helen',
            last_name='Rodriguez',
            role=Role.HR,
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arcofintech.com',
            password='Admin@123!',
            first_name='David',
            last_name='Kumar',
            role=Role.IT_ADMIN,
        )
        self.it_support = User.objects.create_user(
            email='itsupport@arcofintech.com',
            password='Support@123!',
            first_name='Lisa',
            last_name='Anderson',
            role=Role.IT_SUPPORT,
        )
        self.employee_alice = User.objects.create_user(
            email='alice@arcofintech.com',
            password='Employee@123!',
            first_name='Alice',
            last_name='Smith',
            role=Role.EMPLOYEE,
        )
        self.employee_bob = User.objects.create_user(
            email='bob@arcofintech.com',
            password='Employee@123!',
            first_name='Bob',
            last_name='Jones',
            role=Role.EMPLOYEE,
        )

        # ── 2. Departments & Employee Profiles ──────────────────────────────
        self.dept_it = Department.objects.create(name='IT')
        self.dept_hr = Department.objects.create(name='Human Resources')
        self.dept_finance = Department.objects.create(name='Finance')
        self.dept_ops = Department.objects.create(name='Operations')

        self.emp_alice = Employee.objects.create(
            employee_id='EMP001',
            user=self.employee_alice,
            full_name='Alice Smith',
            email='alice@arcofintech.com',
            department=self.dept_ops,
            job_title='Operations Analyst',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )
        self.emp_bob = Employee.objects.create(
            employee_id='EMP002',
            user=self.employee_bob,
            full_name='Bob Jones',
            email='bob@arcofintech.com',
            department=self.dept_finance,
            job_title='Financial Analyst',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )
        self.emp_it_admin = Employee.objects.create(
            employee_id='EMP005',
            user=self.it_admin,
            full_name='David Kumar',
            email='itadmin@arcofintech.com',
            department=self.dept_it,
            job_title='IT Administrator',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )

        # ── 3. Asset Setup ──────────────────────────────────────────────────
        self.asset_type = AssetType.objects.create(name='Laptop', description='Portable PCs')
        self.asset_alice = Asset.objects.create(
            asset_tag='ARCO-LAP-001',
            name='ThinkPad T14s',
            asset_type=self.asset_type,
            manufacturer='Lenovo',
            model='T14s Gen 4',
            serial_number='SN-ALICE-123',
            assigned_to=self.emp_alice,
            status=AssetStatus.ASSIGNED,
            condition=AssetCondition.GOOD,
        )
        self.asset_bob = Asset.objects.create(
            asset_tag='ARCO-LAP-002',
            name='MacBook Pro 14',
            asset_type=self.asset_type,
            manufacturer='Apple',
            model='M3 Pro',
            serial_number='SN-BOB-456',
            assigned_to=self.emp_bob,
            status=AssetStatus.ASSIGNED,
            condition=AssetCondition.GOOD,
        )

        # ── 4. Software Setup ───────────────────────────────────────
        self.software = Software.objects.create(
            software_id='SW-0001',
            name='Microsoft 365 E5',
            publisher='Microsoft',
            category=SoftwareCategory.PRODUCTIVITY,
            license_type=LicenseType.SUBSCRIPTION,
            total_licenses=50,
            status=SoftwareStatus.ACTIVE,
        )

        # ── 5. Vendor & Contract Setup ──────────────────────────────────────
        self.vendor = Vendor.objects.create(
            vendor_id='VND-0001',
            name='Dell Direct UAE',
            vendor_type=VendorType.HARDWARE_SUPPLIER,
            status=VendorStatus.ACTIVE,
        )
        self.contract = Contract.objects.create(
            contract_id='CTR-0001',
            vendor=self.vendor,
            name='Annual IT Hardware Support',
            contract_type=ContractType.SUPPORT,
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(days=365),
            status=ContractStatus.ACTIVE,
            created_by=self.super_admin,
        )

        # ── 6. Purchasing Setup ─────────────────────────────────────────────
        self.procurement = ProcurementRequest.objects.create(
            request_id='PR-2026-0001',
            requester=self.employee_alice,
            item_name='4K Dell UltraSharp Monitors',
            quantity=5,
            estimated_unit_cost=Decimal('1500.00'),
            business_justification='Monitors for development cluster.',
            status=ProcurementStatus.SUBMITTED,
        )

        # ── 7. Office Expenses Setup ────────────────────────────────────────
        self.expense_category = ExpenseCategory.objects.create(
            name='Office Pantry',
            category_type=CategoryType.EXPENSE,
        )
        self.expense_txn = ExpenseTransaction.objects.create(
            voucher_number='VCH-EXP-2026-0001',
            transaction_type=TransactionType.CASH_OUT,
            amount=Decimal('500.00'),
            running_balance=Decimal('500.00'),
            payee_or_source='Al Maya Supermarket',
            category=self.expense_category,
            authorized_by=self.super_admin,
            recorded_by=self.super_admin,
            transaction_date=timezone.now().date(),
        )

        # ── 8. Rewards Setup ────────────────────────────────────────────────
        self.program = EngagementProgram.objects.create(
            program_id='PRG-2026-0001',
            program_name='Q3 Customer Delight Recognition',
            program_type=ProgramType.EMPLOYEE_RECOGNITION,
            program_date=timezone.now().date(),
            budget=Decimal('5000.00'),
            status=ProgramStatus.ACTIVE,
            created_by=self.hr_user,
        )

        # ── 9. Tickets & Service Requests Setup ─────────────────────────────
        self.ticket_cat = TicketCategory.objects.create(name='Hardware')
        self.ticket_alice = Ticket.objects.create(
            requester=self.employee_alice,
            created_by=self.employee_alice,
            subject='Alice Laptop Battery Issue',
            description='Battery draining rapidly.',
            category=self.ticket_cat,
            priority=Priority.MEDIUM,
            status=TicketStatus.OPEN,
        )
        self.ticket_bob = Ticket.objects.create(
            requester=self.employee_bob,
            created_by=self.employee_bob,
            subject='Bob VPN Access Failure',
            description='Cannot connect to remote VPN.',
            category=self.ticket_cat,
            priority=Priority.HIGH,
            status=TicketStatus.NEW,
        )

        self.sr_alice = ServiceRequest.objects.create(
            request_id='SR-2026-0001',
            requester=self.employee_alice,
            requested_for=self.emp_alice,
            request_type=RequestType.HARDWARE_REQUEST,
            subject='Laptop Request',
            description='Need portable laptop for field meetings.',
            business_justification='Field meetings.',
            status=RequestStatus.SUBMITTED,
        )
        self.sr_bob = ServiceRequest.objects.create(
            request_id='SR-2026-0002',
            requester=self.employee_bob,
            requested_for=self.emp_bob,
            request_type=RequestType.HARDWARE_REQUEST,
            subject='RAM Upgrade',
            description='Need upgraded RAM for modeling.',
            business_justification='Financial modeling.',
            status=RequestStatus.SUBMITTED,
        )

        # ── 10. Audit Log & Notifications ───────────────────────────────────
        self.audit_entry = AuditLog.objects.create(
            actor=self.super_admin,
            actor_name='Super Admin',
            action='System Initialized',
            target_type='System',
            target_id='SYS-001',
            description='System initialized securely.',
        )
        self.notif_alice = Notification.objects.create(
            recipient=self.employee_alice,
            title='Welcome Alice',
            message='Your account is active.',
            is_read=False,
        )
        self.notif_bob = Notification.objects.create(
            recipient=self.employee_bob,
            title='Welcome Bob',
            message='Your account is active.',
            is_read=False,
        )

    # ══════════════════════════════════════════════════════════════════════════
    # 1. EMPLOYEE DATA ISOLATION & PROHIBITED ACCESS TESTS
    # ══════════════════════════════════════════════════════════════════════════

    def test_employee_cannot_access_full_employee_directory(self):
        """Standard employees must receive 403 Forbidden when accessing the employee directory."""
        self.client.force_authenticate(user=self.employee_alice)
        res = self.client.get('/api/v1/employees/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        res_detail = self.client.get(f'/api/v1/employees/{self.emp_bob.id}/')
        self.assertEqual(res_detail.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_access_audit_logs(self):
        """Standard employees must receive 403 Forbidden when attempting to view system audit logs."""
        self.client.force_authenticate(user=self.employee_alice)
        res = self.client.get('/api/v1/audit-logs/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_access_office_expenses(self):
        """Standard employees must receive 403 Forbidden when accessing expense ledgers or categories."""
        self.client.force_authenticate(user=self.employee_alice)
        self.assertEqual(self.client.get('/api/v1/expenses/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/expenses/categories/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/expenses/summary/').status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_access_purchasing_module(self):
        """Standard employees must receive 403 Forbidden when accessing general purchasing endpoints."""
        self.client.force_authenticate(user=self.employee_alice)
        self.assertEqual(self.client.get('/api/v1/procurement/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/procurement/stats/').status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_access_vendor_directory(self):
        """Standard employees must receive 403 Forbidden when accessing the vendor directory or contracts."""
        self.client.force_authenticate(user=self.employee_alice)
        self.assertEqual(self.client.get('/api/v1/vendors/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/vendors/contracts/').status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_access_hardware_catalog_or_stats(self):
        """Standard employees receive 403 Forbidden on general asset catalog and stats."""
        self.client.force_authenticate(user=self.employee_alice)
        self.assertEqual(self.client.get('/api/v1/assets/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/assets/stats/').status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_access_software_catalog_or_stats(self):
        """Standard employees receive 403 Forbidden on general software catalog and stats."""
        self.client.force_authenticate(user=self.employee_alice)
        self.assertEqual(self.client.get('/api/v1/software/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/software/stats/').status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_access_other_employee_asset(self):
        """Direct ID manipulation: Employee cannot view or acknowledge assets not assigned to them."""
        self.client.force_authenticate(user=self.employee_alice)

        # Alice can view her own asset
        res_own = self.client.get(f'/api/v1/assets/{self.asset_alice.id}/')
        self.assertEqual(res_own.status_code, status.HTTP_200_OK)

        # Alice is forbidden from viewing Bob's asset
        res_bob = self.client.get(f'/api/v1/assets/{self.asset_bob.id}/')
        self.assertEqual(res_bob.status_code, status.HTTP_403_FORBIDDEN)

        # Alice cannot acknowledge Bob's asset
        res_ack = self.client.post(f'/api/v1/assets/{self.asset_bob.id}/acknowledge/')
        self.assertEqual(res_ack.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_manipulate_other_employee_notification(self):
        """Direct ID manipulation: Alice cannot mark Bob's notifications as read."""
        self.client.force_authenticate(user=self.employee_alice)
        res = self.client.post(f'/api/v1/notifications/{self.notif_bob.id}/read/')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_employee_data_isolation_on_tickets(self):
        """Employee only sees their own submitted tickets in the Service Desk list."""
        self.client.force_authenticate(user=self.employee_alice)
        res = self.client.get('/api/v1/tickets/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        ticket_ids = [t['id'] for t in res.data['results']]
        self.assertIn(self.ticket_alice.id, ticket_ids)
        self.assertNotIn(self.ticket_bob.id, ticket_ids)

    def test_employee_data_isolation_on_service_requests(self):
        """Employee only sees service requests they requested or that were requested for them."""
        self.client.force_authenticate(user=self.employee_alice)
        res = self.client.get('/api/v1/service-requests/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        sr_ids = [sr['id'] for sr in res.data['results']]
        self.assertIn(self.sr_alice.id, sr_ids)
        self.assertNotIn(self.sr_bob.id, sr_ids)

    # ══════════════════════════════════════════════════════════════════════════
    # 2. IT SUPPORT ROLE BOUNDARIES TESTS
    # ══════════════════════════════════════════════════════════════════════════

    def test_it_support_operational_read_permissions(self):
        """IT Support can view tickets, assets, software, vendors, procurement, and employees."""
        self.client.force_authenticate(user=self.it_support)

        self.assertEqual(self.client.get('/api/v1/tickets/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/service-requests/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/assets/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/software/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/vendors/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/procurement/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/employees/').status_code, status.HTTP_200_OK)

    def test_it_support_forbidden_from_admin_mutations(self):
        """IT Support is strictly forbidden from creating assets, approving POs, creating employees, or viewing audit logs."""
        self.client.force_authenticate(user=self.it_support)

        # Forbidden from creating assets (IT Admin / Super Admin only)
        res_asset = self.client.post('/api/v1/assets/', {
            'asset_tag': 'ARCO-LAP-999',
            'name': 'Test Laptop',
            'asset_type': self.asset_type.id,
            'manufacturer': 'Dell',
            'model': 'XPS',
        })
        self.assertEqual(res_asset.status_code, status.HTTP_403_FORBIDDEN)

        # Forbidden from creating software
        res_sw = self.client.post('/api/v1/software/', {
            'software_id': 'SW-9999',
            'name': 'Adobe Creative Cloud',
            'category': 'design',
            'license_type': 'subscription',
            'total_licenses': 10,
        })
        self.assertEqual(res_sw.status_code, status.HTTP_403_FORBIDDEN)

        # Forbidden from approving procurement
        res_appr = self.client.post(f'/api/v1/procurement/{self.procurement.id}/approve/')
        self.assertEqual(res_appr.status_code, status.HTTP_403_FORBIDDEN)

        # Forbidden from viewing audit logs
        self.assertEqual(self.client.get('/api/v1/audit-logs/').status_code, status.HTTP_403_FORBIDDEN)

        # Forbidden from accessing office expenses
        self.assertEqual(self.client.get('/api/v1/expenses/').status_code, status.HTTP_403_FORBIDDEN)

    # ══════════════════════════════════════════════════════════════════════════
    # 3. HR ROLE BOUNDARIES TESTS
    # ══════════════════════════════════════════════════════════════════════════

    def test_hr_management_permissions(self):
        """HR can manage employee records and manage rewards."""
        self.client.force_authenticate(user=self.hr_user)

        # HR can list and create employees
        self.assertEqual(self.client.get('/api/v1/employees/').status_code, status.HTTP_200_OK)

        # HR can manage rewards
        self.assertEqual(self.client.get('/api/v1/rewards/programs/').status_code, status.HTTP_200_OK)

    def test_hr_forbidden_from_it_infrastructure(self):
        """HR is forbidden from managing IT assets, software licenses, vendor contracts, purchasing, or audit logs."""
        self.client.force_authenticate(user=self.hr_user)

        # Forbidden from asset catalog & stats
        self.assertEqual(self.client.get('/api/v1/assets/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/assets/stats/').status_code, status.HTTP_403_FORBIDDEN)

        # Forbidden from software catalog
        self.assertEqual(self.client.get('/api/v1/software/').status_code, status.HTTP_403_FORBIDDEN)

        # Forbidden from purchasing
        self.assertEqual(self.client.get('/api/v1/procurement/').status_code, status.HTTP_403_FORBIDDEN)

        # Forbidden from vendor directory
        self.assertEqual(self.client.get('/api/v1/vendors/').status_code, status.HTTP_403_FORBIDDEN)

        # Forbidden from audit logs
        self.assertEqual(self.client.get('/api/v1/audit-logs/').status_code, status.HTTP_403_FORBIDDEN)

    # ══════════════════════════════════════════════════════════════════════════
    # 4. IT ADMIN & SUPER ADMIN PRIVILEGED ACCESS TESTS
    # ══════════════════════════════════════════════════════════════════════════

    def test_it_admin_full_operations_access(self):
        """IT Admin has full access to IT assets, software, vendors, purchasing, service desk, and audit logs."""
        self.client.force_authenticate(user=self.it_admin)

        self.assertEqual(self.client.get('/api/v1/assets/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/assets/stats/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/software/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/software/stats/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/vendors/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/procurement/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/procurement/stats/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/audit-logs/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/expenses/').status_code, status.HTTP_200_OK)

    def test_super_admin_unrestricted_access(self):
        """Super Admin has unrestricted system-wide access to all modules and configurations."""
        self.client.force_authenticate(user=self.super_admin)

        self.assertEqual(self.client.get('/api/v1/audit-logs/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/employees/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/assets/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/software/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/vendors/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/procurement/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/expenses/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/rewards/programs/').status_code, status.HTTP_200_OK)

    # ══════════════════════════════════════════════════════════════════════════
    # 5. USER LIFECYCLE & DEACTIVATION SYNCHRONIZATION
    # ══════════════════════════════════════════════════════════════════════════

    def test_employee_deactivation_deactivates_linked_user(self):
        """Setting employee status to 'inactive' or 'exited' automatically deactivates linked User login."""
        self.client.force_authenticate(user=self.hr_user)

        self.assertTrue(self.employee_alice.is_active)

        # 1. Update employee status to inactive
        res = self.client.patch(f'/api/v1/employees/{self.emp_alice.id}/', {
            'status': EmployeeStatus.INACTIVE,
        })
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Verify linked User is now inactive
        self.employee_alice.refresh_from_db()
        self.assertFalse(self.employee_alice.is_active)

        # 2. Inactive user fails login attempt
        anon_client = APIClient()
        res_login = anon_client.post('/api/v1/auth/login/', {
            'email': 'alice@arcofintech.com',
            'password': 'Employee@123!',
        })
        self.assertEqual(res_login.status_code, status.HTTP_401_UNAUTHORIZED)

        # 3. Reactivating employee restores active login
        res_reactivate = self.client.patch(f'/api/v1/employees/{self.emp_alice.id}/', {
            'status': EmployeeStatus.ACTIVE,
        })
        self.assertEqual(res_reactivate.status_code, status.HTTP_200_OK)
        self.employee_alice.refresh_from_db()
        self.assertTrue(self.employee_alice.is_active)

    def test_protected_deletion_preserves_historical_records(self):
        """Deleting an employee who has historical assets or tickets is blocked with 400 Bad Request."""
        self.client.force_authenticate(user=self.super_admin)

        # Attempt to delete Alice who has linked assets and tickets
        res = self.client.delete(f'/api/v1/employees/{self.emp_alice.id}/')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('historical records', res.data['detail'])

        # Alice record is still intact
        self.assertTrue(Employee.objects.filter(pk=self.emp_alice.id).exists())

    # ══════════════════════════════════════════════════════════════════════════
    # 6. AUDIT TRAIL IMMUTABILITY TESTS
    # ══════════════════════════════════════════════════════════════════════════

    def test_audit_logs_are_append_only_and_immutable(self):
        """Audit log endpoint does not support POST, PUT, PATCH, or DELETE methods."""
        self.client.force_authenticate(user=self.super_admin)

        # POST not allowed on audit log list
        res_post = self.client.post('/api/v1/audit-logs/', {'action': 'Tamper'})
        self.assertEqual(res_post.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        # PUT not allowed
        res_put = self.client.put(f'/api/v1/audit-logs/', {'action': 'Tamper'})
        self.assertEqual(res_put.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        # DELETE not allowed
        res_del = self.client.delete(f'/api/v1/audit-logs/')
        self.assertEqual(res_del.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
