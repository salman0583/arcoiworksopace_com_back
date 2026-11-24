from django.core.management.base import BaseCommand
from django.utils import timezone
from decimal import Decimal
from datetime import timedelta

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee
from apps.vendors.models import Vendor, VendorType, VendorStatus
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition
from apps.software.models import Software, SoftwareCategory, LicenseType, SoftwareStatus
from apps.procurement.models import (
    ProcurementRequest,
    ProcurementReceivingLog,
    RequestType,
    ProcurementStatus,
    ProcurementPriority,
    ReceivingCondition,
)


class Command(BaseCommand):
    help = 'Seed realistic IT procurement demo data for ARCO IT HUB'

    def handle(self, *args, **options):
        self.stdout.write('Seeding IT Procurement data...')

        # Get or create IT Admin user
        it_admin = User.objects.filter(role=Role.IT_ADMIN).first()
        if not it_admin:
            it_admin = User.objects.filter(role=Role.SUPER_ADMIN).first()
        if not it_admin:
            it_admin = User.objects.create_user(
                email='itadmin@arcofintech.com',
                password='Admin@123!',
                first_name='David',
                last_name='Kumar',
                role=Role.IT_ADMIN,
            )

        # Get or create Employee user
        employee = User.objects.filter(role=Role.EMPLOYEE).first()
        if not employee:
            employee = User.objects.create_user(
                email='employee@arcofintech.com',
                password='Employee@123!',
                first_name='Kevin',
                last_name='Wilson',
                role=Role.EMPLOYEE,
            )

        # Get or create Department
        it_dept = Department.objects.filter(name='IT').first()
        if not it_dept:
            it_dept = Department.objects.create(name='IT', description='Information Technology')

        # Get or create Vendor: Dell Technologies
        dell_vendor = Vendor.objects.filter(name__icontains='Dell').first()
        if not dell_vendor:
            dell_vendor = Vendor.objects.create(
                vendor_id='VND-0001',
                name='Dell Technologies',
                vendor_type=VendorType.HARDWARE_SUPPLIER,
                status=VendorStatus.ACTIVE,
                email='enterprise.sales@dell.com',
                phone='+971 4 391 1111',
                website='https://www.dell.com',
                address='Dubai Internet City, Building 3',
                city='Dubai',
                country='United Arab Emirates',
            )

        # Get or create Asset Type: Laptop & Monitor
        laptop_type, _ = AssetType.objects.get_or_create(
            name='Laptop',
            defaults={'description': 'Enterprise Laptops', 'icon': 'laptop'}
        )
        monitor_type, _ = AssetType.objects.get_or_create(
            name='Monitor',
            defaults={'description': 'Displays and Screens', 'icon': 'monitor'}
        )

        today = timezone.now().date()

        # 1. PR-2026-0001: 3 x Dell Latitude 5440 Laptops (COMPLETED with 3 created assets)
        pr1, created = ProcurementRequest.objects.get_or_create(
            request_id='PR-2026-0001',
            defaults={
                'requester': it_admin,
                'department': it_dept,
                'request_type': RequestType.HARDWARE,
                'item_name': 'Dell Latitude 5440 Laptop',
                'description': '14-inch FHD, Intel Core i7 13th Gen, 16GB RAM, 512GB SSD, Windows 11 Pro Enterprise.',
                'quantity': 3,
                'received_quantity': 3,
                'estimated_unit_cost': Decimal('60000.00'),
                'estimated_total_cost': Decimal('180000.00'),
                'actual_unit_cost': Decimal('58500.00'),
                'actual_total_cost': Decimal('175500.00'),
                'priority': ProcurementPriority.HIGH,
                'business_justification': 'Standard hardware replacements for employees with aging systems.',
                'preferred_vendor': dell_vendor,
                'actual_vendor': dell_vendor,
                'required_by_date': today - timedelta(days=10),
                'status': ProcurementStatus.COMPLETED,
                'order_number': 'PO-2026-001',
                'order_date': today - timedelta(days=20),
                'expected_delivery_date': today - timedelta(days=15),
                'actual_delivery_date': today - timedelta(days=14),
                'approved_by': it_admin,
                'approved_date': timezone.now() - timedelta(days=22),
                'approval_comment': 'Approved by IT Admin under annual hardware budget.',
                'notes': 'Delivered in full by Dell Express logistics.',
            }
        )
        if created:
            ProcurementReceivingLog.objects.create(
                procurement=pr1,
                received_date=today - timedelta(days=14),
                quantity_received=3,
                condition=ReceivingCondition.GOOD,
                notes='All 3 boxes received sealed with chargers and carry sleeves.',
                received_by=it_admin,
            )
            # Create 3 corresponding assets in Asset Management
            for idx, tag in enumerate(['ARCO-LAP-026', 'ARCO-LAP-027', 'ARCO-LAP-028'], start=1):
                Asset.objects.get_or_create(
                    asset_tag=tag,
                    defaults={
                        'asset_type': laptop_type,
                        'name': 'Dell Latitude 5440',
                        'manufacturer': 'Dell',
                        'model': 'Latitude 5440',
                        'serial_number': f'DL-5440-9988{idx}',
                        'status': AssetStatus.AVAILABLE,
                        'condition': AssetCondition.NEW,
                        'location': 'Dubai, UAE',
                        'purchase_date': today - timedelta(days=14),
                        'purchase_price': Decimal('58500.00'),
                        'vendor': dell_vendor.name,
                        'vendor_supplier': dell_vendor,
                        'warranty_start_date': today - timedelta(days=14),
                        'warranty_end_date': today - timedelta(days=14) + timedelta(days=1095),
                        'notes': f'Created from Procurement {pr1.request_id} (PO-2026-001)',
                        'procurement_request': pr1,
                    }
                )

        # 2. PR-2026-0002: Microsoft 365 Business Standard 20 Seats (COMPLETED)
        m365_software = Software.objects.filter(name__icontains='Microsoft 365').first()
        pr2, _ = ProcurementRequest.objects.get_or_create(
            request_id='PR-2026-0002',
            defaults={
                'requester': it_admin,
                'department': it_dept,
                'request_type': RequestType.SOFTWARE,
                'item_name': 'Microsoft 365 Business Standard (20 Licenses)',
                'description': 'Annual cloud subscription license seats for new team members.',
                'quantity': 20,
                'received_quantity': 20,
                'estimated_unit_cost': Decimal('800.00'),
                'estimated_total_cost': Decimal('16000.00'),
                'actual_unit_cost': Decimal('780.00'),
                'actual_total_cost': Decimal('15600.00'),
                'priority': ProcurementPriority.HIGH,
                'business_justification': 'Expansion of operations team requiring Office suite, OneDrive and Teams.',
                'preferred_vendor': dell_vendor,
                'actual_vendor': dell_vendor,
                'required_by_date': today - timedelta(days=8),
                'status': ProcurementStatus.COMPLETED,
                'order_number': 'PO-2026-002',
                'order_date': today - timedelta(days=12),
                'expected_delivery_date': today - timedelta(days=8),
                'actual_delivery_date': today - timedelta(days=7),
                'approved_by': it_admin,
                'approved_date': timezone.now() - timedelta(days=13),
                'approval_comment': 'Approved license renewal and seat expansion.',
                'linked_software': m365_software,
                'notes': 'License keys activated on Microsoft Tenant portal.',
            }
        )

        # 3. PR-2026-0003: 10 x Dell UltraSharp 27" Monitors (PARTIALLY RECEIVED: 6 of 10)
        pr3, created3 = ProcurementRequest.objects.get_or_create(
            request_id='PR-2026-0003',
            defaults={
                'requester': it_admin,
                'department': it_dept,
                'request_type': RequestType.HARDWARE,
                'item_name': 'Dell UltraSharp 27" 4K USB-C Hub Monitor (U2723QE)',
                'description': '4K UHD, IPS Black panel, 90W USB-C Power Delivery, RJ45 Ethernet.',
                'quantity': 10,
                'received_quantity': 6,
                'estimated_unit_cost': Decimal('14000.00'),
                'estimated_total_cost': Decimal('140000.00'),
                'actual_unit_cost': Decimal('13500.00'),
                'actual_total_cost': Decimal('135000.00'),
                'priority': ProcurementPriority.MEDIUM,
                'business_justification': 'Workstation upgrade for software engineering and finance departments.',
                'preferred_vendor': dell_vendor,
                'actual_vendor': dell_vendor,
                'required_by_date': today + timedelta(days=5),
                'status': ProcurementStatus.PARTIALLY_RECEIVED,
                'order_number': 'PO-2026-003',
                'order_date': today - timedelta(days=7),
                'expected_delivery_date': today - timedelta(days=2),
                'approved_by': it_admin,
                'approved_date': timezone.now() - timedelta(days=8),
                'approval_comment': 'Approved for engineering dual-monitor setups.',
                'notes': 'First shipment of 6 received. Backlog of 4 expected next week.',
            }
        )
        if created3:
            ProcurementReceivingLog.objects.create(
                procurement=pr3,
                received_date=today - timedelta(days=2),
                quantity_received=6,
                condition=ReceivingCondition.GOOD,
                notes='Initial shipment of 6 monitors delivered to 2nd floor IT storage.',
                received_by=it_admin,
            )

        # 4. PR-2026-0004: Jabra Evolve2 65 Wireless Headsets (APPROVED)
        pr4, _ = ProcurementRequest.objects.get_or_create(
            request_id='PR-2026-0004',
            defaults={
                'requester': employee,
                'department': it_dept,
                'request_type': RequestType.ACCESSORIES,
                'item_name': 'Jabra Evolve2 65 Bluetooth Headset with Charging Stand',
                'description': 'Active noise cancelling wireless headset for customer support and remote conference calls.',
                'quantity': 5,
                'received_quantity': 0,
                'estimated_unit_cost': Decimal('7500.00'),
                'estimated_total_cost': Decimal('37500.00'),
                'priority': ProcurementPriority.MEDIUM,
                'business_justification': 'Replacements for worn out wired headsets for client support reps.',
                'preferred_vendor': dell_vendor,
                'required_by_date': today + timedelta(days=12),
                'status': ProcurementStatus.APPROVED,
                'approved_by': it_admin,
                'approved_date': timezone.now() - timedelta(days=1),
                'approval_comment': 'Approved. Proceed with PO placement.',
            }
        )

        # 5. PR-2026-0005: Cisco Meraki MR44 Wi-Fi 6 Access Point (SUBMITTED)
        pr5, _ = ProcurementRequest.objects.get_or_create(
            request_id='PR-2026-0005',
            defaults={
                'requester': it_admin,
                'department': it_dept,
                'request_type': RequestType.NETWORK,
                'item_name': 'Cisco Meraki MR44 Wi-Fi 6 Cloud Managed AP',
                'description': 'Dual-band Wi-Fi 6 access point with 2.5 Gbps Multigigabit uplink and PoE support.',
                'quantity': 2,
                'received_quantity': 0,
                'estimated_unit_cost': Decimal('45000.00'),
                'estimated_total_cost': Decimal('90000.00'),
                'priority': ProcurementPriority.HIGH,
                'business_justification': 'Improve wireless coverage in trading floor and conference room B.',
                'preferred_vendor': dell_vendor,
                'required_by_date': today + timedelta(days=14),
                'status': ProcurementStatus.SUBMITTED,
                'notes': 'Pending network survey review.',
            }
        )

        self.stdout.write(self.style.SUCCESS('Successfully seeded IT Procurement demo data!'))
