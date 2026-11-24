from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status as http_status
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee
from apps.tickets.models import (
    Ticket, TicketCategory, TicketSubcategory,
    TicketComment, TicketHistory, TicketAttachment,
    TicketStatus, Priority, CommentType, HistoryAction
)


class TicketTestBase(TestCase):
    """Shared setup for all ticket tests."""

    def setUp(self):
        self.client = APIClient()

        # Users
        self.employee_user = User.objects.create_user(
            email='emp@test.com', password='Pass@123', role=Role.EMPLOYEE,
            first_name='Test', last_name='Employee',
        )
        self.employee2_user = User.objects.create_user(
            email='emp2@test.com', password='Pass@123', role=Role.EMPLOYEE,
            first_name='Second', last_name='Employee',
        )
        self.support_user = User.objects.create_user(
            email='support@test.com', password='Pass@123', role=Role.IT_SUPPORT,
            first_name='IT', last_name='Support',
        )
        self.support_user2 = User.objects.create_user(
            email='support2@test.com', password='Pass@123', role=Role.IT_SUPPORT,
            first_name='Support', last_name='Two',
        )
        self.admin_user = User.objects.create_user(
            email='admin@test.com', password='Pass@123', role=Role.IT_ADMIN,
            first_name='IT', last_name='Admin',
        )

        # Category
        self.category = TicketCategory.objects.create(name='Network')
        self.subcategory = TicketSubcategory.objects.create(
            category=self.category, name='Wi-Fi'
        )

        # A ticket owned by employee_user
        self.ticket = Ticket.objects.create(
            subject='Wi-Fi not working',
            description='My laptop cannot connect to Wi-Fi.',
            requester=self.employee_user,
            created_by=self.employee_user,
            category=self.category,
            priority=Priority.HIGH,
        )

        # A ticket owned by employee2_user
        self.ticket2 = Ticket.objects.create(
            subject='Email issue',
            description='Cannot receive emails.',
            requester=self.employee2_user,
            created_by=self.employee2_user,
            priority=Priority.MEDIUM,
        )

    def auth(self, user):
        self.client.force_authenticate(user=user)


# ────────────────────────────────────────
# 1. Ticket Creation
# ────────────────────────────────────────
class TicketCreateTests(TicketTestBase):

    def test_employee_can_create_ticket(self):
        self.auth(self.employee_user)
        resp = self.client.post('/api/v1/tickets/', {
            'subject': 'New Issue',
            'description': 'Details about the issue.',
            'priority': 'medium',
        })
        self.assertEqual(resp.status_code, http_status.HTTP_201_CREATED)
        self.assertIn('ticket_number', resp.data)
        self.assertTrue(resp.data['ticket_number'].startswith('IT-'))
        self.assertEqual(resp.data['status'], 'new')
        self.assertIsNone(resp.data['assigned_to'])

    def test_ticket_number_is_unique(self):
        self.auth(self.employee_user)
        r1 = self.client.post('/api/v1/tickets/', {
            'subject': 'Issue A', 'description': 'Description A for ticket', 'priority': 'low',
        })
        r2 = self.client.post('/api/v1/tickets/', {
            'subject': 'Issue B', 'description': 'Description B for ticket', 'priority': 'low',
        })
        self.assertNotEqual(r1.data['ticket_number'], r2.data['ticket_number'])

    def test_sla_due_date_is_set_on_create(self):
        self.auth(self.employee_user)
        resp = self.client.post('/api/v1/tickets/', {
            'subject': 'Critical Issue',
            'description': 'Something critical.',
            'priority': 'critical',
        })
        self.assertEqual(resp.status_code, 201)
        self.assertIsNotNone(resp.data['due_date'])

    def test_unauthenticated_cannot_create_ticket(self):
        resp = self.client.post('/api/v1/tickets/', {
            'subject': 'Hack attempt', 'description': 'No auth.', 'priority': 'low',
        })
        self.assertEqual(resp.status_code, http_status.HTTP_401_UNAUTHORIZED)


