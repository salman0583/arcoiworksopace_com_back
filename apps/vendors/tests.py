from django.test import TestCase
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal
from rest_framework.test import APIClient
from rest_framework import status

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee
from apps.assets.models import Asset, AssetType
from apps.software.models import Software, SoftwareCategory, LicenseType
from apps.tickets.models import Ticket, TicketCategory, TicketStatus, Priority
from apps.vendors.models import (
    Vendor, VendorType, VendorStatus,
    VendorContact, ContactType,
    Contract, ContractType, ContractStatus,
    VendorHistory
)
from apps.core.models import AuditLog


class VendorTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.today = timezone.now().date()

        # Users
        self.super_admin = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Super',
            last_name='Admin',
            role=Role.SUPER_ADMIN,
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arcofintech.com',
            password='AdminPassword123!',
            first_name='IT',
            last_name='Admin',
            role=Role.IT_ADMIN,
        )
        self.it_support = User.objects.create_user(
            email='support@arcofintech.com',
            password='SupportPassword123!',
            first_name='IT',
            last_name='Support',
            role=Role.IT_SUPPORT,
        )
        self.employee_user = User.objects.create_user(
            email='employee@arcofintech.com',
            password='EmployeePassword123!',
            first_name='Regular',
            last_name='Employee',
            role=Role.EMPLOYEE,
        )

        # Department & Employee
        self.dept = Department.objects.create(name='IT')
        self.emp = Employee.objects.create(
            employee_id='EMP099',
            full_name='Regular Employee',
            email='employee@arcofintech.com',
            user=self.employee_user,
            department=self.dept,
            job_title='Analyst',
            joining_date='2023-01-01',
        )

        # Base Vendor
        self.vendor = Vendor.objects.create(
            vendor_id='VND-0001',
            name='Dell Technologies',
            vendor_type=VendorType.HARDWARE_SUPPLIER,
            status=VendorStatus.ACTIVE,
            primary_contact_name='Rahul Kumar',
            primary_contact_email='rahul@dell.com',
            primary_contact_phone='+971 4 391 2000',
            support_email='support@dell.com',
            support_phone='+971 800 03570',
            website='https://www.dell.com',
            city='Dubai',
            country='United Arab Emirates',
            created_by=self.super_admin,
        )

    def test_vendor_id_auto_generation(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'Apple Enterprise Middle East',
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
            'status': VendorStatus.ACTIVE,
            'primary_contact_name': 'Tariq Mansoor',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['vendor_id'].startswith('VND-'))
        self.assertEqual(res.data['name'], 'Apple Enterprise Middle East')

    def test_case_insensitive_duplicate_prevention(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'DELL TECHNOLOGIES',  # uppercase of existing Dell Technologies
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
        })
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('name', res.data)

    def test_employee_forbidden_from_vendors(self):
        self.client.force_authenticate(user=self.employee_user)
        # List
        res_list = self.client.get('/api/v1/vendors/')
        self.assertEqual(res_list.status_code, status.HTTP_403_FORBIDDEN)
        # Detail
        res_detail = self.client.get(f'/api/v1/vendors/{self.vendor.id}/')
        self.assertEqual(res_detail.status_code, status.HTTP_403_FORBIDDEN)
        # Stats
        res_stats = self.client.get('/api/v1/vendors/stats/')
        self.assertEqual(res_stats.status_code, status.HTTP_403_FORBIDDEN)
        # Contracts
        res_contracts = self.client.get('/api/v1/contracts/')
        self.assertEqual(res_contracts.status_code, status.HTTP_403_FORBIDDEN)

    def test_it_support_read_only_access(self):
        self.client.force_authenticate(user=self.it_support)
        # List & Detail: Allowed
        res_list = self.client.get('/api/v1/vendors/')
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)

        res_detail = self.client.get(f'/api/v1/vendors/{self.vendor.id}/')
        self.assertEqual(res_detail.status_code, status.HTTP_200_OK)

        # Create vendor: Forbidden
        res_create = self.client.post('/api/v1/vendors/', {
            'name': 'Unauthorized Vendor Ltd',
            'vendor_type': VendorType.OTHER,
        })
        self.assertEqual(res_create.status_code, status.HTTP_403_FORBIDDEN)

        # Delete vendor: Forbidden
        res_del = self.client.delete(f'/api/v1/vendors/{self.vendor.id}/')
        self.assertEqual(res_del.status_code, status.HTTP_403_FORBIDDEN)

    def test_contract_financial_masking_for_support(self):
        contract = Contract.objects.create(
            contract_id='CTR-0001',
            name='Dell ProSupport Fleet AMC',
            vendor=self.vendor,
            contract_type=ContractType.AMC,
            start_date=self.today - timedelta(days=50),
            end_date=self.today + timedelta(days=200),
            contract_value=Decimal('15000.00'),
            created_by=self.super_admin,
        )

        # IT Admin sees contract_value
        self.client.force_authenticate(user=self.it_admin)
        res_admin = self.client.get(f'/api/v1/contracts/{contract.id}/')
        self.assertEqual(res_admin.status_code, status.HTTP_200_OK)
        self.assertEqual(str(res_admin.data['contract_value']), '15000.00')

        # IT Support sees masked contract_value (None)
        self.client.force_authenticate(user=self.it_support)
        res_supp = self.client.get(f'/api/v1/contracts/{contract.id}/')
        self.assertEqual(res_supp.status_code, status.HTTP_200_OK)
        self.assertIsNone(res_supp.data['contract_value'])

    def test_contract_computed_status(self):
        # 1. Expired
        c_expired = Contract.objects.create(
            contract_id='CTR-EX1',
            name='Expired Contract',
            vendor=self.vendor,
            contract_type=ContractType.SUPPORT,
            start_date=self.today - timedelta(days=400),
            end_date=self.today - timedelta(days=10),
        )
        self.assertEqual(c_expired.computed_status, ContractStatus.EXPIRED)

        # 2. Expiring soon (e.g. 15 days left <= 30 days)
        c_soon = Contract.objects.create(
            contract_id='CTR-SOON1',
            name='Expiring Soon Contract',
            vendor=self.vendor,
            contract_type=ContractType.SUPPORT,
            start_date=self.today - timedelta(days=300),
            end_date=self.today + timedelta(days=15),
        )
        self.assertEqual(c_soon.computed_status, ContractStatus.EXPIRING_SOON)

        # 3. Active (e.g. 90 days left > 30 days)
        c_active = Contract.objects.create(
            contract_id='CTR-ACT1',
            name='Active Long Term Contract',
            vendor=self.vendor,
            contract_type=ContractType.SUPPORT,
            start_date=self.today - timedelta(days=30),
            end_date=self.today + timedelta(days=90),
        )
        self.assertEqual(c_active.computed_status, ContractStatus.ACTIVE)

    def test_vendor_contact_addition_and_removal(self):
        self.client.force_authenticate(user=self.it_admin)
        res_add = self.client.post(f'/api/v1/vendors/{self.vendor.id}/contacts/', {
            'name': 'Sunita Rao',
            'role_title': 'Lead Account Manager',
            'email': 'sunita@dell.com',
            'phone': '+971 4 391 2044',
            'contact_type': ContactType.TECHNICAL,
            'is_primary': False,
        })
        self.assertEqual(res_add.status_code, status.HTTP_201_CREATED)
        contact_id = res_add.data['id']

        # Remove contact
        res_del = self.client.delete(f'/api/v1/vendors/contacts/{contact_id}/')
        self.assertEqual(res_del.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(VendorContact.objects.filter(pk=contact_id).exists())

    def test_asset_vendor_integration(self):
        atype = AssetType.objects.create(name='Laptop')
        asset = Asset.objects.create(
            asset_tag='TAG-VND-01',
            asset_type=atype,
            name='Latitude 5440',
            manufacturer='Dell',
            model='Latitude 5440',
            vendor_supplier=self.vendor,
            vendor='Dell Technologies',
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.get(f'/api/v1/assets/{asset.id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['vendor_supplier'], self.vendor.id)
        self.assertEqual(res.data['vendor_supplier_name'], 'Dell Technologies')

        # Vendor detail reflects supplied asset
        res_vendor = self.client.get(f'/api/v1/vendors/{self.vendor.id}/')
        self.assertEqual(res_vendor.status_code, status.HTTP_200_OK)
        self.assertEqual(res_vendor.data['assets_count'], 1)
        self.assertEqual(res_vendor.data['supplied_assets'][0]['asset_tag'], 'TAG-VND-01')

    def test_software_vendor_integration(self):
        sw = Software.objects.create(
            software_id='SW-VND-01',
            name='Microsoft 365 E5',
            publisher='Microsoft Corporation',
            vendor=self.vendor,
            category=SoftwareCategory.PRODUCTIVITY,
            license_type=LicenseType.SUBSCRIPTION,
            total_licenses=20,
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.get(f'/api/v1/software/{sw.id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['vendor'], self.vendor.id)
        self.assertEqual(res.data['vendor_name'], 'Dell Technologies')

        # Vendor detail reflects software
        res_vendor = self.client.get(f'/api/v1/vendors/{self.vendor.id}/')
        self.assertEqual(res_vendor.data['software_count'], 1)
        self.assertEqual(res_vendor.data['software_licenses'][0]['name'], 'Microsoft 365 E5')

    def test_ticket_vendor_support_update(self):
        tcat = TicketCategory.objects.create(name='Hardware')
        ticket = Ticket.objects.create(
            ticket_number='IT-2026-9999',
            subject='Laptop Screen Flickering & Motherboard Issue',
            description='Screen blinks erratically during boot.',
            requester=self.employee_user,
            created_by=self.employee_user,
            category=tcat,
            status=TicketStatus.OPEN,
            priority=Priority.HIGH,
        )


        self.client.force_authenticate(user=self.it_support)
        res = self.client.patch(f'/api/v1/tickets/{ticket.id}/vendor-support/', {
            'vendor_id': self.vendor.id,
            'vendor_case_number': 'DELL-SR-884920',
            'vendor_notes': 'Dispatched technician on Thursday with replacement motherboard.',
            'set_waiting_for_vendor': True,
        })
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['vendor']['id'], self.vendor.id)
        self.assertEqual(res.data['vendor_case_number'], 'DELL-SR-884920')
        self.assertEqual(res.data['status'], TicketStatus.WAITING_FOR_VENDOR)

        # Audit log verified
        audit = AuditLog.objects.filter(target_id='IT-2026-9999', action='Vendor Support Updated').first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.action, 'Vendor Support Updated')


    def test_cannot_delete_vendor_with_linked_assets(self):
        atype = AssetType.objects.create(name='Server')
        Asset.objects.create(
            asset_tag='SRV-001',
            asset_type=atype,
            name='PowerEdge Server',
            manufacturer='Dell',
            model='R750',
            vendor_supplier=self.vendor,
        )

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.delete(f'/api/v1/vendors/{self.vendor.id}/')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Cannot delete vendor', res.data['detail'])

    def test_vendor_website_empty_succeeds(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'No Website Vendor',
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
            'website': '',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['website'], '')

    def test_vendor_website_null_succeeds(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'Null Website Vendor',
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
            'website': None,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['website'], '')

    def test_vendor_website_https_succeeds(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'HTTPS Vendor',
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
            'website': 'https://example.com',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['website'], 'https://example.com')

    def test_vendor_website_http_succeeds(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'HTTP Vendor',
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
            'website': 'http://example.com',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['website'], 'http://example.com')

    def test_vendor_website_domain_normalized_to_https(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'Domain Only Vendor',
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
            'website': 'example.com',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['website'], 'https://example.com')

    def test_vendor_website_trimmed(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'Spaced Vendor',
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
            'website': '   https://www.vendor.com/ae   ',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['website'], 'https://www.vendor.com/ae')

    def test_vendor_website_invalid_rejected_with_clear_error(self):
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post('/api/v1/vendors/', {
            'name': 'Invalid Website Vendor',
            'vendor_type': VendorType.HARDWARE_SUPPLIER,
            'website': 'random invalid text',
        })
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('website', res.data)
        self.assertTrue(len(res.data['website']) > 0)

