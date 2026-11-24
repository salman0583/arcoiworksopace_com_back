from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee
from apps.assets.models import Asset, AssetType
from apps.software.models import (
    Software,
    SoftwareAssignment,
    SoftwareHistory,
    SoftwareCategory,
    LicenseType,
    SoftwareStatus,
)
from apps.tickets.models import Ticket, Priority, TicketStatus
from apps.core.models import AuditLog, Notification


class SoftwareBaseTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Users
        self.super_admin = User.objects.create_user(
            email='superadmin@arco.com', password='Password@123', role=Role.SUPER_ADMIN,
            first_name='Super', last_name='Admin',
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arco.com', password='Password@123', role=Role.IT_ADMIN,
            first_name='IT', last_name='Admin',
        )
        self.it_support = User.objects.create_user(
            email='support@arco.com', password='Password@123', role=Role.IT_SUPPORT,
            first_name='Support', last_name='Tech',
        )
        self.employee1_user = User.objects.create_user(
            email='emp1@arco.com', password='Password@123', role=Role.EMPLOYEE,
            first_name='Alice', last_name='Wonder',
        )
        self.employee2_user = User.objects.create_user(
            email='emp2@arco.com', password='Password@123', role=Role.EMPLOYEE,
            first_name='Bob', last_name='Builder',
        )

        # Department & Employees
        self.dept = Department.objects.create(name='Technology')
        self.emp1 = Employee.objects.create(
            employee_id='EMP001',
            full_name='Alice Wonder',
            email='emp1@arco.com',
            department=self.dept,
            job_title='Software Engineer',
            joining_date=timezone.now().date(),
            user=self.employee1_user,
        )
        self.emp2 = Employee.objects.create(
            employee_id='EMP002',
            full_name='Bob Builder',
            email='emp2@arco.com',
            department=self.dept,
            job_title='DevOps Specialist',
            joining_date=timezone.now().date(),
            user=self.employee2_user,
        )

        # Asset
        self.asset_type = AssetType.objects.create(name='Laptop')
        self.asset1 = Asset.objects.create(
            asset_tag='ARCO-LAP-901',
            name='MacBook Pro 16',
            asset_type=self.asset_type,
            manufacturer='Apple',
            model='M3 Pro',
            assigned_to=self.emp1,
        )

        # Sample Software
        self.today = timezone.now().date()
        self.software = Software.objects.create(
            software_id='SW-0001',
            name='Microsoft 365 Business',
            publisher='Microsoft',
            version='2024',
            category=SoftwareCategory.PRODUCTIVITY,
            license_type=LicenseType.SUBSCRIPTION,
            license_key='M365-SECRET-KEY-1234',
            total_licenses=3,
            used_licenses=0,
            cost=360.00,
            license_start_date=self.today - timedelta(days=30),
            license_expiry_date=self.today + timedelta(days=335),
            status=SoftwareStatus.ACTIVE,
        )

    def auth(self, user):
        self.client.force_authenticate(user=user)


