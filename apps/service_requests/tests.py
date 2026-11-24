from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee, EmployeeStatus
from apps.tickets.models import Ticket, TicketCategory, Priority as TicketPriority
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition
from apps.software.models import Software, SoftwareCategory, LicenseType, SoftwareStatus
from apps.procurement.models import ProcurementRequest, RequestType as ProcurementType, ProcurementStatus
from apps.core.models import AuditLog, Notification
from .models import (
    ServiceRequest,
    ServiceRequestComment,
    ServiceRequestAttachment,
    RequestType,
    RequestPriority,
    RequestStatus,
    CommentType,
)


class ServiceRequestTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Users
        self.super_admin = User.objects.create_superuser(
            email='admin@arcofintech.com',
            password='Admin@123!',
            first_name='Admin',
            last_name='User',
            role=Role.SUPER_ADMIN,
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
        self.employee1 = User.objects.create_user(
            email='emp1@arcofintech.com',
            password='Employee@123!',
            first_name='Kevin',
            last_name='Wilson',
            role=Role.EMPLOYEE,
        )
        self.employee2 = User.objects.create_user(
            email='emp2@arcofintech.com',
            password='Employee@123!',
            first_name='Alice',
            last_name='Wonder',
            role=Role.EMPLOYEE,
        )

        # Department & Employees
        self.dept_it = Department.objects.create(name='IT')
        self.dept_dev = Department.objects.create(name='Engineering')

        self.emp_profile1 = Employee.objects.create(
            employee_id='EMP015',
            user=self.employee1,
            full_name='Kevin Wilson',
            email='emp1@arcofintech.com',
            department=self.dept_dev,
            job_title='Junior Developer',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )
        self.emp_profile2 = Employee.objects.create(
            employee_id='EMP016',
            user=self.employee2,
            full_name='Alice Wonder',
            email='emp2@arcofintech.com',
            department=self.dept_dev,
            job_title='Software Engineer',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )

        # Related modules for cross-linking
        self.ticket_cat = TicketCategory.objects.create(name='Software & Tools')
        self.ticket = Ticket.objects.create(
            ticket_number='IT-2026-0040',
            requester=self.employee1,
            created_by=self.employee1,
            category=self.ticket_cat,
            subject='VPN technical config',
            description='Config issue for VPN',
            priority=TicketPriority.MEDIUM,
        )



        self.asset_type = AssetType.objects.create(name='Monitor')
        self.asset = Asset.objects.create(
            asset_tag='ARCO-MON-001',
            asset_type=self.asset_type,
            name='Dell UltraSharp Monitor',
            manufacturer='Dell',
            model='UltraSharp U2723QE',
            serial_number='SN-DELL-9988',
            status=AssetStatus.AVAILABLE,
            condition=AssetCondition.NEW,
        )


        self.software = Software.objects.create(
            software_id='SW-0005',
            name='VS Code',
            category=SoftwareCategory.DEVELOPMENT,
            license_type=LicenseType.OPEN_SOURCE,
            status=SoftwareStatus.ACTIVE,
            total_licenses=100,
        )



        self.procurement = ProcurementRequest.objects.create(
            request_id='PR-2026-0010',
            requester=self.it_admin,
            department=self.dept_it,
            request_type=ProcurementType.HARDWARE,
            item_name='4K Monitor 27 inch',
            quantity=1,
            estimated_unit_cost=1500,
            estimated_total_cost=1500,
            business_justification='Required for developer workstation',
        )

    # ──────────────────────────────────────────────
    # 1. CREATE & READ
    # ──────────────────────────────────────────────
    def test_employee_can_create_service_request(self):
        self.client.force_authenticate(user=self.employee1)
        data = {
            'request_type': RequestType.SOFTWARE_ACCESS,
            'subject': 'Need VS Code',
            'description': 'I need VS Code for development work.',
            'priority': RequestPriority.MEDIUM,
            'required_by_date': (timezone.now() + timedelta(days=2)).date().isoformat(),
            'business_justification': 'Daily coding tasks',
        }
        res = self.client.post('/api/v1/service-requests/', data, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['request_id'].startswith('SR-'))
        self.assertEqual(res.data['status'], RequestStatus.SUBMITTED)
        self.assertEqual(res.data['requester']['email'], self.employee1.email)
        self.assertEqual(res.data['requested_for']['id'], self.emp_profile1.id)

        # Verify audit log & notifications
        audit = AuditLog.objects.filter(target_id=res.data['request_id']).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.action, 'Service Request Created')

        # Requester got notification
        emp_notif = Notification.objects.filter(recipient=self.employee1, title__icontains=res.data['request_id']).first()
        self.assertIsNotNone(emp_notif)

        # IT Admins got notification
        admin_notif = Notification.objects.filter(recipient=self.it_admin, title__icontains=res.data['request_id']).first()
        self.assertIsNotNone(admin_notif)

    def test_employee_sees_only_own_requests(self):
        sr1 = ServiceRequest.objects.create(
            requester=self.employee1,
            requested_for=self.emp_profile1,
            subject='Request from Kevin',
            description='Test 1',
        )
        sr2 = ServiceRequest.objects.create(
            requester=self.employee2,
            requested_for=self.emp_profile2,
            subject='Request from Alice',
            description='Test 2',
        )

        self.client.force_authenticate(user=self.employee1)
        res = self.client.get('/api/v1/service-requests/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        results = res.data['results']
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['request_id'], sr1.request_id)

        # Kevin cannot access Alice's request directly
        res_detail = self.client.get(f'/api/v1/service-requests/{sr2.id}/')
        self.assertEqual(res_detail.status_code, status.HTTP_404_NOT_FOUND)

    def test_it_staff_sees_all_requests(self):
        ServiceRequest.objects.create(requester=self.employee1, subject='R1', description='D1')
        ServiceRequest.objects.create(requester=self.employee2, subject='R2', description='D2')

        self.client.force_authenticate(user=self.it_support)
        res = self.client.get('/api/v1/service-requests/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 2)

    # ──────────────────────────────────────────────
    # 2. APPROVAL WORKFLOW
    # ──────────────────────────────────────────────
    def test_it_admin_can_approve_request(self):
        sr = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Need VS Code',
            description='Dev tool',
            status=RequestStatus.SUBMITTED,
        )
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/service-requests/{sr.id}/approve/', {'comment': 'Approved standard tool'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        sr.refresh_from_db()
        self.assertEqual(sr.status, RequestStatus.APPROVED)
        self.assertEqual(sr.approved_by, self.it_admin)
        self.assertEqual(sr.approval_comment, 'Approved standard tool')
        self.assertIsNotNone(sr.approved_date)

        # Requester notified
        notif = Notification.objects.filter(recipient=self.employee1, title__icontains='Approved').first()
        self.assertIsNotNone(notif)

    def test_employee_and_it_support_cannot_approve(self):
        sr = ServiceRequest.objects.create(requester=self.employee1, subject='Test', description='Test')
        
        # Employee
        self.client.force_authenticate(user=self.employee1)
        res1 = self.client.post(f'/api/v1/service-requests/{sr.id}/approve/')
        self.assertEqual(res1.status_code, status.HTTP_403_FORBIDDEN)

        # IT Support
        self.client.force_authenticate(user=self.it_support)
        res2 = self.client.post(f'/api/v1/service-requests/{sr.id}/approve/')
        self.assertEqual(res2.status_code, status.HTTP_403_FORBIDDEN)

    def test_it_admin_can_reject_request_with_reason(self):
        sr = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Expensive Peripheral',
            description='Need gaming mouse',
            status=RequestStatus.SUBMITTED,
        )
        self.client.force_authenticate(user=self.it_admin)

        # Reject without reason fails
        res_fail = self.client.post(f'/api/v1/service-requests/{sr.id}/reject/', {'reason': ''}, format='json')
        self.assertEqual(res_fail.status_code, status.HTTP_400_BAD_REQUEST)

        # Reject with reason
        res = self.client.post(f'/api/v1/service-requests/{sr.id}/reject/', {'reason': 'Non-standard device'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        sr.refresh_from_db()
        self.assertEqual(sr.status, RequestStatus.REJECTED)
        self.assertEqual(sr.rejection_reason, 'Non-standard device')

        notif = Notification.objects.filter(recipient=self.employee1, title__icontains='Rejected').first()
        self.assertIsNotNone(notif)

    # ──────────────────────────────────────────────
    # 3. ASSIGNMENT WORKFLOW
    # ──────────────────────────────────────────────
    def test_it_admin_can_assign_to_it_support(self):
        sr = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Need VS Code',
            description='Dev tool',
            status=RequestStatus.APPROVED,
        )
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/service-requests/{sr.id}/assign/', {'assigned_to': self.it_support.id}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        sr.refresh_from_db()
        self.assertEqual(sr.assigned_to, self.it_support)
        self.assertEqual(sr.status, RequestStatus.IN_PROGRESS)

        # Verify notifications
        tech_notif = Notification.objects.filter(recipient=self.it_support, title__icontains='Assigned').first()
        self.assertIsNotNone(tech_notif)

    def test_cannot_assign_to_non_it_staff(self):
        sr = ServiceRequest.objects.create(requester=self.employee1, subject='Test', description='Test')
        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/service-requests/{sr.id}/assign/', {'assigned_to': self.employee2.id}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    # ──────────────────────────────────────────────
    # 4. IT SUPPORT & STATUS TRANSITIONS
    # ──────────────────────────────────────────────
    def test_waiting_for_user_and_employee_response(self):
        sr = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Need VPN',
            description='Remote work',
            status=RequestStatus.IN_PROGRESS,
            assigned_to=self.it_support,
        )

        # Technician requests more information
        self.client.force_authenticate(user=self.it_support)
        res1 = self.client.post(f'/api/v1/service-requests/{sr.id}/status/', {'status': RequestStatus.WAITING_FOR_USER}, format='json')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        sr.refresh_from_db()
        self.assertEqual(sr.status, RequestStatus.WAITING_FOR_USER)

        # Requester notified
        notif = Notification.objects.filter(recipient=self.employee1, title__icontains='Action Required').first()
        self.assertIsNotNone(notif)

        # Employee responds
        self.client.force_authenticate(user=self.employee1)
        res2 = self.client.post(f'/api/v1/service-requests/{sr.id}/respond/', {'message': 'My static IP is 192.168.1.50'}, format='json')
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        sr.refresh_from_db()
        self.assertEqual(sr.status, RequestStatus.IN_PROGRESS)

        # Comment recorded
        comment = ServiceRequestComment.objects.filter(service_request=sr).first()
        self.assertEqual(comment.message, 'My static IP is 192.168.1.50')
        self.assertEqual(comment.comment_type, CommentType.PUBLIC)

        # Technician notified
        tech_notif = Notification.objects.filter(recipient=self.it_support, title__icontains='User Responded').first()
        self.assertIsNotNone(tech_notif)

    def test_complete_service_request(self):
        sr = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Need VS Code',
            description='Tool',
            status=RequestStatus.IN_PROGRESS,
            assigned_to=self.it_support,
        )
        self.client.force_authenticate(user=self.it_support)
        res = self.client.post(f'/api/v1/service-requests/{sr.id}/complete/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        sr.refresh_from_db()
        self.assertEqual(sr.status, RequestStatus.COMPLETED)
        self.assertEqual(sr.completed_by, self.it_support)
        self.assertIsNotNone(sr.completed_date)

        notif = Notification.objects.filter(recipient=self.employee1, title__icontains='Completed').first()
        self.assertIsNotNone(notif)

    # ──────────────────────────────────────────────
    # 5. CANCELLATION
    # ──────────────────────────────────────────────
    def test_employee_can_cancel_own_uncompleted_request(self):
        sr = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Need Wireless Mouse',
            description='Found my old one',
            status=RequestStatus.SUBMITTED,
        )
        self.client.force_authenticate(user=self.employee1)
        res = self.client.post(f'/api/v1/service-requests/{sr.id}/cancel/', {'reason': 'Found my old mouse'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        sr.refresh_from_db()
        self.assertEqual(sr.status, RequestStatus.CANCELLED)
        self.assertEqual(sr.cancellation_reason, 'Found my old mouse')

    def test_cannot_cancel_completed_request(self):
        sr = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Completed request',
            description='Done',
            status=RequestStatus.COMPLETED,
        )
        self.client.force_authenticate(user=self.employee1)
        res = self.client.post(f'/api/v1/service-requests/{sr.id}/cancel/')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    # ──────────────────────────────────────────────
    # 6. OVERDUE CALCULATION
    # ──────────────────────────────────────────────
    def test_overdue_property(self):
        past_date = (timezone.now() - timedelta(days=3)).date()
        future_date = (timezone.now() + timedelta(days=3)).date()

        sr_overdue = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Overdue request',
            description='Test',
            required_by_date=past_date,
            status=RequestStatus.IN_PROGRESS,
        )
        self.assertTrue(sr_overdue.is_overdue)

        sr_future = ServiceRequest.objects.create(
            requester=self.employee1,
            subject='Future request',
            description='Test',
            required_by_date=future_date,
            status=RequestStatus.IN_PROGRESS,
        )
        self.assertFalse(sr_future.is_overdue)

        # Completed requests are not overdue even if required date passed
        sr_overdue.status = RequestStatus.COMPLETED
        sr_overdue.save()
        self.assertFalse(sr_overdue.is_overdue)

    # ──────────────────────────────────────────────
    # 7. COMMENTS & INTERNAL NOTES
    # ──────────────────────────────────────────────
    def test_internal_notes_hidden_from_employees(self):
        sr = ServiceRequest.objects.create(requester=self.employee1, subject='Test', description='Test')
        ServiceRequestComment.objects.create(
            service_request=sr, author=self.it_support, comment_type=CommentType.INTERNAL, message='Secret tech note'
        )
        ServiceRequestComment.objects.create(
            service_request=sr, author=self.it_support, comment_type=CommentType.PUBLIC, message='Public update'
        )

        # Employee sees only public
        self.client.force_authenticate(user=self.employee1)
        res1 = self.client.get(f'/api/v1/service-requests/{sr.id}/comments/')
        self.assertEqual(len(res1.data), 1)
        self.assertEqual(res1.data[0]['message'], 'Public update')

        # IT Staff sees both
        self.client.force_authenticate(user=self.it_admin)
        res2 = self.client.get(f'/api/v1/service-requests/{sr.id}/comments/')
        self.assertEqual(len(res2.data), 2)

    def test_employee_cannot_post_internal_note(self):
        sr = ServiceRequest.objects.create(requester=self.employee1, subject='Test', description='Test')
        self.client.force_authenticate(user=self.employee1)
        res = self.client.post(
            f'/api/v1/service-requests/{sr.id}/comments/',
            {'message': 'Employee note', 'comment_type': 'internal'},
            format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        # Forced to public
        self.assertEqual(res.data['comment_type'], CommentType.PUBLIC)

    # ──────────────────────────────────────────────
    # 8. CROSS-MODULE FULFILLMENT LINKING
    # ──────────────────────────────────────────────
    def test_cross_module_linking(self):
        sr = ServiceRequest.objects.create(requester=self.employee1, subject='Hardware & Software', description='Fulfillment test')
        self.client.force_authenticate(user=self.it_admin)

        res = self.client.post(
            f'/api/v1/service-requests/{sr.id}/link/',
            {
                'ticket_id': self.ticket.id,
                'asset_id': self.asset.id,
                'software_id': self.software.id,
                'procurement_id': self.procurement.id,
            },
            format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        sr.refresh_from_db()
        self.assertEqual(sr.linked_ticket, self.ticket)
        self.assertEqual(sr.linked_asset, self.asset)
        self.assertEqual(sr.linked_software, self.software)
        self.assertEqual(sr.linked_procurement, self.procurement)

        # Detail view includes serialized linked objects
        res_detail = self.client.get(f'/api/v1/service-requests/{sr.id}/')
        self.assertEqual(res_detail.data['linked_ticket']['ticket_number'], 'IT-2026-0040')
        self.assertEqual(res_detail.data['linked_asset']['asset_tag'], 'ARCO-MON-001')
        self.assertEqual(res_detail.data['linked_software']['software_id'], 'SW-0005')
        self.assertEqual(res_detail.data['linked_procurement']['request_id'], 'PR-2026-0010')

    # ──────────────────────────────────────────────
    # 9. KPI STATS FOR SUMMARY CARDS
    # ──────────────────────────────────────────────
    def test_stats_endpoint(self):
        ServiceRequest.objects.create(requester=self.employee1, subject='S1', description='D1', status=RequestStatus.SUBMITTED)
        ServiceRequest.objects.create(requester=self.employee1, subject='S2', description='D2', status=RequestStatus.UNDER_REVIEW)
        ServiceRequest.objects.create(requester=self.employee1, subject='S3', description='D3', status=RequestStatus.IN_PROGRESS)
        ServiceRequest.objects.create(requester=self.employee1, subject='S4', description='D4', status=RequestStatus.WAITING_FOR_USER)
        ServiceRequest.objects.create(requester=self.employee1, subject='S5', description='D5', status=RequestStatus.COMPLETED)
        ServiceRequest.objects.create(
            requester=self.employee1,
            subject='S6',
            description='D6',
            status=RequestStatus.IN_PROGRESS,
            required_by_date=(timezone.now() - timedelta(days=2)).date(),
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.get('/api/v1/service-requests/stats/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['total'], 6)
        self.assertEqual(res.data['submitted'], 1)
        self.assertEqual(res.data['pending_approval'], 1)
        self.assertEqual(res.data['in_progress'], 2)
        self.assertEqual(res.data['waiting_for_user'], 1)
        self.assertEqual(res.data['completed'], 1)
        self.assertEqual(res.data['overdue'], 1)
