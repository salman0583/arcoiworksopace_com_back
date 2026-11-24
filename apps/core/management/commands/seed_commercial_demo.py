"""
Commercial Demo Data Seeder for ARCO Workplace SaaS Template
Seeds 100% fictional, high-quality sample data for marketplace demonstration (Envato / CodeCanyon).
Zero exposure of internal emails, employees, personal names, production records, or credentials.

SAFEGUARDS & LIMITS:
- Requires deliberate confirmation flag: --confirm-commercial-demo
- Requires explicit environment marker: COMMERCIAL_DEMO_ALLOWED=true
- Strictly verifies target database name matches 'arco_workplace_envato'
- Rejects known production databases (e.g. 'arco_it_hub') and DEBUG=False environments
- Strictly preserves existing administrators and user credentials
- Application-level safeguards cannot guarantee physical host/network isolation;
  external verification of MySQL credentials and database provenance is required.
"""
import os
import datetime
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee, EmployeeStatus
from apps.assets.models import (
    Asset, AssetType, AssetStatus, AssetCondition,
    AssetAssignmentHistory, AssetActivityLog, AssetCategory,
)
from apps.software.models import (
    Software, SoftwareAssignment, SoftwareHistory, SoftwareCategory,
    LicenseType, SoftwareStatus, AllocationScope,
)
from apps.vendors.models import (
    Vendor, VendorType, VendorStatus, VendorContact, ContactType,
    Contract, ContractType, ContractStatus, VendorHistory,
)
from apps.tickets.models import (
    Ticket, TicketCategory, TicketSubcategory, TicketComment,
    TicketAttachment, TicketHistory, TicketStatus, Priority, CommentType,
)
from apps.service_requests.models import (
    ServiceRequest, ServiceRequestComment,
    RequestType as SRType, RequestPriority as SRPriority, RequestStatus as SRStatus,
)
from apps.procurement.models import (
    ProcurementRequest, ProcurementReceivingLog,
    RequestType as PRType, ProcurementStatus as PRStatus, ProcurementPriority as PRPriority,
)
from apps.rewards.models import (
    EngagementProgram, RewardItem, RewardDistribution,
    ProgramType, ProgramStatus, RewardCategory,
)
from apps.expenses.models import (
    ExpenseCategory, ExpenseTransaction, CategoryType,
    TransactionType, TransactionStatus, PaymentMethod, RecordType,
    Reimbursement, ReimbursementItem, ReimbursementStatus,
)
from apps.core.models import AuditLog, Notification, CompanySetting