class SoftwareCRUDTests(SoftwareBaseTestCase):
    def test_admin_create_software_success(self):
        self.auth(self.it_admin)
        data = {
            'name': 'Slack Enterprise',
            'publisher': 'Slack Technologies',
            'version': '4.36',
            'category': 'communication',
            'license_type': 'subscription',
            'license_key': 'SLACK-KEY-999',
            'total_licenses': 25,
            'cost': 1500.00,
            'license_start_date': str(self.today),
            'license_expiry_date': str(self.today + timedelta(days=365)),
        }
        resp = self.client.post('/api/v1/software/', data)
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['name'], 'Slack Enterprise')
        self.assertTrue(resp.data['software_id'].startswith('SW-'))
        
        # Verify Audit & History
        self.assertTrue(SoftwareHistory.objects.filter(software__name='Slack Enterprise').exists())
        self.assertTrue(AuditLog.objects.filter(target_type='Software', action='Software Created').exists())

    def test_employee_cannot_create_software(self):
        self.auth(self.employee1_user)
        resp = self.client.post('/api/v1/software/', {'name': 'Hacker App', 'publisher': 'Bad', 'total_licenses': 1})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_it_support_cannot_create_software(self):
        self.auth(self.it_support)
        resp = self.client.post('/api/v1/software/', {'name': 'Support Tool', 'publisher': 'Internal', 'total_licenses': 1})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_software_validation_rules(self):
        self.auth(self.it_admin)
        # 1. Total licenses < 1
        resp = self.client.post('/api/v1/software/', {
            'name': 'Invalid', 'publisher': 'Pub', 'total_licenses': 0,
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('total_licenses', resp.data)

        # 2. Expiry before start date
        resp = self.client.post('/api/v1/software/', {
            'name': 'Invalid Dates', 'publisher': 'Pub', 'total_licenses': 5,
            'license_start_date': str(self.today),
            'license_expiry_date': str(self.today - timedelta(days=1)),
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_software_pagination(self):
        self.auth(self.it_admin)
        # Create 25 software items to test pagination
        for i in range(2, 26):
            Software.objects.create(
                software_id=f'SW-{str(i).zfill(4)}',
                name=f'App {i}',
                publisher='Vendor',
                total_licenses=5,
            )

        resp1 = self.client.get('/api/v1/software/?page=1&page_size=10')
        self.assertEqual(resp1.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp1.data['results']), 10)
        self.assertIsNotNone(resp1.data['next'])

        resp2 = self.client.get('/api/v1/software/?page=2&page_size=10')
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp2.data['results']), 10)


class SoftwareLicenseAndAssignmentTests(SoftwareBaseTestCase):
    def test_license_calculation(self):
        self.assertEqual(self.software.total_licenses, 3)
        self.assertEqual(self.software.used_licenses, 0)
        self.assertEqual(self.software.available_licenses, 3)

    def test_assign_software_to_employee(self):
        self.auth(self.it_admin)
        resp = self.client.post(f'/api/v1/software/{self.software.id}/assign/', {
            'employee_id': self.emp1.id,
            'notes': 'Granted for project A',
        })
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        self.software.refresh_from_db()
        self.assertEqual(self.software.used_licenses, 1)
        self.assertEqual(self.software.available_licenses, 2)

        # Verify assignment record
        assignment = SoftwareAssignment.objects.filter(software=self.software, employee=self.emp1).first()
        self.assertIsNotNone(assignment)
        self.assertTrue(assignment.is_active)

        # Verify notification was sent to Alice (emp1)
        self.assertTrue(Notification.objects.filter(recipient=self.employee1_user).exists())

    def test_cannot_assign_beyond_total_licenses(self):
        self.auth(self.it_admin)
        # Software has 3 licenses: assign 3 times
        emp3 = Employee.objects.create(employee_id='EMP003', full_name='C', email='c@a.com', department=self.dept, joining_date=self.today)
        emp4 = Employee.objects.create(employee_id='EMP004', full_name='D', email='d@a.com', department=self.dept, joining_date=self.today)

        self.client.post(f'/api/v1/software/{self.software.id}/assign/', {'employee_id': self.emp1.id})
        self.client.post(f'/api/v1/software/{self.software.id}/assign/', {'employee_id': self.emp2.id})
        self.client.post(f'/api/v1/software/{self.software.id}/assign/', {'employee_id': emp3.id})

        self.software.refresh_from_db()
        self.assertEqual(self.software.available_licenses, 0)

        # 4th assignment must fail
        resp = self.client.post(f'/api/v1/software/{self.software.id}/assign/', {'employee_id': emp4.id})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('No licenses available', resp.data['detail'])

    def test_cannot_assign_same_software_twice_to_same_employee(self):
        self.auth(self.it_admin)
        self.client.post(f'/api/v1/software/{self.software.id}/assign/', {'employee_id': self.emp1.id})
        resp = self.client.post(f'/api/v1/software/{self.software.id}/assign/', {'employee_id': self.emp1.id})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already has an active license', resp.data['detail'])

    def test_reassign_software(self):
        self.auth(self.it_admin)
        # Assign to emp1 first
        self.client.post(f'/api/v1/software/{self.software.id}/assign/', {'employee_id': self.emp1.id})
        
        # Reassign from emp1 to emp2
        resp = self.client.post(f'/api/v1/software/{self.software.id}/reassign/', {
            'from_employee_id': self.emp1.id,
            'to_employee_id': self.emp2.id,
            'notes': 'Role transition',
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        self.software.refresh_from_db()
        self.assertEqual(self.software.used_licenses, 1)  # Stays 1

        # emp1 assignment is inactive
        a1 = SoftwareAssignment.objects.get(software=self.software, employee=self.emp1)
        self.assertFalse(a1.is_active)
        self.assertIsNotNone(a1.revoked_date)

        # emp2 assignment is active
        a2 = SoftwareAssignment.objects.get(software=self.software, employee=self.emp2)
        self.assertTrue(a2.is_active)

    def test_revoke_assignment(self):
        self.auth(self.it_admin)
        self.client.post(f'/api/v1/software/{self.software.id}/assign/', {'employee_id': self.emp1.id})
        self.software.refresh_from_db()
        self.assertEqual(self.software.used_licenses, 1)

        # Revoke
        resp = self.client.post(f'/api/v1/software/{self.software.id}/revoke/', {
            'employee_id': self.emp1.id,
            'notes': 'Offboarding',
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        self.software.refresh_from_db()
        self.assertEqual(self.software.used_licenses, 0)
        self.assertEqual(self.software.available_licenses, 3)

        assignment = SoftwareAssignment.objects.get(software=self.software, employee=self.emp1)
        self.assertFalse(assignment.is_active)


class SoftwareExpiryAndStatusTests(SoftwareBaseTestCase):
    def test_expiring_soon_status(self):
        sw = Software.objects.create(
            software_id='SW-EXP1',
            name='Expiring Soon App',
            publisher='Vendor',
            total_licenses=5,
            license_expiry_date=self.today + timedelta(days=15),
        )
        self.assertEqual(sw.computed_status, SoftwareStatus.EXPIRING_SOON)

    def test_expired_status(self):
        sw = Software.objects.create(
            software_id='SW-EXP2',
            name='Expired App',
            publisher='Vendor',
            total_licenses=5,
            license_expiry_date=self.today - timedelta(days=5),
        )
        self.assertEqual(sw.computed_status, SoftwareStatus.EXPIRED)

    def test_filter_expiring_soon_and_expired(self):
        self.auth(self.it_admin)
        Software.objects.create(
            software_id='SW-ES', name='Soon', publisher='V', total_licenses=1,
            license_expiry_date=self.today + timedelta(days=10),
        )
        Software.objects.create(
            software_id='SW-EX', name='Passed', publisher='V', total_licenses=1,
            license_expiry_date=self.today - timedelta(days=10),
        )

        resp_soon = self.client.get('/api/v1/software/?expiring_soon=true')
        self.assertEqual(resp_soon.status_code, status.HTTP_200_OK)
        names_soon = [item['name'] for item in resp_soon.data['results']]
        self.assertIn('Soon', names_soon)
        self.assertNotIn('Passed', names_soon)

        resp_exp = self.client.get('/api/v1/software/?expired=true')
        self.assertEqual(resp_exp.status_code, status.HTTP_200_OK)
        names_exp = [item['name'] for item in resp_exp.data['results']]
        self.assertIn('Passed', names_exp)
        self.assertNotIn('Soon', names_exp)


class SoftwareSecurityAndPrivacyTests(SoftwareBaseTestCase):
    def test_employee_cannot_access_software_directory_details(self):
        self.auth(self.employee1_user)
        resp = self.client.get(f'/api/v1/software/{self.software.id}/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_it_support_cannot_see_sensitive_license_key_or_cost(self):
        self.auth(self.it_support)
        resp = self.client.get(f'/api/v1/software/{self.software.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        # license_key and cost MUST be masked (None)
        self.assertIsNone(resp.data['license_key'])
        self.assertIsNone(resp.data['cost'])


    def test_admin_can_see_sensitive_license_key_and_cost(self):
        self.auth(self.it_admin)
        resp = self.client.get(f'/api/v1/software/{self.software.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['license_key'], 'M365-SECRET-KEY-1234')
        self.assertEqual(float(resp.data['cost']), 360.00)

    def test_my_software_shows_only_current_employee_software(self):
        # Assign software to emp1
        SoftwareAssignment.objects.create(
            software=self.software,
            employee=self.emp1,
            is_active=True,
        )
        # Create second software assigned to emp2
        sw2 = Software.objects.create(
            software_id='SW-0002', name='Figma', publisher='Figma', total_licenses=2
        )
        SoftwareAssignment.objects.create(
            software=sw2,
            employee=self.emp2,
            is_active=True,
        )

        # Alice logs in
        self.auth(self.employee1_user)
        resp = self.client.get('/api/v1/software/my-software/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        names = [item['name'] for item in resp.data]
        self.assertIn('Microsoft 365 Business', names)
        self.assertNotIn('Figma', names)  # Does NOT see Bob's software!


class TicketSoftwareIntegrationTests(SoftwareBaseTestCase):
    def test_create_ticket_with_software(self):
        self.auth(self.employee1_user)
        resp = self.client.post('/api/v1/tickets/', {
            'subject': 'Outlook crash on launch',
            'description': 'Every time I open Outlook it terminates immediately.',
            'priority': 'high',
            'software_id': self.software.id,
        })
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['software']['name'], 'Microsoft 365 Business')

        ticket = Ticket.objects.get(ticket_number=resp.data['ticket_number'])
        self.assertEqual(ticket.software, self.software)


class SoftwareExpiryFilterTests(SoftwareBaseTestCase):
    def setUp(self):
        super().setUp()
        self.auth(self.it_admin)
        Software.objects.all().delete()

        # 1. Expiring this week (today + 2 days)
        self.sw_this_week = Software.objects.create(
            software_id='SW-0010',
            name='Weekly Renew App',
            publisher='Acme',
            license_expiry_date=self.today + timedelta(days=2),
            total_licenses=5,
        )

        # 2. Expiring in 20 days (Next 30 Days & This Month if within month)
        self.sw_next_20d = Software.objects.create(
            software_id='SW-0020',
            name='Monthly Cloud Tool',
            publisher='CloudCorp',
            license_expiry_date=self.today + timedelta(days=20),
            total_licenses=5,
        )

        # 3. Expiring in 60 days (Next 90 Days)
        self.sw_next_60d = Software.objects.create(
            software_id='SW-0030',
            name='Quarterly Suite',
            publisher='SuiteCo',
            license_expiry_date=self.today + timedelta(days=60),
            total_licenses=5,
        )

        # 4. Expired 15 days ago
        self.sw_expired = Software.objects.create(
            software_id='SW-0040',
            name='Old Utility',
            publisher='LegacySoft',
            license_expiry_date=self.today - timedelta(days=15),
            total_licenses=2,
        )

        # 5. Perpetual (None / null expiry date)
        self.sw_perpetual = Software.objects.create(
            software_id='SW-0050',
            name='Perpetual Enterprise DB',
            publisher='Oracle/SQL',
            license_type=LicenseType.PERPETUAL,
            license_expiry_date=None,
            total_licenses=10,
        )

    def test_filter_expiry_preset_next_30_days(self):
        resp = self.client.get('/api/v1/software/?expiry_preset=next_30_days')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        names = [r['name'] for r in resp.data['results']]
        self.assertIn('Monthly Cloud Tool', names)
        self.assertNotIn('Quarterly Suite', names)
        self.assertNotIn('Old Utility', names)
        self.assertNotIn('Perpetual Enterprise DB', names)  # Perpetual licenses must NOT match!

    def test_filter_expiry_preset_next_90_days(self):
        resp = self.client.get('/api/v1/software/?expiry_preset=next_90_days')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        names = [r['name'] for r in resp.data['results']]
        self.assertIn('Monthly Cloud Tool', names)
        self.assertIn('Quarterly Suite', names)
        self.assertNotIn('Old Utility', names)
        self.assertNotIn('Perpetual Enterprise DB', names)  # Perpetual licenses must NOT match!

    def test_filter_expiry_preset_expired(self):
        resp = self.client.get('/api/v1/software/?expiry_preset=expired')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        names = [r['name'] for r in resp.data['results']]
        self.assertEqual(names, ['Old Utility'])
        self.assertNotIn('Perpetual Enterprise DB', names)

    def test_filter_expiry_custom_range(self):
        start = str(self.today + timedelta(days=50))
        end = str(self.today + timedelta(days=70))
        resp = self.client.get(f'/api/v1/software/?expiry_date_from={start}&expiry_date_to={end}')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        names = [r['name'] for r in resp.data['results']]
        self.assertEqual(names, ['Quarterly Suite'])
        self.assertNotIn('Perpetual Enterprise DB', names)

    def test_all_time_includes_perpetual_licenses(self):
        resp = self.client.get('/api/v1/software/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        names = [r['name'] for r in resp.data['results']]
        self.assertIn('Perpetual Enterprise DB', names)
        self.assertEqual(len(names), 5)

