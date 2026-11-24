from rest_framework.test import APITestCase
from rest_framework import status
from apps.accounts.models import User, Role
from .models import Department, Employee
from datetime import date


class DepartmentTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='test@example.com', password='password123',
            first_name='Test', last_name='User', role=Role.EMPLOYEE
        )
        self.dept = Department.objects.create(name='IT')
        self.url = '/api/v1/departments/'

    def test_list_departments_authenticated(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['name'], 'IT')

    def test_list_departments_unauthenticated(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class EmployeeTests(APITestCase):
    def setUp(self):
        self.employee_user = User.objects.create_user(
            email='emp@example.com', password='password123',
            first_name='Emp', last_name='User', role=Role.EMPLOYEE
        )
        self.support_user = User.objects.create_user(
            email='support@example.com', password='password123',
            first_name='Support', last_name='User', role=Role.IT_SUPPORT
        )
        self.admin_user = User.objects.create_user(
            email='admin@example.com', password='password123',
            first_name='Admin', last_name='User', role=Role.IT_ADMIN
        )
        
        self.dept1 = Department.objects.create(name='IT')
        self.dept2 = Department.objects.create(name='HR')
        
        self.emp1 = Employee.objects.create(
            employee_id='EMP001', full_name='Alice Smith', email='alice@example.com',
            department=self.dept1, job_title='Dev', joining_date=date(2022, 1, 1), status='active'
        )
        self.emp2 = Employee.objects.create(
            employee_id='EMP002', full_name='Bob Jones', email='bob@example.com',
            department=self.dept2, job_title='HR', joining_date=date(2022, 2, 1), status='inactive'
        )
        
        self.list_url = '/api/v1/employees/'
        self.detail_url = f'/api/v1/employees/{self.emp1.pk}/'

    def test_list_employees_as_employee_forbidden(self):
        self.client.force_authenticate(user=self.employee_user)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_employees_as_it_support(self):
        self.client.force_authenticate(user=self.support_user)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 2)

    def test_list_employees_as_it_admin(self):
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 2)

    def test_employee_detail_as_employee_forbidden(self):
        self.client.force_authenticate(user=self.employee_user)
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_detail_as_it_support(self):
        self.client.force_authenticate(user=self.support_user)
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['full_name'], 'Alice Smith')

    def test_employee_search_as_it_staff(self):
        self.client.force_authenticate(user=self.support_user)
        response = self.client.get(self.list_url + '?search=Alice')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)

    def test_employee_filter_by_status(self):
        self.client.force_authenticate(user=self.support_user)
        response = self.client.get(self.list_url + '?status=inactive')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)

    def test_employee_filter_by_department(self):
        self.client.force_authenticate(user=self.support_user)
        response = self.client.get(self.list_url + f'?department={self.dept1.pk}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)

    def test_create_employee_as_admin_creates_linked_user(self):
        self.client.force_authenticate(user=self.admin_user)
        data = {
            'employee_id': 'EMP003',
            'full_name': 'Charlie Chaplin',
            'email': 'charlie@example.com',
            'department_id': self.dept1.pk,
            'job_title': 'QA',
            'joining_date': '2023-01-01',
            'status': 'active'
        }
        response = self.client.post(self.list_url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['employee_id'], 'EMP003')
        self.assertTrue(response.data['has_user_account'])
        self.assertIsNotNone(response.data['generated_password'])

        # Verify User was actually created in DB
        created_user = User.objects.get(email='charlie@example.com')
        self.assertEqual(created_user.role, Role.EMPLOYEE)
        self.assertEqual(created_user.first_name, 'Charlie')
        self.assertEqual(created_user.last_name, 'Chaplin')
        self.assertTrue(created_user.check_password(response.data['generated_password']))

    def test_create_employee_without_user_account(self):
        self.client.force_authenticate(user=self.admin_user)
        data = {
            'employee_id': 'EMP004',
            'full_name': 'David NoLogin',
            'email': 'david@example.com',
            'department_id': self.dept1.pk,
            'job_title': 'Contractor',
            'joining_date': '2023-01-01',
            'status': 'active',
            'create_user_account': False,
        }
        response = self.client.post(self.list_url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data['has_user_account'])
        self.assertIsNone(response.data['generated_password'])
        self.assertFalse(User.objects.filter(email='david@example.com').exists())

    def test_create_employee_duplicate_id(self):
        self.client.force_authenticate(user=self.admin_user)
        data = {
            'employee_id': 'EMP001',
            'full_name': 'Duplicate',
            'email': 'dup@example.com',
            'department_id': self.dept1.pk,
            'job_title': 'Dev',
            'joining_date': '2023-01-01',
            'status': 'active'
        }
        response = self.client.post(self.list_url, data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_employee_as_support_forbidden(self):
        self.client.force_authenticate(user=self.support_user)
        data = {
            'employee_id': 'EMP003',
            'full_name': 'Charlie',
            'email': 'charlie@example.com',
            'department_id': self.dept1.pk,
            'job_title': 'QA',
            'joining_date': '2023-01-01',
            'status': 'active'
        }
        response = self.client.post(self.list_url, data)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_employee_as_employee_forbidden(self):
        self.client.force_authenticate(user=self.employee_user)
        data = {
            'employee_id': 'EMP003',
            'full_name': 'Charlie',
            'email': 'charlie@example.com',
            'department_id': self.dept1.pk,
            'job_title': 'QA',
            'joining_date': '2023-01-01',
            'status': 'active'
        }
        response = self.client.post(self.list_url, data)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_update_employee_as_admin(self):
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.patch(self.detail_url, {'job_title': 'Senior Dev', 'location': 'Abu Dhabi', 'status': 'active'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['job_title'], 'Senior Dev')
        self.assertEqual(response.data['location'], 'Abu Dhabi')

    def test_update_employee_as_support_forbidden(self):
        self.client.force_authenticate(user=self.support_user)
        response = self.client.patch(self.detail_url, {'job_title': 'Senior Dev'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_update_employee_as_employee_forbidden(self):
        self.client.force_authenticate(user=self.employee_user)
        response = self.client.patch(self.detail_url, {'job_title': 'Senior Dev'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_user_for_existing_unlinked_employee(self):
        self.client.force_authenticate(user=self.admin_user)
        url = f'/api/v1/employees/{self.emp1.pk}/create-user/'
        response = self.client.post(url, {})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['email'], 'alice@example.com')
        self.assertIsNotNone(response.data['temporary_password'])

        self.emp1.refresh_from_db()
        self.assertIsNotNone(self.emp1.user)
        self.assertTrue(self.emp1.user.check_password(response.data['temporary_password']))

    def test_create_user_for_already_linked_employee_fails(self):
        self.emp1.user = self.employee_user
        self.emp1.save()

        self.client.force_authenticate(user=self.admin_user)
        url = f'/api/v1/employees/{self.emp1.pk}/create-user/'
        response = self.client.post(url, {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reset_password_for_employee(self):
        self.emp1.user = self.employee_user
        self.emp1.save()

        self.client.force_authenticate(user=self.admin_user)
        url = f'/api/v1/employees/{self.emp1.pk}/reset-password/'
        response = self.client.post(url, {'temp_password': 'NewPassword123!'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['temporary_password'], 'NewPassword123!')

        self.employee_user.refresh_from_db()
        self.assertTrue(self.employee_user.check_password('NewPassword123!'))

    def test_reset_password_for_unlinked_employee_fails(self):
        self.client.force_authenticate(user=self.admin_user)
        url = f'/api/v1/employees/{self.emp1.pk}/reset-password/'
        response = self.client.post(url, {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_deactivation_disables_linked_user(self):
        self.emp1.user = self.employee_user
        self.emp1.save()
        self.assertTrue(self.employee_user.is_active)

        self.client.force_authenticate(user=self.admin_user)
        response = self.client.patch(self.detail_url, {'status': 'inactive'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.employee_user.refresh_from_db()
        self.assertFalse(self.employee_user.is_active)

    def test_employee_reactivation_enables_linked_user(self):
        self.employee_user.is_active = False
        self.employee_user.save()
        self.emp1.user = self.employee_user
        self.emp1.status = 'inactive'
        self.emp1.save()

        self.client.force_authenticate(user=self.admin_user)
        response = self.client.patch(self.detail_url, {'status': 'active'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.employee_user.refresh_from_db()
        self.assertTrue(self.employee_user.is_active)

    def test_employee_delete_protected_when_reward_history_exists(self):
        from apps.rewards.models import EngagementProgram, RewardItem, RewardDistribution
        self.emp1.user = self.employee_user
        self.emp1.save()

        program = EngagementProgram.objects.create(
            program_name="Holiday Rewards 2026",
            created_by=self.admin_user
        )
        item = RewardItem.objects.create(
            program=program,
            reward_name="Tumbler",
            quantity_received=10,
            created_by=self.admin_user
        )
        RewardDistribution.objects.create(
            program=program,
            item=item,
            employee=self.emp1,
            quantity=1,
            distributed_by=self.admin_user
        )

        self.client.force_authenticate(user=self.admin_user)
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("historical records", response.data['detail'])
        # Verify employee still exists
        self.assertTrue(Employee.objects.filter(pk=self.emp1.pk).exists())

    def test_create_employee_with_duplicate_email_fails(self):
        """Creating an employee with an existing email returns 400 validation error."""
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.post(self.list_url, {
            'employee_id': 'EMP999',
            'full_name': 'Duplicate Email Person',
            'email': self.emp1.email,  # Existing email
            'department_id': self.dept1.id,
            'job_title': 'Specialist',
            'joining_date': '2023-01-01',
            'status': 'active',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)

    def test_create_employee_auto_links_existing_unlinked_user(self):
        """Creating an employee whose email matches an unlinked user account automatically links them."""
        unlinked_user = User.objects.create_user(
            email='unlinked_onboard@example.com',
            password='Password123!',
            first_name='Unlinked',
            last_name='Onboard',
            role=Role.EMPLOYEE,
        )
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.post(self.list_url, {
            'employee_id': 'EMP888',
            'full_name': 'Unlinked Onboard',
            'email': 'unlinked_onboard@example.com',
            'department_id': self.dept1.id,
            'job_title': 'Engineer',
            'joining_date': '2023-01-01',
            'status': 'active',
            'create_user_account': True,
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_emp = Employee.objects.get(employee_id='EMP888')
        self.assertEqual(new_emp.user, unlinked_user)

    def test_create_employee_with_user_linked_to_other_employee_fails(self):
        """Creating an employee whose email matches a user already linked to another employee returns 400 error."""
        linked_user = User.objects.create_user(
            email='already_taken@example.com',
            password='Password123!',
            first_name='Already',
            last_name='Taken',
            role=Role.EMPLOYEE,
        )
        self.emp1.user = linked_user
        self.emp1.save()

        self.client.force_authenticate(user=self.admin_user)
        response = self.client.post(self.list_url, {
            'employee_id': 'EMP777',
            'full_name': 'Intruder',
            'email': 'already_taken@example.com',
            'department_id': self.dept1.id,
            'job_title': 'Engineer',
            'joining_date': '2023-01-01',
            'status': 'active',
            'create_user_account': True,
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


