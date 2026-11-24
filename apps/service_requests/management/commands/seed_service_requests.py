from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.accounts.models import User, Role
from apps.employees.models import Employee
from apps.service_requests.models import (
    ServiceRequest,
    ServiceRequestComment,
    RequestType,
    RequestPriority,
    RequestStatus,
    CommentType,
)


class Command(BaseCommand):
    help = 'Seeds initial realistic service requests for testing'

    def handle(self, *args, **options):
        self.stdout.write('Seeding service requests...')

        admin = User.objects.filter(role=Role.IT_ADMIN).first()
        support = User.objects.filter(role=Role.IT_SUPPORT).first()
        emp1 = User.objects.filter(email='employee@arcofintech.com').first()
        emp2 = User.objects.filter(email='employee2@arcofintech.com').first() or User.objects.filter(role=Role.EMPLOYEE).exclude(id=emp1.id if emp1 else 0).first()

        if not emp1 or not admin:
            self.stdout.write(self.style.ERROR('Please run seed_data first to create demo users.'))
            return

        today = timezone.now().date()

        # 1. In Progress
        sr1, created1 = ServiceRequest.objects.get_or_create(
            request_id='SR-2026-0001',
            defaults={
                'requester': emp1,
                'requested_for': getattr(emp1, 'employee_profile', None),
                'department': getattr(getattr(emp1, 'employee_profile', None), 'department', None),
                'request_type': RequestType.SOFTWARE_ACCESS,
                'subject': 'Docker Desktop & Postman Pro License',
                'description': 'Need local containerization and API testing environment for backend microservices development.',
                'priority': RequestPriority.MEDIUM,
                'business_justification': 'Required for daily engineering sprint deliverables.',
                'required_by_date': today + timedelta(days=5),
                'status': RequestStatus.IN_PROGRESS,
                'assigned_to': support,
                'assigned_date': timezone.now() - timedelta(days=1),
                'approval_required': True,
                'approved_by': admin,
                'approved_date': timezone.now() - timedelta(days=1),
                'approval_comment': 'Standard engineering software stack approved.',
            }
        )
        if created1:
            ServiceRequestComment.objects.create(
                service_request=sr1,
                author=support,
                comment_type=CommentType.PUBLIC,
                message='Assigned license seat in Postman enterprise workspace. Sending setup instructions.',
            )
            ServiceRequestComment.objects.create(
                service_request=sr1,
                author=support,
                comment_type=CommentType.INTERNAL,
                message='Note to team: Checked available seats, we have 4 remaining in the annual plan.',
            )
            self.stdout.write(self.style.SUCCESS(f'✓ Created {sr1.request_id}'))

        # 2. Pending Approval
        target_emp2 = emp2 or emp1
        sr2, created2 = ServiceRequest.objects.get_or_create(
            request_id='SR-2026-0002',
            defaults={
                'requester': target_emp2,
                'requested_for': getattr(target_emp2, 'employee_profile', None),
                'department': getattr(getattr(target_emp2, 'employee_profile', None), 'department', None),
                'request_type': RequestType.HARDWARE_REQUEST,
                'subject': 'Secondary 27-inch 4K Monitor for Workstation',
                'description': 'Requesting secondary monitor to improve productivity with multi-window code reviews and live logs.',
                'priority': RequestPriority.HIGH,
                'business_justification': 'CTO pre-approved ergonomic dual-display setup for development team.',
                'required_by_date': today + timedelta(days=7),
                'status': RequestStatus.PENDING_APPROVAL,
                'approval_required': True,
            }
        )
        if created2:
            self.stdout.write(self.style.SUCCESS(f'✓ Created {sr2.request_id}'))

        # 3. Waiting for User
        sr3, created3 = ServiceRequest.objects.get_or_create(
            request_id='SR-2026-0003',
            defaults={
                'requester': emp1,
                'requested_for': getattr(emp1, 'employee_profile', None),
                'department': getattr(getattr(emp1, 'employee_profile', None), 'department', None),
                'request_type': RequestType.VPN_REQUEST,
                'subject': 'Remote Access VPN & Certificate for Dubai Data Center',
                'description': 'Require secure remote access to staging environment servers during on-call rotation.',
                'priority': RequestPriority.HIGH,
                'business_justification': 'Critical for weekend deployment and incident response.',
                'required_by_date': today + timedelta(days=2),
                'status': RequestStatus.WAITING_FOR_USER,
                'assigned_to': admin,
                'assigned_date': timezone.now() - timedelta(days=2),
            }
        )
        if created3:
            ServiceRequestComment.objects.create(
                service_request=sr3,
                author=admin,
                comment_type=CommentType.PUBLIC,
                message='Please provide your static home ISP IP address so we can whitelist it in the Fortinet perimeter firewall.',
            )
            self.stdout.write(self.style.SUCCESS(f'✓ Created {sr3.request_id}'))

        # 4. Completed
        sr4, created4 = ServiceRequest.objects.get_or_create(
            request_id='SR-2026-0004',
            defaults={
                'requester': target_emp2,
                'requested_for': getattr(target_emp2, 'employee_profile', None),
                'department': getattr(getattr(target_emp2, 'employee_profile', None), 'department', None),
                'request_type': RequestType.PERIPHERAL_REQUEST,
                'subject': 'Ergonomic Wireless Keyboard & Mouse Combo',
                'description': 'Current mechanical keyboard has intermittent key chatter and wireless mouse scroll wheel is failing.',
                'priority': RequestPriority.LOW,
                'status': RequestStatus.COMPLETED,
                'assigned_to': support,
                'assigned_date': timezone.now() - timedelta(days=4),
                'completed_by': support,
                'completed_date': timezone.now() - timedelta(days=1),
            }
        )
        if created4:
            self.stdout.write(self.style.SUCCESS(f'✓ Created {sr4.request_id}'))

        # 5. Submitted / New
        sr5, created5 = ServiceRequest.objects.get_or_create(
            request_id='SR-2026-0005',
            defaults={
                'requester': emp1,
                'requested_for': getattr(emp1, 'employee_profile', None),
                'department': getattr(getattr(emp1, 'employee_profile', None), 'department', None),
                'request_type': RequestType.ACCOUNT_PERMISSION,
                'subject': 'GitHub Organization Access for Mobile App Repositories',
                'description': 'Transferred to mobile app sprint for the next 4 weeks. Need write permissions on mobile repositories.',
                'priority': RequestPriority.MEDIUM,
                'business_justification': 'Sprint assignment under engineering roadmap.',
                'required_by_date': today + timedelta(days=3),
                'status': RequestStatus.SUBMITTED,
            }
        )
        if created5:
            self.stdout.write(self.style.SUCCESS(f'✓ Created {sr5.request_id}'))

        # 6. Overdue Request
        sr6, created6 = ServiceRequest.objects.get_or_create(
            request_id='SR-2026-0006',
            defaults={
                'requester': target_emp2,
                'requested_for': getattr(target_emp2, 'employee_profile', None),
                'department': getattr(getattr(target_emp2, 'employee_profile', None), 'department', None),
                'request_type': RequestType.EQUIPMENT_REPLACEMENT,
                'subject': 'Laptop Battery Replacement & Power Adapter',
                'description': 'MacBook Pro battery health has degraded below 70%, diagnostic tool recommends immediate service.',
                'priority': RequestPriority.URGENT,
                'business_justification': 'Work machine shuts down unexpectedly without AC power.',
                'required_by_date': today - timedelta(days=2),  # Past date: OVERDUE!
                'status': RequestStatus.IN_PROGRESS,
                'assigned_to': support,
                'assigned_date': timezone.now() - timedelta(days=3),
            }
        )
        if created6:
            self.stdout.write(self.style.SUCCESS(f'✓ Created {sr6.request_id} (Overdue test request)'))

        self.stdout.write(self.style.SUCCESS('Finished seeding service requests successfully!'))
