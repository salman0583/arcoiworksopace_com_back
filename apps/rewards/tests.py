import datetime
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee, EmployeeStatus
from apps.procurement.models import (
    ProcurementRequest,
    RequestType as PRType,
    ProcurementStatus as PRStatus,
)
from apps.rewards.models import (
    EngagementProgram,
    RewardItem,
    RewardDistribution,
    ProgramType,
    ProgramStatus,
    RewardCategory,
)
from apps.core.models import AuditLog, Notification


class RewardsModuleTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # 1. Setup Users across all roles
        self.super_admin = User.objects.create_superuser(
            email='ceo@arcofintech.com',
            password='Admin@123!',
            first_name='James',
            last_name='Mitchell',
            role=Role.SUPER_ADMIN,
        )
        self.hr_user = User.objects.create_user(
            email='hr@arcofintech.com',
            password='Hr@123!',
            first_name='Michael',
            last_name='Torres',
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
            email='support@arcofintech.com',
            password='Support@123!',
            first_name='Lisa',
            last_name='Anderson',
            role=Role.IT_SUPPORT,
        )
        self.employee_user1 = User.objects.create_user(
            email='s.chen@arcofintech.com',
            password='Employee@123!',
            first_name='Sarah',
            last_name='Chen',
            role=Role.EMPLOYEE,
        )
        self.employee_user2 = User.objects.create_user(
            email='e.patel@arcofintech.com',
            password='Employee@123!',
            first_name='Emily',
            last_name='Patel',
            role=Role.EMPLOYEE,
        )
        self.employee_user3 = User.objects.create_user(
            email='r.williams@arcofintech.com',
            password='Employee@123!',
            first_name='Robert',
            last_name='Williams',
            role=Role.EMPLOYEE,
        )

        # 2. Setup Departments and Employee directory records
        self.dept_it = Department.objects.create(name='IT')
        self.dept_hr = Department.objects.create(name='HR')
        self.dept_finance = Department.objects.create(name='Finance')

        self.emp1 = Employee.objects.create(
            employee_id='EMP002',
            user=self.employee_user1,
            full_name='Sarah Chen',
            email='s.chen@arcofintech.com',
            department=self.dept_it,
            job_title='Chief Technology Officer',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )
        self.emp2 = Employee.objects.create(
            employee_id='EMP004',
            user=self.employee_user2,
            full_name='Emily Patel',
            email='e.patel@arcofintech.com',
            department=self.dept_finance,
            job_title='Finance Director',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )
        self.emp3 = Employee.objects.create(
            employee_id='EMP007',
            user=self.employee_user3,
            full_name='Robert Williams',
            email='r.williams@arcofintech.com',
            department=self.dept_it,
            job_title='Senior Software Engineer',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )

        # 3. Optional Procurement Request for testing procurement link
        self.procurement = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Corporate Appreciation Merchandise',
            request_type=PRType.HARDWARE,
            quantity=50,
            estimated_unit_cost=Decimal('75.00'),
            business_justification='Rewards program stock',
            status=PRStatus.RECEIVED,
        )

    # =========================================================================
    # 1. PROGRAM CREATION & PROPERTIES
    # =========================================================================
    def test_01_program_creation_by_hr(self):
        """HR can create an engagement program, auto-assigning PRG-YYYY-NNNN code and recording audit log."""
        self.client.force_authenticate(user=self.hr_user)
        payload = {
            'program_name': 'Annual Founders Celebration 2026',
            'program_type': 'appreciation',
            'description': 'Company celebration of annual corporate milestones.',
            'program_date': str(timezone.now().date()),
            'status': 'planned',
            'budget': '15000.00',
            'notes': 'Venue booked.',
        }
        res = self.client.post('/api/v1/rewards/programs/', payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['program_id'].startswith('PRG-'))
        self.assertEqual(res.data['program_name'], 'Annual Founders Celebration 2026')

        # Check AuditLog
        audit = AuditLog.objects.filter(target_id=res.data['program_id']).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.action, 'Engagement Program Created')

    # =========================================================================
    # 2. PROGRAM LIST & FILTERING
    # =========================================================================
    def test_02_program_list_and_filtering(self):
        """Filter programs by type, status, and search query."""
        EngagementProgram.objects.create(
            program_name='Eid Celebration',
            program_type=ProgramType.FESTIVAL,
            status=ProgramStatus.ACTIVE,
            created_by=self.hr_user,
        )
        EngagementProgram.objects.create(
            program_name='Quarterly Innovation Award',
            program_type=ProgramType.PERFORMANCE_RECOGNITION,
            status=ProgramStatus.PLANNED,
            created_by=self.hr_user,
        )

        self.client.force_authenticate(user=self.it_admin)

        # Filter by festival
        res = self.client.get('/api/v1/rewards/programs/?program_type=festival')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['program_name'], 'Eid Celebration')

        # Filter by search
        res_search = self.client.get('/api/v1/rewards/programs/?search=Innovation')
        self.assertEqual(res_search.status_code, status.HTTP_200_OK)
        self.assertEqual(res_search.data['count'], 1)
        self.assertEqual(res_search.data['results'][0]['program_name'], 'Quarterly Innovation Award')

    # =========================================================================
    # 3. PROGRAM DETAIL & METRICS CALCULATION
    # =========================================================================
    def test_03_program_detail_and_metrics(self):
        """Program detail includes aggregated item and distribution quantities."""
        prg = EngagementProgram.objects.create(
            program_name='Metrics Test Program',
            program_type=ProgramType.EMPLOYEE_ENGAGEMENT,
            created_by=self.hr_user,
        )
        item1 = RewardItem.objects.create(
            program=prg,
            reward_name='Item Alpha',
            quantity_received=20,
            created_by=self.hr_user,
        )
        item2 = RewardItem.objects.create(
            program=prg,
            reward_name='Item Beta',
            quantity_received=30,
            created_by=self.hr_user,
        )
        # Distribute 5 of Alpha, 10 of Beta
        RewardDistribution.objects.create(program=prg, item=item1, employee=self.emp1, quantity=5)
        RewardDistribution.objects.create(program=prg, item=item2, employee=self.emp2, quantity=10)

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.get(f'/api/v1/rewards/programs/{prg.id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['total_items_count'], 2)
        self.assertEqual(res.data['total_quantity_received'], 50)
        self.assertEqual(res.data['total_quantity_distributed'], 15)
        self.assertEqual(res.data['total_quantity_remaining'], 35)
        self.assertEqual(len(res.data['items']), 2)

    # =========================================================================
    # 4. PROGRAM CANCELLATION & ITEM / DISTRIBUTION LOCK
    # =========================================================================
    def test_04_cancelled_program_locks_items_and_distributions(self):
        """Cannot add items or distribute rewards from a cancelled program."""
        prg = EngagementProgram.objects.create(
            program_name='Cancelled Initiative',
            program_type=ProgramType.OTHER,
            status=ProgramStatus.CANCELLED,
            created_by=self.hr_user,
        )
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Unused Reward',
            quantity_received=10,
            created_by=self.hr_user,
        )

        self.client.force_authenticate(user=self.hr_user)

        # 1. Attempt creating item in cancelled program
        res_item = self.client.post('/api/v1/rewards/items/', {
            'program': prg.id,
            'reward_name': 'New Lock Test Item',
            'quantity_received': 5,
        })
        self.assertEqual(res_item.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Attempt single distribution
        res_dist = self.client.post('/api/v1/rewards/distributions/', {
            'item_id': item.id,
            'employee_id': self.emp1.id,
            'quantity': 1,
        })
        self.assertEqual(res_dist.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Attempt bulk distribution
        res_bulk = self.client.post('/api/v1/rewards/distributions/bulk/', {
            'item_id': item.id,
            'employee_ids': [self.emp1.id],
            'quantity_per_employee': 1,
        })
        self.assertEqual(res_bulk.status_code, status.HTTP_400_BAD_REQUEST)

    # =========================================================================
    # 5. PROGRAM DELETION INTEGRITY
    # =========================================================================
    def test_05_program_deletion_prevention_with_distributions(self):
        """Cannot delete program if distribution records exist."""
        prg = EngagementProgram.objects.create(
            program_name='Protected Program',
            created_by=self.hr_user,
        )
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Desk Mat',
            quantity_received=5,
            created_by=self.hr_user,
        )
        RewardDistribution.objects.create(program=prg, item=item, employee=self.emp1, quantity=1)

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.delete(f'/api/v1/rewards/programs/{prg.id}/')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Cannot delete', res.data['detail'])

    # =========================================================================
    # 6. DYNAMIC FREE-TEXT REWARD ITEM CREATION & AUTO-ID
    # =========================================================================
    def test_06_reward_item_creation_free_text(self):
        """Reward item accepts free-text reward_name, assigns RWD-YYYY-NNNN code, and records audit log."""
        prg = EngagementProgram.objects.create(
            program_name='Tech Fest 2026',
            created_by=self.hr_user,
        )
        self.client.force_authenticate(user=self.it_admin)
        payload = {
            'program': prg.id,
            'reward_name': 'Custom Engraved 100W GaN Fast Charger & Multi-Cable Kit',
            'category': 'merchandise',
            'description': 'Universal multi-device USB-C fast charging hub.',
            'quantity_received': 25,
            'unit_cost': '120.50',
            'procurement_reference': 'PO-2026-CHG-99',
            'procurement_request': self.procurement.id,
        }
        res = self.client.post('/api/v1/rewards/items/', payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['item_id'].startswith('RWD-'))
        self.assertEqual(res.data['reward_name'], 'Custom Engraved 100W GaN Fast Charger & Multi-Cable Kit')
        self.assertEqual(res.data['distributed_quantity'], 0)
        self.assertEqual(res.data['remaining_quantity'], 25)
        self.assertFalse(res.data['is_exhausted'])

        # AuditLog check
        audit = AuditLog.objects.filter(target_id=res.data['item_id']).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.action, 'Reward Item Created')

    # =========================================================================
    # 7. QUANTITY CALCULATION & EXHAUSTION
    # =========================================================================
    def test_07_item_quantity_and_exhaustion_calculation(self):
        """Remaining quantity correctly decreases and is_exhausted triggers when stock reaches 0."""
        prg = EngagementProgram.objects.create(program_name='Appreciation Day')
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Coffee Mug',
            quantity_received=3,
        )
        self.assertEqual(item.remaining_quantity, 3)
        self.assertFalse(item.is_exhausted)

        # Distribute 2
        RewardDistribution.objects.create(program=prg, item=item, employee=self.emp1, quantity=2)
        item.refresh_from_db()
        self.assertEqual(item.distributed_quantity, 2)
        self.assertEqual(item.remaining_quantity, 1)
        self.assertFalse(item.is_exhausted)

        # Distribute remaining 1
        RewardDistribution.objects.create(program=prg, item=item, employee=self.emp2, quantity=1)
        item.refresh_from_db()
        self.assertEqual(item.distributed_quantity, 3)
        self.assertEqual(item.remaining_quantity, 0)
        self.assertTrue(item.is_exhausted)

    # =========================================================================
    # 8. REWARD ITEM UPDATE QUANTITY VALIDATION
    # =========================================================================
    def test_08_reward_item_quantity_update_validation(self):
        """Cannot reduce quantity_received below already distributed quantity."""
        prg = EngagementProgram.objects.create(program_name='Program')
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Headphones',
            quantity_received=10,
        )
        RewardDistribution.objects.create(program=prg, item=item, employee=self.emp1, quantity=4)

        self.client.force_authenticate(user=self.hr_user)
        # Attempt reducing to 3 (less than 4 distributed)
        res = self.client.patch(f'/api/v1/rewards/items/{item.id}/', {'quantity_received': 3})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already been distributed', str(res.data))

        # Reducing to 4 (exact distributed) succeeds
        res_ok = self.client.patch(f'/api/v1/rewards/items/{item.id}/', {'quantity_received': 4})
        self.assertEqual(res_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(res_ok.data['quantity_received'], 4)

    # =========================================================================
    # 9. REWARD ITEM DELETION INTEGRITY
    # =========================================================================
    def test_09_reward_item_deletion_integrity(self):
        """Cannot delete reward item if distribution records exist; unused item can be deleted."""
        prg = EngagementProgram.objects.create(program_name='Program')
        item1 = RewardItem.objects.create(program=prg, reward_name='Item 1', quantity_received=5)
        item2 = RewardItem.objects.create(program=prg, reward_name='Item 2', quantity_received=5)
        RewardDistribution.objects.create(program=prg, item=item1, employee=self.emp1, quantity=1)

        self.client.force_authenticate(user=self.hr_user)

        # Deleting item1 fails (has distributions)
        res1 = self.client.delete(f'/api/v1/rewards/items/{item1.id}/')
        self.assertEqual(res1.status_code, status.HTTP_400_BAD_REQUEST)

        # Deleting item2 succeeds (no distributions)
        res2 = self.client.delete(f'/api/v1/rewards/items/{item2.id}/')
        self.assertEqual(res2.status_code, status.HTTP_204_NO_CONTENT)

    # =========================================================================
    # 10. SINGLE REWARD DISTRIBUTION CREATION & NOTIFICATION
    # =========================================================================
    def test_10_single_distribution_creation_and_notification(self):
        """Creating distribution creates DST-YYYY-NNNN record, creates notification, and writes audit log."""
        prg = EngagementProgram.objects.create(program_name='Team Event', status=ProgramStatus.ACTIVE)
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Mechanical Keyboard',
            quantity_received=10,
        )

        self.client.force_authenticate(user=self.hr_user)
        payload = {
            'item_id': item.id,
            'employee_id': self.emp1.id,
            'quantity': 1,
            'notes': 'Awarded for technical leadership.',
        }
        res = self.client.post('/api/v1/rewards/distributions/', payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['distribution_id'].startswith('DST-'))
        self.assertEqual(res.data['employee_name'], 'Sarah Chen')
        self.assertEqual(res.data['item_name'], 'Mechanical Keyboard')

        # Verify notification sent to Sarah Chen's user account
        notif = Notification.objects.filter(recipient=self.employee_user1).first()
        self.assertIsNotNone(notif)
        self.assertIn('Reward Received', notif.title)
        self.assertIn('Mechanical Keyboard', notif.message)

        # Verify AuditLog
        audit = AuditLog.objects.filter(target_id=res.data['distribution_id']).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.action, 'Reward Distributed')

    # =========================================================================
    # 11. OVER-DISTRIBUTION PREVENTION (SINGLE)
    # =========================================================================
    def test_11_over_distribution_prevention_single(self):
        """Distributing more units than available stock is rejected."""
        prg = EngagementProgram.objects.create(program_name='Program')
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Smart Watch',
            quantity_received=2,
        )

        self.client.force_authenticate(user=self.hr_user)
        res = self.client.post('/api/v1/rewards/distributions/', {
            'item_id': item.id,
            'employee_id': self.emp1.id,
            'quantity': 3,
        })
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Only 2 unit(s) remaining', str(res.data))

    # =========================================================================
    # 12. ZERO OR NEGATIVE QUANTITY PREVENTION
    # =========================================================================
    def test_12_zero_or_negative_quantity_prevention(self):
        """Distribution quantity <= 0 is rejected."""
        prg = EngagementProgram.objects.create(program_name='Program')
        item = RewardItem.objects.create(program=prg, reward_name='Voucher', quantity_received=10)

        self.client.force_authenticate(user=self.hr_user)
        res = self.client.post('/api/v1/rewards/distributions/', {
            'item_id': item.id,
            'employee_id': self.emp1.id,
            'quantity': 0,
        })
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    # =========================================================================
    # 13. DUPLICATE DISTRIBUTION WARNING & OVERRIDE
    # =========================================================================
    def test_13_duplicate_distribution_warning_and_override(self):
        """Duplicate distribution triggers warning flag unless override_duplicate=True."""
        prg = EngagementProgram.objects.create(program_name='Program')
        item = RewardItem.objects.create(program=prg, reward_name='Leather Notebook', quantity_received=10)

        # First distribution succeeds
        RewardDistribution.objects.create(program=prg, item=item, employee=self.emp1, quantity=1)

        self.client.force_authenticate(user=self.hr_user)

        # Second distribution without override fails with duplicate_warning
        res_warn = self.client.post('/api/v1/rewards/distributions/', {
            'item_id': item.id,
            'employee_id': self.emp1.id,
            'quantity': 1,
        })
        self.assertEqual(res_warn.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(res_warn.data.get('duplicate_warning', False))

        # Second distribution with override=True succeeds
        res_override = self.client.post('/api/v1/rewards/distributions/', {
            'item_id': item.id,
            'employee_id': self.emp1.id,
            'quantity': 1,
            'override_duplicate': True,
        })
        self.assertEqual(res_override.status_code, status.HTTP_201_CREATED)
        self.assertEqual(RewardDistribution.objects.filter(item=item, employee=self.emp1).count(), 2)

    # =========================================================================
    # 14. DUPLICATE CHECK ENDPOINT
    # =========================================================================
    def test_14_duplicate_check_endpoint(self):
        """GET /api/v1/rewards/check-duplicate/ provides real-time duplicate status for UI."""
        prg = EngagementProgram.objects.create(program_name='Program')
        item = RewardItem.objects.create(program=prg, reward_name='Tumbler', quantity_received=10)
        RewardDistribution.objects.create(
            program=prg,
            item=item,
            employee=self.emp1,
            quantity=1,
            distribution_date=timezone.now().date(),
        )

        self.client.force_authenticate(user=self.it_support)

        # Check for emp1 (already received)
        res1 = self.client.get(f'/api/v1/rewards/check-duplicate/?item_id={item.id}&employee_id={self.emp1.id}')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertTrue(res1.data['already_received'])
        self.assertEqual(res1.data['total_quantity_received'], 1)

        # Check for emp2 (not received yet)
        res2 = self.client.get(f'/api/v1/rewards/check-duplicate/?item_id={item.id}&employee_id={self.emp2.id}')
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertFalse(res2.data['already_received'])
        self.assertEqual(res2.data['total_quantity_received'], 0)

    # =========================================================================
    # 15. ATOMIC BULK REWARD DISTRIBUTION
    # =========================================================================
    def test_15_atomic_bulk_reward_distribution(self):
        """Bulk distribution distributes items to multiple employees atomically and sends notifications."""
        prg = EngagementProgram.objects.create(program_name='Company Townhall')
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Company Swag Bag',
            quantity_received=10,
        )

        self.client.force_authenticate(user=self.hr_user)
        payload = {
            'item_id': item.id,
            'employee_ids': [self.emp1.id, self.emp2.id, self.emp3.id],
            'quantity_per_employee': 1,
            'notes': 'Distributed at Townhall',
        }
        res = self.client.post('/api/v1/rewards/distributions/bulk/', payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['distributed_count'], 3)
        self.assertEqual(res.data['total_quantity_distributed'], 3)
        self.assertEqual(res.data['remaining_quantity'], 7)

        # Verify 3 individual distribution records created
        self.assertEqual(RewardDistribution.objects.filter(item=item).count(), 3)

        # Verify notifications sent to all 3
        self.assertEqual(Notification.objects.filter(title__icontains='Company Swag Bag').count(), 3)

    # =========================================================================
    # 16. BULK DISTRIBUTION OVER-QUANTITY ROLLBACK
    # =========================================================================
    def test_16_bulk_distribution_over_quantity_rollback(self):
        """If bulk request total exceeds remaining stock, transaction rolls back and 0 records created."""
        prg = EngagementProgram.objects.create(program_name='Townhall')
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Power Bank',
            quantity_received=2,  # Only 2 available
        )

        self.client.force_authenticate(user=self.hr_user)
        # Attempt bulk to 3 employees (requires 3 units > 2 available)
        payload = {
            'item_id': item.id,
            'employee_ids': [self.emp1.id, self.emp2.id, self.emp3.id],
            'quantity_per_employee': 1,
        }
        res = self.client.post('/api/v1/rewards/distributions/bulk/', payload)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Only 2 unit(s) remaining', str(res.data))

        # Verify database is unchanged
        self.assertEqual(RewardDistribution.objects.filter(item=item).count(), 0)
        item.refresh_from_db()
        self.assertEqual(item.remaining_quantity, 2)

    # =========================================================================
    # 17. EMPLOYEE SELF-SERVICE REWARD HISTORY & DATA ISOLATION
    # =========================================================================
    def test_17_employee_self_service_and_data_isolation(self):
        """Employee calling /api/v1/rewards/my-rewards/ sees ONLY their own distributions."""
        prg = EngagementProgram.objects.create(program_name='General Rewards')
        item_a = RewardItem.objects.create(program=prg, reward_name='Item For Sarah', quantity_received=5)
        item_b = RewardItem.objects.create(program=prg, reward_name='Item For Emily', quantity_received=5)

        # Sarah Chen distribution
        RewardDistribution.objects.create(program=prg, item=item_a, employee=self.emp1, quantity=1)
        # Emily Patel distribution
        RewardDistribution.objects.create(program=prg, item=item_b, employee=self.emp2, quantity=1)

        # Sarah Chen calls self-service
        self.client.force_authenticate(user=self.employee_user1)
        res_sarah = self.client.get('/api/v1/rewards/my-rewards/')
        self.assertEqual(res_sarah.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_sarah.data), 1)
        self.assertEqual(res_sarah.data[0]['reward_name'], 'Item For Sarah')

        # Emily Patel calls self-service
        self.client.force_authenticate(user=self.employee_user2)
        res_emily = self.client.get('/api/v1/rewards/my-rewards/')
        self.assertEqual(res_emily.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_emily.data), 1)
        self.assertEqual(res_emily.data[0]['reward_name'], 'Item For Emily')

    # =========================================================================
    # 18. ROLE PERMISSIONS: SUPER ADMIN / IT ADMIN / HR FULL ACCESS
    # =========================================================================
    def test_18_role_permissions_management_roles(self):
        """Super Admin, IT Admin, and HR have full create/update/delete management access."""
        for user in [self.super_admin, self.it_admin, self.hr_user]:
            self.client.force_authenticate(user=user)
            # Create program
            res = self.client.post('/api/v1/rewards/programs/', {
                'program_name': f'Program by {user.role}',
                'program_type': 'appreciation',
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED, f"Failed for {user.role}")

    # =========================================================================
    # 19. ROLE PERMISSIONS: IT SUPPORT READ-ONLY
    # =========================================================================
    def test_19_role_permissions_it_support_read_only(self):
        """IT Support has GET read-only permissions; POST/PATCH/DELETE return 403 Forbidden."""
        prg = EngagementProgram.objects.create(program_name='Test Read-Only', created_by=self.hr_user)
        item = RewardItem.objects.create(program=prg, reward_name='Test Item', quantity_received=5)

        self.client.force_authenticate(user=self.it_support)

        # GET is allowed
        self.assertEqual(self.client.get('/api/v1/rewards/programs/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(f'/api/v1/rewards/programs/{prg.id}/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/rewards/items/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/v1/rewards/distributions/').status_code, status.HTTP_200_OK)

        # POST / PATCH / DELETE are forbidden (403)
        self.assertEqual(
            self.client.post('/api/v1/rewards/programs/', {'program_name': 'Hacked'}).status_code,
            status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            self.client.post('/api/v1/rewards/items/', {'program': prg.id, 'reward_name': 'Hacked', 'quantity_received': 1}).status_code,
            status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            self.client.delete(f'/api/v1/rewards/items/{item.id}/').status_code,
            status.HTTP_403_FORBIDDEN
        )

    # =========================================================================
    # 20. ROLE PERMISSIONS: EMPLOYEE RESTRICTIONS
    # =========================================================================
    def test_20_role_permissions_employee_forbidden(self):
        """Standard employees are forbidden from accessing rewards management endpoints."""
        self.client.force_authenticate(user=self.employee_user1)

        self.assertEqual(self.client.get('/api/v1/rewards/programs/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/rewards/items/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/rewards/distributions/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/v1/rewards/stats/').status_code, status.HTTP_403_FORBIDDEN)

    # =========================================================================
    # 21. PROCUREMENT REQUEST OPTIONAL LINK
    # =========================================================================
    def test_21_procurement_request_optional_link(self):
        """RewardItem can be linked to ProcurementRequest, returning procurement_request_id."""
        prg = EngagementProgram.objects.create(program_name='Procured Program')
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Linked Laptop Bags',
            quantity_received=50,
            procurement_request=self.procurement,
            procurement_reference='PO-2026-099',
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.get(f'/api/v1/rewards/items/{item.id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['procurement_request'], self.procurement.id)
        self.assertEqual(res.data['procurement_request_id'], self.procurement.request_id)
        self.assertEqual(res.data['procurement_reference'], 'PO-2026-099')

    # =========================================================================
    # 22. REWARDS STATS / KPI SUMMARY ENDPOINT
    # =========================================================================
    def test_22_reward_stats_kpi_summary(self):
        """GET /api/v1/rewards/stats/ returns aggregated counters and category breakdown."""
        prg1 = EngagementProgram.objects.create(program_name='P1', status=ProgramStatus.ACTIVE)
        prg2 = EngagementProgram.objects.create(program_name='P2', status=ProgramStatus.COMPLETED)

        item1 = RewardItem.objects.create(program=prg1, reward_name='I1', category=RewardCategory.PHYSICAL_ITEM, quantity_received=10)
        item2 = RewardItem.objects.create(program=prg2, reward_name='I2', category=RewardCategory.VOUCHER, quantity_received=5)

        RewardDistribution.objects.create(program=prg1, item=item1, employee=self.emp1, quantity=3)
        RewardDistribution.objects.create(program=prg2, item=item2, employee=self.emp2, quantity=5)

        self.client.force_authenticate(user=self.hr_user)
        res = self.client.get('/api/v1/rewards/stats/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['total_programs'], 2)
        self.assertEqual(res.data['active_programs'], 1)
        self.assertEqual(res.data['completed_programs'], 1)
        self.assertEqual(res.data['total_items'], 2)
        self.assertEqual(res.data['total_units_received'], 15)
        self.assertEqual(res.data['total_units_distributed'], 8)
        self.assertEqual(res.data['total_units_remaining'], 7)

    # =========================================================================
    # 23. REWARDS REPORTS SUMMARY ENDPOINT
    # =========================================================================
    def test_23_rewards_reports_summary(self):
        """GET /api/v1/rewards/reports/summary/ returns full portfolio stats, breakdown by category, dept, status."""
        prg = EngagementProgram.objects.create(
            program_name='Annual Fest 2026',
            program_type=ProgramType.FESTIVAL,
            status=ProgramStatus.ACTIVE,
            budget=Decimal('5000.00'),
        )
        item = RewardItem.objects.create(
            program=prg,
            reward_name='Smart Watch',
            category=RewardCategory.PHYSICAL_ITEM,
            quantity_received=20,
        )
        RewardDistribution.objects.create(
            program=prg,
            item=item,
            employee=self.emp1,
            quantity=5,
            distributed_by=self.hr_user,
        )

        self.client.force_authenticate(user=self.hr_user)
        res = self.client.get('/api/v1/rewards/reports/summary/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('total_programs', res.data)
        self.assertIn('total_items_procured', res.data)
        self.assertIn('total_units_distributed', res.data)
        self.assertIn('total_units_remaining', res.data)
        self.assertIn('by_category', res.data)
        self.assertIn('by_department', res.data)
        self.assertIn('by_status', res.data)
        self.assertEqual(res.data['total_units_distributed'], 5)
        self.assertEqual(res.data['total_units_remaining'], 15)

    # =========================================================================
    # 24. REWARDS REPORTS PREVIEW DATA ENDPOINT
    # =========================================================================
    def test_24_rewards_reports_data_filtered(self):
        """GET /api/v1/rewards/reports/data/ returns paginated distribution records."""
        prg = EngagementProgram.objects.create(program_name='Innovation Awards')
        item = RewardItem.objects.create(program=prg, reward_name='Echo Dot', quantity_received=10)
        dist1 = RewardDistribution.objects.create(program=prg, item=item, employee=self.emp1, quantity=1)
        dist2 = RewardDistribution.objects.create(program=prg, item=item, employee=self.emp2, quantity=2)

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.get('/api/v1/rewards/reports/data/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 2)

        # Filter by employee
        res_filtered = self.client.get(f'/api/v1/rewards/reports/data/?employee={self.emp1.id}')
        self.assertEqual(res_filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(res_filtered.data['count'], 1)

    # =========================================================================
    # 25. REWARDS REPORTS EXCEL EXPORT
    # =========================================================================
    def test_25_rewards_reports_excel_export(self):
        """GET /api/v1/rewards/reports/export/excel/ streams formatted .xlsx file."""
        prg = EngagementProgram.objects.create(program_name='Excellence Gala')
        item = RewardItem.objects.create(program=prg, reward_name='Crystal Trophy', quantity_received=5)
        RewardDistribution.objects.create(program=prg, item=item, employee=self.emp1, quantity=1, distributed_by=self.super_admin)

        self.client.force_authenticate(user=self.super_admin)
        res = self.client.get('/api/v1/rewards/reports/export/excel/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(
            res['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        self.assertTrue(len(res.content) > 0)
        self.assertIn('Content-Disposition', res)

    # =========================================================================
    # 26. REWARDS REPORTS WORD EXPORT
    # =========================================================================
    def test_26_rewards_reports_word_export(self):
        """GET /api/v1/rewards/reports/export/word/ streams executive .docx file."""
        prg = EngagementProgram.objects.create(program_name='Eid Gifts 2026')
        item = RewardItem.objects.create(program=prg, reward_name='Gourmet Hamper', quantity_received=30)
        RewardDistribution.objects.create(program=prg, item=item, employee=self.emp2, quantity=1, distributed_by=self.hr_user)

        self.client.force_authenticate(user=self.hr_user)
        res = self.client.get('/api/v1/rewards/reports/export/word/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(
            res['Content-Type'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )
        self.assertTrue(len(res.content) > 0)
        self.assertIn('Content-Disposition', res)
