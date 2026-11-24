from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal

from apps.vendors.models import (
    Vendor, VendorType, VendorStatus,
    VendorContact, ContactType,
    Contract, ContractType, ContractStatus,
    VendorHistory
)
from apps.assets.models import Asset
from apps.software.models import Software
from apps.accounts.models import User


class Command(BaseCommand):
    help = 'Seeds standard technology vendors, contacts, contracts, and links existing assets & software.'

    def handle(self, *args, **options):
        self.stdout.write("Seeding vendors, contacts, contracts, and integrations...")

        today = timezone.now().date()
        admin_user = User.objects.filter(role='super_admin').first() or User.objects.first()

        vendors_data = [
            {
                'vendor_id': 'VND-0001',
                'name': 'Dell Middle East',
                'vendor_type': VendorType.HARDWARE_SUPPLIER,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Rahul Kumar',
                'primary_contact_email': 'rahul.kumar@dell-support.ae',
                'primary_contact_phone': '+971 4 391 2000',
                'support_email': 'support@dell.com',
                'support_phone': '+971 800 03570 2741',
                'website': 'https://www.dell.com/ae',
                'address': 'Building 3, Dubai Internet City',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100293848100003',
                'notes': 'Primary corporate laptop and server supplier. Account manager: Rahul Kumar.',
                'contacts': [
                    ('Rahul Kumar', 'Enterprise Account Director', 'rahul.kumar@dell-support.ae', '+971 4 391 2000', ContactType.SALES, True),
                    ('Suresh Nair', 'Senior Technical Account Manager', 'suresh.nair@dell.com', '+971 4 391 2005', ContactType.SUPPORT, False),
                    ('Dell Accounts UAE', 'Finance & Invoicing', 'ar.middleeast@dell.com', '+971 4 391 2010', ContactType.BILLING, False),
                ]
            },
            {
                'vendor_id': 'VND-0002',
                'name': 'Apple Authorised Reseller',
                'vendor_type': VendorType.HARDWARE_SUPPLIER,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Tariq Mansoor',
                'primary_contact_email': 'tariq@apple-reseller.ae',
                'primary_contact_phone': '+971 4 419 8800',
                'support_email': 'support@apple-reseller.ae',
                'support_phone': '+971 800 0444 0407',
                'website': 'https://www.apple.com/ae',
                'address': 'Level 2, Fashion Avenue, The Dubai Mall',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100348291000003',
                'notes': 'Apple enterprise hardware supplier for executive and CTO laptops.',
                'contacts': [
                    ('Tariq Mansoor', 'Corporate Sales Lead', 'tariq@apple-reseller.ae', '+971 4 419 8800', ContactType.PRIMARY, True),
                    ('Genius Bar Enterprise', 'AppleCare Support Coordinator', 'care@apple-reseller.ae', '+971 4 419 8805', ContactType.SUPPORT, False),
                ]
            },
            {
                'vendor_id': 'VND-0003',
                'name': 'Lenovo Commercial Store',
                'vendor_type': VendorType.HARDWARE_SUPPLIER,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Vikram Singh',
                'primary_contact_email': 'vikram@lenovo-uae.com',
                'primary_contact_phone': '+971 4 299 1122',
                'support_email': 'support@lenovo-uae.com',
                'support_phone': '+971 800 03570 3274',
                'website': 'https://www.lenovo.com/ae',
                'address': 'Sheikh Zayed Road, Near Business Bay Metro',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100582910000003',
                'notes': 'ThinkPad and workstation provider for IT administration staff.',
                'contacts': [
                    ('Vikram Singh', 'Commercial Sales Specialist', 'vikram@lenovo-uae.com', '+971 4 299 1122', ContactType.PRIMARY, True),
                ]
            },
            {
                'vendor_id': 'VND-0004',
                'name': 'Al Falak Computers',
                'vendor_type': VendorType.IT_SUPPORT,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Fatima Al-Zahra',
                'primary_contact_email': 'fatima@alfalak.ae',
                'primary_contact_phone': '+971 4 347 5500',
                'support_email': 'support@alfalak.ae',
                'support_phone': '+971 4 347 5511',
                'website': 'https://www.alfalak.ae',
                'address': 'Al Barsha 1, Near Mall of the Emirates',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100918273600003',
                'notes': 'Local IT procurement partner for Dell monitors, accessories, and spare laptops.',
                'contacts': [
                    ('Fatima Al-Zahra', 'Client Relations Director', 'fatima@alfalak.ae', '+971 4 347 5500', ContactType.PRIMARY, True),
                    ('Ibrahim Qureshi', 'Field Support Technician', 'ibrahim@alfalak.ae', '+971 4 347 5522', ContactType.SUPPORT, False),
                ]
            },
            {
                'vendor_id': 'VND-0005',
                'name': 'HP Direct UAE',
                'vendor_type': VendorType.PRINTER_AMC,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Zaid Khan',
                'primary_contact_email': 'zaid@hp-uae.com',
                'primary_contact_phone': '+971 4 883 9900',
                'support_email': 'support@hp-service.ae',
                'support_phone': '+971 800 4782',
                'website': 'https://www.hp.com/ae-en',
                'address': 'Dubai Silicon Oasis HQ Complex',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100112233400003',
                'notes': 'Printer fleet leasing and annual maintenance partner (HP LaserJet).',
                'contacts': [
                    ('Zaid Khan', 'Printer Services Manager', 'zaid@hp-uae.com', '+971 4 883 9900', ContactType.PRIMARY, True),
                    ('HP Helpdesk Middle East', 'Toll Free Customer Support', 'support@hp-service.ae', '+971 800 4782', ContactType.SUPPORT, False),
                ]
            },
            {
                'vendor_id': 'VND-0006',
                'name': 'Amazon Business UAE',
                'vendor_type': VendorType.OFFICE_TECH,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'B2B Procurement Team',
                'primary_contact_email': 'b2b@amazon.ae',
                'primary_contact_phone': '+971 4 458 8000',
                'support_email': 'business-cs@amazon.ae',
                'support_phone': '+971 800 03570 4118',
                'website': 'https://business.amazon.ae',
                'address': 'Al Maryah Island / Dubai Distribution Center',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100445566700003',
                'notes': 'Fast delivery for cables, adapters, wireless keyboards, mice, and peripherals.',
                'contacts': [
                    ('Enterprise Support', 'Commercial Helpdesk', 'b2b@amazon.ae', '+971 4 458 8000', ContactType.SUPPORT, True),
                ]
            },
            {
                'vendor_id': 'VND-0007',
                'name': 'Microsoft Gulf FZ-LLC',
                'vendor_type': VendorType.CLOUD_HOSTING,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Sarah O\'Connor',
                'primary_contact_email': 'sarah.o@microsoft.com',
                'primary_contact_phone': '+971 4 391 7000',
                'support_email': 'support@microsoft.com',
                'support_phone': '+971 800 03570 2872',
                'website': 'https://www.microsoft.com/en-ae',
                'address': 'Building 8, Dubai Internet City',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100778899000003',
                'notes': 'Direct licensing and cloud partner for Microsoft 365, Azure, and Windows 11 Enterprise.',
                'contacts': [
                    ('Sarah O\'Connor', 'Cloud Licensing Strategist', 'sarah.o@microsoft.com', '+971 4 391 7000', ContactType.SALES, True),
                    ('Microsoft Premier Support', 'Enterprise Cloud Escalations', 'premier@microsoft.com', '+971 4 391 7020', ContactType.SUPPORT, False),
                ]
            },
            {
                'vendor_id': 'VND-0008',
                'name': 'Etisalat by e&',
                'vendor_type': VendorType.INTERNET_NETWORK,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Majid Al-Nuaimi',
                'primary_contact_email': 'enterprise@etisalat.ae',
                'primary_contact_phone': '+971 800 5800',
                'support_email': 'business101@etisalat.ae',
                'support_phone': '+971 800 5800',
                'website': 'https://www.etisalat.ae/b2b',
                'address': 'Al Kifaf Commercial Building, Zabeel',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100889900100003',
                'notes': 'Primary Internet Service Provider. Leased lines, VoIP telephony, and office SIP trunking.',
                'contacts': [
                    ('Majid Al-Nuaimi', 'Key Account Manager', 'majid.n@etisalat.ae', '+971 4 301 2222', ContactType.PRIMARY, True),
                    ('Enterprise NOC', 'Network Operations Center (24/7)', 'noc@etisalat.ae', '+971 800 5800', ContactType.TECHNICAL, False),
                ]
            },
            {
                'vendor_id': 'VND-0009',
                'name': 'Cisco Systems UAE',
                'vendor_type': VendorType.SECURITY,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Omar Farooq',
                'primary_contact_email': 'omar.farooq@cisco-uae.com',
                'primary_contact_phone': '+971 4 390 1000',
                'support_email': 'tac@cisco.com',
                'support_phone': '+971 800 03570 2167',
                'website': 'https://www.cisco.com/c/en_ae',
                'address': 'Building 14, Dubai Media City',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100667788900003',
                'notes': 'Firewall, VPN gateways, Cisco AnyConnect, and office networking infrastructure.',
                'contacts': [
                    ('Omar Farooq', 'Security Solutions Engineer', 'omar.farooq@cisco-uae.com', '+971 4 390 1000', ContactType.PRIMARY, True),
                ]
            },
            {
                'vendor_id': 'VND-0010',
                'name': 'JetBrains Partner EMEA',
                'vendor_type': VendorType.SOFTWARE_VENDOR,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Elena Rostova',
                'primary_contact_email': 'licensing@jetbrains-emea.com',
                'primary_contact_phone': '+420 2 4172 2501',
                'support_email': 'support@jetbrains.com',
                'support_phone': '+420 2 4172 2500',
                'website': 'https://www.jetbrains.com',
                'address': 'Kavci Hory Office Park, Prague (Regional EMEA Desk)',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100223344500003',
                'notes': 'Developer IDE tools (IntelliJ IDEA, PyCharm, WebStorm All Products Pack).',
                'contacts': [
                    ('Elena Rostova', 'Regional Account Manager', 'elena@jetbrains-emea.com', '+420 2 4172 2501', ContactType.SALES, True),
                ]
            },
            {
                'vendor_id': 'VND-0011',
                'name': 'Postman Cloud Inc.',
                'vendor_type': VendorType.SOFTWARE_VENDOR,
                'status': VendorStatus.ACTIVE,
                'primary_contact_name': 'Enterprise Sales EMEA',
                'primary_contact_email': 'enterprise@postman.com',
                'primary_contact_phone': '+1 415 890 5543',
                'support_email': 'help@postman.com',
                'support_phone': '+1 415 890 5500',
                'website': 'https://www.postman.com',
                'address': 'Online SaaS (San Francisco / London Hub)',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100998877600003',
                'notes': 'API development and integration testing licenses. Subscription expiring soon!',
                'contacts': [
                    ('SaaS Customer Success', 'Account Executive', 'enterprise@postman.com', '+1 415 890 5543', ContactType.PRIMARY, True),
                ]
            },
            {
                'vendor_id': 'VND-0012',
                'name': 'Legacy BI Systems',
                'vendor_type': VendorType.SOFTWARE_VENDOR,
                'status': VendorStatus.INACTIVE,
                'primary_contact_name': 'Mark Peterson',
                'primary_contact_email': 'mark@legacybi.ae',
                'primary_contact_phone': '+971 4 220 4499',
                'support_email': 'support@legacybi.ae',
                'support_phone': '+971 4 220 4400',
                'website': 'https://www.legacybi.ae',
                'address': 'Al Garhoud Center',
                'city': 'Dubai',
                'country': 'United Arab Emirates',
                'tax_id': 'TRN-100554433200003',
                'notes': 'Former Tableau reseller. Contract terminated; record kept for audit history.',
                'contacts': [
                    ('Mark Peterson', 'Former Account Executive', 'mark@legacybi.ae', '+971 4 220 4499', ContactType.PRIMARY, True),
                ]
            }
        ]

        created_vendors = {}
        for vdata in vendors_data:
            contacts_list = vdata.pop('contacts')
            vendor, created = Vendor.objects.get_or_create(
                vendor_id=vdata['vendor_id'],
                defaults={**vdata, 'created_by': admin_user}
            )
            created_vendors[vendor.name] = vendor

            # Create contacts
            for c_name, c_role, c_email, c_phone, c_type, c_primary in contacts_list:
                VendorContact.objects.get_or_create(
                    vendor=vendor,
                    name=c_name,
                    defaults={
                        'role_title': c_role,
                        'email': c_email,
                        'phone': c_phone,
                        'contact_type': c_type,
                        'is_primary': c_primary,
                    }
                )

            # Record initial history
            if created:
                VendorHistory.objects.create(
                    vendor=vendor,
                    action='Vendor Created',
                    actor=admin_user,
                    actor_name='System Administrator',
                    details=f'Initial vendor onboarding for {vendor.name} ({vendor.vendor_id})'
                )

        self.stdout.write(self.style.SUCCESS(f"✓ {len(created_vendors)} Vendors verified with contacts."))

        # 2. Connect Existing Assets
        self.stdout.write("Linking existing Asset records to Vendors...")
        vendor_aliases = {
            'Dell Middle East': created_vendors['Dell Middle East'],
            'Apple Authorised Reseller': created_vendors['Apple Authorised Reseller'],
            'Lenovo Commercial Store': created_vendors['Lenovo Commercial Store'],
            'Al Falak Computers': created_vendors['Al Falak Computers'],
            'HP Direct UAE': created_vendors['HP Direct UAE'],
            'Amazon Business UAE': created_vendors['Amazon Business UAE'],
        }

        linked_assets_count = 0
        for asset in Asset.objects.all():
            v_name = (asset.vendor or '').strip()
            if v_name in vendor_aliases and not asset.vendor_supplier:
                asset.vendor_supplier = vendor_aliases[v_name]
                asset.save(update_fields=['vendor_supplier'])
                linked_assets_count += 1
            elif not v_name and asset.manufacturer.lower() == 'dell':
                # Default dell to Dell Middle East
                asset.vendor_supplier = created_vendors['Dell Middle East']
                asset.vendor = 'Dell Middle East'
                asset.save(update_fields=['vendor_supplier', 'vendor'])
                linked_assets_count += 1

        self.stdout.write(self.style.SUCCESS(f"✓ {linked_assets_count} Assets connected to official Vendor records."))

        # 3. Connect Existing Software
        self.stdout.write("Linking existing Software records to Vendors...")
        software_vendor_map = {
            'Microsoft 365 Business Standard': created_vendors['Microsoft Gulf FZ-LLC'],
            'Windows 11 Pro OEM': created_vendors['Microsoft Gulf FZ-LLC'],
            'Bitdefender GravityZone Business Security': created_vendors['Cisco Systems UAE'],
            'Cisco AnyConnect Secure Mobility Client': created_vendors['Cisco Systems UAE'],
            'JetBrains All Products Pack': created_vendors['JetBrains Partner EMEA'],
            'Postman Enterprise API Platform': created_vendors['Postman Cloud Inc.'],
            'Legacy Tableau Desktop v2022': created_vendors['Legacy BI Systems'],
        }

        linked_sw_count = 0
        for sw in Software.objects.all():
            if sw.name in software_vendor_map and not sw.vendor:
                sw.vendor = software_vendor_map[sw.name]
                sw.save(update_fields=['vendor'])
                linked_sw_count += 1

        self.stdout.write(self.style.SUCCESS(f"✓ {linked_sw_count} Software records connected to official Vendor records."))

        # 4. Seed Contracts
        self.stdout.write("Seeding maintenance contracts & service agreements...")
        contracts_data = [
            {
                'contract_id': 'CTR-0001',
                'name': 'Dell Latitude Fleet ProSupport & AMC 2026',
                'vendor': created_vendors['Dell Middle East'],
                'contract_type': ContractType.AMC,
                'start_date': date(today.year, 1, 1),
                'end_date': date(today.year, 12, 31),
                'renewal_date': date(today.year, 12, 1),
                'contract_value': Decimal('14500.00'),
                'currency': 'AED',
                'status': ContractStatus.ACTIVE,
                'support_notes': 'SLA: 24/7 phone support, Next Business Day onsite motherboard and screen parts replacement.',
                'notes': 'Covers all 5440 laptops and Latitude developer fleet.'
            },
            {
                'contract_id': 'CTR-0002',
                'name': 'HP LaserJet Enterprise Comprehensive AMC',
                'vendor': created_vendors['HP Direct UAE'],
                'contract_type': ContractType.AMC,
                'start_date': today - timedelta(days=200),

                'end_date': today + timedelta(days=165),
                'renewal_date': today + timedelta(days=135),
                'contract_value': Decimal('6200.00'),
                'currency': 'AED',
                'status': ContractStatus.ACTIVE,
                'support_notes': 'SLA: 4-hour onsite response time during Dubai business hours (Sun-Thu 8am-6pm). Includes toner & drum maintenance.',
                'notes': 'Covers Floor 1 & Floor 2 shared network multifunction printers.'
            },
            {
                'contract_id': 'CTR-0003',
                'name': 'Etisalat Corporate High-Speed Internet Leased Line',
                'vendor': created_vendors['Etisalat by e&'],
                'contract_type': ContractType.INTERNET,
                'start_date': today - timedelta(days=300),
                'end_date': today + timedelta(days=65),
                'renewal_date': today + timedelta(days=35),
                'contract_value': Decimal('36000.00'),
                'currency': 'AED',
                'status': ContractStatus.ACTIVE,
                'support_notes': 'SLA: 99.95% availability guarantee. Dedicated optical fiber circuit ID #DXB-FIBER-8812.',
                'notes': 'Primary office connectivity with static /28 IP block.'
            },
            {
                'contract_id': 'CTR-0004',
                'name': 'Postman Enterprise API Cloud Subscription',
                'vendor': created_vendors['Postman Cloud Inc.'],
                'contract_type': ContractType.SOFTWARE_SUB,
                'start_date': today - timedelta(days=351),
                'end_date': today + timedelta(days=14),  # EXPIRING SOON! (<= 30 days)
                'renewal_date': today + timedelta(days=7),
                'contract_value': Decimal('8400.00'),
                'currency': 'AED',
                'status': ContractStatus.EXPIRING_SOON,
                'support_notes': '25 developer seats with mock servers and CI/CD collection monitors.',
                'notes': 'Renewal quote received from Postman sales team; awaiting IT Director sign-off.'
            },
            {
                'contract_id': 'CTR-0005',
                'name': 'Legacy Tableau BI Server Support',
                'vendor': created_vendors['Legacy BI Systems'],
                'contract_type': ContractType.SUPPORT,
                'start_date': today - timedelta(days=400),
                'end_date': today - timedelta(days=35),  # EXPIRED! (< today)
                'renewal_date': today - timedelta(days=60),
                'contract_value': Decimal('12000.00'),
                'currency': 'AED',
                'status': ContractStatus.EXPIRED,
                'support_notes': 'Standard 8x5 email ticketing support.',
                'notes': 'Replaced by internal PowerBI stack. Contract allowed to lapse.'
            },
        ]

        for cdata in contracts_data:
            Contract.objects.get_or_create(
                contract_id=cdata['contract_id'],
                defaults={**cdata, 'created_by': admin_user}
            )

        self.stdout.write(self.style.SUCCESS(f"✓ {len(contracts_data)} Contracts verified with dynamic expiry dates."))
        self.stdout.write(self.style.SUCCESS("✨ Vendor management seeding complete!"))
