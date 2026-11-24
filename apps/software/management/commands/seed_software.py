import datetime
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db import transaction
from apps.accounts.models import User
from apps.employees.models import Employee
from apps.assets.models import Asset
from apps.vendors.models import Vendor, VendorType, VendorStatus
from apps.core.services import record_audit
from apps.software.models import (
    Software,
    SoftwareAssignment,
    SoftwareHistory,
    SoftwareCategory,
    LicenseType,
    SoftwareStatus,
    AllocationScope,
)


class Command(BaseCommand):
    help = 'Imports real confirmed software, company-wide services, and real user license assignments for ARCO Workplace'

    def handle(self, *args, **options):
        self.stdout.write(self.style.WARNING('=================================================='))
        self.stdout.write(self.style.WARNING('ARCO WORKPLACE — REAL SOFTWARE & LICENSE IMPORT'))
        self.stdout.write(self.style.WARNING('=================================================='))

        with transaction.atomic():
            admin_user = User.objects.filter(role__in=['super_admin', 'it_admin']).first()
            if not admin_user:
                admin_user = User.objects.first()

            # 1. Vendor: GoDaddy
            godaddy_vendor, _ = Vendor.objects.get_or_create(
                name='GoDaddy',
                defaults={
                    'vendor_id': 'VND-0001',
                    'vendor_type': VendorType.CLOUD_HOSTING,
                    'status': VendorStatus.ACTIVE,
                    'notes': 'Domain registration, DNS hosting, and cloud web hosting provider for ARCO Workplace.',
                }
            )

            # 2. Real Software Specifications
            # Order: Excel, Word, Teams, Outlook, Figma, GoDaddy, Test Slots
            software_dataset = [
                {
                    'software_id': 'SW-0001',
                    'name': 'Microsoft Excel',
                    'publisher': 'Microsoft Corporation',
                    'version': 'Microsoft 365 Apps',
                    'category': SoftwareCategory.PRODUCTIVITY,
                    'allocation_scope': AllocationScope.USER_SPECIFIC,
                    'license_type': LicenseType.PER_USER,
                    'total_licenses': 3,
                    'display_order': 10,
                    'notes': 'Spreadsheet, financial modeling, and data analysis software. Active seats assigned to confirmed business users.',
                    'assign_to_emp_codes': ['10038', '10020', '1007'],  # Kalyani, Salman Syed, Abdul Rahim Sayyed
                },
                {
                    'software_id': 'SW-0002',
                    'name': 'Microsoft Word',
                    'publisher': 'Microsoft Corporation',
                    'version': 'Microsoft 365 Apps',
                    'category': SoftwareCategory.PRODUCTIVITY,
                    'allocation_scope': AllocationScope.USER_SPECIFIC,
                    'license_type': LicenseType.PER_USER,
                    'total_licenses': 3,
                    'display_order': 20,
                    'notes': 'Document creation, contract formatting, and corporate word processing. Active seats assigned to confirmed business users.',
                    'assign_to_emp_codes': ['10038', '10020', '1007'],  # Kalyani, Salman Syed, Abdul Rahim Sayyed
                },
                {
                    'software_id': 'SW-0003',
                    'name': 'Microsoft Teams',
                    'publisher': 'Microsoft Corporation',
                    'version': 'Company-wide Suite',
                    'category': SoftwareCategory.COMMUNICATION,
                    'allocation_scope': AllocationScope.COMPANY_WIDE,
                    'license_type': LicenseType.SUBSCRIPTION,
                    'total_licenses': 1,
                    'display_order': 30,
                    'notes': 'Company-wide collaboration, team messaging, and video conferencing platform. Available to all corporate personnel.',
                    'assign_to_emp_codes': [],  # Company-wide, no fake individual assignments
                },
                {
                    'software_id': 'SW-0004',
                    'name': 'Microsoft Outlook',
                    'publisher': 'Microsoft Corporation',
                    'version': 'Company-wide Suite',
                    'category': SoftwareCategory.COMMUNICATION,
                    'allocation_scope': AllocationScope.COMPANY_WIDE,
                    'license_type': LicenseType.SUBSCRIPTION,
                    'total_licenses': 1,
                    'display_order': 40,
                    'notes': 'Company-wide corporate email, calendar scheduling, and contact management. Available to all corporate personnel.',
                    'assign_to_emp_codes': [],  # Company-wide, no fake individual assignments
                },
                {
                    'software_id': 'SW-0005',
                    'name': 'Figma',
                    'publisher': 'Figma, Inc.',
                    'version': 'Professional / Enterprise Cloud',
                    'category': SoftwareCategory.DESIGN,
                    'allocation_scope': AllocationScope.USER_SPECIFIC,
                    'license_type': LicenseType.PER_USER,
                    'total_licenses': 1,
                    'display_order': 50,
                    'notes': 'Collaborative interface design, wireframing, and product prototyping. Assigned to lead designer.',
                    'assign_to_emp_codes': ['10030'],  # Shaik Ishaq Ali
                },
                {
                    'software_id': 'SW-0006',
                    'name': 'GoDaddy Hosting & Web Services',
                    'publisher': 'GoDaddy Operating Company, LLC',
                    'vendor': godaddy_vendor,
                    'version': 'Cloud Web Hosting / DNS',
                    'category': SoftwareCategory.HOSTING_INFRASTRUCTURE,
                    'allocation_scope': AllocationScope.INFRASTRUCTURE,
                    'license_type': LicenseType.SUBSCRIPTION,
                    'total_licenses': 1,
                    'display_order': 60,
                    'notes': 'Company-level application hosting, DNS management, and related web services for ARCO Workplace infrastructure.',
                    'assign_to_emp_codes': [],  # Infrastructure service, no employee assignment
                },
                {
                    'software_id': 'SW-0007',
                    'name': 'Available License Test Slot A (Pending Business Confirmation)',
                    'publisher': 'Pending Confirmation',
                    'version': 'Inventory Test Seat',
                    'category': SoftwareCategory.PRODUCTIVITY,
                    'allocation_scope': AllocationScope.USER_SPECIFIC,
                    'license_type': LicenseType.PER_USER,
                    'total_licenses': 1,
                    'display_order': 100,
                    'notes': 'Unassigned available license inventory test slot. Reserved for license workflow testing pending business confirmation.',
                    'assign_to_emp_codes': [],  # Unassigned test slot
                },
                {
                    'software_id': 'SW-0008',
                    'name': 'Available License Test Slot B (Pending Business Confirmation)',
                    'publisher': 'Pending Confirmation',
                    'version': 'Inventory Test Seat',
                    'category': SoftwareCategory.DEVELOPMENT,
                    'allocation_scope': AllocationScope.USER_SPECIFIC,
                    'license_type': LicenseType.PER_USER,
                    'total_licenses': 1,
                    'display_order': 110,
                    'notes': 'Unassigned available license inventory test slot. Reserved for license workflow testing pending business confirmation.',
                    'assign_to_emp_codes': [],  # Unassigned test slot
                },
                {
                    'software_id': 'SW-0009',
                    'name': 'Available License Test Slot C (Pending Business Confirmation)',
                    'publisher': 'Pending Confirmation',
                    'version': 'Inventory Test Seat',
                    'category': SoftwareCategory.SECURITY,
                    'allocation_scope': AllocationScope.USER_SPECIFIC,
                    'license_type': LicenseType.PER_USER,
                    'total_licenses': 1,
                    'display_order': 120,
                    'notes': 'Unassigned available license inventory test slot. Reserved for license workflow testing pending business confirmation.',
                    'assign_to_emp_codes': [],  # Unassigned test slot
                },
            ]

            self.stdout.write('\nImporting confirmed software catalog records...')

            for item in software_dataset:
                assign_codes = item.pop('assign_to_emp_codes', [])
                sw_id = item['software_id']

                software, created = Software.objects.get_or_create(
                    software_id=sw_id,
                    defaults={**item, 'created_by': admin_user},
                )

                if not created:
                    # Update fields if record exists
                    for field_name, val in item.items():
                        setattr(software, field_name, val)
                    software.save()
                    action_type = 'Updated'
                else:
                    action_type = 'Created'

                SoftwareHistory.objects.get_or_create(
                    software=software,
                    action=action_type,
                    defaults={
                        'actor': admin_user,
                        'actor_name': admin_user.full_name if admin_user else 'System Admin',
                        'details': f'{action_type} software {software.name} ({software.software_id}) with {software.total_licenses} licenses [Allocation: {software.get_allocation_scope_display()}].',
                    }
                )

                record_audit(
                    actor=admin_user,
                    action=f'Software {action_type}',
                    target_type='Software',
                    target_id=software.software_id,
                    description=f'{action_type} software {software.name} ({software.software_id})',
                )

                self.stdout.write(self.style.SUCCESS(f'✓ Software: {software.software_id} — {software.name} [{software.get_allocation_scope_display()}]'))

                # Assign to confirmed employees
                for emp_code in assign_codes:
                    emp = Employee.objects.filter(employee_id=emp_code).first()
                    if emp:
                        # Find assigned laptop if available
                        laptop = Asset.objects.filter(assigned_to=emp, asset_type__name__icontains='Laptop').first()
                        if not laptop:
                            laptop = Asset.objects.filter(assigned_to=emp).first()

                        assignment, created_assign = SoftwareAssignment.objects.get_or_create(
                            software=software,
                            employee=emp,
                            defaults={
                                'asset': laptop,
                                'assigned_by': admin_user,
                                'is_active': True,
                                'notes': f'Confirmed real user assignment for {emp.full_name}.',
                            }
                        )

                        if created_assign:
                            target_device = f' on {laptop.asset_tag}' if laptop else ''
                            SoftwareHistory.objects.create(
                                software=software,
                                action='Assigned',
                                actor=admin_user,
                                actor_name=admin_user.full_name if admin_user else 'System Admin',
                                details=f'Assigned license seat to {emp.full_name} ({emp.employee_id}){target_device}.',
                            )
                            record_audit(
                                actor=admin_user,
                                action='Software Assigned',
                                target_type='Software',
                                target_id=software.software_id,
                                description=f'Assigned {software.name} to {emp.full_name} ({emp.employee_id})',
                            )
                            self.stdout.write(self.style.SUCCESS(f'   ↳ Assigned to: {emp.full_name} ({emp.employee_id}) [Laptop: {laptop.asset_tag if laptop else "None"}]'))

                # Recalculate usage and status
                software.sync_status_and_counts(save=True)

            self.stdout.write(self.style.SUCCESS('\n✓ Real software data import completed successfully!'))
