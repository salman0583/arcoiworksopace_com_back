from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from datetime import date, timedelta
from decimal import Decimal

from apps.accounts.models import User, Role
from apps.employees.models import Employee, Department
from apps.assets.models import (
    Asset,
    AssetType,
    AssetStatus,
    AssetCondition,
    AssetCategory,
    AssetAssignmentHistory,
)
from apps.vendors.models import Vendor, VendorType, VendorStatus


class AssetLifecycleAndReassignmentTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Users
        self.admin_user = User.objects.create_user(
            email='admin@arcofintech.com',
            password='AdminPassword123!',
            first_name='Admin',
            last_name='User',
            role=Role.IT_ADMIN,
        )
        self.staff_user = User.objects.create_user(
            email='support@arcofintech.com',
            password='SupportPassword123!',
            first_name='Support',
            last_name='User',
            role=Role.IT_SUPPORT,
        )
        self.employee_user = User.objects.create_user(
            email='employee@arcofintech.com',
            password='EmployeePassword123!',
            first_name='Regular',
            last_name='Employee',
            role=Role.EMPLOYEE,
        )

        # Department & Employees
        self.dept = Department.objects.create(name='Technology')
        self.emp_a = Employee.objects.create(
            employee_id='EMP-101',
            full_name='Alice Smith',
            email='alice@arcofintech.com',
            department=self.dept,
            job_title='Software Engineer',
            joining_date=date(2023, 1, 1),
            status='active',
        )
        self.emp_b = Employee.objects.create(
            employee_id='EMP-102',
            full_name='Bob Jones',
            email='bob@arcofintech.com',
            department=self.dept,
            job_title='Senior Analyst',
            joining_date=date(2023, 6, 1),
            status='active',
        )
        self.emp_c = Employee.objects.create(
            employee_id='EMP-103',
            full_name='Charlie Brown',
            email='charlie@arcofintech.com',
            department=self.dept,
            job_title='Operations Lead',
            joining_date=date(2024, 1, 1),
            status='active',
        )

        # Asset Type
        self.laptop_type = AssetType.objects.create(
            name='Laptop',
            default_category=AssetCategory.IT,
        )

        # Asset
        self.asset = Asset.objects.create(
            asset_tag='ARCO-IT-9901',
            category=AssetCategory.IT,
            asset_type=self.laptop_type,
            name='Dell Latitude 7440',
            manufacturer='Dell',
            model='Latitude 7440',
            serial_number='DL7440-TEST-01',
            status=AssetStatus.AVAILABLE,
            condition=AssetCondition.GOOD,
            purchase_date=date(2023, 5, 1),
            purchase_price=Decimal('1500.00'),
            warranty_end_date=timezone.now().date() + timedelta(days=365),
        )

    def test_assign_asset_with_accessories_checklist(self):
        """Test assigning an asset with accessories kit recorded in history and on asset."""
        self.client.force_authenticate(user=self.admin_user)
        payload = {
            'employee_id': self.emp_a.id,
            'condition': AssetCondition.GOOD,
            'reason': 'initial_issue',
            'accessories': {
                'laptop': True,
                'charger': True,
                'mouse': True,
                'keyboard': True,
                'headphone': True,
                'hdmi': True,
                'monitor': False,
            },
            'notes': 'Issued standard workstation kit.'
        }
        res = self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/assign/', data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.asset.refresh_from_db()
        self.assertEqual(self.asset.assigned_to, self.emp_a)
        self.assertEqual(self.asset.status, AssetStatus.ASSIGNED)
        self.assertTrue(self.asset.accessories_issued.get('mouse'))

        # Check history
        history = AssetAssignmentHistory.objects.filter(asset=self.asset, employee=self.emp_a).first()
        self.assertIsNotNone(history)
        self.assertEqual(history.action, 'assigned')
        self.assertIsNone(history.return_date)
        self.assertTrue(history.accessories_issued.get('headphone'))
        self.assertEqual(history.reason, 'initial_issue')

    def test_return_asset_with_accessories_returned(self):
        """Test returning an asset properly records accessories returned and clears assigned_to."""
        self.client.force_authenticate(user=self.admin_user)
        # First assign
        self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/assign/', {
            'employee_id': self.emp_a.id,
            'condition': AssetCondition.GOOD,
            'accessories': {'laptop': True, 'charger': True, 'mouse': True},
        }, format='json')

        # Now return
        return_payload = {
            'condition': AssetCondition.GOOD,
            'destination_status': AssetStatus.AVAILABLE,
            'accessories_returned': {'laptop': True, 'charger': True, 'mouse': True},
            'notes': 'All items returned in excellent condition.'
        }
        res = self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/return/', data=return_payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.asset.refresh_from_db()
        self.assertIsNone(self.asset.assigned_to)
        self.assertEqual(self.asset.status, AssetStatus.AVAILABLE)

        history = AssetAssignmentHistory.objects.filter(asset=self.asset, employee=self.emp_a).first()
        self.assertIsNotNone(history.return_date)
        self.assertTrue(history.accessories_returned.get('laptop'))

    def test_atomic_reassignment_preserves_custody_history(self):
        """
        Test atomic reassignment from Employee A to Employee B:
        - History of Employee A is closed with return_date and accessories_returned
        - History of Employee B is created with action='transferred', reason, and accessories_issued
        - Asset is updated to Employee B
        - Reassigning again to Employee C preserves all 3 history records unbroken
        """
        self.client.force_authenticate(user=self.admin_user)

        # 1. Initial Assign to Employee A
        self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/assign/', {
            'employee_id': self.emp_a.id,
            'condition': AssetCondition.GOOD,
            'accessories': {'laptop': True, 'charger': True, 'mouse': True},
            'reason': 'initial_issue'
        }, format='json')

        # 2. Reassign to Employee B
        reassign_payload = {
            'new_employee_id': self.emp_b.id,
            'condition_on_return': AssetCondition.GOOD,
            'condition_on_assignment': AssetCondition.GOOD,
            'reason': 'redistribution',
            'accessories_returned': {'laptop': True, 'charger': True, 'mouse': True},
            'accessories_issued': {'laptop': True, 'charger': True, 'mouse': True, 'headphone': True},
            'notes': 'Redistributed from Alice to Bob for new Q3 project.'
        }
        res = self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/reassign/', data=reassign_payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.asset.refresh_from_db()
        self.assertEqual(self.asset.assigned_to, self.emp_b)
        self.assertEqual(self.asset.status, AssetStatus.ASSIGNED)
        self.assertTrue(self.asset.accessories_issued.get('headphone'))

        # Check histories
        histories = list(AssetAssignmentHistory.objects.filter(asset=self.asset).order_by('created_at'))
        self.assertEqual(len(histories), 2)
        # Record 1 (Alice): closed
        self.assertEqual(histories[0].employee, self.emp_a)
        self.assertIsNotNone(histories[0].return_date)
        # Record 2 (Bob): active
        self.assertEqual(histories[1].employee, self.emp_b)
        self.assertIsNone(histories[1].return_date)
        self.assertEqual(histories[1].action, 'transferred')
        self.assertEqual(histories[1].reason, 'redistribution')

        # 3. Second Reassignment from Employee B to Employee C
        reassign_payload_2 = {
            'new_employee_id': self.emp_c.id,
            'condition_on_return': AssetCondition.GOOD,
            'condition_on_assignment': AssetCondition.GOOD,
            'reason': 'hardware_upgrade',
            'accessories_returned': {'laptop': True, 'charger': True, 'mouse': True, 'headphone': True},
            'accessories_issued': {'laptop': True, 'charger': True, 'mouse': True, 'headphone': True},
            'notes': 'Redistributed from Bob to Charlie.'
        }
        res2 = self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/reassign/', data=reassign_payload_2, format='json')
        self.assertEqual(res2.status_code, status.HTTP_200_OK)

        self.asset.refresh_from_db()
        self.assertEqual(self.asset.assigned_to, self.emp_c)

        # Full unbroken chain of custody: 3 records
        histories_all = list(AssetAssignmentHistory.objects.filter(asset=self.asset).order_by('created_at'))
        self.assertEqual(len(histories_all), 3)
        self.assertEqual(histories_all[0].employee, self.emp_a)
        self.assertIsNotNone(histories_all[0].return_date)
        self.assertEqual(histories_all[1].employee, self.emp_b)
        self.assertIsNotNone(histories_all[1].return_date)
        self.assertEqual(histories_all[2].employee, self.emp_c)
        self.assertIsNone(histories_all[2].return_date)

    def test_reassign_validation_errors(self):
        """Test validation: cannot reassign to current custodian or without permission."""
        # Non-admin user cannot reassign
        self.client.force_authenticate(user=self.staff_user)
        res = self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/reassign/', {
            'new_employee_id': self.emp_b.id,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Admin user
        self.client.force_authenticate(user=self.admin_user)
        # Assign to emp_a
        self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/assign/', {
            'employee_id': self.emp_a.id,
        }, format='json')

        # Reassigning to emp_a again fails
        res_same = self.client.post(f'/api/v1/assets/{self.asset.asset_tag}/reassign/', {
            'new_employee_id': self.emp_a.id,
        }, format='json')
        self.assertEqual(res_same.status_code, status.HTTP_400_BAD_REQUEST)
