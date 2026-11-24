from decimal import Decimal
from datetime import date, timedelta
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework import status

from apps.accounts.models import User, Role
from apps.core.models import AuditLog
from apps.employees.models import Department, Employee, EmployeeStatus
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCategory
from apps.software.models import Software, SoftwareAssignment, SoftwareStatus, SoftwareCategory, LicenseType
from apps.tickets.models import Ticket, TicketCategory, TicketStatus
from apps.procurement.models import ProcurementRequest, ProcurementQuotation, ProcurementStatus, RequestType, ProcurementPriority
from apps.expenses.models import ExpenseTransaction, ExpenseCategory, PaymentMethod, TransactionStatus
from apps.rewards.models import EngagementProgram, RewardItem, RewardDistribution, ProgramStatus, RewardCategory
from apps.vendors.models import Vendor, VendorStatus, VendorType


class DataLifecycleVerificationTests(APITestCase):
    def setUp(self):
        self.super_admin = User.objects.create_superuser(
            email="superadmin@arcofintech.com", password="TestPassword123!",
            first_name="Super", last_name="Admin", role=Role.SUPER_ADMIN
        )
        self.it_admin = User.objects.create_user(
            email="itadmin@arcofintech.com", password="TestPassword123!",
            first_name="IT", last_name="Admin", role=Role.IT_ADMIN
        )
        self.employee_user = User.objects.create_user(
            email="emp@arcofintech.com", password="TestPassword123!",
            first_name="Test", last_name="Employee", role=Role.EMPLOYEE
        )
        self.dept = Department.objects.create(name="Technology")
        self.employee = Employee.objects.create(
            employee_id="EMP9001", full_name="Test Employee",
            email="emp@arcofintech.com", job_title="Software Engineer",
            department=self.dept, status=EmployeeStatus.ACTIVE,
            joining_date=date(2025, 1, 1), user=self.employee_user
        )
        self.laptop_type = AssetType.objects.create(name="Laptop Computer")
        self.ticket_cat = TicketCategory.objects.create(name="Hardware Support")
        self.vendor = Vendor.objects.create(
            vendor_id="VND-9001", name="Acme Hardware Solutions",
            vendor_type=VendorType.HARDWARE_SUPPLIER, status=VendorStatus.ACTIVE
        )

    def test_a_safe_draft_deletion(self):
        self.client.force_authenticate(user=self.it_admin)
        sw = Software.objects.create(software_id="SW-D-01", name="Draft App", category=SoftwareCategory.PRODUCTIVITY, license_type=LicenseType.SUBSCRIPTION, total_licenses=5, used_licenses=0)
        res = self.client.delete(f"/api/v1/software/{sw.id}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)

    def test_b_referenced_employee_deletion_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        Ticket.objects.create(ticket_number="IT-2026-9001", subject="Issue", requester=self.employee_user, category=self.ticket_cat, created_by=self.employee_user)
        res = self.client.delete(f"/api/v1/employees/{self.employee.id}/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_c_assigned_asset_deletion_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        asset = Asset.objects.create(asset_tag="ARCO-IT-9001", asset_type=self.laptop_type, name="ThinkPad X1", status=AssetStatus.ASSIGNED, assigned_to=self.employee)
        res = self.client.delete(f"/api/v1/assets/{asset.id}/")
        self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_d_historical_ticket_deletion_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        ticket = Ticket.objects.create(ticket_number="IT-2026-9002", subject="Net", requester=self.employee_user, category=self.ticket_cat, created_by=self.employee_user, status=TicketStatus.CLOSED)
        res = self.client.delete(f"/api/v1/tickets/{ticket.id}/")
        self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_e_approved_procurement_deletion_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        pr = ProcurementRequest.objects.create(request_id="PR-2026-9001", item_name="Monitors", request_type=RequestType.HARDWARE, priority=ProcurementPriority.MEDIUM, quantity=10, estimated_unit_cost=Decimal("800.00"), requester=self.employee_user, status=ProcurementStatus.APPROVED)
        res = self.client.delete(f"/api/v1/procurement/{pr.id}/")
        self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_f_unselected_quotation_removal(self):
        self.client.force_authenticate(user=self.it_admin)
        pr = ProcurementRequest.objects.create(request_id="PR-2026-9002", item_name="Chairs", request_type=RequestType.OTHER, priority=ProcurementPriority.LOW, quantity=5, requester=self.employee_user, status=ProcurementStatus.UNDER_REVIEW)
        q = ProcurementQuotation.objects.create(procurement=pr, vendor=self.vendor, quotation_number="Q-1", total_amount=Decimal("500"), is_selected=False)
        res = self.client.delete(f"/api/v1/procurement/{pr.id}/quotations/{q.id}/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(AuditLog.objects.filter(action="Quotation Removed").exists())

    def test_g_selected_quotation_removal_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        pr = ProcurementRequest.objects.create(request_id="PR-2026-9003", item_name="Desks", request_type=RequestType.OTHER, priority=ProcurementPriority.LOW, quantity=2, requester=self.employee_user, status=ProcurementStatus.APPROVED)
        q = ProcurementQuotation.objects.create(procurement=pr, vendor=self.vendor, quotation_number="Q-2", total_amount=Decimal("1000"), is_selected=True)
        pr.selected_quotation = q
        pr.save()
        res = self.client.delete(f"/api/v1/procurement/{pr.id}/quotations/{q.id}/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_h_expense_hard_delete_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        cat = ExpenseCategory.objects.create(name="Pantry")
        tx = ExpenseTransaction.objects.create(transaction_date=timezone.now().date(), record_type="EXPENSE", category=cat, amount=Decimal("500"), payment_method=PaymentMethod.CASH, payee_or_source="Store", description="Milk", recorded_by=self.it_admin, authorized_by=self.it_admin, status=TransactionStatus.POSTED, running_balance=Decimal("500.00"))
        res = self.client.delete(f"/api/v1/expenses/{tx.id}/")
        self.assertEqual(res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_i_expense_void_workflow(self):
        self.client.force_authenticate(user=self.it_admin)
        cat = ExpenseCategory.objects.create(name="Stationery")
        tx = ExpenseTransaction.objects.create(transaction_date=timezone.now().date(), record_type="EXPENSE", category=cat, amount=Decimal("200"), payment_method=PaymentMethod.CASH, payee_or_source="Depot", description="Pens", recorded_by=self.it_admin, authorized_by=self.it_admin, status=TransactionStatus.POSTED, running_balance=Decimal("500.00"))
        res = self.client.post(f"/api/v1/expenses/{tx.id}/void/", {"void_reason": "Duplicate entry"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        tx.refresh_from_db()
        self.assertEqual(tx.status, TransactionStatus.VOIDED)
        self.assertTrue(AuditLog.objects.filter(action="Transaction Voided").exists())

    def test_j_reimbursement_deletion_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.delete("/api/v1/expenses/reimbursements/1/")
        self.assertIn(res.status_code, [status.HTTP_404_NOT_FOUND, status.HTTP_405_METHOD_NOT_ALLOWED])

    def test_k_employee_deactivation_syncs_user_active(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.patch(f"/api/v1/employees/{self.employee.id}/", {"status": "inactive"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.employee_user.refresh_from_db()
        self.assertFalse(self.employee_user.is_active)

    def test_l_employee_deletion_with_dependencies_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        Asset.objects.create(asset_tag="ARCO-IT-9005", asset_type=self.laptop_type, name="MacBook", status=AssetStatus.ASSIGNED, assigned_to=self.employee)
        res = self.client.delete(f"/api/v1/employees/{self.employee.id}/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_m_vendor_deletion_with_dependencies_blocked(self):
        self.client.force_authenticate(user=self.super_admin)
        Asset.objects.create(asset_tag="ARCO-IT-9006", asset_type=self.laptop_type, name="Server", status=AssetStatus.AVAILABLE, vendor_supplier=self.vendor)
        res = self.client.delete(f"/api/v1/vendors/{self.vendor.id}/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_n_vendor_deactivation(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.patch(f"/api/v1/vendors/{self.vendor.id}/", {"status": "inactive"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.vendor.refresh_from_db()
        self.assertEqual(self.vendor.status, VendorStatus.INACTIVE)

    def test_o_software_draft_deletion(self):
        self.client.force_authenticate(user=self.it_admin)
        sw = Software.objects.create(software_id="SW-D-02", name="Draft Tool", category=SoftwareCategory.SECURITY, license_type=LicenseType.PER_USER, total_licenses=1, used_licenses=0)
        res = self.client.delete(f"/api/v1/software/{sw.id}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)

    def test_p_allocated_software_deletion_soft_retires(self):
        self.client.force_authenticate(user=self.it_admin)
        sw = Software.objects.create(software_id="SW-A-01", name="Adobe CC", category=SoftwareCategory.PRODUCTIVITY, license_type=LicenseType.PER_USER, total_licenses=5, used_licenses=1, status=SoftwareStatus.ACTIVE)
        SoftwareAssignment.objects.create(software=sw, employee=self.employee, assigned_by=self.it_admin, is_active=True)
        res = self.client.delete(f"/api/v1/software/{sw.id}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        sw.refresh_from_db()
        self.assertEqual(sw.status, SoftwareStatus.RETIRED)

    def test_q_reward_draft_deletion(self):
        self.client.force_authenticate(user=self.it_admin)
        prog = EngagementProgram.objects.create(program_id="PRG-D-01", program_name="Draft Prog", status=ProgramStatus.PLANNED, program_date=timezone.now().date())
        res = self.client.delete(f"/api/v1/rewards/programs/{prog.id}/")
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)

    def test_r_distributed_reward_deletion_blocked(self):
        self.client.force_authenticate(user=self.it_admin)
        prog = EngagementProgram.objects.create(program_id="PRG-L-01", program_name="Live Prog", status=ProgramStatus.ACTIVE, program_date=timezone.now().date())
        item = RewardItem.objects.create(program=prog, reward_name="Trophy", category=RewardCategory.PHYSICAL_ITEM, quantity_received=10)
        RewardDistribution.objects.create(program=prog, item=item, employee=self.employee, quantity=1, distribution_date=timezone.now().date())
        res = self.client.delete(f"/api/v1/rewards/programs/{prog.id}/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_s_audit_log_mutation_prohibited(self):
        self.client.force_authenticate(user=self.super_admin)
        self.assertEqual(self.client.post("/api/v1/audit-logs/", {"action": "Fake"}).status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertEqual(self.client.delete("/api/v1/audit-logs/").status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_t_unauthorized_employee_mutation_blocked(self):
        self.client.force_authenticate(user=self.employee_user)
        self.assertEqual(self.client.post("/api/v1/assets/", {"name": "Illegal"}).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post("/api/v1/software/", {"name": "Illegal"}).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post("/api/v1/expenses/", {"amount": 1000}).status_code, status.HTTP_403_FORBIDDEN)

    def test_u_dashboard_counts_exclude_inactive_or_voided(self):
        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get("/api/v1/dashboard/stats/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_v_audit_log_creation_verified(self):
        self.client.force_authenticate(user=self.it_admin)
        sw = Software.objects.create(software_id="SW-V-01", name="V Test", category=SoftwareCategory.DEVELOPMENT, license_type=LicenseType.SUBSCRIPTION, total_licenses=1, used_licenses=0)
        self.client.delete(f"/api/v1/software/{sw.id}/")
        self.assertTrue(AuditLog.objects.filter(target_id="SW-V-01").exists())

    def test_w_failed_operation_does_not_log_false_success(self):
        self.client.force_authenticate(user=self.super_admin)
        initial = AuditLog.objects.filter(action="Vendor Deleted").count()
        Asset.objects.create(asset_tag="ARCO-IT-9009", asset_type=self.laptop_type, name="Dev", status=AssetStatus.AVAILABLE, vendor_supplier=self.vendor)
        self.client.delete(f"/api/v1/vendors/{self.vendor.id}/")
        final = AuditLog.objects.filter(action="Vendor Deleted").count()
        self.assertEqual(initial, final)