# ────────────────────────────────────────
# 2. Ticket Access & Listing
# ────────────────────────────────────────
class TicketAccessTests(TicketTestBase):

    def test_employee_can_view_own_ticket(self):
        self.auth(self.employee_user)
        resp = self.client.get(f'/api/v1/tickets/{self.ticket.pk}/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['ticket_number'], self.ticket.ticket_number)

    def test_employee_cannot_view_other_employees_ticket(self):
        self.auth(self.employee_user)
        resp = self.client.get(f'/api/v1/tickets/{self.ticket2.pk}/')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_employee_list_shows_only_own_tickets(self):
        self.auth(self.employee_user)
        resp = self.client.get('/api/v1/tickets/')
        self.assertEqual(resp.status_code, 200)
        ticket_numbers = [t['ticket_number'] for t in resp.data['results']]
        self.assertIn(self.ticket.ticket_number, ticket_numbers)
        self.assertNotIn(self.ticket2.ticket_number, ticket_numbers)

    def test_it_support_can_view_all_tickets(self):
        self.auth(self.support_user)
        resp = self.client.get('/api/v1/tickets/')
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(len(resp.data['results']), 2)

    def test_it_admin_can_view_all_tickets(self):
        self.auth(self.admin_user)
        resp = self.client.get('/api/v1/tickets/')
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(len(resp.data['results']), 2)


# ────────────────────────────────────────
# 3. Ticket Assignment & Dispatching
# ────────────────────────────────────────
class TicketAssignmentTests(TicketTestBase):

    def test_it_admin_can_assign_ticket(self):
        self.auth(self.admin_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/assign/', {
            'assigned_to_id': self.support_user.pk,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['assigned_to']['id'], self.support_user.pk)
        self.assertEqual(resp.data['status'], 'open')

        history = TicketHistory.objects.filter(ticket=self.ticket, action=HistoryAction.ASSIGNED)
        self.assertTrue(history.exists())

    def test_it_admin_can_reassign_ticket(self):
        self.auth(self.admin_user)
        # First assign to support_user
        self.client.post(f'/api/v1/tickets/{self.ticket.pk}/assign/', {
            'assigned_to_id': self.support_user.pk,
        })
        # Reassign to support_user2
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/assign/', {
            'assigned_to_id': self.support_user2.pk,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['assigned_to']['id'], self.support_user2.pk)

        history = TicketHistory.objects.filter(ticket=self.ticket, action=HistoryAction.REASSIGNED)
        self.assertTrue(history.exists())

    def test_it_admin_can_unassign_ticket(self):
        self.auth(self.admin_user)
        # First assign
        self.client.post(f'/api/v1/tickets/{self.ticket.pk}/assign/', {
            'assigned_to_id': self.support_user.pk,
        }, format='json')
        # Unassign
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/assign/', {
            'assigned_to_id': None,
        }, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(resp.data['assigned_to'])

        history = TicketHistory.objects.filter(ticket=self.ticket, action=HistoryAction.UNASSIGNED)
        self.assertTrue(history.exists())


    def test_it_support_cannot_assign_ticket(self):
        self.auth(self.support_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/assign/', {
            'assigned_to_id': self.support_user.pk,
        })
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_employee_cannot_assign_ticket(self):
        self.auth(self.employee_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/assign/', {
            'assigned_to_id': self.support_user.pk,
        })
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_assign_employee_as_technician_rejected(self):
        self.auth(self.admin_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/assign/', {
            'assigned_to_id': self.employee2_user.pk,
        })
        self.assertEqual(resp.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_technicians_list_endpoint(self):
        self.auth(self.admin_user)
        resp = self.client.get('/api/v1/tickets/technicians/')
        self.assertEqual(resp.status_code, 200)
        tech_emails = [t['email'] for t in resp.data]
        self.assertIn(self.support_user.email, tech_emails)
        self.assertIn(self.admin_user.email, tech_emails)
        self.assertNotIn(self.employee_user.email, tech_emails)


# ────────────────────────────────────────
# 4. Status Changes
# ────────────────────────────────────────
class StatusChangeTests(TicketTestBase):

    def test_status_change_works(self):
        self.auth(self.support_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/status/', {
            'status': 'in_progress',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['status'], 'in_progress')

    def test_status_change_records_history(self):
        self.auth(self.support_user)
        self.client.post(f'/api/v1/tickets/{self.ticket.pk}/status/', {'status': 'open'})
        history = TicketHistory.objects.filter(
            ticket=self.ticket, action='status_changed'
        )
        self.assertTrue(history.exists())

    def test_resolve_ticket(self):
        self.auth(self.support_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/resolve/', {
            'resolution_summary': 'Restarted the Wi-Fi adapter driver.',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['status'], 'resolved')

    def test_close_ticket_requires_resolved(self):
        self.auth(self.admin_user)
        # Ticket is NEW, cannot close directly
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/close/')
        self.assertEqual(resp.status_code, 400)

    def test_close_resolved_ticket(self):
        self.auth(self.admin_user)
        self.client.post(f'/api/v1/tickets/{self.ticket.pk}/resolve/', {
            'resolution_summary': 'Fixed the issue.',
        })
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/close/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['status'], 'closed')


