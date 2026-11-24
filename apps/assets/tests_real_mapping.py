from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from apps.accounts.models import User, Role
from apps.employees.models import Employee, Department
from apps.assets.models import (
    Asset,
    AssetType,
    AssetStatus,
    AssetCategory,
    AssetAssignmentHistory,
    generate_next_asset_tag,
    get_prefix_for_asset_type,
)

class RealAssetMappingTests(TestCase):
    def setUp(self):
        self.dept = Department.objects.create(name='IT')
        self.admin = User.objects.create_superuser(
            email='admin@test.com',
            password='TestPassword123!',
            first_name='Admin',
            last_name='User',
        )
        self.emp = Employee.objects.create(
            employee_id='1007',
            full_name='Abdul Rahim Sayyed',
            email='a.sayyed@test.com',
            department=self.dept,
            job_title='Software Engineer',
            joining_date='2023-10-06',
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_asset_tag_generation_per_category(self):
        type_laptop = AssetType.objects.create(name='Laptop', default_category='it')
        type_monitor = AssetType.objects.create(name='Monitor', default_category='it')
        type_keyboard = AssetType.objects.create(name='Keyboard', default_category='it')

        tag1 = generate_next_asset_tag(type_laptop)
        self.assertEqual(tag1, 'LAP-001')

        a1 = Asset.objects.create(
            asset_tag=tag1,
            asset_type=type_laptop,
            name='Test Laptop',
            manufacturer='Dell',
            model='Latitude',
        )

        tag2 = generate_next_asset_tag(type_laptop)
        self.assertEqual(tag2, 'LAP-002')

        mon_tag = generate_next_asset_tag(type_monitor)
        self.assertEqual(mon_tag, 'MON-001')

        key_tag = generate_next_asset_tag(type_keyboard)
        self.assertEqual(key_tag, 'KEY-001')

    def test_asset_assignment_history(self):
        type_laptop = AssetType.objects.create(name='Laptop', default_category='it')
        asset = Asset.objects.create(
            asset_tag='LAP-001',
            asset_type=type_laptop,
            name='Dell Latitude 3440',
            manufacturer='Dell',
            model='Latitude 3440',
            status=AssetStatus.ASSIGNED,
            assigned_to=self.emp,
        )
        history = AssetAssignmentHistory.objects.create(
            asset=asset,
            employee=self.emp,
            action='assigned',
            reason='initial_issue',
            condition_on_assignment='good',
            performed_by=self.admin,
        )
        self.assertEqual(asset.assignment_history.count(), 1)
        self.assertEqual(self.emp.asset_assignment_history.count(), 1)

    def test_lookup_by_tag(self):
        type_laptop = AssetType.objects.create(name='Laptop', default_category='it')
        asset = Asset.objects.create(
            asset_tag='LAP-001',
            asset_type=type_laptop,
            name='Dell Latitude 3440',
            manufacturer='Dell',
            model='Latitude 3440',
        )
        res = self.client.get('/api/v1/assets/LAP-001/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['asset_tag'], 'LAP-001')
