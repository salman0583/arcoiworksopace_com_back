"""
Management command: reset_demo_data
Safely resets all transactional/business demo data in reverse foreign-key order
and restores a clean, realistic, fully interconnected demo dataset with:
- 1 CEO / Super Admin
- 1 HR User
- 1 IT Admin
- 1 IT Support
- 10 Employees (1-to-1 linked User accounts with data isolation)
- Syed Salman Super Admin
- Full relational assets, software, vendors, contracts, tickets, service requests, and procurement data.
"""
import datetime
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee, EmployeeStatus
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition, AssetAssignmentHistory, AssetActivityLog
from apps.software.models import Software, SoftwareAssignment, SoftwareHistory, SoftwareCategory, LicenseType, SoftwareStatus
from apps.vendors.models import Vendor, VendorType, VendorStatus, VendorContact, ContactType, Contract, ContractType, ContractStatus, VendorHistory
from apps.tickets.models import Ticket, TicketCategory, TicketSubcategory, TicketComment, TicketAttachment, TicketHistory, TicketStatus, Priority, CommentType
from apps.service_requests.models import ServiceRequest, ServiceRequestComment, ServiceRequestAttachment, RequestType as SRType, RequestPriority as SRPriority, RequestStatus as SRStatus
from apps.procurement.models import ProcurementRequest, ProcurementReceivingLog, RequestType as PRType, ProcurementStatus as PRStatus, ProcurementPriority as PRPriority, ReceivingCondition
from apps.rewards.models import EngagementProgram, RewardItem, RewardDistribution
from apps.core.models import AuditLog, Notification


