from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

from apps.accounts.models import User, Role
from apps.employees.models import Employee, Department
from apps.assets.models import (
    Asset,
    AssetType,
    AssetStatus,
    AssetCondition,
    AssetCategory,
    generate_next_asset_tag,
)
from apps.assets.labels import generate_single_label_pdf, generate_sheet_labels_pdf


class QRCodeAssetTrackingTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Users & Roles
        self.admin_user = User.objects.create_user(
            email='itadmin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Admin',
            last_name='User',
            role=Role.IT_ADMIN,
        )
        self.employee_user = User.objects.create_user(
            email='emp@arcofintech.com',
            password='EmpPassword123!',
            first_name='John',
            last_name='Doe',
            role=Role.EMPLOYEE,
        )

        self.dept = Department.objects.create(name='Engineering')
        self.employee = Employee.objects.create(
            user=self.employee_user,
            employee_id='EMP099',
            full_name='John Doe',
            email='emp@arcofintech.com',
            department=self.dept,
            job_title='Software Engineer',
            joining_date=timezone.now().date(),
            status='active',
        )

        # Asset Types
        self.laptop_type = AssetType.objects.create(
            name='Laptop',
            default_category=AssetCategory.IT,
            icon='laptop',
        )
        self.chair_type = AssetType.objects.create(
            name='Office Chair',
            default_category=AssetCategory.ADMIN_FACILITIES,
            icon='chair',
        )

    def test_01_sequential_asset_tag_generation(self):
        """Test sequential auto-generation of ARCO-IT-NNNN and ARCO-AD-NNNN IDs."""
        # Initial empty DB sequences
        next_it = generate_next_asset_tag(AssetCategory.IT)
        self.assertEqual(next_it, 'ARCO-IT-0001')

        next_ad = generate_next_asset_tag(AssetCategory.ADMIN_FACILITIES)
        self.assertEqual(next_ad, 'ARCO-AD-0001')

        # Create first IT asset (Laptop -> LAP-001)
        a1 = Asset.objects.create(
            asset_type=self.laptop_type,
            category=AssetCategory.IT,
            name='Dell Latitude 5440',
            manufacturer='Dell',
            model='5440',
        )
        self.assertEqual(a1.asset_tag, 'LAP-001')

        # Create second IT asset (Laptop -> LAP-002)
        a2 = Asset.objects.create(
            asset_type=self.laptop_type,
            category=AssetCategory.IT,
            name='MacBook Pro 14"',
            manufacturer='Apple',
            model='M3',
        )
        self.assertEqual(a2.asset_tag, 'LAP-002')

        # Next Laptop should be LAP-003
        self.assertEqual(generate_next_asset_tag(self.laptop_type), 'LAP-003')

        # Create first Admin asset (Office Chair -> AD-CHAIR-001)
        ad1 = Asset.objects.create(
            asset_type=self.chair_type,
            category=AssetCategory.ADMIN_FACILITIES,
            name='Aeron Chair',
            manufacturer='Herman Miller',
            model='Aeron',
        )
        self.assertEqual(ad1.asset_tag, 'AD-CHAIR-001')
        self.assertEqual(generate_next_asset_tag(self.chair_type), 'AD-CHAIR-002')

    def test_02_api_next_tag_endpoint(self):
        """Test GET /api/v1/assets/next-tag/ endpoint."""
        self.client.force_authenticate(user=self.admin_user)

        res = self.client.get('/api/v1/assets/next-tag/?category=it')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['next_tag'], 'ARCO-IT-0001')

        res_ad = self.client.get('/api/v1/assets/next-tag/?category=admin_facilities')
        self.assertEqual(res_ad.status_code, status.HTTP_200_OK)
        self.assertEqual(res_ad.data['next_tag'], 'ARCO-AD-0001')

    def test_03_lookup_by_pk_and_tag(self):
        """Test that /api/v1/assets/{lookup}/ resolves both numeric ID and asset_tag string."""
        self.client.force_authenticate(user=self.admin_user)

        asset = Asset.objects.create(
            asset_tag='ARCO-IT-0001',
            asset_type=self.laptop_type,
            category=AssetCategory.IT,
            name='Developer Laptop',
            manufacturer='Dell',
            model='Latitude',
        )

        # Lookup by ID
        res_by_id = self.client.get(f'/api/v1/assets/{asset.id}/')
        self.assertEqual(res_by_id.status_code, status.HTTP_200_OK)
        self.assertEqual(res_by_id.data['asset_tag'], 'ARCO-IT-0001')
        self.assertEqual(res_by_id.data['qr_code_url'], '/assets/ARCO-IT-0001')

        # Lookup by tag
        res_by_tag = self.client.get('/api/v1/assets/ARCO-IT-0001/')
        self.assertEqual(res_by_tag.status_code, status.HTTP_200_OK)
        self.assertEqual(res_by_tag.data['id'], asset.id)
        self.assertEqual(res_by_tag.data['name'], 'Developer Laptop')

    def test_04_qr_verify_endpoint(self):
        """Test GET /api/v1/assets/<tag>/verify/ returns valid verification structure."""
        self.client.force_authenticate(user=self.employee_user)

        asset = Asset.objects.create(
            asset_tag='ARCO-AD-0001',
            asset_type=self.chair_type,
            category=AssetCategory.ADMIN_FACILITIES,
            name='Ergonomic Chair',
            manufacturer='Herman Miller',
            model='Aeron',
        )

        res = self.client.get('/api/v1/assets/ARCO-AD-0001/verify/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data['is_valid'])
        self.assertEqual(res.data['asset_tag'], 'ARCO-AD-0001')
        self.assertEqual(res.data['barcode_value'], 'ARCO-AD-0001')
        self.assertEqual(res.data['qr_code_url'], '/assets/ARCO-AD-0001')

    def test_05_immutability_of_qr_url_on_assignment_and_status(self):
        """Verify that assigning an asset or changing status leaves QR URL intact."""
        self.client.force_authenticate(user=self.admin_user)

        asset = Asset.objects.create(
            asset_tag='ARCO-IT-0021',
            asset_type=self.laptop_type,
            category=AssetCategory.IT,
            name='Test Device',
            manufacturer='Lenovo',
            model='T14',
            status=AssetStatus.AVAILABLE,
        )
        original_qr = asset.qr_code_url

        # Assign to employee
        res_assign = self.client.post(
            f'/api/v1/assets/{asset.asset_tag}/assign/',
            {'employee_id': self.employee.id, 'condition': 'good', 'notes': 'Handed over'},
        )
        self.assertEqual(res_assign.status_code, status.HTTP_200_OK)
        asset.refresh_from_db()
        self.assertEqual(asset.status, AssetStatus.ASSIGNED)
        self.assertEqual(asset.qr_code_url, original_qr)

        # Change status to in_repair
        res_status = self.client.post(
            f'/api/v1/assets/{asset.asset_tag}/status/',
            {'status': AssetStatus.IN_REPAIR, 'notes': 'Screen check'},
        )
        self.assertEqual(res_status.status_code, status.HTTP_200_OK)
        asset.refresh_from_db()
        self.assertEqual(asset.status, AssetStatus.IN_REPAIR)
        self.assertEqual(asset.qr_code_url, original_qr)

    def test_06_label_pdf_generation(self):
        """Test single and sheet PDF label generation using ReportLab."""
        asset1 = Asset.objects.create(
            asset_tag='ARCO-IT-0001',
            asset_type=self.laptop_type,
            category=AssetCategory.IT,
            name='Dell Laptop',
            manufacturer='Dell',
            model='5440',
        )
        asset2 = Asset.objects.create(
            asset_tag='ARCO-AD-0001',
            asset_type=self.chair_type,
            category=AssetCategory.ADMIN_FACILITIES,
            name='Office Chair',
            manufacturer='Herman Miller',
            model='Aeron',
        )

        single_pdf = generate_single_label_pdf(asset1, base_url='http://testserver')
        self.assertTrue(single_pdf.startswith(b'%PDF'))
        self.assertGreater(len(single_pdf), 1000)

        sheet_pdf = generate_sheet_labels_pdf([asset1, asset2], base_url='http://testserver')
        self.assertTrue(sheet_pdf.startswith(b'%PDF'))
        self.assertGreater(len(sheet_pdf), 1000)

        # Test API endpoint
        self.client.force_authenticate(user=self.admin_user)
        res = self.client.get(f'/api/v1/assets/labels/pdf/?ids={asset1.id},{asset2.id}')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res['Content-Type'], 'application/pdf')

    def test_07_retired_asset_access(self):
        """Test scanning/viewing a retired asset preserves history and displays RETIRED."""
        self.client.force_authenticate(user=self.employee_user)

        asset = Asset.objects.create(
            asset_tag='ARCO-IT-0099',
            asset_type=self.laptop_type,
            category=AssetCategory.IT,
            name='Old ThinkPad',
            manufacturer='Lenovo',
            model='T480',
            status=AssetStatus.RETIRED,
            condition=AssetCondition.DAMAGED,
            notes='Decommissioned due to end-of-life.',
        )

        res = self.client.get('/api/v1/assets/ARCO-IT-0099/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['status'], 'retired')
        self.assertEqual(res.data['condition'], 'damaged')
        self.assertEqual(res.data['asset_tag'], 'ARCO-IT-0099')

    def test_08_export_qr_label_data_csv_and_excel(self):
        """Test GET /api/v1/assets/export-qr-data/ for CSV and Excel formats."""
        self.client.force_authenticate(user=self.admin_user)

        asset1 = Asset.objects.create(
            asset_tag='ARCO-IT-0001',
            asset_type=self.laptop_type,
            category=AssetCategory.IT,
            name='Dell Latitude 5450',
            manufacturer='Dell',
            model='5450',
            serial_number='SN-DELL-12345',
        )
        asset2 = Asset.objects.create(
            asset_tag='ARCO-AD-0001',
            asset_type=self.chair_type,
            category=AssetCategory.ADMIN_FACILITIES,
            name='Herman Miller Aeron',
            manufacturer='Herman Miller',
            model='Aeron B',
            serial_number='SN-HM-9988',
        )

        # 1. CSV Export
        res_csv = self.client.get(f'/api/v1/assets/export-qr-data/?ids={asset1.id},{asset2.id}&format=csv')
        self.assertEqual(res_csv.status_code, status.HTTP_200_OK)
        self.assertIn('text/csv', res_csv['Content-Type'])
        content_csv = res_csv.content.decode('utf-8')
        self.assertIn('Asset ID,QR Value,Relative QR Path,Asset Name,Asset Type,Category,Manufacturer,Model,Serial Number', content_csv)
        self.assertIn('ARCO-IT-0001', content_csv)
        self.assertIn('SN-DELL-12345', content_csv)
        self.assertIn('/assets/ARCO-IT-0001', content_csv)
        self.assertIn('ARCO-AD-0001', content_csv)
        self.assertIn('SN-HM-9988', content_csv)

        # 2. Excel Export
        res_xlsx = self.client.get(f'/api/v1/assets/export-qr-data/?ids={asset1.id}&format=xlsx')
        self.assertEqual(res_xlsx.status_code, status.HTTP_200_OK)
        self.assertIn('spreadsheetml.sheet', res_xlsx['Content-Type'])
        self.assertGreater(len(res_xlsx.content), 1000)

        # 3. JSON Export
        res_json = self.client.get(f'/api/v1/assets/export-qr-data/?ids={asset1.id}&format=json')
        self.assertEqual(res_json.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_json.data), 1)
        self.assertEqual(res_json.data[0]['asset_id'], 'ARCO-IT-0001')
        self.assertEqual(res_json.data[0]['serial_number'], 'SN-DELL-12345')

    def test_09_unknown_qr_returns_404_without_side_effects(self):
        """Test that scanning/requesting an unknown asset tag returns 404 and creates no dummy records."""
        self.client.force_authenticate(user=self.employee_user)

        initial_count = Asset.objects.count()
        res = self.client.get('/api/v1/assets/ARCO-IT-9999/')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

        # Verify no dummy records were created
        self.assertEqual(Asset.objects.count(), initial_count)

    def test_10_duplicate_asset_tag_rejected(self):
        """Verify duplicate asset tags are rejected at the model/database level."""
        Asset.objects.create(
            asset_tag='ARCO-IT-0001',
            asset_type=self.laptop_type,
            category=AssetCategory.IT,
            name='First Asset',
            manufacturer='Dell',
            model='5440',
        )

        with self.assertRaises(Exception):
            Asset.objects.create(
                asset_tag='ARCO-IT-0001',
                asset_type=self.laptop_type,
                category=AssetCategory.IT,
                name='Duplicate Asset',
                manufacturer='HP',
                model='EliteBook',
            )

    def test_11_rbac_permission_on_qr_data_export(self):
        """Regular employee cannot export bulk QR label data (requires IT Support or above)."""
        self.client.force_authenticate(user=self.employee_user)
        res = self.client.get('/api/v1/assets/export-qr-data/?format=csv')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

