import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'arco_hub.settings')

import django
django.setup()

from django.db import transaction
from django.utils import timezone
from apps.accounts.models import User
from apps.employees.models import Employee, Department
from apps.assets.models import Asset
from apps.tickets.models import (
    Ticket,
    TicketCategory,
    TicketSubcategory,
    TicketComment,
    TicketHistory,
    Priority,
    TicketStatus,
)
from apps.core.services import record_audit, create_notification

TICKETS_DATA = [
    {
        'ticket_number': 'IT-2026-0001',
        'requester_email': 'a.sayyed@arcofintech.com',
        'assignee_email': 's.salman@arcofintech.com',
        'asset_tag': 'LAP-001',
        'category_name': 'Hardware',
        'subcategory_name': 'Laptop',
        'priority': Priority.HIGH,
        'status': TicketStatus.IN_PROGRESS,
        'subject': 'Laptop battery draining rapidly and unexpected shutdown on battery power',
        'description': 'My Dell Latitude 3440 (LAP-001) battery health indicator reports degraded capacity. It shuts down immediately after unplugging the AC adapter even when showing 80% charge. Requesting diagnostic check or battery replacement.',
        'hours_ago': 28,
        'comments': [
            {
                'author_email': 's.salman@arcofintech.com',
                'comment_type': 'public',
                'message': 'Hello Abdul Rahim, I have logged this with our hardware support. Please bring your laptop to the IT room tomorrow morning between 10:00 AM and 11:00 AM for battery diagnostics.',
                'hours_ago': 24,
            },
            {
                'author_email': 's.salman@arcofintech.com',
                'comment_type': 'internal',
                'message': 'Checked Dell warranty details for Service Tag 7JKQ6Z3. Laptop is covered under OEM warranty until Oct 2026. If cell degraded, Dell on-site technician can dispatch replacement battery.',
                'hours_ago': 22,
            }
        ]
    },
    {
        'ticket_number': 'IT-2026-0002',
        'requester_email': 'm.vanipenta@arcofintech.com',
        'assignee_email': 's.salman@arcofintech.com',
        'asset_tag': 'LAP-002',
        'category_name': 'Network',
        'subcategory_name': 'VPN',
        'priority': Priority.MEDIUM,
        'status': TicketStatus.RESOLVED,
        'subject': 'VPN configuration and multi-factor authentication setup for Dubai office network',
        'description': 'Need remote VPN tunnel configured on my workstation laptop (LAP-002) for accessing internal operations dashboards during off-site audits.',
        'hours_ago': 72,
        'resolution_summary': 'FortiClient SSL VPN configured with MFA token authentication. Verified connectivity to internal operations server.',
        'comments': [
            {
                'author_email': 's.salman@arcofintech.com',
                'comment_type': 'public',
                'message': 'VPN profile deployed and push authentication verified on your mobile device. You can now connect securely from remote locations.',
                'hours_ago': 48,
            }
        ]
    },
    {
        'ticket_number': 'IT-2026-0003',
        'requester_email': 's.shaik@arcofintech.com',
        'assignee_email': 's.salman@arcofintech.com',
        'asset_tag': 'MON-004',
        'category_name': 'Hardware',
        'subcategory_name': 'Monitor',
        'priority': Priority.MEDIUM,
        'status': TicketStatus.OPEN,
        'subject': 'Secondary monitor screen intermittent flickering when connected via HDMI',
        'description': 'My workstation monitor (MON-004) keeps going black for 1-2 seconds intermittently during testing sessions. Tried reseating the HDMI cable, issue persists.',
        'hours_ago': 14,
        'comments': [
            {
                'author_email': 's.salman@arcofintech.com',
                'comment_type': 'public',
                'message': 'Hi Sabiya, will bring a replacement 4K HDMI cable to your desk shortly to isolate if it is a cable or display port issue.',
                'hours_ago': 10,
            }
        ]
    },
    {
        'ticket_number': 'IT-2026-0004',
        'requester_email': 's.sundaray@arcofintech.com',
        'assignee_email': 's.salman@arcofintech.com',
        'asset_tag': 'LAP-009',
        'category_name': 'Software',
        'subcategory_name': 'Installation',
        'priority': Priority.MEDIUM,
        'status': TicketStatus.IN_PROGRESS,
        'subject': 'Node.js build environment & Docker Desktop configuration assistance',
        'description': 'Encountering WSL2 backend virtualization error when running Docker containers for the new frontend test suite on LAP-009. Requesting admin credentials/configuration for Hyper-V settings.',
        'hours_ago': 8,
        'comments': [
            {
                'author_email': 's.salman@arcofintech.com',
                'comment_type': 'public',
                'message': 'Enabling nested virtualization in BIOS and updating WSL2 kernel now.',
                'hours_ago': 5,
            }
        ]
    },
    {
        'ticket_number': 'IT-2026-0005',
        'requester_email': 'praizy@arcofintech.com',
        'assignee_email': 's.salman@arcofintech.com',
        'asset_tag': 'LAP-021',
        'category_name': 'Access / Permissions',
        'subcategory_name': 'New Access',
        'priority': Priority.LOW,
        'status': TicketStatus.NEW,
        'subject': 'Request access to Operations team shared inbox (ops@arcofintech.com)',
        'description': 'Please grant send-on-behalf and read access to the central operations mailbox for coordinating customer service schedules.',
        'hours_ago': 3,
        'comments': []
    },
    {
        'ticket_number': 'IT-2026-0006',
        'requester_email': 'harshith@arcofintech.com',
        'assignee_email': 's.salman@arcofintech.com',
        'asset_tag': 'KEY-020',
        'category_name': 'Hardware',
        'subcategory_name': 'Keyboard',
        'priority': Priority.LOW,
        'status': TicketStatus.WAITING_FOR_USER,
        'subject': 'Spacebar and Enter key sticking on external USB keyboard',
        'description': 'The spacebar on external keyboard (KEY-020) is sticking down during typing. Requesting replacement keyboard from inventory.',
        'hours_ago': 18,
        'comments': [
            {
                'author_email': 's.salman@arcofintech.com',
                'comment_type': 'public',
                'message': 'Hi Harshith, a brand new Dell Multimedia Keyboard (KEY-021) is packaged and ready at the IT Support desk for pickup at your convenience.',
                'hours_ago': 12,
            }
        ]
    },
    {
        'ticket_number': 'IT-2026-0007',
        'requester_email': 'k.kumar@arcofintech.com',
        'assignee_email': 'syedsalman0583@gmail.com',
        'asset_tag': 'LAP-015',
        'category_name': 'Security',
        'subcategory_name': 'Phishing Email',
        'priority': Priority.CRITICAL,
        'status': TicketStatus.CLOSED,
        'subject': 'Suspicious vendor invoice email received with macro-enabled attachment',
        'description': 'Received unexpected email from billing@fake-vendor-portal.com with invoice.xlsm attachment. Header forwarded for security inspection.',
        'hours_ago': 96,
        'resolution_summary': 'Sender domain blacklisted at mail gateway. Endpoint antivirus scanned LAP-015 with zero detections.',
        'comments': [
            {
                'author_email': 'syedsalman0583@gmail.com',
                'comment_type': 'public',
                'message': 'Thank you for reporting Krishna. The sender domain has been blocked across the organization.',
                'hours_ago': 90,
            }
        ]
    },
    {
        'ticket_number': 'IT-2026-0008',
        'requester_email': 'p.sowjanya@arcofintech.com',
        'assignee_email': 's.salman@arcofintech.com',
        'asset_tag': 'LAP-016',
        'category_name': 'Microsoft 365',
        'subcategory_name': 'OneDrive',
        'priority': Priority.MEDIUM,
        'status': TicketStatus.OPEN,
        'subject': 'OneDrive sync error on operations reporting folder (Error code 0x8004de40)',
        'description': 'OneDrive client paused syncing on workstation laptop (LAP-016) with error 0x8004de40. Need help unblocking sync.',
        'hours_ago': 6,
        'comments': [
            {
                'author_email': 's.salman@arcofintech.com',
                'comment_type': 'public',
                'message': 'Hi Sowjanya, this is usually a cached credential issue. I will initiate a remote reset of the Microsoft 365 token.',
                'hours_ago': 2,
            }
        ]
    }
]