class Command(BaseCommand):
    help = (
        'Seeds clean, 100% fictional, cross-module demo data for commercial marketplace evaluation. '
        'Requires explicit authorization and environment markers.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--confirm-commercial-demo',
            action='store_true',
            help='Required explicit deliberate confirmation to authorize commercial demo seeding.',
        )
        parser.add_argument(
            '--clean-demo',
            action='store_true',
            help='Safely remove only prior synthetic demo records (matching demo prefixes) before seeding.',
        )
        parser.add_argument(
            '--authorized-db-name',
            type=str,
            default='arco_workplace_envato',
            help='Expected database target name for commercial evaluation (default: arco_workplace_envato).',
        )

    def handle(self, *args, **options):
        # ── 1. FAIL-CLOSED SAFEGUARDS ──────────────────────────────────────
        self.stdout.write(self.style.WARNING("=================================================="))
        self.stdout.write(self.style.WARNING("ARCO WORKPLACE — COMMERCIAL SAAS DEMO SEEDER"))
        self.stdout.write(self.style.WARNING("=================================================="))

        # Check 1: Deliberate CLI confirmation flag
        if not options.get('confirm_commercial_demo'):
            raise CommandError(
                "SAFETY ABORT: Refusing to seed demo data without deliberate confirmation.\n"
                "You must pass '--confirm-commercial-demo' to authorize seeding."
            )

        # Check 2: Separate environment variable marker
        demo_env_marker = os.environ.get('COMMERCIAL_DEMO_ALLOWED', '').strip().lower()
        if demo_env_marker not in ['true', '1', 'yes']:
            raise CommandError(
                "SAFETY ABORT: Environment variable 'COMMERCIAL_DEMO_ALLOWED=true' is not set.\n"
                "An explicit environment marker is required to prevent accidental execution."
            )

        # Check 3: Database target verification
        db_conf = settings.DATABASES.get('default', {})
        db_name = str(db_conf.get('NAME', '')).strip()
        db_host = str(db_conf.get('HOST', '127.0.0.1')).strip()
        db_port = str(db_conf.get('PORT', '3306')).strip()

        if not db_name:
            raise CommandError("SAFETY ABORT: Target database NAME is empty or undefined in settings.")

        # Hard refusal of known production databases
        PROD_NAMES = {'arco_it_hub', 'arco_workplace_prod', 'production', 'master', 'prod', 'arco_hub'}
        if db_name.lower() in PROD_NAMES:
            raise CommandError(
                f"SAFETY ABORT: Database '{db_name}' matches known production database identifier.\n"
                "Execution is strictly forbidden against production."
            )

        # Check against authorized target
        expected_db = options.get('authorized_db_name', 'arco_workplace_envato')
        if db_name != expected_db:
            raise CommandError(
                f"SAFETY ABORT: Configured database '{db_name}' does not match authorized commercial target '{expected_db}'.\n"
                "Execution halted to protect database integrity."
            )

        # Check 4: Production mode guard (DEBUG=False)
        if not getattr(settings, 'DEBUG', True):
            raise CommandError(
                "SAFETY ABORT: Application is running in production mode (DEBUG=False).\n"
                "Refusing to execute synthetic demo seeder."
            )

        # Report target context and safeguard limits
        self.stdout.write(f"Target Database : {db_name}")
        self.stdout.write(f"Target Host/Port: {db_host}:{db_port}")
        self.stdout.write(self.style.NOTICE(
            "Note: Application-level guards verify Django settings and local environment markers.\n"
            "External verification of MySQL user privileges and provenance is recommended."
        ))

        # ── 2. PRESERVE EXISTING ADMINISTRATORS & SESSIONS ─────────────────
        existing_superadmin = (
            User.objects.filter(is_superuser=True, is_active=True).first()
            or User.objects.filter(role=Role.SUPER_ADMIN, is_active=True).first()
        )
        if existing_superadmin:
            self.stdout.write(self.style.SUCCESS(
                f"✓ Identified existing administrator: {existing_superadmin.email} (ID: {existing_superadmin.id})\n"
                "  Zero modifications will be made to existing user credentials, passwords, or authentication state."
            ))
        else:
            self.stdout.write("  No pre-existing superuser found; demo operational accounts will be established.")

        with transaction.atomic():
            # ── 3. COMPANY BRANDING PROFILE ────────────────────────────────
            self.stdout.write("\n[1/11] Establishing corporate profile & branding...")
            company_setting = CompanySetting.get_settings()
            company_setting.company_name = "Apex Global Technologies"
            company_setting.tagline = "Enterprise Operations & Workplace Management Platform"
            company_setting.primary_color = "#2563EB"
            company_setting.company_email = "support@example.com"
            company_setting.phone_number = "+1 (555) 019-2834"
            company_setting.website = "https://workplace.example.com"
            company_setting.address = "100 Innovation Way, Suite 400, Tech City"
            company_setting.currency_symbol = "₹"
            company_setting.save()

            # ── 4. SAFE OPT-IN CLEANUP OF PRIOR DEMO RECORDS ONLY ──────────
            if options.get('clean_demo'):
                self.stdout.write("Purging ONLY prior synthetic demo records (matching demo prefixes)...")
                # Rewards
                RewardDistribution.objects.filter(distribution_id__startswith='DST-DEMO-').delete()
                RewardItem.objects.filter(item_id__startswith='RWD-DEMO-').delete()
                EngagementProgram.objects.filter(program_id__startswith='PRG-DEMO-').delete()
                # Expenses & Reimbursements
                ReimbursementItem.objects.filter(reimbursement__reimbursement_number__startswith='REIMB-DEMO-').delete()
                Reimbursement.objects.filter(reimbursement_number__startswith='REIMB-DEMO-').delete()
                ExpenseTransaction.objects.filter(voucher_number__startswith='VCH-DEMO-').delete()
                # Procurement
                ProcurementReceivingLog.objects.filter(procurement__request_id__startswith='PR-DEMO-').delete()
                ProcurementRequest.objects.filter(request_id__startswith='PR-DEMO-').delete()
                # Service Requests
                ServiceRequestComment.objects.filter(service_request__request_id__startswith='SR-DEMO-').delete()
                ServiceRequest.objects.filter(request_id__startswith='SR-DEMO-').delete()
                # Tickets
                TicketComment.objects.filter(ticket__ticket_number__startswith='INC-DEMO-').delete()
                TicketHistory.objects.filter(ticket__ticket_number__startswith='INC-DEMO-').delete()
                Ticket.objects.filter(ticket_number__startswith='INC-DEMO-').delete()
                # Software
                SoftwareAssignment.objects.filter(software__software_id__startswith='APEX-SW-').delete()
                SoftwareHistory.objects.filter(software__software_id__startswith='APEX-SW-').delete()
                Software.objects.filter(software_id__startswith='APEX-SW-').delete()
                # Assets
                AssetActivityLog.objects.filter(asset__asset_tag__startswith='APEX-').delete()
                AssetAssignmentHistory.objects.filter(asset__asset_tag__startswith='APEX-').delete()
                Asset.objects.filter(asset_tag__startswith='APEX-').delete()
                # Vendors
                VendorHistory.objects.filter(vendor__vendor_id__startswith='APEX-VND-').delete()
                Contract.objects.filter(vendor__vendor_id__startswith='APEX-VND-').delete()
                VendorContact.objects.filter(vendor__vendor_id__startswith='APEX-VND-').delete()
                Vendor.objects.filter(vendor_id__startswith='APEX-VND-').delete()
                # Demo Employees & Demo Users (strictly non-superuser and ending in @example.com)
                Employee.objects.filter(employee_id__startswith='EMP-APEX-').delete()
                User.objects.filter(email__endswith='@example.com', is_superuser=False).delete()
                # Notifications & Audit
                Notification.objects.filter(title__startswith='[Demo]').delete()
                AuditLog.objects.filter(target_id__startswith='DEMO-').delete()
                self.stdout.write(self.style.SUCCESS("✓ Prior synthetic records cleared cleanly."))

            # ── 5. MASTER DEPARTMENTS ──────────────────────────────────────
            self.stdout.write("[2/11] Seeding corporate departments...")
            dept_specs = [
                ('Information Technology', 'IT Engineering, Systems Infrastructure & Helpdesk'),
                ('Human Resources', 'People Operations, Recruitment & Talent Development'),
                ('Finance & Accounting', 'Corporate Finance, Payroll & Cash Flow Operations'),
                ('Executive Leadership', 'Corporate Governance, Strategy & Administration'),
                ('Product Engineering', 'Software Development, QA & Cloud Architecture'),
                ('Operations & Facilities', 'Workplace Logistics, Facilities & Office Supplies'),
            ]
            departments = {}
            for name, desc in dept_specs:
                dept, _ = Department.objects.get_or_create(name=name, defaults={'description': desc})
                departments[name] = dept

            # ── 6. ASSET TYPES & TICKET TAXONOMY ───────────────────────────
            self.stdout.write("[3/11] Seeding asset types and ticket taxonomy...")
            asset_type_specs = [
                ('Laptop', 'Corporate notebook workstations', 'laptop', AssetCategory.IT),
                ('Desktop', 'High-performance workstation computers', 'desktop', AssetCategory.IT),
                ('Monitor', 'Ultra-wide and 4K external displays', 'monitor', AssetCategory.IT),
                ('Peripherals', 'Keyboards, mice, and docks', 'keyboard', AssetCategory.IT),
                ('Networking', 'Routers, switches, and access points', 'wifi', AssetCategory.IT),
                ('Mobile Device', 'Company-issued smartphones and tablets', 'smartphone', AssetCategory.IT),
            ]
            asset_types = {}
            for name, desc, icon, cat in asset_type_specs:
                at, _ = AssetType.objects.get_or_create(
                    name=name,
                    defaults={'description': desc, 'icon': icon, 'default_category': cat, 'is_active': True}
                )
                asset_types[name] = at

            cat_specs = [
                ('Hardware', ['Laptop Issue', 'Monitor Fault', 'Peripheral Request', 'Docking Station']),
                ('Software & Tools', ['Access Request', 'Installation', 'License Renewal', 'App Crash']),
                ('Network & VPN', ['Wi-Fi Connectivity', 'VPN Gateway', 'Slow Speed', 'DNS Issue']),
                ('Email & Accounts', ['Password Reset', 'MFA Token Reset', 'Mailing List', 'Spam Quarantine']),
                ('Security & Compliance', ['Phishing Report', 'Device Encryption', 'Suspicious Activity']),
            ]
            categories = {}
            for cname, subs in cat_specs:
                cat, _ = TicketCategory.objects.get_or_create(name=cname, defaults={'description': f'{cname} issues'})
                categories[cname] = cat
                for sname in subs:
                    TicketSubcategory.objects.get_or_create(category=cat, name=sname)

            # ── 7. FICTIONAL DEMO PERSONAS & EMPLOYEES ─────────────────────
            self.stdout.write("[4/11] Establishing fictional personas & employee profiles...")
            # All demo accounts are strictly non-superuser with RFC 2606 @example.com domains.
            # Distinct individual passwords are used only upon creation; existing accounts are never overwritten.
            users_data = [
                {
                    'email': 'itadmin@example.com',
                    'pw': 'Demo!ItAdmin#2026',
                    'fn': 'David',
                    'ln': 'Kim',
                    'role': Role.IT_ADMIN,
                    'is_staff': True,
                    'is_superuser': False,
                    'title': 'IT Infrastructure Director',
                    'dept': 'Information Technology',
                    'emp_id': 'EMP-APEX-1001',
                },
                {
                    'email': 'support@example.com',
                    'pw': 'Demo!Support#2026',
                    'fn': 'Lisa',
                    'ln': 'Anderson',
                    'role': Role.IT_SUPPORT,
                    'is_staff': False,
                    'is_superuser': False,
                    'title': 'Senior IT Support Specialist',
                    'dept': 'Information Technology',
                    'emp_id': 'EMP-APEX-1002',
                },
                {
                    'email': 'hr@example.com',
                    'pw': 'Demo!People#2026',
                    'fn': 'Michael',
                    'ln': 'Torres',
                    'role': Role.HR,
                    'is_staff': False,
                    'is_superuser': False,
                    'title': 'Head of People Operations',
                    'dept': 'Human Resources',
                    'emp_id': 'EMP-APEX-1003',
                },
                {
                    'email': 'finance@example.com',
                    'pw': 'Demo!Finance#2026',
                    'fn': 'Emily',
                    'ln': 'Patel',
                    'role': Role.EMPLOYEE,
                    'is_staff': False,
                    'is_superuser': False,
                    'title': 'Finance & Operations Controller',
                    'dept': 'Finance & Accounting',
                    'emp_id': 'EMP-APEX-1004',
                },
                {
                    'email': 'employee@example.com',
                    'pw': 'Demo!Engineer#2026',
                    'fn': 'Sarah',
                    'ln': 'Chen',
                    'role': Role.EMPLOYEE,
                    'is_staff': False,
                    'is_superuser': False,
                    'title': 'Staff Software Architect',
                    'dept': 'Product Engineering',
                    'emp_id': 'EMP-APEX-1005',
                },
                {
                    'email': 'marcus.vance@example.com',
                    'pw': 'Demo!Facilities#2026',
                    'fn': 'Marcus',
                    'ln': 'Vance',
                    'role': Role.EMPLOYEE,
                    'is_staff': False,
                    'is_superuser': False,
                    'title': 'Workplace Operations Specialist',
                    'dept': 'Operations & Facilities',
                    'emp_id': 'EMP-APEX-1006',
                },
            ]

            created_users = {}
            created_employees = {}
            for u in users_data:
                user, created = User.objects.get_or_create(
                    email=u['email'].strip().lower(),
                    defaults={
                        'first_name': u['fn'],
                        'last_name': u['ln'],
                        'role': u['role'],
                        'is_active': True,
                        'is_staff': u['is_staff'],
                        'is_superuser': u['is_superuser'],
                    }
                )
                if created:
                    user.set_password(u['pw'])
                    user.save(update_fields=['password'])
                created_users[u['email']] = user

                emp, _ = Employee.objects.get_or_create(
                    employee_id=u['emp_id'],
                    defaults={
                        'full_name': f"{u['fn']} {u['ln']}",
                        'email': u['email'],
                        'department': departments[u['dept']],
                        'job_title': u['title'],
                        'location': 'Tech Park, Building B',
                        'joining_date': datetime.date(2023, 1, 15),
                        'status': EmployeeStatus.ACTIVE,
                        'user': user,
                    }
                )
                if emp.user != user:
                    emp.user = user
                    emp.save(update_fields=['user'])
                created_employees[u['email']] = emp

            # Reference user for authorized workflow transactions
            auth_user = existing_superadmin or created_users['itadmin@example.com']

            # ── 8. VENDORS & SUPPLIERS ─────────────────────────────────────
            self.stdout.write("[5/11] Seeding corporate vendors & partners...")
            vendor_specs = [
                ('APEX-VND-0001', 'Dell Direct Enterprise', 'Hardware OEM Manufacturer', VendorType.HARDWARE_SUPPLIER, 'dell-orders@example.com', '+1 (800) 555-0144'),
                ('APEX-VND-0002', 'CDW Corporate Solutions', 'Hardware & Software Reseller', VendorType.HARDWARE_SUPPLIER, 'cdw-support@example.com', '+1 (800) 555-0199'),
                ('APEX-VND-0003', 'FastNet Corporate Telecom', 'Fiber Leased Line & ISP Provider', VendorType.INTERNET_NETWORK, 'noc@example.com', '+1 (800) 555-0182'),
                ('APEX-VND-0004', 'Prime Office Logistics', 'Workplace Supplies & Stationery', VendorType.OFFICE_TECH, 'orders@example.com', '+1 (800) 555-0123'),
            ]
            vendors = {}
            for vid, vname, desc, vtype, vemail, vphone in vendor_specs:
                v, _ = Vendor.objects.get_or_create(
                    vendor_id=vid,
                    defaults={
                        'name': vname,
                        'vendor_type': vtype,
                        'status': VendorStatus.ACTIVE,
                        'primary_contact_name': f"{vname} Enterprise Team",
                        'primary_contact_email': vemail,
                        'primary_contact_phone': vphone,
                        'support_email': vemail,
                        'support_phone': vphone,
                        'website': 'https://vendor.example.com',
                        'address': 'Corporate Industrial Zone, Hub 4',
                        'notes': desc,
                    }
                )
                vendors[vid] = v

            # ── 9. HARDWARE ASSETS ─────────────────────────────────────────
            self.stdout.write("[6/11] Seeding hardware inventory fleet...")
            today = timezone.now().date()
            assets_specs = [
                # Assigned
                ('APEX-LAP-001', 'Apple MacBook Pro 14"', 'Apple', 'MacBook Pro 14" M3 Pro', 'Laptop', 'employee@example.com', AssetStatus.ASSIGNED, Decimal('219900.00'), today + datetime.timedelta(days=180)),
                ('APEX-LAP-002', 'ThinkPad T14s Gen 4', 'Lenovo', 'ThinkPad T14s AMD Ryzen 7', 'Laptop', 'itadmin@example.com', AssetStatus.ASSIGNED, Decimal('145000.00'), today + datetime.timedelta(days=240)),
                # Available
                ('APEX-LAP-003', 'Dell Latitude 5540', 'Dell', 'Latitude 5540 Core i7', 'Laptop', None, AssetStatus.AVAILABLE, Decimal('115000.00'), today + datetime.timedelta(days=300)),
                # In-Repair
                ('APEX-LAP-004', 'HP EliteBook 840 G10', 'HP', 'EliteBook 840 Core i7', 'Laptop', None, AssetStatus.IN_REPAIR, Decimal('128000.00'), today + datetime.timedelta(days=90)),
                # Expiring Soon Warranty (Within 30 days)
                ('APEX-MON-001', 'Dell UltraSharp 27" 4K', 'Dell', 'U2723QE USB-C Hub', 'Monitor', 'employee@example.com', AssetStatus.ASSIGNED, Decimal('54900.00'), today + datetime.timedelta(days=18)),
                # Available Network
                ('APEX-NET-001', 'Cisco Meraki MR46 AP', 'Cisco Meraki', 'MR46 Wi-Fi 6', 'Networking', None, AssetStatus.AVAILABLE, Decimal('82000.00'), today + datetime.timedelta(days=365)),
            ]
            for tag, name, mfr, mdl, at_name, assignee_email, astatus, cost, war_end in assets_specs:
                assignee_emp = created_employees.get(assignee_email) if assignee_email else None
                Asset.objects.get_or_create(
                    asset_tag=tag,
                    defaults={
                        'category': AssetCategory.IT,
                        'name': name,
                        'manufacturer': mfr,
                        'model': mdl,
                        'asset_type': asset_types[at_name],
                        'serial_number': f"SN-{tag}-2026",
                        'status': astatus,
                        'condition': AssetCondition.GOOD if astatus != AssetStatus.IN_REPAIR else AssetCondition.FAIR,
                        'assigned_to': assignee_emp,
                        'assigned_date': today - datetime.timedelta(days=60) if assignee_emp else None,
                        'purchase_date': today - datetime.timedelta(days=180),
                        'purchase_price': cost,
                        'vendor_supplier': vendors.get('APEX-VND-0001'),
                        'warranty_start_date': today - datetime.timedelta(days=180),
                        'warranty_end_date': war_end,
                        'warranty_provider_type': 'oem_manufacturer',
                        'location': 'Tech Park, Floor 3',
                        'accessories_issued': {'laptop': True, 'charger': True, 'mouse': True, 'keyboard': True},
                    }
                )

            # ── 10. SOFTWARE & LICENSES ────────────────────────────────────
            self.stdout.write("[7/11] Seeding software titles & subscription seats...")
            software_specs = [
                # Active
                ('APEX-SW-0001', 'Slack Enterprise Grid', 'Slack Technologies', SoftwareCategory.COMMUNICATION, 50, 12, Decimal('650.00'), today + datetime.timedelta(days=220), SoftwareStatus.ACTIVE),
                ('APEX-SW-0002', 'GitHub Enterprise Cloud', 'GitHub Inc.', SoftwareCategory.DEVELOPMENT, 25, 8, Decimal('1750.00'), today + datetime.timedelta(days=310), SoftwareStatus.ACTIVE),
                # Expiring Soon (Within 30 days)
                ('APEX-SW-0003', 'JetBrains All Products Pack', 'JetBrains s.r.o.', SoftwareCategory.DEVELOPMENT, 15, 5, Decimal('2100.00'), today + datetime.timedelta(days=14), SoftwareStatus.EXPIRING_SOON),
                # Expired
                ('APEX-SW-0004', 'Figma Organization Suite', 'Figma Inc.', SoftwareCategory.PRODUCTIVITY, 10, 2, Decimal('1200.00'), today - datetime.timedelta(days=10), SoftwareStatus.EXPIRED),
            ]
            for sw_id, sname, publisher, scat, total_lic, used_lic, cost_per, exp_date, sw_stat in software_specs:
                sw, _ = Software.objects.get_or_create(
                    software_id=sw_id,
                    defaults={
                        'name': sname,
                        'publisher': publisher,
                        'version': '2026.1',
                        'category': scat,
                        'license_type': LicenseType.SUBSCRIPTION,
                        'allocation_scope': AllocationScope.USER_SPECIFIC,
                        'total_licenses': total_lic,
                        'used_licenses': used_lic,
                        'cost': cost_per * total_lic,
                        'status': sw_stat,
                        'license_expiry_date': exp_date,
                        'notes': f"Enterprise subscription managed under corporate contract.",
                    }
                )
                SoftwareAssignment.objects.get_or_create(
                    software=sw,
                    employee=created_employees['employee@example.com'],
                    defaults={'assigned_by': auth_user, 'assigned_date': today - datetime.timedelta(days=30), 'is_active': True}
                )

            # ── 11. SERVICE DESK TICKETS ───────────────────────────────────
            self.stdout.write("[8/11] Seeding realistic service desk incident tickets...")
            now = timezone.now()
            ticket_specs = [
                # 1. Critical + Unassigned (Open)
                {
                    'num': 'INC-DEMO-001',
                    'subj': 'Primary VPN gateway TLS certificate expiring and handshake failure',
                    'cat': 'Network & VPN',
                    'req': 'employee@example.com',
                    'tech': None,
                    'pri': Priority.CRITICAL,
                    'stat': TicketStatus.OPEN,
                    'due': now + datetime.timedelta(hours=4),
                },
                # 2. High + Overdue (In Progress)
                {
                    'num': 'INC-DEMO-002',
                    'subj': 'Developer workstation 4K external display flickering intermittently',
                    'cat': 'Hardware',
                    'req': 'employee@example.com',
                    'tech': 'support@example.com',
                    'pri': Priority.HIGH,
                    'stat': TicketStatus.IN_PROGRESS,
                    'due': now - datetime.timedelta(hours=8),  # Overdue
                },
                # 3. Medium + Active (In Progress)
                {
                    'num': 'INC-DEMO-003',
                    'subj': 'GitHub Enterprise organization team permissions upgrade for QA staging',
                    'cat': 'Software & Tools',
                    'req': 'marcus.vance@example.com',
                    'tech': 'itadmin@example.com',
                    'pri': Priority.MEDIUM,
                    'stat': TicketStatus.IN_PROGRESS,
                    'due': now + datetime.timedelta(days=2),
                },
                # 4. Resolved in Current Month
                {
                    'num': 'INC-DEMO-004',
                    'subj': 'Wireless ergonomic keyboard pairing failure on desk docking station',
                    'cat': 'Hardware',
                    'req': 'finance@example.com',
                    'tech': 'support@example.com',
                    'pri': Priority.LOW,
                    'stat': TicketStatus.RESOLVED,
                    'due': now - datetime.timedelta(days=5),
                    'resolved_at': now - datetime.timedelta(days=5),
                    'res_summary': 'Replaced degraded ergonomic keyboard with tested replacement from inventory. User confirmed pairing.',
                },
                # 5. Closed in Current Month
                {
                    'num': 'INC-DEMO-005',
                    'subj': 'Multi-Factor Authentication (MFA) hardware token resync',
                    'cat': 'Email & Accounts',
                    'req': 'employee@example.com',
                    'tech': 'itadmin@example.com',
                    'pri': Priority.MEDIUM,
                    'stat': TicketStatus.CLOSED,
                    'due': now - datetime.timedelta(days=12),
                    'resolved_at': now - datetime.timedelta(days=12),
                    'closed_at': now - datetime.timedelta(days=12),
                    'res_summary': 'Resynchronized hardware token drift on primary authentication gateway. Token validated successfully.',
                },
            ]
            fictional_it_admin = created_users['itadmin@example.com']
            for ts in ticket_specs:
                req_user = created_users.get(ts['req'], created_users['employee@example.com'])
                tech_user = created_users.get(ts['tech']) if ts['tech'] else None
                t, _ = Ticket.objects.get_or_create(
                    ticket_number=ts['num'],
                    defaults={
                        'subject': ts['subj'],
                        'description': f"Demonstration ticket record for: {ts['subj']}.",
                        'category': categories[ts['cat']],
                        'requester': req_user,
                        'created_by': fictional_it_admin,
                        'updated_by': fictional_it_admin,
                        'assigned_to': tech_user,
                        'priority': ts['pri'],
                        'status': ts['stat'],
                        'due_date': ts['due'],
                        'resolved_at': ts.get('resolved_at'),
                        'closed_at': ts.get('closed_at'),
                        'resolution_summary': ts.get('res_summary', ''),
                    }
                )
                TicketComment.objects.get_or_create(
                    ticket=t,
                    author=req_user,
                    message=f"Investigation record created for {ts['subj']}.",
                    defaults={'comment_type': CommentType.PUBLIC}
                )

            # ── 12. PURCHASING & IT PROCUREMENT ───────────────────────────
            self.stdout.write("[9/11] Seeding procurement purchasing requests...")
            procurement_specs = [
                # Submitted (Awaiting Approval) -> feeds dashboard pending approvals
                {
                    'id': 'PR-DEMO-001',
                    'item': 'Dell UltraSharp 32" 6K Monitor (Productivity Station)',
                    'type': PRType.HARDWARE,
                    'qty': 2,
                    'unit_cost': Decimal('89900.00'),
                    'total_cost': Decimal('179800.00'),
                    'pri': PRPriority.HIGH,
                    'status': PRStatus.SUBMITTED,
                    'justification': 'High-resolution displays required for engineering architecture and design reviews.',
                    'vendor': vendors.get('APEX-VND-0001'),
                },
                # Approved
                {
                    'id': 'PR-DEMO-002',
                    'item': 'CalDigit TS4 Thunderbolt 4 Enterprise Docks',
                    'type': PRType.ACCESSORIES,
                    'qty': 5,
                    'unit_cost': Decimal('36000.00'),
                    'total_cost': Decimal('180000.00'),
                    'pri': PRPriority.MEDIUM,
                    'status': PRStatus.APPROVED,
                    'justification': 'Standardizing docking stations for agile hot-desking pods.',
                    'vendor': vendors.get('APEX-VND-0002'),
                },
                # Ordered
                {
                    'id': 'PR-DEMO-003',
                    'item': 'Cat6A High-Speed Shielded Patch Cables & Patch Panels',
                    'type': PRType.NETWORK,
                    'qty': 20,
                    'unit_cost': Decimal('1250.00'),
                    'total_cost': Decimal('25000.00'),
                    'pri': PRPriority.LOW,
                    'status': PRStatus.ORDERED,
                    'justification': 'Server room structured network rack patch panel re-cabling.',
                    'vendor': vendors.get('APEX-VND-0003'),
                },
            ]
            for ps in procurement_specs:
                ProcurementRequest.objects.get_or_create(
                    request_id=ps['id'],
                    defaults={
                        'item_name': ps['item'],
                        'request_type': ps['type'],
                        'requester': created_users['itadmin@example.com'],
                        'requested_for': created_employees['employee@example.com'],
                        'department': departments['Product Engineering'],
                        'quantity': ps['qty'],
                        'estimated_unit_cost': ps['unit_cost'],
                        'estimated_total_cost': ps['total_cost'],
                        'priority': ps['pri'],
                        'status': ps['status'],
                        'preferred_vendor': ps['vendor'],
                        'business_justification': ps['justification'],
                        'approved_by': auth_user if ps['status'] == PRStatus.APPROVED else None,
                        'approved_date': now - datetime.timedelta(days=2) if ps['status'] == PRStatus.APPROVED else None,
                        'order_number': 'PO-APEX-2026-0042' if ps['status'] == PRStatus.ORDERED else '',
                    }
                )

            # ── 13. SERVICE REQUESTS ───────────────────────────────────────
            self.stdout.write("[10/11] Seeding service requests...")
            # 1. Pending Approval -> feeds dashboard pending approvals
            ServiceRequest.objects.get_or_create(
                request_id='SR-DEMO-001',
                defaults={
                    'requester': created_users['employee@example.com'],
                    'requested_for': created_employees['employee@example.com'],
                    'department': departments['Product Engineering'],
                    'request_type': SRType.SOFTWARE_ACCESS,
                    'subject': 'Docker Desktop & Postman Enterprise Workspace Access',
                    'description': 'Local container orchestration and API testing licenses required for cloud microservices.',
                    'priority': SRPriority.HIGH,
                    'business_justification': 'Required for daily engineering sprint deliverables.',
                    'required_by_date': today + datetime.timedelta(days=5),
                    'status': SRStatus.PENDING_APPROVAL,
                    'approval_required': True,
                }
            )
            # 2. In Progress
            ServiceRequest.objects.get_or_create(
                request_id='SR-DEMO-002',
                defaults={
                    'requester': created_users['marcus.vance@example.com'],
                    'requested_for': created_employees['marcus.vance@example.com'],
                    'department': departments['Operations & Facilities'],
                    'request_type': SRType.NEW_EQUIPMENT,
                    'subject': 'Ergonomic Standing Desk Converter & Dual Monitor Arm',
                    'description': 'Adjustable height pneumatic desk converter for ergonomics.',
                    'priority': SRPriority.MEDIUM,
                    'business_justification': 'Ergonomic occupational workplace recommendation.',
                    'required_by_date': today + datetime.timedelta(days=10),
                    'status': SRStatus.IN_PROGRESS,
                    'assigned_to': created_users['support@example.com'],
                    'assigned_date': now - datetime.timedelta(days=1),
                }
            )

            # ── 14. OFFICE EXPENSES & REIMBURSEMENTS ───────────────────────
            self.stdout.write("[11/11] Seeding cash ledger, reimbursements & rewards...")
            exp_cat_opening, _ = ExpenseCategory.objects.get_or_create(
                name='Petty Cash Opening Reserve',
                defaults={'category_type': CategoryType.IN, 'description': 'Monthly petty cash float replenishment'}
            )
            exp_cat_supplies, _ = ExpenseCategory.objects.get_or_create(
                name='Office Logistics & Supplies',
                defaults={'category_type': CategoryType.EXPENSE, 'description': 'Stationery, cables, and kitchen supplies'}
            )
            exp_cat_internet, _ = ExpenseCategory.objects.get_or_create(
                name='Utilities & Communications',
                defaults={'category_type': CategoryType.EXPENSE, 'description': 'Broadband, telephone, and hosting utilities'}
            )

            # Strict ledger calculations:
            # 1. Opening: +₹150,000.00 -> balance ₹150,000.00
            # 2. Outflow: -₹3,450.00   -> balance ₹146,550.00
            # 3. Outflow: -₹4,800.00   -> balance ₹141,750.00
            ExpenseTransaction.objects.get_or_create(
                voucher_number='VCH-DEMO-IN-001',
                defaults={
                    'transaction_type': TransactionType.CASH_IN,
                    'transaction_date': today - datetime.timedelta(days=10),
                    'category': exp_cat_opening,
                    'amount': Decimal('150000.00'),
                    'running_balance': Decimal('150000.00'),
                    'payee_or_source': 'Apex Bank Corporate Withdrawal to Vault',
                    'payment_method': PaymentMethod.BANK_WITHDRAWAL,
                    'description': 'Opening cash float allocated for monthly facility operations',
                    'authorized_by': auth_user,
                    'recorded_by': created_users['finance@example.com'],
                    'record_type': RecordType.DEMO,
                    'status': TransactionStatus.POSTED,
                }
            )
            ExpenseTransaction.objects.get_or_create(
                voucher_number='VCH-DEMO-OUT-002',
                defaults={
                    'transaction_type': TransactionType.CASH_OUT,
                    'transaction_date': today - datetime.timedelta(days=6),
                    'category': exp_cat_supplies,
                    'amount': Decimal('3450.00'),
                    'running_balance': Decimal('146550.00'),
                    'payee_or_source': 'Prime Office Logistics Partner',
                    'payment_method': PaymentMethod.PETTY_CASH,
                    'description': 'High-speed HDMI cables, whiteboard dry-erase markers, notebook stationery',
                    'authorized_by': auth_user,
                    'recorded_by': created_users['itadmin@example.com'],
                    'record_type': RecordType.DEMO,
                    'status': TransactionStatus.POSTED,
                }
            )
            ExpenseTransaction.objects.get_or_create(
                voucher_number='VCH-DEMO-OUT-003',
                defaults={
                    'transaction_type': TransactionType.CASH_OUT,
                    'transaction_date': today - datetime.timedelta(days=3),
                    'category': exp_cat_internet,
                    'amount': Decimal('4800.00'),
                    'running_balance': Decimal('141750.00'),
                    'payee_or_source': 'FastNet Corporate Telecom',
                    'payment_method': PaymentMethod.PETTY_CASH,
                    'description': 'Backup optical fiber line monthly maintenance & static IP allocation',
                    'authorized_by': auth_user,
                    'recorded_by': created_users['finance@example.com'],
                    'record_type': RecordType.DEMO,
                    'status': TransactionStatus.POSTED,
                }
            )

            # Reimbursement Form (Awaiting Approval)
            reimb_claim, _ = Reimbursement.objects.get_or_create(
                reimbursement_number='REIMB-DEMO-001',
                defaults={
                    'applicant_user': created_users['employee@example.com'],
                    'employee': created_employees['employee@example.com'],
                    'employee_name': 'Sarah Chen',
                    'employee_id_code': 'EMP-APEX-1005',
                    'department_name': 'Product Engineering',
                    'manager_name': 'David Kim',
                    'purpose': 'Monthly high-speed remote fiber broadband connectivity allowance',
                    'total_amount': Decimal('2499.00'),
                    'application_date': today - datetime.timedelta(days=2),
                    'status': ReimbursementStatus.PENDING_APPROVAL,
                }
            )
            ReimbursementItem.objects.get_or_create(
                reimbursement=reimb_claim,
                item_date=today - datetime.timedelta(days=2),
                defaults={
                    'description': 'Monthly broadband connectivity invoice (Synthetic metadata)',
                    'expense_type': 'Broadband & Communications',
                    'amount': Decimal('2499.00'),
                    'order': 1,
                }
            )

            # ── 15. REWARDS & ENGAGEMENT PROGRAMS ──────────────────────────
            # Program 1: Active recognition
            prog1, _ = EngagementProgram.objects.get_or_create(
                program_id='PRG-DEMO-001',
                defaults={
                    'program_name': 'Apex Annual Excellence & Innovation Recognition',
                    'program_type': ProgramType.EMPLOYEE_RECOGNITION,
                    'program_date': today - datetime.timedelta(days=15),
                    'status': ProgramStatus.ACTIVE,
                    'budget': Decimal('125000.00'),
                    'description': 'Annual company-wide recognition for high-impact innovation and engineering excellence.',
                    'created_by': auth_user,
                }
            )
            item1, _ = RewardItem.objects.get_or_create(
                item_id='RWD-DEMO-001',
                program=prog1,
                defaults={
                    'reward_name': 'Titanium Vacuum Thermal Tumbler (Laser Engraved)',
                    'category': RewardCategory.PHYSICAL_ITEM,
                    'description': 'Custom double-wall insulated tumbler with laser-engraved corporate crest.',
                    'quantity_received': 25,
                    'unit_cost': Decimal('1500.00'),
                    'created_by': auth_user,
                }
            )
            RewardDistribution.objects.get_or_create(
                distribution_id='DST-DEMO-001',
                program=prog1,
                item=item1,
                employee=created_employees['employee@example.com'],
                defaults={
                    'quantity': 1,
                    'distribution_date': today - datetime.timedelta(days=5),
                    'distributed_by': auth_user,
                    'notes': 'Awarded for leading the cloud infrastructure migration initiative.',
                }
            )

            # Program 2: Planned festival / performance
            EngagementProgram.objects.get_or_create(
                program_id='PRG-DEMO-002',
                defaults={
                    'program_name': 'Q4 Customer Obsession & Teamwork Spotlight',
                    'program_type': ProgramType.PERFORMANCE_RECOGNITION,
                    'program_date': today + datetime.timedelta(days=20),
                    'status': ProgramStatus.PLANNED,
                    'budget': Decimal('75000.00'),
                    'description': 'Quarterly peer-nominated appreciation initiative.',
                    'created_by': auth_user,
                }
            )

            # ── 16. AUDIT LOGS & NOTIFICATIONS ─────────────────────────────
            AuditLog.objects.get_or_create(
                target_id='DEMO-SYS-001',
                defaults={
                    'action': 'System Initialization',
                    'actor': auth_user,
                    'actor_name': f"{auth_user.first_name} {auth_user.last_name} (Administrator)",
                    'target_type': 'System',
                    'description': 'ARCO Workplace commercial demo environment seeded with synthetic datasets.',
                }
            )
            AuditLog.objects.get_or_create(
                target_id='DEMO-PR-001',
                defaults={
                    'action': 'Procurement Submitted',
                    'actor': created_users['itadmin@example.com'],
                    'actor_name': 'David Kim (IT Admin)',
                    'target_type': 'ProcurementRequest',
                    'description': 'Submitted PR-DEMO-001 for 2x Dell UltraSharp 32" Monitors.',
                }
            )

            Notification.objects.get_or_create(
                recipient=auth_user,
                title='[Demo] Welcome to ARCO Workplace',
                defaults={
                    'message': 'Your commercial SaaS workplace operations command center is ready for demonstration.',
                    'is_read': False,
                }
            )

        self.stdout.write(self.style.SUCCESS("\n=================================================="))
        self.stdout.write(self.style.SUCCESS("COMMERCIAL DEMO DATA SEEDING COMPLETE!"))
        self.stdout.write(self.style.SUCCESS("All records are 100% fictional & production-isolated."))
        self.stdout.write(self.style.SUCCESS("=================================================="))
