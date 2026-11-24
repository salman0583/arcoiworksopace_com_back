from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee
from apps.tickets.models import Ticket, TicketCategory, Priority, TicketStatus
from apps.core.models import AuditLog, Notification
from apps.core.services import record_audit, create_notification


class Phase3BaseTest(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.dept = Department.objects.create(name='IT Engineering')

        # Users
        self.super_admin = User.objects.create_user(
            email='super@arco.com', password='Password@123', role=Role.SUPER_ADMIN,
            first_name='Super', last_name='Admin',
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arco.com', password='Password@123', role=Role.IT_ADMIN,
            first_name='IT', last_name='Admin',
        )
        self.it_support = User.objects.create_user(
            email='support@arco.com', password='Password@123', role=Role.IT_SUPPORT,
            first_name='Support', last_name='Staff',
        )
        self.employee = User.objects.create_user(
            email='emp@arco.com', password='Password@123', role=Role.EMPLOYEE,
            first_name='Regular', last_name='Employee',
        )
        self.employee2 = User.objects.create_user(
            email='emp2@arco.com', password='Password@123', role=Role.EMPLOYEE,
            first_name='Second', last_name='Employee',
        )

    def auth(self, user):
        self.client.force_authenticate(user=user)


# ──────────────────────────────────────────────
# 1. EMPLOYEE PAGINATION REGRESSION TESTS
# ──────────────────────────────────────────────
class EmployeePaginationRegressionTests(Phase3BaseTest):
    def setUp(self):
        super().setUp()
        # Create 15 employees
        for i in range(1, 16):
            Employee.objects.create(
                employee_id=f'EMP{str(i).zfill(3)}',
                full_name=f'Employee {i}',
                email=f'emp{i}@arco.com',
                department=self.dept,
                job_title='Staff',
                joining_date=timezone.now().date(),
                status='active',
            )

    def test_employee_pagination_page_1_and_page_2_success(self):
        self.auth(self.it_admin)

        # Page 1
        resp1 = self.client.get('/api/v1/employees/?page=1&page_size=10')
        self.assertEqual(resp1.status_code, status.HTTP_200_OK)
        self.assertEqual(resp1.data['count'], 15)
        self.assertEqual(len(resp1.data['results']), 10)
        self.assertIsNotNone(resp1.data['next'])
        self.assertIsNone(resp1.data['previous'])

        # Page 2 (Regression test: must NOT return 404)
        resp2 = self.client.get('/api/v1/employees/?page=2&page_size=10')
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        self.assertEqual(resp2.data['count'], 15)
        self.assertEqual(len(resp2.data['results']), 5)
        self.assertIsNone(resp2.data['next'])
        self.assertIsNotNone(resp2.data['previous'])


# ──────────────────────────────────────────────
# 2. AUDIT LOG TESTS
# ──────────────────────────────────────────────
class AuditLogTests(Phase3BaseTest):

    def test_record_audit_service_creates_entry(self):
        log = record_audit(
            actor=self.it_admin,
            action='Employee Created',
            target_type='Employee',
            target_id='EMP099',
            description='Test description',
        )
        self.assertEqual(log.action, 'Employee Created')
        self.assertEqual(log.target_id, 'EMP099')
        self.assertEqual(log.actor_name, self.it_admin.full_name)

    def test_it_admin_can_view_audit_logs(self):
        record_audit(self.it_admin, 'Ticket Assigned', 'Ticket', 'IT-2026-0001', 'Assigned')
        self.auth(self.it_admin)
        resp = self.client.get('/api/v1/audit-logs/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(resp.data['count'], 1)

    def test_super_admin_can_view_audit_logs(self):
        record_audit(self.super_admin, 'Ticket Closed', 'Ticket', 'IT-2026-0001', 'Closed')
        self.auth(self.super_admin)
        resp = self.client.get('/api/v1/audit-logs/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_it_support_cannot_view_audit_logs_forbidden(self):
        self.auth(self.it_support)
        resp = self.client.get('/api/v1/audit-logs/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_view_audit_logs_forbidden(self):
        self.auth(self.employee)
        resp = self.client.get('/api/v1/audit-logs/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_create_and_update_triggers_audit_log(self):
        self.auth(self.it_admin)
        # Create
        resp = self.client.post('/api/v1/employees/', {
            'employee_id': 'EMP088',
            'full_name': 'Audit Tester',
            'email': 'audittester@arco.com',
            'department_id': self.dept.id,
            'job_title': 'Auditor',
            'joining_date': '2026-01-01',
            'status': 'active',
        })
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        created_audit = AuditLog.objects.filter(target_id='EMP088', action='Employee Created')
        self.assertTrue(created_audit.exists())

        emp_id = resp.data['id']
        # Update
        update_resp = self.client.patch(f'/api/v1/employees/{emp_id}/', {
            'job_title': 'Senior Auditor',
        })
        self.assertEqual(update_resp.status_code, status.HTTP_200_OK)
        updated_audit = AuditLog.objects.filter(target_id='EMP088', action='Employee Updated')
        self.assertTrue(updated_audit.exists())


# ──────────────────────────────────────────────
# 3. NOTIFICATIONS TESTS
# ──────────────────────────────────────────────
class NotificationTests(Phase3BaseTest):

    def setUp(self):
        super().setUp()
        self.cat = TicketCategory.objects.create(name='Hardware')
        self.ticket = Ticket.objects.create(
            subject='Monitor broken',
            description='Screen flickers',
            requester=self.employee,
            created_by=self.employee,
            category=self.cat,
            priority=Priority.MEDIUM,
        )

    def test_ticket_assigned_creates_notification_for_technician(self):
        self.auth(self.it_admin)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.id}/assign/', {
            'assigned_to_id': self.it_support.id,
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        notif = Notification.objects.filter(recipient=self.it_support, ticket=self.ticket)
        self.assertTrue(notif.exists())
        self.assertIn('Assigned', notif.first().title)

    def test_ticket_status_change_creates_notification_for_requester(self):
        self.auth(self.it_support)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.id}/status/', {
            'status': 'in_progress',
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        notif = Notification.objects.filter(recipient=self.employee, ticket=self.ticket)
        self.assertTrue(notif.exists())
        self.assertIn('Status', notif.first().title)

    def test_unrelated_employee_receives_no_notification_on_ticket_status_change(self):
        """
        Verify that when Ticket A (owned by Employee A) changes status:
        Employee A receives the notification.
        Employee B (unrelated) receives NO notification.
        """
        self.auth(self.it_support)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.id}/status/', {
            'status': 'in_progress',
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        # Employee 1 (requester) receives notification
        emp1_notifs = Notification.objects.filter(recipient=self.employee, ticket=self.ticket)
        self.assertEqual(emp1_notifs.count(), 1)

        # Employee 2 (unrelated) receives NO notification
        emp2_notifs = Notification.objects.filter(recipient=self.employee2, ticket=self.ticket)
        self.assertEqual(emp2_notifs.count(), 0)

    def test_notification_filtering_by_is_read(self):
        """Verify is_read=true and is_read=false query parameter filtering."""
        n1 = create_notification(self.employee, 'Unread Notif', 'Body 1', self.ticket)
        n2 = create_notification(self.employee, 'Read Notif', 'Body 2', self.ticket)
        n2.is_read = True
        n2.save(update_fields=['is_read'])

        self.auth(self.employee)

        # Filter is_read=false
        resp_unread = self.client.get('/api/v1/notifications/?is_read=false')
        self.assertEqual(resp_unread.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_unread.data['count'], 1)
        self.assertEqual(resp_unread.data['results'][0]['id'], n1.id)
        self.assertEqual(resp_unread.data['unread_count'], 1)

        # Filter is_read=true
        resp_read = self.client.get('/api/v1/notifications/?is_read=true')
        self.assertEqual(resp_read.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_read.data['count'], 1)
        self.assertEqual(resp_read.data['results'][0]['id'], n2.id)

    def test_clear_read_notifications(self):
        """Verify POST /api/v1/notifications/clear-read/ deletes read records for user."""
        n1 = create_notification(self.employee, 'Unread', 'Body', self.ticket)
        n2 = create_notification(self.employee, 'Read', 'Body', self.ticket)
        n2.is_read = True
        n2.save(update_fields=['is_read'])

        self.auth(self.employee)
        resp = self.client.post('/api/v1/notifications/clear-read/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['cleared_count'], 1)
        self.assertEqual(resp.data['unread_count'], 1)

        # Remaining notification is unread
        self.assertFalse(Notification.objects.filter(id=n2.id).exists())
        self.assertTrue(Notification.objects.filter(id=n1.id).exists())

    def test_list_and_read_notifications(self):
        create_notification(self.employee, 'Test 1', 'Message 1', self.ticket)
        n2 = create_notification(self.employee, 'Test 2', 'Message 2', self.ticket)

        self.auth(self.employee)
        # List
        resp = self.client.get('/api/v1/notifications/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['unread_count'], 2)

        # Mark single as read
        read_resp = self.client.post(f'/api/v1/notifications/{n2.id}/read/')
        self.assertEqual(read_resp.status_code, status.HTTP_200_OK)
        n2.refresh_from_db()
        self.assertTrue(n2.is_read)

        # Mark all as read
        all_read_resp = self.client.post('/api/v1/notifications/mark-all-read/')
        self.assertEqual(all_read_resp.status_code, status.HTTP_200_OK)
        unread_rem = Notification.objects.filter(recipient=self.employee, is_read=False).count()
        self.assertEqual(unread_rem, 0)

    def test_user_cannot_mark_other_users_notification(self):
        n = create_notification(self.employee2, 'Private', 'Private text')
        self.auth(self.employee)
        resp = self.client.post(f'/api/v1/notifications/{n.id}/read/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)



# ──────────────────────────────────────────────
# 4. DASHBOARD STATS TESTS
# ──────────────────────────────────────────────
class DashboardStatsTests(Phase3BaseTest):

    def setUp(self):
        super().setUp()
        self.cat = TicketCategory.objects.create(name='Software')
        # Unassigned ticket
        self.t1 = Ticket.objects.create(
            subject='Outlook crash',
            description='Crash on launch',
            requester=self.employee,
            created_by=self.employee,
            priority=Priority.CRITICAL,
        )
        # Assigned ticket overdue
        self.t2 = Ticket.objects.create(
            subject='VPN not connecting',
            description='Cannot reach staging',
            requester=self.employee,
            created_by=self.employee,
            assigned_to=self.it_support,
            status=TicketStatus.IN_PROGRESS,
            priority=Priority.HIGH,
            due_date=timezone.now() - timedelta(hours=5),
        )

    def test_it_admin_dashboard_stats(self):
        self.auth(self.it_admin)
        resp = self.client.get('/api/v1/dashboard/stats/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.data
        self.assertIn('metrics', data)
        self.assertEqual(data['metrics']['open_tickets'], 2)
        self.assertEqual(data['metrics']['unassigned_tickets'], 1)
        self.assertEqual(data['metrics']['overdue_tickets'], 1)
        self.assertEqual(data['metrics']['critical_tickets'], 1)
        self.assertIn('technician_workload', data)
        self.assertIn('unassigned_tickets', data)
        self.assertIn('overdue_tickets', data)

    def test_it_support_dashboard_stats(self):
        self.auth(self.it_support)
        resp = self.client.get('/api/v1/dashboard/stats/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.data
        self.assertEqual(data['metrics']['assigned_to_me'], 1)
        self.assertEqual(data['metrics']['in_progress'], 1)
        self.assertEqual(data['metrics']['overdue'], 1)

    def test_employee_dashboard_stats(self):
        self.auth(self.employee)
        resp = self.client.get('/api/v1/dashboard/stats/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.data
        self.assertEqual(data['metrics']['my_open_tickets'], 1)
        self.assertEqual(data['metrics']['my_in_progress_tickets'], 1)
        self.assertIn('recent_tickets', data)
