"""
Management command: seed_tickets
Creates realistic demo ticket data with varied categories, priorities, statuses.
Idempotent — safe to run multiple times.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User, Role
from apps.employees.models import Department
from apps.tickets.models import (
    TicketCategory, TicketSubcategory, Ticket,
    TicketComment, TicketStatus, Priority, CommentType,
)
from apps.tickets.services import (
    record_ticket_created, record_status_change,
    record_assignment, record_resolved, record_closed,
)


CATEGORIES_DATA = [
    ('Hardware', ['Laptop', 'Monitor', 'Keyboard', 'Mouse', 'Docking Station']),
    ('Software', ['Installation', 'Error / Crash', 'License', 'Update']),
    ('Network', ['Wi-Fi', 'Internet', 'VPN', 'Cable']),
    ('Email', ['Cannot Send', 'Cannot Receive', 'Configuration', 'Spam']),
    ('Microsoft 365', ['Word', 'Excel', 'Teams', 'OneDrive', 'SharePoint']),
    ('Access / Permissions', ['New Access', 'Remove Access', 'Password Reset', 'Account Locked']),
    ('Printer', ['Not Printing', 'Paper Jam', 'Driver Issue', 'Network Printer']),
    ('Security', ['Virus / Malware', 'Phishing Email', 'Data Breach', 'USB Policy']),
    ('New Employee Setup', ['Account Creation', 'Equipment', 'Email Setup', 'Access']),
    ('Employee Exit', ['Account Deactivation', 'Equipment Return', 'Data Backup']),
    ('Other', []),
]

TICKETS_DATA = [
    {
        'subject': 'Laptop cannot connect to office Wi-Fi',
        'description': 'My laptop suddenly stopped connecting to the office Wi-Fi network after the latest Windows update. It shows "No internet" even though other devices work fine on the same network.',
        'category': 'Network', 'subcategory': 'Wi-Fi',
        'priority': 'high', 'status': 'in_progress',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'support@arcofintech.com',
        'comments': [
            ('public', 'employee@arcofintech.com', 'I tried restarting but still no connection.'),
            ('public', 'support@arcofintech.com', 'Hi! Could you tell me which Windows update installed recently?'),
            ('internal', 'support@arcofintech.com', 'Likely KB5028185 causing Wi-Fi driver conflict. Will push driver update remotely.'),
            ('public', 'employee@arcofintech.com', 'The update was KB5028185 from yesterday.'),
        ],
    },
    {
        'subject': 'Cannot access Microsoft Teams — licence error',
        'description': 'When I open Teams, I get "Your account does not have a Teams licence." I was able to use it last week without any issues.',
        'category': 'Microsoft 365', 'subcategory': 'Teams',
        'priority': 'medium', 'status': 'resolved',
        'requester_email': 'itadmin@arcofintech.com',
        'assigned_email': 'itadmin@arcofintech.com',
        'resolution': 'Reassigned the Microsoft 365 Business Standard licence via the admin portal. User should now have full Teams access.',
        'comments': [
            ('public', 'itadmin@arcofintech.com', 'Checking the M365 admin centre.'),
            ('internal', 'itadmin@arcofintech.com', 'Licence was accidentally removed during bulk reassignment.'),
            ('public', 'itadmin@arcofintech.com', 'Fixed! Please log out and log back into Teams.'),
        ],
    },
    {
        'subject': 'New employee setup — Sarah Chen, Finance',
        'description': 'Please set up a new Windows account, M365 email, and access permissions for Sarah Chen joining the Finance department on 1 September 2026.',
        'category': 'New Employee Setup', 'subcategory': 'Account Creation',
        'priority': 'high', 'status': 'open',
        'requester_email': 'itadmin@arcofintech.com',
        'assigned_email': 'itadmin@arcofintech.com',
        'comments': [
            ('internal', 'itadmin@arcofintech.com', 'Account creation checklist started. Waiting for IT Security approval for Finance system access.'),
        ],
    },
    {
        'subject': 'Printer on 2nd floor not printing',
        'description': 'The HP LaserJet on the 2nd floor shows as offline in Windows. I tried turning it off and on. Print jobs are stuck in the queue.',
        'category': 'Printer', 'subcategory': 'Network Printer',
        'priority': 'medium', 'status': 'waiting_for_user',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'support@arcofintech.com',
        'comments': [
            ('public', 'support@arcofintech.com', 'Please try clearing the print queue: Go to Services → Print Spooler → Restart.'),
            ('internal', 'support@arcofintech.com', 'May need to re-add the printer. Will check network config tomorrow.'),
        ],
    },
    {
        'subject': 'Request: Install Figma on design workstation',
        'description': 'I need Figma Desktop installed on my workstation for the upcoming product sprint. I can install via browser too, but desktop version would be better.',
        'category': 'Software', 'subcategory': 'Installation',
        'priority': 'low', 'status': 'closed',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'support@arcofintech.com',
        'resolution': 'Figma Desktop installed from the official website. User confirmed it works.',
        'comments': [
            ('public', 'support@arcofintech.com', 'Installed Figma Desktop 116.9.4. Please check and confirm.'),
            ('public', 'employee@arcofintech.com', 'Working perfectly, thank you!'),
        ],
    },
    {
        'subject': 'VPN disconnecting every 10 minutes',
        'description': 'The Cisco AnyConnect VPN keeps disconnecting approximately every 10 minutes while working from home. It reconnects automatically but interrupts video calls.',
        'category': 'Network', 'subcategory': 'VPN',
        'priority': 'high', 'status': 'in_progress',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'support@arcofintech.com',
        'comments': [
            ('public', 'support@arcofintech.com', 'This sounds like a session timeout configuration issue. Let me check the Cisco ASA settings.'),
            ('internal', 'support@arcofintech.com', 'Session timeout set to 600 seconds (10 min). Changing to 3600s. Also checking keep-alive packets.'),
            ('public', 'support@arcofintech.com', 'I have adjusted the VPN session timeout. Please test and let me know.'),
        ],
    },
    {
        'subject': 'Suspicious email received — possible phishing',
        'description': 'I received an email appearing to be from our CEO asking me to urgently transfer AED 50,000 to a new vendor. The email domain is "arcof1ntech.com" not our real domain. I did not click anything.',
        'category': 'Security', 'subcategory': 'Phishing Email',
        'priority': 'critical', 'status': 'resolved',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'itadmin@arcofintech.com',
        'resolution': 'Phishing email identified as a BEC (Business Email Compromise) attempt. Email quarantined. Sender domain blocked at M365 level. All staff alerted via company-wide email. Finance team briefed not to process any wire transfers without verbal confirmation.',
        'comments': [
            ('internal', 'itadmin@arcofintech.com', 'High severity incident. Engaging incident response protocol. Preserving email headers.'),
            ('public', 'itadmin@arcofintech.com', 'Thank you for reporting this immediately. Please do not click any links in that email. We are investigating.'),
            ('internal', 'itadmin@arcofintech.com', 'Email headers confirm spoofed sender. Domain typosquatting: arcof1ntech.com registered 3 days ago. Blocking at MX level.'),
            ('public', 'itadmin@arcofintech.com', 'Threat has been neutralised. We have sent a company-wide security alert. Well done for reporting promptly!'),
        ],
    },
    {
        'subject': 'Monitor flickering — display corruption',
        'description': 'My second monitor (Dell 27") has started flickering intermittently. The screen shows display corruption for 1–2 seconds then recovers. This happens about 5–6 times per hour.',
        'category': 'Hardware', 'subcategory': 'Monitor',
        'priority': 'medium', 'status': 'new',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': None,
    },
    {
        'subject': 'Password reset — account locked',
        'description': 'My Windows account was locked after entering the wrong password multiple times. Please reset it.',
        'category': 'Access / Permissions', 'subcategory': 'Account Locked',
        'priority': 'high', 'status': 'resolved',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'support@arcofintech.com',
        'resolution': 'Account unlocked and temporary password issued via secure channel. User has been advised to update password immediately.',
        'comments': [
            ('public', 'support@arcofintech.com', 'Account unlocked. Please check your mobile for the temporary password.'),
        ],
    },
    {
        'subject': 'Excel file not opening — corrupt file message',
        'description': 'I received a .xlsx file from a client and when I try to open it, Excel shows "The file is corrupt and cannot be opened." Other Excel files work fine.',
        'category': 'Microsoft 365', 'subcategory': 'Excel',
        'priority': 'medium', 'status': 'resolved',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'support@arcofintech.com',
        'resolution': 'Used Excel\'s built-in repair function (Open & Repair). File recovered successfully. Sent repaired copy to user. Also advised on requesting files in CSV format as a backup from the client.',
        'comments': [
            ('public', 'support@arcofintech.com', 'Please try: File → Open → Browse → select file → click arrow next to Open → Open and Repair.'),
            ('public', 'employee@arcofintech.com', 'Still not working. Can you access my screen?'),
            ('internal', 'support@arcofintech.com', 'File has OOXML corruption in shared strings table. Running repair via Python openpyxl.'),
        ],
    },
    {
        'subject': 'Keyboard not working after coffee spill',
        'description': 'I accidentally spilled coffee on my keyboard this morning. Some keys are now sticking and the spacebar is intermittently not working.',
        'category': 'Hardware', 'subcategory': 'Keyboard',
        'priority': 'medium', 'status': 'open',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'support@arcofintech.com',
        'comments': [
            ('public', 'support@arcofintech.com', 'Please stop using the keyboard immediately and let it dry. I will bring you a spare keyboard within the hour.'),
            ('internal', 'support@arcofintech.com', 'Physical replacement needed. Checking IT spare stock — we have 2 spare HP keyboards.'),
        ],
    },
    {
        'subject': 'Request: Dual monitor setup for new desk',
        'description': 'I have moved to a new desk and need an additional monitor and HDMI cable set up. My current laptop has one HDMI port.',
        'category': 'Hardware', 'subcategory': 'Monitor',
        'priority': 'low', 'status': 'new',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': None,
    },
    {
        'subject': 'OneDrive sync stopped — 0 KB/s',
        'description': 'OneDrive shows it is syncing but the transfer speed shows 0 KB/s. It has been stuck like this for 3 days. I have important documents that need to sync.',
        'category': 'Microsoft 365', 'subcategory': 'OneDrive',
        'priority': 'medium', 'status': 'waiting_for_vendor',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'itadmin@arcofintech.com',
        'comments': [
            ('public', 'itadmin@arcofintech.com', 'We have identified this as a Microsoft-side sync issue. Raised case #SRX001234 with Microsoft support. Monitoring their status page.'),
            ('internal', 'itadmin@arcofintech.com', 'MS Support confirmed this is a known issue in build 23.200.1001.0011. Fix rolling out in next week\'s update.'),
            ('public', 'itadmin@arcofintech.com', 'Microsoft has confirmed a fix is coming in next week\'s update. We are monitoring. Your files are safe.'),
        ],
    },
    {
        'subject': 'Employee exit — Ranjit Sharma departing 30 August',
        'description': 'Please process IT offboarding for Ranjit Sharma (Finance Analyst) who is leaving on 30 August 2026. Accounts to deactivate: Windows, M365, Slack, QuickBooks.',
        'category': 'Employee Exit', 'subcategory': 'Account Deactivation',
        'priority': 'high', 'status': 'closed',
        'requester_email': 'itadmin@arcofintech.com',
        'assigned_email': 'itadmin@arcofintech.com',
        'resolution': 'All accounts deactivated on 30 Aug 2026 at 17:00. Equipment (laptop + accessories) returned and logged in asset inventory. M365 mailbox converted to shared mailbox as per manager request. Data backup completed.',
        'comments': [
            ('internal', 'itadmin@arcofintech.com', 'Offboarding checklist: Windows AD ✓, M365 ✓, Slack ✓, QuickBooks ✓. Equipment collected by IT.'),
        ],
    },
    {
        'subject': 'Internet slow in meeting room B',
        'description': 'The internet connection in Meeting Room B is very slow (1–2 Mbps) compared to the rest of the office. Video calls keep buffering.',
        'category': 'Network', 'subcategory': 'Internet',
        'priority': 'medium', 'status': 'in_progress',
        'requester_email': 'employee@arcofintech.com',
        'assigned_email': 'support@arcofintech.com',
        'comments': [
            ('public', 'support@arcofintech.com', 'Running a bandwidth test on the access point in Meeting Room B.'),
            ('internal', 'support@arcofintech.com', 'AP showing 45% utilisation but only 2 clients. Possible channel congestion. Changing from channel 6 to channel 11.'),
        ],
    },
]


class Command(BaseCommand):
    help = 'Seeds demo ticket categories and tickets. Idempotent.'

    def handle(self, *args, **kwargs):
        self.stdout.write('Seeding ticket categories...')
        self._seed_categories()
        self.stdout.write('Seeding demo tickets...')
        self._seed_tickets()
        self.stdout.write(self.style.SUCCESS('Ticket seed complete.'))

    def _seed_categories(self):
        for cat_name, subcats in CATEGORIES_DATA:
            cat, _ = TicketCategory.objects.get_or_create(name=cat_name)
            for sub_name in subcats:
                TicketSubcategory.objects.get_or_create(category=cat, name=sub_name)

    def _seed_tickets(self):
        user_map = {u.email: u for u in User.objects.all()}
        cat_map = {c.name: c for c in TicketCategory.objects.all()}
        subcat_map = {(s.category.name, s.name): s for s in TicketSubcategory.objects.select_related('category')}

        for i, data in enumerate(TICKETS_DATA):
            if Ticket.objects.filter(subject=data['subject']).exists():
                self.stdout.write(f'  ↳ skip (exists): {data["subject"][:50]}')
                continue

            requester = user_map.get(data['requester_email'])
            assigned = user_map.get(data.get('assigned_email')) if data.get('assigned_email') else None
            category = cat_map.get(data.get('category'))
            subcategory = subcat_map.get((data.get('category'), data.get('subcategory')))

            # Stagger created_at for realistic ordering
            created_at = timezone.now() - timedelta(days=len(TICKETS_DATA) - i, hours=i * 3)

            ticket = Ticket(
                subject=data['subject'],
                description=data['description'],
                requester=requester,
                created_by=requester,
                updated_by=requester,
                category=category,
                subcategory=subcategory,
                priority=data['priority'],
                assigned_to=assigned,
            )
            # Don't call save() yet — we need to set created_at manually
            ticket.save()

            # Force created_at for demo realism
            Ticket.objects.filter(pk=ticket.pk).update(
                created_at=created_at,
                status=data['status'],
            )
            ticket.refresh_from_db()

            # Resolution
            if data.get('resolution'):
                ticket.resolution_summary = data['resolution']
                if data['status'] == 'resolved':
                    ticket.resolved_at = created_at + timedelta(hours=2)
                elif data['status'] == 'closed':
                    ticket.resolved_at = created_at + timedelta(hours=2)
                    ticket.closed_at = created_at + timedelta(hours=3)
                ticket.save(update_fields=['resolution_summary', 'resolved_at', 'closed_at'])

            # History
            actor = assigned or requester
            record_ticket_created(ticket, requester)

            if assigned:
                record_assignment(ticket, actor, None, assigned)

            if data['status'] not in ['new']:
                record_status_change(ticket, actor, 'new', data['status'])

            if data.get('resolution'):
                record_resolved(ticket, actor)

            if data['status'] == 'closed':
                record_closed(ticket, actor)

            # Comments
            for ctype, author_email, message in data.get('comments', []):
                author = user_map.get(author_email)
                if author:
                    TicketComment.objects.create(
                        ticket=ticket,
                        author=author,
                        comment_type=ctype,
                        message=message,
                    )

            self.stdout.write(f'  ✓ {ticket.ticket_number}: {data["subject"][:55]}')