# ────────────────────────────────────────
# 5. Comments & Internal Notes
# ────────────────────────────────────────
class CommentTests(TicketTestBase):

    def test_employee_can_add_public_comment(self):
        self.auth(self.employee_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/comments/', {
            'message': 'Still not working after restart.',
            'comment_type': 'public',
        })
        self.assertEqual(resp.status_code, 201)

    def test_employee_cannot_add_internal_note(self):
        self.auth(self.employee_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/comments/', {
            'message': 'Secret note.',
            'comment_type': 'internal',
        })
        self.assertEqual(resp.status_code, 400)

    def test_employee_cannot_see_internal_notes(self):
        # IT creates an internal note
        TicketComment.objects.create(
            ticket=self.ticket,
            author=self.support_user,
            comment_type=CommentType.INTERNAL,
            message='Driver appears outdated — do not share.',
        )
        # Employee fetches comments
        self.auth(self.employee_user)
        resp = self.client.get(f'/api/v1/tickets/{self.ticket.pk}/comments/')
        self.assertEqual(resp.status_code, 200)
        for comment in resp.data['results']:
            self.assertEqual(comment['comment_type'], 'public',
                             'Employee received an internal note!')

    def test_it_support_can_see_internal_notes(self):
        TicketComment.objects.create(
            ticket=self.ticket,
            author=self.support_user,
            comment_type=CommentType.INTERNAL,
            message='Internal detail.',
        )
        self.auth(self.support_user)
        resp = self.client.get(f'/api/v1/tickets/{self.ticket.pk}/comments/')
        self.assertEqual(resp.status_code, 200)
        types = [c['comment_type'] for c in resp.data['results']]
        self.assertIn('internal', types)

    def test_internal_notes_work(self):
        self.auth(self.support_user)
        resp = self.client.post(f'/api/v1/tickets/{self.ticket.pk}/comments/', {
            'message': 'Checking remotely.',
            'comment_type': 'internal',
        })
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['comment_type'], 'internal')

    def test_comment_on_other_employees_ticket_denied_for_employee(self):
        self.auth(self.employee_user)
        resp = self.client.get(f'/api/v1/tickets/{self.ticket2.pk}/comments/')
        self.assertEqual(resp.status_code, 403)


# ────────────────────────────────────────
# 6. Attachments & Security
# ────────────────────────────────────────
class AttachmentTests(TicketTestBase):

    def setUp(self):
        super().setUp()
        self.file = SimpleUploadedFile("test_log.txt", b"System log contents", content_type="text/plain")
        self.attachment = TicketAttachment.objects.create(
            ticket=self.ticket,
            uploaded_by=self.employee_user,
            file=self.file,
            original_filename="test_log.txt",
            file_size=19,
            content_type="text/plain",
        )

    def test_authorized_employee_can_download_attachment(self):
        self.auth(self.employee_user)
        resp = self.client.get(f'/api/v1/tickets/{self.ticket.pk}/attachments/{self.attachment.pk}/')
        self.assertEqual(resp.status_code, 200)

    def test_unauthorized_employee_cannot_download_attachment(self):
        self.auth(self.employee2_user)
        resp = self.client.get(f'/api/v1/tickets/{self.ticket.pk}/attachments/{self.attachment.pk}/')
        self.assertEqual(resp.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_it_staff_can_download_attachment(self):
        self.auth(self.support_user)
        resp = self.client.get(f'/api/v1/tickets/{self.ticket.pk}/attachments/{self.attachment.pk}/')
        self.assertEqual(resp.status_code, 200)


# ────────────────────────────────────────
# 7. Search & Filter & Unassigned Queue
# ────────────────────────────────────────
class SearchFilterTests(TicketTestBase):

    def test_search_by_subject(self):
        self.auth(self.support_user)
        resp = self.client.get('/api/v1/tickets/?search=Wi-Fi')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(
            any('Wi-Fi' in t['subject'] for t in resp.data['results'])
        )

    def test_filter_by_unassigned(self):
        self.auth(self.admin_user)
        resp = self.client.get('/api/v1/tickets/?unassigned=true')
        self.assertEqual(resp.status_code, 200)
        for t in resp.data['results']:
            self.assertIsNone(t['assigned_to_name'])


# ────────────────────────────────────────
# 8. Technician Workload Uniqueness
# ────────────────────────────────────────
class TechnicianWorkloadTests(TicketTestBase):

    def test_technicians_list_returns_each_technician_once(self):
        """Each eligible technician appears exactly once in the technician list."""
        self.auth(self.admin_user)
        resp = self.client.get('/api/v1/tickets/technicians/')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)

        tech_ids = [t['id'] for t in resp.data]
        self.assertEqual(len(tech_ids), len(set(tech_ids)), "Duplicate technician IDs returned!")
        self.assertIn(self.support_user.id, tech_ids)
        self.assertIn(self.admin_user.id, tech_ids)

    def test_distinct_technicians_with_same_name_remain_separate(self):
        """Two different user accounts with the same display name are both retained as distinct cards."""
        # Create second user with identical name
        same_name_user = User.objects.create_user(
            email='support_twin@test.com',
            password='Pass@123',
            role=Role.IT_SUPPORT,
            first_name=self.support_user.first_name,
            last_name=self.support_user.last_name,
        )
        self.auth(self.admin_user)
        resp = self.client.get('/api/v1/tickets/technicians/')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)

        tech_ids = [t['id'] for t in resp.data]
        self.assertIn(self.support_user.id, tech_ids)
        self.assertIn(same_name_user.id, tech_ids)
        self.assertEqual(len(tech_ids), len(set(tech_ids)))

    def test_technician_workload_open_ticket_count(self):
        """Technician open ticket count correctly computes assigned open/active tickets."""
        # Assign tickets
        self.ticket.assigned_to = self.support_user
        self.ticket.status = TicketStatus.IN_PROGRESS
        self.ticket.save()

        self.auth(self.support_user)
        resp = self.client.get('/api/v1/tickets/technicians/')
        self.assertEqual(resp.status_code, http_status.HTTP_200_OK)

        support_card = next(t for t in resp.data if t['id'] == self.support_user.id)
        self.assertEqual(support_card['open_tickets_count'], 1)