def seed_tickets():
    print("=" * 60)
    print("ARCO WORKPLACE — REAL EMPLOYEE TICKETS SEEDING")
    print("=" * 60)

    now = timezone.now()

    with transaction.atomic():
        # Clear existing tickets
        TicketHistory.objects.all().delete()
        TicketComment.objects.all().delete()
        Ticket.objects.all().delete()

        created_count = 0

        for t_data in TICKETS_DATA:
            requester = User.objects.filter(email=t_data['requester_email']).first()
            if not requester:
                print(f"Warning: Requester {t_data['requester_email']} not found, skipping.")
                continue

            assignee = User.objects.filter(email=t_data['assignee_email']).first()
            asset = Asset.objects.filter(asset_tag=t_data['asset_tag']).first()
            cat = TicketCategory.objects.filter(name=t_data['category_name']).first()
            subcat = TicketSubcategory.objects.filter(category=cat, name=t_data['subcategory_name']).first() if cat else None
            dept = getattr(requester, 'employee_profile', None).department if hasattr(requester, 'employee_profile') and requester.employee_profile else None

            created_time = now - timedelta(hours=t_data['hours_ago'])

            ticket = Ticket.objects.create(
                ticket_number=t_data['ticket_number'],
                subject=t_data['subject'],
                description=t_data['description'],
                requester=requester,
                department=dept,
                category=cat,
                subcategory=subcat,
                assigned_to=assignee,
                asset=asset,
                priority=t_data['priority'],
                status=t_data['status'],
                resolution_summary=t_data.get('resolution_summary', ''),
                created_by=requester,
                updated_by=assignee or requester,
            )

            # Update timestamp manually
            Ticket.objects.filter(pk=ticket.pk).update(
                created_at=created_time,
                updated_at=created_time + timedelta(hours=1),
                resolved_at=created_time + timedelta(hours=20) if t_data['status'] in [TicketStatus.RESOLVED, TicketStatus.CLOSED] else None,
                closed_at=created_time + timedelta(hours=24) if t_data['status'] == TicketStatus.CLOSED else None,
            )

            # Ticket History
            TicketHistory.objects.create(
                ticket=ticket,
                action='created',
                actor=requester,
                field_name='status',
                new_value=TicketStatus.NEW,
                note='Ticket submitted via employee portal',
            )

            if assignee:
                TicketHistory.objects.create(
                    ticket=ticket,
                    action='assigned',
                    actor=assignee,
                    field_name='assigned_to',
                    new_value=assignee.full_name,
                    note=f'Assigned to {assignee.full_name}',
                )

            # Comments
            for c in t_data.get('comments', []):
                author = User.objects.filter(email=c['author_email']).first()
                if author:
                    comment = TicketComment.objects.create(
                        ticket=ticket,
                        author=author,
                        comment_type=c['comment_type'],
                        message=c['message'],
                    )
                    c_time = now - timedelta(hours=c['hours_ago'])
                    TicketComment.objects.filter(pk=comment.pk).update(
                        created_at=c_time,
                        updated_at=c_time,
                    )

            created_count += 1
            print(f"Created ticket: {ticket.ticket_number} - {ticket.subject[:50]}... (Requester: {requester.email})")

    print(f"\nSuccessfully seeded {created_count} tickets!")

if __name__ == '__main__':
    seed_tickets()