class Command(BaseCommand):
    help = 'Safely resets and seeds complete demo dataset for presentation to CEO and HR.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.WARNING("=================================================="))
        self.stdout.write(self.style.WARNING("ARCO IT HUB — DEMO DATA RESET & RESTORATION"))
        self.stdout.write(self.style.WARNING("=================================================="))

        with transaction.atomic():
            # =================================================================
            # STEP 1: SAFE REVERSE-FK PURGE OF TRANSACTIONAL & DEMO BUSINESS DATA
            # =================================================================
            self.stdout.write("\n[1/8] Purging existing demo records in safe reverse FK order...")

            Notification.objects.all().delete()
            AuditLog.objects.all().delete()

            ServiceRequestAttachment.objects.all().delete()
            ServiceRequestComment.objects.all().delete()
            ServiceRequest.objects.all().delete()

            TicketAttachment.objects.all().delete()
            TicketComment.objects.all().delete()
            TicketHistory.objects.all().delete()
            Ticket.objects.all().delete()

            RewardDistribution.objects.all().delete()
            RewardItem.objects.all().delete()
            EngagementProgram.objects.all().delete()

            ProcurementReceivingLog.objects.all().delete()
            ProcurementRequest.objects.all().delete()

            VendorHistory.objects.all().delete()
            Contract.objects.all().delete()
            VendorContact.objects.all().delete()
            Vendor.objects.all().delete()

            SoftwareHistory.objects.all().delete()
            SoftwareAssignment.objects.all().delete()
            Software.objects.all().delete()

            AssetActivityLog.objects.all().delete()
            AssetAssignmentHistory.objects.all().delete()
            Asset.objects.all().delete()

            # Break self-referencing manager relationships before deleting employees
            Employee.objects.all().update(manager=None, user=None)
            Employee.objects.all().delete()

            User.objects.all().delete()

            AssetType.objects.all().delete()
            TicketSubcategory.objects.all().delete()
            TicketCategory.objects.all().delete()
            Department.objects.all().delete()

            self.stdout.write(self.style.SUCCESS("✓ All old business tables cleared cleanly."))

            # =================================================================
            # STEP 2: MASTER DEPARTMENTS
            # =================================================================
            self.stdout.write("\n[2/8] Seeding corporate departments...")
            departments_data = [
                ('IT', 'Information Technology and Infrastructure'),
                ('HR', 'Human Resources and People Operations'),
                ('Finance', 'Financial Planning, Accounting & Payroll'),
                ('Administration', 'Executive Management and Corporate Governance'),
                ('Operations', 'Business Operations and Facilities Management'),
                ('Sales', 'Sales, Business Development & Partnerships'),
            ]
            departments = {}
            for name, desc in departments_data:
                dept, _ = Department.objects.get_or_create(name=name, defaults={'description': desc})
                departments[name] = dept
            self.stdout.write(self.style.SUCCESS(f"✓ {len(departments)} departments verified."))

            # =================================================================
            # STEP 3: MASTER ASSET TYPES & TICKET CATEGORIES
            # =================================================================
            self.stdout.write("\n[3/8] Seeding asset types and ticket categories...")
            asset_types_data = [
                ('Laptop', 'Portable notebook computers for staff', 'laptop'),
                ('Desktop', 'High-performance workstation desktops', 'desktop'),
                ('Monitor', 'External displays and screens', 'monitor'),
                ('Keyboard', 'Keyboards (mechanical/membrane/wireless)', 'keyboard'),
                ('Mouse', 'Optical and wireless mice', 'mouse'),
                ('Mobile Phone', 'Company-issued mobile devices', 'smartphone'),
                ('Tablet', 'iPads and Android tablets', 'tablet'),
                ('Printer', 'Network and departmental printers', 'printer'),
                ('Headset', 'Noise-canceling headsets for calls', 'headphones'),
                ('Docking Station', 'USB-C / Thunderbolt multi-port docks', 'dock'),
                ('Network Equipment', 'Routers, switches, and access points', 'wifi'),
                ('Other', 'Miscellaneous IT peripherals and accessories', 'box'),
            ]
            for name, desc, icon in asset_types_data:
                AssetType.objects.get_or_create(name=name, defaults={'description': desc, 'icon': icon, 'is_active': True})

            categories_data = [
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
            for cat_name, subcats in categories_data:
                cat, _ = TicketCategory.objects.get_or_create(name=cat_name, defaults={'description': f'{cat_name} support issues'})
                for sub_name in subcats:
                    TicketSubcategory.objects.get_or_create(category=cat, name=sub_name)

            self.stdout.write(self.style.SUCCESS("✓ Asset types and ticket taxonomy established."))

            # =================================================================
            # STEP 4: CREATE DEMO USERS & 1-TO-1 LINKED EMPLOYEES
            # =================================================================
            self.stdout.write("\n[4/8] Creating demo accounts (1 CEO, 1 HR, 1 IT Admin, 1 IT Support, 10 Employees)...")

            users_seed = [
                # CEO / Super Admin
                {'email': 'ceo@arcofintech.com', 'pw': 'Admin@123!', 'fn': 'James', 'ln': 'Mitchell', 'role': Role.SUPER_ADMIN, 'is_staff': True, 'is_superuser': True},
                {'email': 'admin@arcofintech.com', 'pw': 'Admin@123!', 'fn': 'Super', 'ln': 'Admin', 'role': Role.SUPER_ADMIN, 'is_staff': True, 'is_superuser': True},
                # HR User
                {'email': 'hr@arcofintech.com', 'pw': 'Hr@123!', 'fn': 'Michael', 'ln': 'Torres', 'role': Role.HR, 'is_staff': False, 'is_superuser': False},
                # IT Admin
                {'email': 'itadmin@arcofintech.com', 'pw': 'Admin@123!', 'fn': 'David', 'ln': 'Kumar', 'role': Role.IT_ADMIN, 'is_staff': True, 'is_superuser': False},
                # IT Support
                {'email': 'support@arcofintech.com', 'pw': 'Support@123!', 'fn': 'Lisa', 'ln': 'Anderson', 'role': Role.IT_SUPPORT, 'is_staff': False, 'is_superuser': False},
                # 10 Employees
                {'email': 's.chen@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Sarah', 'ln': 'Chen', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'e.patel@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Emily', 'ln': 'Patel', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'r.williams@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Robert', 'ln': 'Williams', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'employee2@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Robert', 'ln': 'Williams', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'j.lee@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Jennifer', 'ln': 'Lee', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'm.johnson@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Marcus', 'ln': 'Johnson', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'a.foster@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Amanda', 'ln': 'Foster', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'c.davis@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Chris', 'ln': 'Davis', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'r.green@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Rachel', 'ln': 'Green', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'd.brown@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Daniel', 'ln': 'Brown', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                {'email': 'employee@arcofintech.com', 'pw': 'Employee@123!', 'fn': 'Kevin', 'ln': 'Wilson', 'role': Role.EMPLOYEE, 'is_staff': False, 'is_superuser': False},
                # Syed Salman (Super Admin)
                {'email': 's.salman@arcofintech.com', 'pw': 'Admin@123!', 'fn': 'Syed', 'ln': 'Salman', 'role': Role.SUPER_ADMIN, 'is_staff': True, 'is_superuser': True},
            ]

            created_users = {}
            for u in users_seed:
                user = User.objects.create_user(
                    email=u['email'].strip().lower(),
                    password=u['pw'],
                    first_name=u['fn'],
                    last_name=u['ln'],
                    role=u['role'],
                    is_active=True,
                    is_staff=u['is_staff'],
                    is_superuser=u['is_superuser'],
                )
                created_users[u['email'].strip().lower()] = user

            # Employee directory profiles
            employees_seed = [
                {'emp_id': 'EMP001', 'name': 'James Mitchell', 'title': 'Chief Executive Officer', 'dept': 'Administration', 'email': 'ceo@arcofintech.com', 'user_email': 'ceo@arcofintech.com', 'manager': None},
                {'emp_id': 'EMP002', 'name': 'Sarah Chen', 'title': 'Chief Technology Officer', 'dept': 'IT', 'email': 's.chen@arcofintech.com', 'user_email': 's.chen@arcofintech.com', 'manager': 'EMP001'},
                {'emp_id': 'EMP003', 'name': 'Michael Torres', 'title': 'HR Director', 'dept': 'HR', 'email': 'hr@arcofintech.com', 'user_email': 'hr@arcofintech.com', 'manager': 'EMP001'},
                {'emp_id': 'EMP004', 'name': 'Emily Patel', 'title': 'Finance Director', 'dept': 'Finance', 'email': 'e.patel@arcofintech.com', 'user_email': 'e.patel@arcofintech.com', 'manager': 'EMP001'},
                {'emp_id': 'EMP005', 'name': 'David Kumar', 'title': 'IT Administrator', 'dept': 'IT', 'email': 'itadmin@arcofintech.com', 'user_email': 'itadmin@arcofintech.com', 'manager': 'EMP002'},
                {'emp_id': 'EMP006', 'name': 'Lisa Anderson', 'title': 'IT Support Specialist', 'dept': 'IT', 'email': 'support@arcofintech.com', 'user_email': 'support@arcofintech.com', 'manager': 'EMP002'},
                {'emp_id': 'EMP007', 'name': 'Robert Williams', 'title': 'Senior Software Engineer', 'dept': 'IT', 'email': 'r.williams@arcofintech.com', 'user_email': 'r.williams@arcofintech.com', 'manager': 'EMP002'},
                {'emp_id': 'EMP008', 'name': 'Jennifer Lee', 'title': 'HR Specialist', 'dept': 'HR', 'email': 'j.lee@arcofintech.com', 'user_email': 'j.lee@arcofintech.com', 'manager': 'EMP003'},
                {'emp_id': 'EMP009', 'name': 'Marcus Johnson', 'title': 'Financial Analyst', 'dept': 'Finance', 'email': 'm.johnson@arcofintech.com', 'user_email': 'm.johnson@arcofintech.com', 'manager': 'EMP004'},
                {'emp_id': 'EMP010', 'name': 'Amanda Foster', 'title': 'Operations Manager', 'dept': 'Operations', 'email': 'a.foster@arcofintech.com', 'user_email': 'a.foster@arcofintech.com', 'manager': 'EMP001'},
                {'emp_id': 'EMP011', 'name': 'Chris Davis', 'title': 'Sales Manager', 'dept': 'Sales', 'email': 'c.davis@arcofintech.com', 'user_email': 'c.davis@arcofintech.com', 'manager': 'EMP001'},
                {'emp_id': 'EMP012', 'name': 'Rachel Green', 'title': 'Account Executive', 'dept': 'Sales', 'email': 'r.green@arcofintech.com', 'user_email': 'r.green@arcofintech.com', 'manager': 'EMP011'},
                {'emp_id': 'EMP013', 'name': 'Daniel Brown', 'title': 'Systems Administrator', 'dept': 'IT', 'email': 'd.brown@arcofintech.com', 'user_email': 'd.brown@arcofintech.com', 'manager': 'EMP002'},
                {'emp_id': 'EMP015', 'name': 'Kevin Wilson', 'title': 'Junior Developer', 'dept': 'IT', 'email': 'employee@arcofintech.com', 'user_email': 'employee@arcofintech.com', 'manager': 'EMP002'},
                {'emp_id': '10020', 'name': 'Syed Salman', 'title': 'Administrator', 'dept': 'Administration', 'email': 's.salman@arcofintech.com', 'user_email': 's.salman@arcofintech.com', 'manager': 'EMP001'},
            ]

            created_employees = {}
            for i, emp in enumerate(employees_seed):
                join_date = datetime.date(2022 + (i % 3), (i % 11) + 1, (i % 25) + 1)
                user_obj = created_users.get(emp['user_email'])

                e_obj = Employee.objects.create(
                    employee_id=emp['emp_id'],
                    full_name=emp['name'],
                    email=emp['email'],
                    department=departments[emp['dept']],
                    job_title=emp['title'],
                    location='Dubai, UAE',
                    joining_date=join_date,
                    status=EmployeeStatus.ACTIVE,
                    user=user_obj,
                )
                created_employees[emp['emp_id']] = e_obj

            # Set hierarchy managers
            for emp in employees_seed:
                if emp['manager'] and emp['manager'] in created_employees:
                    e_rec = created_employees[emp['emp_id']]
                    e_rec.manager = created_employees[emp['manager']]
                    e_rec.save(update_fields=['manager'])

            self.stdout.write(self.style.SUCCESS(f"✓ {len(created_employees)} employees created and 1-to-1 linked to login accounts."))

            # =================================================================
            # STEP 5: SEED ASSETS, SOFTWARE, VENDORS, CONTRACTS
            # =================================================================
            self.stdout.write("\n[5/8] Seeding hardware assets, software licenses, and vendors...")
            call_command('seed_assets')
            call_command('seed_software')
            call_command('seed_vendors')

            # =================================================================
            # STEP 6: SEED TICKETS, SERVICE REQUESTS, PROCUREMENT, REWARDS
            # =================================================================
            self.stdout.write("\n[6/8] Seeding tickets, service requests, procurement, and rewards...")
            call_command('seed_tickets')
            call_command('seed_service_requests')
            call_command('seed_procurement')
            call_command('seed_rewards')

            # =================================================================
            # STEP 7: SEED NOTIFICATIONS & AUDIT LOGS
            # =================================================================
            self.stdout.write("\n[7/8] Seeding initial notifications & audit activity...")
            ceo_user = created_users['ceo@arcofintech.com']
            hr_user = created_users['hr@arcofintech.com']
            it_admin_user = created_users['itadmin@arcofintech.com']
            emp_kevin = created_users['employee@arcofintech.com']

            # Notifications
            sample_ticket = Ticket.objects.first()
            Notification.objects.create(
                recipient=ceo_user,
                title='System Initialized',
                message='Welcome to ARCO IT HUB. System environment has been prepared for executive review.',
                ticket=sample_ticket,
                is_read=False,
            )
            Notification.objects.create(
                recipient=hr_user,
                title='Employee Directory Ready',
                message='All employee profiles and operational accounts have been verified.',
                ticket=sample_ticket,
                is_read=False,
            )
            Notification.objects.create(
                recipient=emp_kevin,
                title='Ticket Update',
                message='Your ticket has been assigned to IT Support and is being investigated.',
                ticket=sample_ticket,
                is_read=True,
            )

            # Audit logs
            AuditLog.objects.create(
                actor=ceo_user,
                action='Demo Environment Reset',
                target_type='System',
                target_id='SYS-001',
                description='Initialized clean enterprise demo dataset for executive presentation',
            )
            AuditLog.objects.create(
                actor=it_admin_user,
                action='Asset Inventory Audit',
                target_type='Asset',
                target_id='ARCO-LAP-001',
                description='Verified hardware condition and assigned to developer Kevin Wilson',
            )

            self.stdout.write(self.style.SUCCESS("✓ Notifications and audit records created."))

            # =================================================================
            # STEP 8: FINAL SUMMARY VERIFICATION
            # =================================================================
            self.stdout.write("\n[8/8] Final verification summary:")
            self.stdout.write(f"  • Total Users: {User.objects.count()}")
            self.stdout.write(f"  • Total Employees: {Employee.objects.count()} (Linked: {Employee.objects.filter(user__isnull=False).count()})")
            self.stdout.write(f"  • Total Assets: {Asset.objects.count()}")
            self.stdout.write(f"  • Total Software Titles: {Software.objects.count()}")
            self.stdout.write(f"  • Total Vendors: {Vendor.objects.count()}")
            self.stdout.write(f"  • Total Tickets: {Ticket.objects.count()}")
            self.stdout.write(f"  • Total Service Requests: {ServiceRequest.objects.count()}")
            self.stdout.write(f"  • Total Procurement Requests: {ProcurementRequest.objects.count()}")
            self.stdout.write(f"  • Total Engagement Programs: {EngagementProgram.objects.count()}")
            self.stdout.write(f"  • Total Reward Items: {RewardItem.objects.count()}")
            self.stdout.write(f"  • Total Reward Distributions: {RewardDistribution.objects.count()}")

        self.stdout.write(self.style.SUCCESS("\n=================================================="))
        self.stdout.write(self.style.SUCCESS("DEMO RESET & RESTORATION COMPLETED SUCCESSFULLY!"))
        self.stdout.write(self.style.SUCCESS("=================================================="))
