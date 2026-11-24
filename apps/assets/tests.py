from django.test import TestCase
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal
from rest_framework.test import APIClient
from rest_framework import status

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee
from apps.tickets.models import Ticket, TicketCategory, Priority, TicketStatus
from apps.core.models import AuditLog, Notification
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition, AssetAssignmentHistory


class AssetModuleTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Users
        self.super_admin = User.objects.create_superuser(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Super',
            last_name='Admin',
            role=Role.SUPER_ADMIN,
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arcofintech.com',
            password='AdminPassword123!',
            first_name='David',
            last_name='Kumar',
            role=Role.IT_ADMIN,
        )
        self.it_support = User.objects.create_user(
            email='support@arcofintech.com',
            password='SupportPassword123!',
            first_name='Lisa',
            last_name='Anderson',
            role=Role.IT_SUPPORT,
        )
        self.employee_user = User.objects.create_user(
            email='employee@arcofintech.com',
            password='EmployeePassword123!',
            first_name='Kevin',
            last_name='Wilson',
            role=Role.EMPLOYEE,
        )
        self.other_employee_user = User.objects.create_user(
            email='other@arcofintech.com',
            password='OtherPassword123!',
            first_name='Sarah',
            last_name='Lee',
            role=Role.EMPLOYEE,
        )

        # Department & Employees
        self.dept = Department.objects.create(name='IT', description='Tech department')
        self.emp_kevin = Employee.objects.create(
            employee_id='EMP015',
            user=self.employee_user,
            full_name='Kevin Wilson',
            email=self.employee_user.email,
            department=self.dept,
            job_title='Junior Developer',
            joining_date='2024-01-15',
            status='active',
        )
        self.emp_sarah = Employee.objects.create(
            employee_id='EMP016',
            user=self.other_employee_user,
            full_name='Sarah Lee',
            email=self.other_employee_user.email,
            department=self.dept,
            job_title='Analyst',
            joining_date='2024-02-01',
            status='active',
        )

        # Asset Types
        self.type_laptop = AssetType.objects.create(name='Laptop', description='Portable laptops', icon='laptop')
        self.type_monitor = AssetType.objects.create(name='Monitor', description='Displays', icon='monitor')

        # Sample Asset
        today = timezone.now().date()
        self.asset_laptop = Asset.objects.create(
            asset_tag='ARCO-LAP-101',
            asset_type=self.type_laptop,
            name='Dell Latitude 5440',
            manufacturer='Dell',
            model='Latitude 5440',
            serial_number='DL5440-TEST-1',
            status=AssetStatus.AVAILABLE,
            condition=AssetCondition.NEW,
            location='Dubai, UAE',
            purchase_date=today - timedelta(days=30),
            purchase_price=Decimal('1500.00'),
            warranty_start_date=today - timedelta(days=30),
            warranty_end_date=today + timedelta(days=365),
        )

        # Category for tickets
        self.category = TicketCategory.objects.create(name='Hardware', description='Hardware devices')

    # ── 1. Permissions & Access Control ───────────────────────────────────────

    def test_employee_cannot_list_all_assets(self):
        self.client.force_authenticate(user=self.employee_user)
        response = self.client.get('/api/v1/assets/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_it_support_can_list_assets(self):
        self.client.force_authenticate(user=self.it_support)
        response = self.client.get('/api/v1/assets/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(response.data['count'], 1)

    def test_employee_cannot_create_asset(self):
        self.client.force_authenticate(user=self.employee_user)
        response = self.client.post('/api/v1/assets/', {
            'asset_tag': 'ARCO-LAP-999',
            'asset_type': self.type_laptop.id,
            'name': 'Hacked Laptop',
            'manufacturer': 'Dell',
            'model': 'XPS 15',
        })
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_it_support_cannot_create_asset(self):
        self.client.force_authenticate(user=self.it_support)
        response = self.client.post('/api/v1/assets/', {
            'asset_tag': 'ARCO-LAP-999',
            'asset_type': self.type_laptop.id,
            'name': 'Support Laptop',
            'manufacturer': 'Dell',
            'model': 'XPS 15',
        })
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # ── 2. Asset Creation & Validation ────────────────────────────────────────

    def test_it_admin_can_create_asset(self):
        self.client.force_authenticate(user=self.it_admin)
        response = self.client.post('/api/v1/assets/', {
            'asset_tag': 'ARCO-LAP-102',
            'asset_type': self.type_laptop.id,
            'name': 'ThinkPad T14s',
            'manufacturer': 'Lenovo',
            'model': 'T14s Gen 4',
            'serial_number': 'SN-LEN-001',
            'status': 'available',
            'condition': 'new',
            'location': 'Dubai Office',
            'purchase_price': '1350.00',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['asset_tag'], 'ARCO-LAP-102')

        # Check Audit Log created
        audit = AuditLog.objects.filter(target_id='ARCO-LAP-102', action='Asset Created').first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.actor, self.it_admin)

    def test_duplicate_asset_tag_fails(self):
        self.client.force_authenticate(user=self.it_admin)
        response = self.client.post('/api/v1/assets/', {
            'asset_tag': 'ARCO-LAP-101',  # Already exists in setUp
            'asset_type': self.type_laptop.id,
            'name': 'Duplicate Tag Laptop',
            'manufacturer': 'Dell',
            'model': 'Latitude 5440',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('asset_tag', response.data)

    # ── 3. Assignment Workflow ────────────────────────────────────────────────

    def test_assign_asset_to_employee(self):
        self.client.force_authenticate(user=self.it_admin)
        response = self.client.post(f'/api/v1/assets/{self.asset_laptop.id}/assign/', {
            'employee_id': self.emp_kevin.id,
            'condition': 'new',
            'notes': 'Handed over in IT Department with charging brick.',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.asset_laptop.refresh_from_db()
        self.assertEqual(self.asset_laptop.status, AssetStatus.ASSIGNED)
        self.assertEqual(self.asset_laptop.assigned_to, self.emp_kevin)

        # Verify Assignment History entry
        hist = AssetAssignmentHistory.objects.filter(asset=self.asset_laptop, employee=self.emp_kevin).first()
        self.assertIsNotNone(hist)
        self.assertEqual(hist.action, 'assigned')
        self.assertEqual(hist.performed_by, self.it_admin)

        # Verify Notification sent to Kevin's user account
        notif = Notification.objects.filter(recipient=self.employee_user).first()
        self.assertIsNotNone(notif)
        self.assertIn('ARCO-LAP-101', notif.title)

        # Verify Audit Log
        audit = AuditLog.objects.filter(target_id='ARCO-LAP-101', action='Asset Assigned').first()
        self.assertIsNotNone(audit)

    def test_cannot_assign_already_assigned_asset(self):
        # Assign first
        self.asset_laptop.assigned_to = self.emp_kevin
        self.asset_laptop.status = AssetStatus.ASSIGNED
        self.asset_laptop.save()

        self.client.force_authenticate(user=self.it_admin)
        response = self.client.post(f'/api/v1/assets/{self.asset_laptop.id}/assign/', {
            'employee_id': self.emp_sarah.id,
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already assigned', response.data['detail'])

    def test_cannot_assign_retired_or_disposed_asset(self):
        self.asset_laptop.status = AssetStatus.RETIRED
        self.asset_laptop.save()

        self.client.force_authenticate(user=self.it_admin)
        response = self.client.post(f'/api/v1/assets/{self.asset_laptop.id}/assign/', {
            'employee_id': self.emp_kevin.id,
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # ── 4. Return Workflow ────────────────────────────────────────────────────

    def test_return_asset_workflow(self):
        # Setup assigned state
        self.asset_laptop.assigned_to = self.emp_kevin
        self.asset_laptop.status = AssetStatus.ASSIGNED
        self.asset_laptop.save()
        AssetAssignmentHistory.objects.create(
            asset=self.asset_laptop,
            employee=self.emp_kevin,
            action='assigned',
            performed_by=self.it_admin,
        )

        self.client.force_authenticate(user=self.it_admin)
        response = self.client.post(f'/api/v1/assets/{self.asset_laptop.id}/return/', {
            'condition': 'good',
            'destination_status': 'available',
            'notes': 'Returned after remote assignment completion.',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.asset_laptop.refresh_from_db()
        self.assertIsNone(self.asset_laptop.assigned_to)
        self.assertEqual(self.asset_laptop.status, AssetStatus.AVAILABLE)
        self.assertEqual(self.asset_laptop.condition, AssetCondition.GOOD)

        # Verify return history updated
        hist = AssetAssignmentHistory.objects.filter(asset=self.asset_laptop, employee=self.emp_kevin).first()
        self.assertIsNotNone(hist.return_date)
        self.assertEqual(hist.condition_on_return, 'good')

        # Verify Audit Log
        audit = AuditLog.objects.filter(target_id='ARCO-LAP-101', action='Asset Returned').first()
        self.assertIsNotNone(audit)

    # ── 5. Employee Portal (My Assets) & Privacy ──────────────────────────────

    def test_employee_my_assets_isolation(self):
        # Assign to Kevin
        self.asset_laptop.assigned_to = self.emp_kevin
        self.asset_laptop.status = AssetStatus.ASSIGNED
        self.asset_laptop.save()

        # Kevin checks My Assets
        self.client.force_authenticate(user=self.employee_user)
        response = self.client.get('/api/v1/assets/my/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['asset_tag'], 'ARCO-LAP-101')

        # Sarah checks My Assets (should see 0)
        self.client.force_authenticate(user=self.other_employee_user)
        response_sarah = self.client.get('/api/v1/assets/my/')
        self.assertEqual(response_sarah.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response_sarah.data), 0)

    def test_employee_can_acknowledge_receipt(self):
        self.asset_laptop.assigned_to = self.emp_kevin
        self.asset_laptop.status = AssetStatus.ASSIGNED
        self.asset_laptop.is_acknowledged = False
        self.asset_laptop.save()

        self.client.force_authenticate(user=self.employee_user)
        response = self.client.post(f'/api/v1/assets/{self.asset_laptop.id}/acknowledge/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])

        self.asset_laptop.refresh_from_db()
        self.assertTrue(self.asset_laptop.is_acknowledged)
        self.assertIsNotNone(self.asset_laptop.acknowledged_at)

    def test_other_employee_cannot_acknowledge_asset(self):
        self.asset_laptop.assigned_to = self.emp_kevin
        self.asset_laptop.save()

        self.client.force_authenticate(user=self.other_employee_user)
        response = self.client.post(f'/api/v1/assets/{self.asset_laptop.id}/acknowledge/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # ── 6. Ticket ↔ Asset Linking ─────────────────────────────────────────────

    def test_ticket_creation_with_linked_asset(self):
        # Assign to Kevin
        self.asset_laptop.assigned_to = self.emp_kevin
        self.asset_laptop.status = AssetStatus.ASSIGNED
        self.asset_laptop.save()

        self.client.force_authenticate(user=self.employee_user)
        response = self.client.post('/api/v1/tickets/', {
            'subject': 'Screen flickering on laptop',
            'description': 'The internal display turns black when moved past 90 degrees angle.',
            'priority': 'medium',
            'category_id': self.category.id,
            'asset_id': self.asset_laptop.id,
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        ticket_id = response.data['id']
        ticket = Ticket.objects.get(pk=ticket_id)
        self.assertEqual(ticket.asset, self.asset_laptop)

        # Inspect ticket detail
        detail_res = self.client.get(f'/api/v1/tickets/{ticket_id}/')
        self.assertEqual(detail_res.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(detail_res.data['asset'])
        self.assertEqual(detail_res.data['asset']['asset_tag'], 'ARCO-LAP-101')
        self.assertEqual(detail_res.data['asset']['model'], 'Latitude 5440')

    def test_employee_cannot_link_another_employees_asset(self):
        # Asset assigned to Sarah
        self.asset_laptop.assigned_to = self.emp_sarah
        self.asset_laptop.status = AssetStatus.ASSIGNED
        self.asset_laptop.save()

        # Kevin tries to raise ticket linked to Sarah's asset
        self.client.force_authenticate(user=self.employee_user)
        response = self.client.post('/api/v1/tickets/', {
            'subject': 'Hacking another device',
            'description': 'Attempting to attach Sarah device.',
            'priority': 'low',
            'category_id': self.category.id,
            'asset_id': self.asset_laptop.id,
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('asset_id', response.data)

    # ── 7. Warranty Calculation ───────────────────────────────────────────────

    def test_warranty_status_calculation(self):
        today = timezone.now().date()

        # Active
        self.asset_laptop.warranty_end_date = today + timedelta(days=60)
        self.assertEqual(self.asset_laptop.warranty_status, 'active')

        # Expiring Soon (<= 30 days)
        self.asset_laptop.warranty_end_date = today + timedelta(days=10)
        self.assertEqual(self.asset_laptop.warranty_status, 'expiring_soon')

        # Expired
        self.asset_laptop.warranty_end_date = today - timedelta(days=5)
        self.assertEqual(self.asset_laptop.warranty_status, 'expired')

        # None
        self.asset_laptop.warranty_end_date = None
        self.assertEqual(self.asset_laptop.warranty_status, 'no_warranty')

    # ── 8. Phase 9A: Asset Reports & Exports ──────────────────────────────────

    def test_asset_reports_summary(self):
        self.client.force_authenticate(user=self.it_admin)
        response = self.client.get('/api/v1/assets/reports/summary/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('total_assets', response.data)
        self.assertIn('total_valuation', response.data)
        self.assertIn('by_status', response.data)
        self.assertIn('by_department', response.data)
        self.assertIn('warranty', response.data)
        self.assertIn('custody', response.data)

    def test_asset_reports_data_preview(self):
        self.client.force_authenticate(user=self.it_admin)
        response = self.client.get('/api/v1/assets/reports/data/?report_type=master_inventory')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('results', response.data)
        self.assertGreaterEqual(response.data['count'], 1)

    def test_asset_export_excel(self):
        self.client.force_authenticate(user=self.it_admin)
        response = self.client.get('/api/v1/assets/reports/export/excel/?report_type=master_inventory')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        self.assertIn('attachment; filename="ARCO_Asset_Report_', response['Content-Disposition'])
        self.assertGreater(len(response.content), 1000)

    def test_asset_export_word(self):
        self.client.force_authenticate(user=self.it_admin)
        response = self.client.get('/api/v1/assets/reports/export/word/?report_type=master_inventory')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        self.assertIn('attachment; filename="ARCO_Asset_Report_', response['Content-Disposition'])
        self.assertGreater(len(response.content), 1000)

    def test_asset_handover_doc(self):
        self.client.force_authenticate(user=self.it_admin)
        response = self.client.get(f'/api/v1/assets/{self.asset_laptop.id}/handover-doc/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        self.assertIn(f'Handover_Slip_{self.asset_laptop.asset_tag}', response['Content-Disposition'])
        self.assertGreater(len(response.content), 1000)

    def test_asset_reports_unauthorized_employee(self):
        self.client.force_authenticate(user=self.employee_user)
        response = self.client.get('/api/v1/assets/reports/summary/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response_excel = self.client.get('/api/v1/assets/reports/export/excel/')
        self.assertEqual(response_excel.status_code, status.HTTP_403_FORBIDDEN)

