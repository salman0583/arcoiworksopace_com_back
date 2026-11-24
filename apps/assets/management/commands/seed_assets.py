from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal

from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition, AssetCategory, AssetAssignmentHistory
from apps.employees.models import Employee
from apps.accounts.models import User


class Command(BaseCommand):
    help = 'Seeds standard Asset Types and realistic sample Assets with ARCO-IT-NNNN and ARCO-AD-NNNN tags.'

    def handle(self, *args, **options):
        self.stdout.write("Seeding asset types and assets...")

        # 1. Asset Types (IT and Admin/Facilities)
        types_data = [
            # IT Types
            ('Laptop', 'Portable notebook computers for staff', 'laptop', AssetCategory.IT),
            ('Desktop', 'High-performance workstation desktops', 'desktop', AssetCategory.IT),
            ('Monitor', 'External displays and screens', 'monitor', AssetCategory.IT),
            ('Keyboard', 'Keyboards (mechanical/membrane/wireless)', 'keyboard', AssetCategory.IT),
            ('Mouse', 'Optical and wireless mice', 'mouse', AssetCategory.IT),
            ('Mobile Phone', 'Company-issued mobile devices', 'smartphone', AssetCategory.IT),
            ('Tablet', 'iPads and Android tablets', 'tablet', AssetCategory.IT),
            ('Printer', 'Network and departmental printers', 'printer', AssetCategory.IT),
            ('Headset', 'Noise-canceling headsets for calls', 'headphones', AssetCategory.IT),
            ('Docking Station', 'USB-C / Thunderbolt multi-port docks', 'dock', AssetCategory.IT),
            ('Network Equipment', 'Routers, switches, and access points', 'wifi', AssetCategory.IT),
            ('UPS & Power', 'Uninterruptible power supply units', 'zap', AssetCategory.IT),
            ('Projector & AV', 'Meeting room projectors and video bars', 'projector', AssetCategory.IT),
            ('Other IT Equipment', 'Miscellaneous IT peripherals and accessories', 'box', AssetCategory.IT),
            
            # Admin & Facilities Types
            ('Office Chair', 'Ergonomic task and executive office chairs', 'chair', AssetCategory.ADMIN_FACILITIES),
            ('Office Desk / Table', 'Workstations, standing desks, and conference tables', 'table', AssetCategory.ADMIN_FACILITIES),
            ('Storage Cabinet', 'Filing cabinets, lockers, and credenzas', 'archive', AssetCategory.ADMIN_FACILITIES),
            ('Air Conditioner / HVAC', 'Split AC units, HVAC chillers, and thermostat controls', 'wind', AssetCategory.ADMIN_FACILITIES),
            ('Pantry Equipment', 'Coffee machines, refrigerators, microwaves, water dispensers', 'coffee', AssetCategory.ADMIN_FACILITIES),
            ('Facility Equipment', 'Safety equipment, fire extinguishers, emergency lights', 'shield', AssetCategory.ADMIN_FACILITIES),
        ]

        types_map = {}
        for name, desc, icon, cat in types_data:
            atype, _ = AssetType.objects.get_or_create(
                name=name,
                defaults={'description': desc, 'icon': icon, 'default_category': cat, 'is_active': True}
            )
            atype.default_category = cat
            atype.save(update_fields=['default_category'])
            types_map[name] = atype

        self.stdout.write(self.style.SUCCESS(f"✓ {len(types_map)} Asset Types verified."))

        # 2. Sample Assets
        today = timezone.now().date()
        admin_user = User.objects.filter(role='super_admin').first()

        # Find employees
        emp_kevin = Employee.objects.filter(employee_id='EMP015').first()   # Kevin Wilson (employee)
        emp_lisa = Employee.objects.filter(employee_id='EMP006').first()    # Lisa Anderson (it_support)
        emp_david = Employee.objects.filter(employee_id='EMP005').first()   # David Kumar (it_admin)
        emp_sarah = Employee.objects.filter(employee_id='EMP002').first()   # Sarah Chen (CTO)
        emp_james = Employee.objects.filter(employee_id='EMP001').first()   # James Mitchell (CEO)

        assets_data = [
            # IT Assets (ARCO-IT-0001 ...)
            {
                'asset_tag': 'ARCO-IT-0001',
                'category': AssetCategory.IT,
                'asset_type': types_map['Laptop'],
                'name': 'Dell Latitude 5440 (Developer)',
                'manufacturer': 'Dell',
                'model': 'Latitude 5440',
                'serial_number': 'DL5440-8891-K',
                'status': AssetStatus.ASSIGNED,
                'condition': AssetCondition.GOOD,
                'assigned_to': emp_kevin,
                'assigned_date': today - timedelta(days=90),
                'location': 'Dubai Office, Dev Pod 1',
                'purchase_date': today - timedelta(days=200),
                'purchase_price': Decimal('1450.00'),
                'vendor': 'Dell Middle East',
                'warranty_start_date': today - timedelta(days=200),
                'warranty_end_date': today + timedelta(days=530),
                'notes': 'Issued to Kevin Wilson with standard developer toolchain.',
                'is_acknowledged': True,
                'acknowledged_at': timezone.now() - timedelta(days=88),
            },
            {
                'asset_tag': 'ARCO-IT-0002',
                'category': AssetCategory.IT,
                'asset_type': types_map['Laptop'],
                'name': 'MacBook Pro 14" M3 Pro',
                'manufacturer': 'Apple',
                'model': 'MacBook Pro 14"',
                'serial_number': 'C02G8942MD6T',
                'status': AssetStatus.ASSIGNED,
                'condition': AssetCondition.NEW,
                'assigned_to': emp_sarah,
                'assigned_date': today - timedelta(days=60),
                'location': 'Dubai Office, Executive Wing',
                'purchase_date': today - timedelta(days=70),
                'purchase_price': Decimal('2399.00'),
                'vendor': 'Apple Authorised Reseller',
                'warranty_start_date': today - timedelta(days=70),
                'warranty_end_date': today + timedelta(days=660),
                'notes': 'CTO primary workstation.',
                'is_acknowledged': True,
                'acknowledged_at': timezone.now() - timedelta(days=59),
            },
            {
                'asset_tag': 'ARCO-IT-0003',
                'category': AssetCategory.IT,
                'asset_type': types_map['Laptop'],
                'name': 'ThinkPad T14s Gen 4',
                'manufacturer': 'Lenovo',
                'model': 'ThinkPad T14s',
                'serial_number': 'PF-39A802',
                'status': AssetStatus.ASSIGNED,
                'condition': AssetCondition.GOOD,
                'assigned_to': emp_david,
                'assigned_date': today - timedelta(days=120),
                'location': 'Dubai Office, IT Operations Room',
                'purchase_date': today - timedelta(days=350),
                'purchase_price': Decimal('1320.00'),
                'vendor': 'Lenovo Commercial Store',
                'warranty_start_date': today - timedelta(days=350),
                'warranty_end_date': today + timedelta(days=15),
                'notes': 'IT Admin primary workstation.',
                'is_acknowledged': True,
                'acknowledged_at': timezone.now() - timedelta(days=118),
            },
            {
                'asset_tag': 'ARCO-IT-0021',
                'category': AssetCategory.IT,
                'asset_type': types_map['Monitor'],
                'name': 'Dell UltraSharp 27" 4K USB-C Hub Monitor (U2723QE)',
                'manufacturer': 'Dell',
                'model': 'U2723QE',
                'serial_number': 'CN-0U2723-8821',
                'status': AssetStatus.AVAILABLE,
                'condition': AssetCondition.NEW,
                'assigned_to': None,
                'assigned_date': None,
                'location': 'IT Storage Room A',
                'purchase_date': today - timedelta(days=40),
                'purchase_price': Decimal('620.00'),
                'vendor': 'Dell Middle East',
                'warranty_start_date': today - timedelta(days=40),
                'warranty_end_date': today + timedelta(days=690),
                'notes': 'High color accuracy IPS Black display with 90W power delivery.',
                'is_acknowledged': False,
            },
            {
                'asset_tag': 'ARCO-IT-0022',
                'category': AssetCategory.IT,
                'asset_type': types_map['Printer'],
                'name': 'HP LaserJet Enterprise MFP M528',
                'manufacturer': 'HP',
                'model': 'LaserJet Enterprise M528',
                'serial_number': 'VNB3B09841',
                'status': AssetStatus.AVAILABLE,
                'condition': AssetCondition.GOOD,
                'assigned_to': None,
                'assigned_date': None,
                'location': 'Floor 2 Central Print Station',
                'purchase_date': today - timedelta(days=450),
                'purchase_price': Decimal('1650.00'),
                'vendor': 'HP Direct UAE',
                'warranty_start_date': today - timedelta(days=450),
                'warranty_end_date': today + timedelta(days=280),
                'notes': 'Departmental secure network MFP.',
                'is_acknowledged': False,
            },

            # Admin & Facilities Assets (ARCO-AD-0001 ...)
            {
                'asset_tag': 'ARCO-AD-0001',
                'category': AssetCategory.ADMIN_FACILITIES,
                'asset_type': types_map['Office Chair'],
                'name': 'Herman Miller Aeron Ergonomic Chair (Size B)',
                'manufacturer': 'Herman Miller',
                'model': 'Aeron Onyx Black',
                'serial_number': 'HM-AER-2024-9128',
                'status': AssetStatus.ASSIGNED,
                'condition': AssetCondition.GOOD,
                'assigned_to': emp_james,
                'assigned_date': today - timedelta(days=180),
                'location': 'CEO Suite, Executive Floor',
                'purchase_date': today - timedelta(days=200),
                'purchase_price': Decimal('1495.00'),
                'vendor': 'Herman Miller Commercial',
                'warranty_start_date': today - timedelta(days=200),
                'warranty_end_date': today + timedelta(days=4180),  # 12 yr warranty
                'notes': 'Full PostureFit SL lumbar support.',
                'is_acknowledged': True,
                'acknowledged_at': timezone.now() - timedelta(days=179),
            },
            {
                'asset_tag': 'ARCO-AD-0002',
                'category': AssetCategory.ADMIN_FACILITIES,
                'asset_type': types_map['Office Desk / Table'],
                'name': 'Dual-Motor Standing Desk (160x80cm Oak/Black)',
                'manufacturer': 'Steelcase',
                'model': 'Migration SE Standing Desk',
                'serial_number': 'SC-MIG-8842',
                'status': AssetStatus.ASSIGNED,
                'condition': AssetCondition.GOOD,
                'assigned_to': emp_sarah,
                'assigned_date': today - timedelta(days=150),
                'location': 'CTO Office, Floor 3',
                'purchase_date': today - timedelta(days=180),
                'purchase_price': Decimal('980.00'),
                'vendor': 'Steelcase Workplace Solutions',
                'warranty_start_date': today - timedelta(days=180),
                'warranty_end_date': today + timedelta(days=1645),
                'notes': 'Memory preset controller with anti-collision sensor.',
                'is_acknowledged': True,
                'acknowledged_at': timezone.now() - timedelta(days=148),
            },
            {
                'asset_tag': 'ARCO-AD-0010',
                'category': AssetCategory.ADMIN_FACILITIES,
                'asset_type': types_map['Air Conditioner / HVAC'],
                'name': 'Daikin 2.5 Ton Inverter Split AC Unit',
                'manufacturer': 'Daikin',
                'model': 'FTKF71TV16U',
                'serial_number': 'DK-HVAC-99381',
                'status': AssetStatus.AVAILABLE,
                'condition': AssetCondition.GOOD,
                'assigned_to': None,
                'assigned_date': None,
                'location': 'Server Room 1 HVAC Backup',
                'purchase_date': today - timedelta(days=365),
                'purchase_price': Decimal('2200.00'),
                'vendor': 'Daikin Airconditioning Middle East',
                'warranty_start_date': today - timedelta(days=365),
                'warranty_end_date': today + timedelta(days=730),
                'notes': 'Precision temperature control unit for IT server room.',
                'is_acknowledged': False,
            },
            {
                'asset_tag': 'ARCO-AD-0011',
                'category': AssetCategory.ADMIN_FACILITIES,
                'asset_type': types_map['Pantry Equipment'],
                'name': "De'Longhi Magnifica S Bean-to-Cup Coffee Machine",
                'manufacturer': "De'Longhi",
                'model': 'ECAM22.110.B',
                'serial_number': 'DL-COF-55821',
                'status': AssetStatus.AVAILABLE,
                'condition': AssetCondition.GOOD,
                'assigned_to': None,
                'assigned_date': None,
                'location': 'Floor 2 Main Pantry',
                'purchase_date': today - timedelta(days=120),
                'purchase_price': Decimal('499.00'),
                'vendor': 'Carrefour Commercial UAE',
                'warranty_start_date': today - timedelta(days=120),
                'warranty_end_date': today + timedelta(days=610),
                'notes': 'Daily maintenance and descaling handled by facility team.',
                'is_acknowledged': False,
            },
        ]

        count = 0
        for item in assets_data:
            tag = item['asset_tag']
            asset = Asset.objects.filter(asset_tag=tag).first()
            if not asset:
                asset = Asset.objects.create(**item)
                if asset.assigned_to:
                    AssetAssignmentHistory.objects.get_or_create(
                        asset=asset,
                        employee=asset.assigned_to,
                        action='assigned',
                        defaults={
                            'assigned_date': timezone.now() - timedelta(days=30),
                            'condition_on_assignment': asset.condition,
                            'notes': f'Initial asset assignment to {asset.assigned_to.full_name}',
                            'performed_by': admin_user,
                        }
                    )
            else:
                for k, v in item.items():
                    setattr(asset, k, v)
                asset.save()
            count += 1

        self.stdout.write(self.style.SUCCESS(f"✓ {count} sample Assets seeded/verified."))
