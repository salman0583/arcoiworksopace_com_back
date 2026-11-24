from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal

from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition, AssetCategory, AssetAssignmentHistory
from apps.employees.models import Employee, Department
from apps.accounts.models import User
from apps.vendors.models import Vendor, VendorType, VendorStatus


class Command(BaseCommand):
    help = 'Synchronizes real company asset records, accessories checklist, warranty mappings, and redistribution custody chains.'

    def handle(self, *args, **options):
        self.stdout.write("Starting company asset lifecycle and redistribution synchronization...")

        admin_user = User.objects.filter(role='super_admin').first() or User.objects.filter(is_staff=True).first()

        # 1. Ensure Vendors Exist
        dell_vendor, _ = Vendor.objects.get_or_create(
            vendor_id='VND-0001',
            defaults={
                'name': 'Dell Middle East',
                'vendor_type': VendorType.HARDWARE_SUPPLIER,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Enterprise Support Desk',
                'primary_contact_email': 'enterprise-support@dell.com',
                'primary_contact_phone': '+971 4 391 8000',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'notes': 'Official OEM Warranty & Hardware Partner for Dell Latitude / OptiPlex systems.',
            }
        )

        hello_amc, _ = Vendor.objects.get_or_create(
            vendor_id='VND-0013',
            defaults={
                'name': 'Hello AMC',
                'vendor_type': VendorType.IT_SUPPORT,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Support Operations',
                'primary_contact_email': 'support@helloamc.com',
                'primary_contact_phone': '+971 4 450 1200',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'notes': 'Authorized Annual Maintenance Contract (AMC) Partner for post-warranty IT hardware & servicing.',
            }
        )
        self.stdout.write(self.style.SUCCESS(f"✓ Vendors verified: {dell_vendor.name} (VND-0001), {hello_amc.name} (VND-0013)"))

        # 2. Ensure Employees exist (including Saif)
        it_dept = Department.objects.filter(name='IT').first() or Department.objects.first()
        saif_emp, _ = Employee.objects.get_or_create(
            employee_id='10043',
            defaults={
                'full_name': 'Saif',
                'email': 'saif@arcofintech.com',
                'department': it_dept,
                'job_title': 'Operations Specialist',
                'location': 'Dubai Office',
                'joining_date': date(2024, 5, 1),
                'status': 'active',
            }
        )

        # 3. Standard accessories kit helper
        std_kit = {
            'laptop': True,
            'charger': True,
            'mouse': True,
            'keyboard': True,
            'headphone': True,
            'hdmi': True,
            'monitor': False,
        }

        # 4. Update Warranty Providers and Accessories on existing laptops
        for asset in Asset.objects.filter(category=AssetCategory.IT):
            if 'DELL' in asset.asset_tag or (asset.manufacturer and 'dell' in asset.manufacturer.lower()):
                # Determine warranty arrangement
                if asset.warranty_end_date and asset.warranty_end_date > timezone.now().date():
                    asset.vendor = dell_vendor.name
                    asset.vendor_supplier = dell_vendor
                    asset.warranty_provider_type = 'Under Dell warranty'
                else:
                    asset.vendor = hello_amc.name
                    asset.vendor_supplier = hello_amc
                    asset.warranty_provider_type = 'Under Hello AMC'

            if asset.status == AssetStatus.ASSIGNED and not asset.accessories_issued:
                asset.accessories_issued = std_kit

            asset.save()

        # 5. Apply Historical Redistribution Matrices (Screenshot 2)
        # Redistribution 1: Shaik Adnan Sami Kallutla (10019) -> praizy (10041) for ARCO-DELL-BJKQ6Z3
        asset_adnan = Asset.objects.filter(serial_number='BJKQ6Z3').first() or Asset.objects.filter(asset_tag='ARCO-DELL-BJKQ6Z3').first()
        emp_adnan = Employee.objects.filter(employee_id='10019').first()
        emp_praizy = Employee.objects.filter(employee_id='10041').first()

        if asset_adnan and emp_adnan and emp_praizy:
            # Clear old history for clean audit sync
            AssetAssignmentHistory.objects.filter(asset=asset_adnan).delete()
            # 1. Historical assignment to Adnan
            AssetAssignmentHistory.objects.create(
                asset=asset_adnan,
                employee=emp_adnan,
                action='assigned',
                assigned_date=timezone.make_aware(timezone.datetime(2023, 10, 8, 9, 0)),
                return_date=timezone.make_aware(timezone.datetime(2024, 4, 15, 17, 30)),
                condition_on_assignment=AssetCondition.GOOD,
                condition_on_return=AssetCondition.GOOD,
                accessories_issued=std_kit,
                accessories_returned=std_kit,
                reason='initial_issue',
                notes='Assigned upon onboarding. Handed over in good working condition upon project reassignment.',
                performed_by=admin_user,
            )
            # 2. Current assignment to Praizy
            AssetAssignmentHistory.objects.create(
                asset=asset_adnan,
                employee=emp_praizy,
                action='transferred',
                assigned_date=timezone.make_aware(timezone.datetime(2024, 4, 16, 9, 30)),
                return_date=None,
                condition_on_assignment=AssetCondition.GOOD,
                accessories_issued=std_kit,
                reason='redistribution',
                notes='Redistributed from Shaik Adnan Sami Kallutla to Praizy. All accessories verified.',
                performed_by=admin_user,
            )
            asset_adnan.assigned_to = emp_praizy
            asset_adnan.assigned_date = date(2024, 4, 16)
            asset_adnan.status = AssetStatus.ASSIGNED
            asset_adnan.accessories_issued = std_kit
            asset_adnan.save()
            self.stdout.write(self.style.SUCCESS(f"✓ Synced redistribution: {asset_adnan.asset_tag} (Adnan -> Praizy)"))

        # Redistribution 2: Mohammad Mansoor Khan Vanipenta (10014) -> Harshith (10042) for ARCO-DELL-B1W5NZ3
        asset_mansoor = Asset.objects.filter(serial_number='B1W5NZ3').first() or Asset.objects.filter(asset_tag='ARCO-DELL-B1W5NZ3').first()
        emp_mansoor = Employee.objects.filter(employee_id='10014').first()
        emp_harshith = Employee.objects.filter(employee_id='10042').first()

        if asset_mansoor and emp_mansoor and emp_harshith:
            AssetAssignmentHistory.objects.filter(asset=asset_mansoor).delete()
            AssetAssignmentHistory.objects.create(
                asset=asset_mansoor,
                employee=emp_mansoor,
                action='assigned',
                assigned_date=timezone.make_aware(timezone.datetime(2024, 1, 18, 9, 0)),
                return_date=timezone.make_aware(timezone.datetime(2024, 5, 10, 16, 0)),
                condition_on_assignment=AssetCondition.GOOD,
                condition_on_return=AssetCondition.GOOD,
                accessories_issued=std_kit,
                accessories_returned=std_kit,
                reason='initial_issue',
                notes='Initial issue. Returned for redistribution upon hardware allocation update.',
                performed_by=admin_user,
            )
            AssetAssignmentHistory.objects.create(
                asset=asset_mansoor,
                employee=emp_harshith,
                action='transferred',
                assigned_date=timezone.make_aware(timezone.datetime(2024, 5, 11, 10, 0)),
                return_date=None,
                condition_on_assignment=AssetCondition.GOOD,
                accessories_issued=std_kit,
                reason='redistribution',
                notes='Redistributed from Mohammad Mansoor Khan to Harshith.',
                performed_by=admin_user,
            )
            asset_mansoor.assigned_to = emp_harshith
            asset_mansoor.assigned_date = date(2024, 5, 11)
            asset_mansoor.status = AssetStatus.ASSIGNED
            asset_mansoor.accessories_issued = std_kit
            asset_mansoor.save()
            self.stdout.write(self.style.SUCCESS(f"✓ Synced redistribution: {asset_mansoor.asset_tag} (Mansoor -> Harshith)"))

        # Redistribution 3: Shaik Mohammed Kaif (C1001) -> Saif (10043) for ARCO-DELL-BQHSM24
        asset_kaif = Asset.objects.filter(serial_number='BQHSM24').first() or Asset.objects.filter(asset_tag='ARCO-DELL-BQHSM24').first()
        emp_kaif = Employee.objects.filter(employee_id='C1001').first()

        if asset_kaif and emp_kaif and saif_emp:
            AssetAssignmentHistory.objects.filter(asset=asset_kaif).delete()
            AssetAssignmentHistory.objects.create(
                asset=asset_kaif,
                employee=emp_kaif,
                action='assigned',
                assigned_date=timezone.make_aware(timezone.datetime(2023, 10, 8, 9, 0)),
                return_date=timezone.make_aware(timezone.datetime(2024, 6, 1, 18, 0)),
                condition_on_assignment=AssetCondition.GOOD,
                condition_on_return=AssetCondition.GOOD,
                accessories_issued=std_kit,
                accessories_returned=std_kit,
                reason='initial_issue',
                notes='Initial workstation setup. Completed return checklist.',
                performed_by=admin_user,
            )
            AssetAssignmentHistory.objects.create(
                asset=asset_kaif,
                employee=saif_emp,
                action='transferred',
                assigned_date=timezone.make_aware(timezone.datetime(2024, 6, 2, 9, 30)),
                return_date=None,
                condition_on_assignment=AssetCondition.GOOD,
                accessories_issued=std_kit,
                reason='redistribution',
                notes='Redistributed from Shaik Mohammed Kaif to Saif.',
                performed_by=admin_user,
            )
            asset_kaif.assigned_to = saif_emp
            asset_kaif.assigned_date = date(2024, 6, 2)
            asset_kaif.status = AssetStatus.ASSIGNED
            asset_kaif.accessories_issued = std_kit
            asset_kaif.save()
            self.stdout.write(self.style.SUCCESS(f"✓ Synced redistribution: {asset_kaif.asset_tag} (Kaif -> Saif)"))

        # Redistribution 4: Pottipati Sai Sowjanya (10031) -> kalyani (10038) for ARCO-DELL-JTJZM24
        asset_sowjanya = Asset.objects.filter(serial_number='JTJZM24').first() or Asset.objects.filter(asset_tag='ARCO-DELL-JTJZM24').first()
        emp_sowjanya = Employee.objects.filter(employee_id='10031').first()
        emp_kalyani = Employee.objects.filter(employee_id='10038').first()

        if asset_sowjanya and emp_sowjanya and emp_kalyani:
            AssetAssignmentHistory.objects.filter(asset=asset_sowjanya).delete()
            AssetAssignmentHistory.objects.create(
                asset=asset_sowjanya,
                employee=emp_sowjanya,
                action='assigned',
                assigned_date=timezone.make_aware(timezone.datetime(2023, 7, 6, 9, 0)),
                return_date=timezone.make_aware(timezone.datetime(2024, 6, 15, 17, 0)),
                condition_on_assignment=AssetCondition.GOOD,
                condition_on_return=AssetCondition.GOOD,
                accessories_issued=std_kit,
                accessories_returned=std_kit,
                reason='initial_issue',
                notes='Initial issue. Completed return and inspection.',
                performed_by=admin_user,
            )
            AssetAssignmentHistory.objects.create(
                asset=asset_sowjanya,
                employee=emp_kalyani,
                action='transferred',
                assigned_date=timezone.make_aware(timezone.datetime(2024, 6, 16, 9, 30)),
                return_date=None,
                condition_on_assignment=AssetCondition.GOOD,
                accessories_issued=std_kit,
                reason='redistribution',
                notes='Redistributed from Pottipati Sai Sowjanya to Kalyani.',
                performed_by=admin_user,
            )
            asset_sowjanya.assigned_to = emp_kalyani
            asset_sowjanya.assigned_date = date(2024, 6, 16)
            asset_sowjanya.status = AssetStatus.ASSIGNED
            asset_sowjanya.accessories_issued = std_kit
            asset_sowjanya.save()
            self.stdout.write(self.style.SUCCESS(f"✓ Synced redistribution: {asset_sowjanya.asset_tag} (Sowjanya -> Kalyani)"))

        # Ensure single assignment history entry for all currently assigned assets that lack one
        for a in Asset.objects.filter(assigned_to__isnull=False):
            if not AssetAssignmentHistory.objects.filter(asset=a).exists():
                AssetAssignmentHistory.objects.create(
                    asset=a,
                    employee=a.assigned_to,
                    action='assigned',
                    assigned_date=timezone.make_aware(timezone.datetime.combine(a.assigned_date or date(2024, 1, 1), timezone.datetime.min.time())),
                    condition_on_assignment=a.condition,
                    accessories_issued=a.accessories_issued or std_kit,
                    reason='initial_issue',
                    notes=f'Workstation issued to {a.assigned_to.full_name}',
                    performed_by=admin_user,
                )

        self.stdout.write(self.style.SUCCESS("✓ All company asset lifecycles, accessories, and redistribution chains successfully synchronized."))
