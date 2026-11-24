from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal

from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee, EmployeeStatus
from apps.vendors.models import Vendor, VendorType, VendorStatus
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition
from apps.software.models import Software, SoftwareCategory, LicenseType, SoftwareStatus
from apps.procurement.models import (
    ProcurementRequest,
    ProcurementQuotation,
    ProcurementReceivingLog,
    RequestType,
    ProcurementStatus,
    ProcurementPriority,
    ReceivingCondition,
)
from apps.core.models import AuditLog, Notification


class ProcurementTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Users
        self.super_admin = User.objects.create_superuser(
            email='admin@arcofintech.com',
            password='Admin@123!',
            first_name='Admin',
            last_name='User',
            role=Role.SUPER_ADMIN,
        )
        self.it_admin = User.objects.create_user(
            email='itadmin@arcofintech.com',
            password='Admin@123!',
            first_name='David',
            last_name='Kumar',
            role=Role.IT_ADMIN,
        )
        self.it_support = User.objects.create_user(
            email='support@arcofintech.com',
            password='Support@123!',
            first_name='Lisa',
            last_name='Anderson',
            role=Role.IT_SUPPORT,
        )
        self.employee1 = User.objects.create_user(
            email='emp1@arcofintech.com',
            password='Employee@123!',
            first_name='Alice',
            last_name='Wonder',
            role=Role.EMPLOYEE,
        )
        self.employee2 = User.objects.create_user(
            email='emp2@arcofintech.com',
            password='Employee@123!',
            first_name='Bob',
            last_name='Builder',
            role=Role.EMPLOYEE,
        )

        # Department & Employees
        self.dept_it = Department.objects.create(name='IT')
        self.dept_ops = Department.objects.create(name='Operations')

        self.emp_profile1 = Employee.objects.create(
            employee_id='EMP101',
            user=self.employee1,
            full_name='Alice Wonder',
            email='emp1@arcofintech.com',
            department=self.dept_ops,
            job_title='Operations Executive',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )
        self.emp_profile2 = Employee.objects.create(
            employee_id='EMP102',
            user=self.employee2,
            full_name='Bob Builder',
            email='emp2@arcofintech.com',
            department=self.dept_ops,
            job_title='Coordinator',
            joining_date=timezone.now().date(),
            status=EmployeeStatus.ACTIVE,
        )

        # Vendors
        self.vendor = Vendor.objects.create(
            vendor_id='VND-0001',
            name='Dell Technologies',
            vendor_type=VendorType.HARDWARE_SUPPLIER,
            status=VendorStatus.ACTIVE,
        )
        self.vendor_lenovo = Vendor.objects.create(
            vendor_id='VND-0002',
            name='Lenovo Enterprise Solutions',
            vendor_type=VendorType.HARDWARE_SUPPLIER,
            status=VendorStatus.ACTIVE,
        )
        self.vendor_hp = Vendor.objects.create(
            vendor_id='VND-0003',
            name='HP Inc Commercial',
            vendor_type=VendorType.HARDWARE_SUPPLIER,
            status=VendorStatus.ACTIVE,
        )

        # Asset Type
        self.laptop_type = AssetType.objects.create(
            name='Laptop',
            description='Portable laptops',
        )

        # Software
        self.software = Software.objects.create(
            software_id='SW-0001',
            name='Microsoft 365 Business Standard',
            publisher='Microsoft Corporation',
            category=SoftwareCategory.PRODUCTIVITY,
            license_type=LicenseType.SUBSCRIPTION,
            total_licenses=40,
            used_licenses=10,
            status=SoftwareStatus.ACTIVE,
        )

    def test_it_admin_create_procurement_request(self):
        """IT Admin can submit a procurement request, creating audit log."""
        self.client.force_authenticate(user=self.it_admin)
        payload = {
            'item_name': 'Dell Latitude 5440 Laptop',
            'request_type': 'hardware',
            'quantity': 1,
            'estimated_unit_cost': '55000.00',
            'priority': 'high',
            'business_justification': 'Workstation upgrade for operations.',
            'preferred_vendor': self.vendor.id,
        }
        res = self.client.post('/api/v1/procurement/', payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['request_id'].startswith('PR-'))
        self.assertEqual(res.data['status'], 'submitted')
        self.assertEqual(Decimal(str(res.data['estimated_total_cost'])), Decimal('55000.00'))

        # Check audit log
        audit = AuditLog.objects.filter(target_id=res.data['request_id']).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.action, 'Procurement Created')

    def test_employee_procurement_access_forbidden(self):
        """Employees and HR are forbidden from viewing or creating procurement requests directly."""
        self.client.force_authenticate(user=self.employee1)
        res_get = self.client.get('/api/v1/procurement/')
        self.assertEqual(res_get.status_code, status.HTTP_403_FORBIDDEN)

        payload = {
            'item_name': 'Direct Purchase Attempt',
            'request_type': 'hardware',
            'quantity': 1,
            'estimated_unit_cost': '1000.00',
            'priority': 'low',
            'business_justification': 'Trying direct purchasing',
        }
        res_post = self.client.post('/api/v1/procurement/', payload)
        self.assertEqual(res_post.status_code, status.HTTP_403_FORBIDDEN)

        # IT Admin has full access
        self.client.force_authenticate(user=self.it_admin)
        res_admin = self.client.get('/api/v1/procurement/')
        self.assertEqual(res_admin.status_code, status.HTTP_200_OK)

    def test_it_admin_approve_and_reject(self):
        """IT Admin can review, approve, or reject procurement requests."""
        req = ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='Ergonomic Chairs',
            quantity=5,
            estimated_unit_cost=Decimal('8000.00'),
            business_justification='Team expansion.',
            status=ProcurementStatus.SUBMITTED,
        )

        # Mark review
        self.client.force_authenticate(user=self.it_admin)
        res_rev = self.client.post(f'/api/v1/procurement/{req.id}/review/')
        self.assertEqual(res_rev.status_code, status.HTTP_200_OK)
        self.assertEqual(res_rev.data['status'], 'under_review')

        # Approve
        res_app = self.client.post(f'/api/v1/procurement/{req.id}/approve/', {'approval_comment': 'Approved by IT.'})
        self.assertEqual(res_app.status_code, status.HTTP_200_OK)
        self.assertEqual(res_app.data['status'], 'approved')
        self.assertEqual(res_app.data['approved_by'], self.it_admin.id)

        # Requester notified
        notif = Notification.objects.filter(recipient=self.employee1, title__icontains='Approved').first()
        self.assertIsNotNone(notif)

    def test_it_admin_reject_request(self):
        """Rejecting request requires a comment."""
        req = ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='High End Gaming PC',
            quantity=1,
            estimated_unit_cost=Decimal('150000.00'),
            business_justification='Testing.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)
        # Empty comment fails
        res_bad = self.client.post(f'/api/v1/procurement/{req.id}/reject/', {'approval_comment': ''})
        self.assertEqual(res_bad.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid rejection
        res = self.client.post(f'/api/v1/procurement/{req.id}/reject/', {'approval_comment': 'Not approved under IT policy.'})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['status'], 'rejected')

    def test_multiple_quotations_workflow_and_comparison(self):
        """A single purchase request supports multiple vendor quotations, comparison, and vendor selection."""
        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Developer Workstation Laptops',
            quantity=2,
            estimated_unit_cost=Decimal('60000.00'),
            business_justification='New joiner equipment.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)

        # Add Quotation 1: Dell (₹48,000 unit = ₹96,000)
        q1_res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-DELL-101',
            'vendor': self.vendor.id,
            'quotation_date': '2026-09-10',
            'total_amount': '96000.00',
            'unit_price': '48000.00',
            'delivery_timeline': '7 business days',
            'payment_terms': 'Net 30 days',
            'warranty_terms': '3 Years ProSupport',
            'notes': 'Includes laptop bag and mouse',
        })
        self.assertEqual(q1_res.status_code, status.HTTP_201_CREATED)
        q1_id = q1_res.data['id']

        # Add Quotation 2: Lenovo (₹45,500 unit = ₹91,000)
        q2_res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-LEN-208',
            'vendor': self.vendor_lenovo.id,
            'quotation_date': '2026-09-10',
            'total_amount': '91000.00',
            'unit_price': '45500.00',
            'delivery_timeline': '10 business days',
            'payment_terms': 'Net 15 days',
            'warranty_terms': '3 Years Premier Support',
            'notes': 'Bulk discount applied',
        })
        self.assertEqual(q2_res.status_code, status.HTTP_201_CREATED)
        q2_id = q2_res.data['id']

        # Add Quotation 3: HP (₹47,200 unit = ₹94,400)
        q3_res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-HP-301',
            'vendor': self.vendor_hp.id,
            'quotation_date': '2026-09-11',
            'total_amount': '94400.00',
            'unit_price': '47200.00',
            'delivery_timeline': '5 business days',
            'payment_terms': 'Net 30 days',
            'warranty_terms': '3 Years Onsite Care Pack',
            'notes': 'Fast delivery option',
        })
        self.assertEqual(q3_res.status_code, status.HTTP_201_CREATED)
        q3_id = q3_res.data['id']

        # Verify all 3 quotations are attached
        list_res = self.client.get(f'/api/v1/procurement/{req.id}/quotations/')
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_res.data), 3)

        # Verify status automatically progressed to quotations_received
        req.refresh_from_db()
        self.assertEqual(req.status, ProcurementStatus.QUOTATIONS_RECEIVED)

        # Select Lenovo quotation (Q2) with justification
        sel_res = self.client.post(f'/api/v1/procurement/{req.id}/select-quotation/', {
            'quotation_id': q2_id,
            'selection_reason': 'Selected based on lowest total cost and acceptable delivery lead time.',
        })
        self.assertEqual(sel_res.status_code, status.HTTP_200_OK)
        self.assertEqual(sel_res.data['actual_vendor'], self.vendor_lenovo.id)
        self.assertEqual(Decimal(str(sel_res.data['actual_total_cost'])), Decimal('91000.00'))
        self.assertEqual(sel_res.data['selected_quotation'], q2_id)
        self.assertEqual(sel_res.data['selection_reason'], 'Selected based on lowest total cost and acceptable delivery lead time.')

        # Verify other quotations (Q1 and Q3) remain intact in database as alternatives
        q1_obj = ProcurementQuotation.objects.get(pk=q1_id)
        q2_obj = ProcurementQuotation.objects.get(pk=q2_id)
        q3_obj = ProcurementQuotation.objects.get(pk=q3_id)
        self.assertFalse(q1_obj.is_selected)
        self.assertTrue(q2_obj.is_selected)
        self.assertFalse(q3_obj.is_selected)

        # Verify Audit Log
        audit = AuditLog.objects.filter(target_id=req.request_id, action='Vendor Selected').first()
        self.assertIsNotNone(audit)
        self.assertIn('Lenovo Enterprise Solutions', audit.description)

    def test_order_tracking(self):
        """Recording purchase order tracks PO number, vendor, delivery dates, and actual cost."""
        req = ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='Dell Latitude Laptops',
            quantity=3,
            estimated_unit_cost=Decimal('60000.00'),
            business_justification='Replacement laptops.',
            status=ProcurementStatus.APPROVED,
        )

        self.client.force_authenticate(user=self.it_admin)
        payload = {
            'order_number': 'PO-2026-001',
            'order_date': '2026-09-10',
            'actual_vendor_id': self.vendor.id,
            'expected_delivery_date': '2026-09-15',
            'actual_unit_cost': '58500.00',
            'order_notes': 'Discount applied by Dell sales rep.',
        }
        res = self.client.post(f'/api/v1/procurement/{req.id}/order/', payload)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['status'], 'ordered')
        self.assertEqual(res.data['order_number'], 'PO-2026-001')
        self.assertEqual(res.data['actual_vendor'], self.vendor.id)
        self.assertEqual(Decimal(str(res.data['actual_total_cost'])), Decimal('175500.00'))

    def test_partial_and_full_receiving(self):
        """Partial receiving sets status to partially_received; completing quantity sets status to received."""
        req = ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='Dell 27-inch Monitors',
            quantity=10,
            estimated_unit_cost=Decimal('12000.00'),
            business_justification='New office monitors.',
            status=ProcurementStatus.ORDERED,
            order_number='PO-2026-002',
            actual_vendor=self.vendor,
        )

        self.client.force_authenticate(user=self.it_admin)

        # Receive 6 units (partial)
        res1 = self.client.post(f'/api/v1/procurement/{req.id}/receive/', {
            'quantity_received': 6,
            'condition': 'good',
            'notes': '6 units delivered in good shape.',
        })
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data['status'], 'partially_received')
        self.assertEqual(res1.data['received_quantity'], 6)
        self.assertEqual(res1.data['pending_quantity'], 4)
        self.assertFalse(res1.data['is_fully_received'])

        # Attempt to over-receive (e.g. 5 units when only 4 are pending) -> should fail with 400
        res_over = self.client.post(f'/api/v1/procurement/{req.id}/receive/', {
            'quantity_received': 5,
            'condition': 'good',
            'notes': 'Trying to over-receive',
        })
        self.assertEqual(res_over.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('quantity_received', res_over.data)

        # Receive remaining 4 units (full)
        res2 = self.client.post(f'/api/v1/procurement/{req.id}/receive/', {
            'quantity_received': 4,
            'condition': 'good',
            'notes': 'Final 4 units delivered.',
        })
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data['status'], 'received')
        self.assertEqual(res2.data['received_quantity'], 10)
        self.assertEqual(res2.data['pending_quantity'], 0)
        self.assertTrue(res2.data['is_fully_received'])

        # Verify receiving history records both logs
        logs = req.receiving_logs.all()
        self.assertEqual(logs.count(), 2)

    def test_create_asset_from_procurement(self):
        """Creates physical Asset in Asset Management linked to procurement with pre-filled vendor and price."""
        req = ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='Dell Latitude 5440',
            quantity=3,
            estimated_unit_cost=Decimal('60000.00'),
            actual_unit_cost=Decimal('58000.00'),
            business_justification='Replacement laptops.',
            status=ProcurementStatus.RECEIVED,
            actual_vendor=self.vendor,
            order_number='PO-2026-001',
        )

        self.client.force_authenticate(user=self.it_admin)
        asset_payload = {
            'asset_tag': 'ARCO-LAP-026',
            'asset_type_id': self.laptop_type.id,
            'name': 'Dell Latitude 5440 Laptop',
            'manufacturer': 'Dell',
            'model': 'Latitude 5440',
            'serial_number': 'DL-5440-99881',
            'purchase_date': '2026-09-10',
            'purchase_price': '58000.00',
        }
        res = self.client.post(f'/api/v1/procurement/{req.id}/create-asset/', asset_payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['asset_tag'], 'ARCO-LAP-026')

        # Verify asset in Asset Management
        asset = Asset.objects.get(asset_tag='ARCO-LAP-026')
        self.assertEqual(asset.status, AssetStatus.AVAILABLE)
        self.assertEqual(asset.condition, AssetCondition.NEW)
        self.assertEqual(asset.procurement_request, req)
        self.assertEqual(asset.vendor_supplier, self.vendor)
        self.assertEqual(asset.purchase_price, Decimal('58000.00'))

        # Verify procurement created_assets relationship
        self.assertEqual(req.created_assets.count(), 1)
        self.assertEqual(req.created_assets.first().asset_tag, 'ARCO-LAP-026')

    def test_update_software_from_procurement(self):
        """Adding software licenses updates existing Software record without duplicating software."""
        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Microsoft 365 Business Standard 20 Seats',
            request_type=RequestType.SOFTWARE,
            quantity=20,
            estimated_unit_cost=Decimal('800.00'),
            business_justification='License expansion.',
            status=ProcurementStatus.RECEIVED,
            actual_vendor=self.vendor,
        )

        initial_total = self.software.total_licenses  # 40
        self.client.force_authenticate(user=self.it_admin)

        res = self.client.post(f'/api/v1/procurement/{req.id}/update-software/', {
            'software_id': self.software.id,
            'additional_licenses': 20,
            'notes': 'Added 20 seats from PO-2026-003',
        })
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['new_total_licenses'], 60)
        self.assertEqual(res.data['available_licenses'], 60)

        self.software.refresh_from_db()
        self.assertEqual(self.software.total_licenses, 60)

        # Verify linked_software on procurement
        req.refresh_from_db()
        self.assertEqual(req.linked_software, self.software)

    def test_complete_and_cancel_procurement(self):
        """Completing and cancelling procurements updates status and creates audit log."""
        req = ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='USB-C Adapters',
            quantity=5,
            estimated_unit_cost=Decimal('500.00'),
            business_justification='Dongles for meeting room.',
            status=ProcurementStatus.RECEIVED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res_comp = self.client.post(f'/api/v1/procurement/{req.id}/complete/')
        self.assertEqual(res_comp.status_code, status.HTTP_200_OK)
        self.assertEqual(res_comp.data['status'], 'completed')

        # Cancel test
        req_cancel = ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='Unneeded Accessories',
            quantity=2,
            estimated_unit_cost=Decimal('100.00'),
            business_justification='Testing cancel.',
            status=ProcurementStatus.DRAFT,
        )
        self.client.force_authenticate(user=self.it_admin)
        res_canc = self.client.post(f'/api/v1/procurement/{req_cancel.id}/cancel/', {'reason': 'Found in spare closet.'})
        self.assertEqual(res_canc.status_code, status.HTTP_200_OK)
        self.assertEqual(res_canc.data['status'], 'cancelled')

    def test_procurement_stats(self):
        """Stats endpoint returns accurate KPI counters."""
        ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='A',
            quantity=1,
            estimated_unit_cost=Decimal('10.00'),
            business_justification='J',
            status=ProcurementStatus.SUBMITTED,
        )
        ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='B',
            quantity=1,
            estimated_unit_cost=Decimal('20.00'),
            business_justification='J',
            status=ProcurementStatus.APPROVED,
        )
        ProcurementRequest.objects.create(
            requester=self.employee1,
            item_name='C',
            quantity=1,
            estimated_unit_cost=Decimal('30.00'),
            business_justification='J',
            status=ProcurementStatus.ORDERED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.get('/api/v1/procurement/stats/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['pending_approval'], 1)
        self.assertEqual(res.data['approved'], 1)
        self.assertEqual(res.data['ordered'], 1)
        self.assertEqual(res.data['total'], 3)

    def test_quotation_xlsx_upload_and_parsing(self):
        """Uploading an Excel (.xlsx) file automatically parses, validates, and populates line items."""
        import io
        import openpyxl
        from django.core.files.uploadedfile import SimpleUploadedFile

        # Build in-memory Excel file
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Quotation"
        ws.append(["Item Description", "Quantity", "Unit Rate", "Total Amount"])
        ws.append(["Dell 27 Monitor P2722H", 5, 14500.00, 72500.00])
        ws.append(["Dell Wireless Keyboard Mouse KM5221W", 5, 1800.00, 9000.00])

        excel_io = io.BytesIO()
        wb.save(excel_io)
        excel_io.seek(0)

        uploaded_file = SimpleUploadedFile(
            "dell_quotation.xlsx",
            excel_io.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Dell Monitors and Peripherals',
            quantity=5,
            estimated_unit_cost=Decimal('16000.00'),
            business_justification='Monitors for development team.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-DELL-XLSX-01',
            'vendor': self.vendor.id,
            'quotation_date': '2026-09-15',
            'delivery_timeline': '5 business days',
            'payment_terms': 'Net 30 days',
            'attachment': uploaded_file,
        }, format='multipart')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(res.data['total_amount'])), Decimal('81500.00'))

        # Verify parsed items in database
        quotation_id = res.data['id']
        items = ProcurementQuotation.objects.get(pk=quotation_id).items.all()
        self.assertEqual(items.count(), 2)

        item1 = items.filter(row_number=1).first()
        self.assertEqual(item1.item_name, "Dell 27 Monitor P2722H")
        self.assertEqual(item1.quantity, 5)
        self.assertEqual(item1.unit_price, Decimal('14500.00'))
        self.assertEqual(item1.line_total, Decimal('72500.00'))

        item2 = items.filter(row_number=2).first()
        self.assertEqual(item2.item_name, "Dell Wireless Keyboard Mouse KM5221W")
        self.assertEqual(item2.quantity, 5)
        self.assertEqual(item2.unit_price, Decimal('1800.00'))
        self.assertEqual(item2.line_total, Decimal('9000.00'))

    def test_quotation_csv_upload_and_parsing(self):
        """Uploading a CSV (.csv) quotation file parses line items and computes line totals."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        csv_content = (
            "Item Name,Qty,Price,Line Total\n"
            "Lenovo ThinkVision 27 Monitor,4,13900.00,55600.00\n"
            "Lenovo Essential Wireless Combo,4,1500.00,6000.00\n"
        )
        uploaded_file = SimpleUploadedFile(
            "lenovo_quote.csv",
            csv_content.encode('utf-8'),
            content_type="text/csv"
        )

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Lenovo Monitors',
            quantity=4,
            estimated_unit_cost=Decimal('15000.00'),
            business_justification='Monitors for support team.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-LEN-CSV-02',
            'vendor': self.vendor_lenovo.id,
            'quotation_date': '2026-09-15',
            'delivery_timeline': '7 business days',
            'payment_terms': 'Net 15 days',
            'attachment': uploaded_file,
        }, format='multipart')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(res.data['total_amount'])), Decimal('61600.00'))

        quotation_id = res.data['id']
        items = ProcurementQuotation.objects.get(pk=quotation_id).items.all()
        self.assertEqual(items.count(), 2)

    def test_quotation_invalid_extension(self):
        """Uploading an unsupported file format like .exe or .zip is rejected with 400."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        bad_file = SimpleUploadedFile("script.exe", b"binary content", content_type="application/octet-stream")
        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Hardware',
            quantity=1,
            estimated_unit_cost=Decimal('1000.00'),
            business_justification='Test',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-BAD-01',
            'vendor': self.vendor.id,
            'total_amount': '1000.00',
            'attachment': bad_file,
        }, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_quotation_spreadsheet_validation_errors(self):
        """Invalid quantity (<=0) or negative unit price in spreadsheet returns clear row error."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        # Bad quantity (0)
        bad_qty_csv = "Item,Qty,Unit Price\nLaptop,0,50000.00\n"
        uploaded_bad_qty = SimpleUploadedFile("bad_qty.csv", bad_qty_csv.encode('utf-8'), content_type="text/csv")

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Laptops',
            quantity=1,
            estimated_unit_cost=Decimal('50000.00'),
            business_justification='Test',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res_bad_qty = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-ERR-01',
            'vendor': self.vendor.id,
            'attachment': uploaded_bad_qty,
        }, format='multipart')
        self.assertEqual(res_bad_qty.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Quantity must be a positive integer', str(res_bad_qty.data))

        # Bad negative price
        bad_price_csv = "Item,Qty,Unit Price\nLaptop,1,-500.00\n"
        uploaded_bad_price = SimpleUploadedFile("bad_price.csv", bad_price_csv.encode('utf-8'), content_type="text/csv")
        res_bad_price = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-ERR-02',
            'vendor': self.vendor.id,
            'attachment': uploaded_bad_price,
        }, format='multipart')
        self.assertEqual(res_bad_price.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Unit price cannot be negative', str(res_bad_price.data))

    def test_quotation_spreadsheet_skips_section_headers_and_subtotals(self):
        """
        Quotation parser must ignore non-item rows (section headers, subtotals, taxes, notes, footers)
        without failing, while parsing real items with float-quantities (e.g. 10.0).
        """
        from django.core.files.uploadedfile import SimpleUploadedFile

        csv_content = (
            "Item Description,Quantity,Unit Rate,Line Total\n"
            "=== Stationery Supplies ===,,,\n"  # Section header with empty numbers
            "A4 Copier paper eco rise 70gsm,10.0,250.00,2500.00\n"  # Float quantity
            "Permanent Marker Blue,5,30.00,150.00\n"
            "Sub Total,,,\n"  # Subtotal
            "VAT 5%,,,132.50\n"  # Tax
            "Grand Total,,,2782.50\n"  # Grand total
            "Payment Terms: Net 30 Days,,,\n"  # Note/Footer
            ",,,\n"  # Blank row
        )
        uploaded_file = SimpleUploadedFile("stationery_quote.csv", csv_content.encode('utf-8'), content_type="text/csv")

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Office Stationery',
            quantity=15,
            estimated_unit_cost=Decimal('200.00'),
            business_justification='Stationery for office staff.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-STAT-SAFE-01',
            'vendor': self.vendor.id,
            'attachment': uploaded_file,
        }, format='multipart')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        quotation_id = res.data['id']
        items = ProcurementQuotation.objects.get(pk=quotation_id).items.all()
        # Only 2 real items should be created
        self.assertEqual(items.count(), 2)
        item1 = items.filter(row_number=1).first()
        self.assertEqual(item1.item_name, "A4 Copier paper eco rise 70gsm")
        self.assertEqual(item1.quantity, 10)
        self.assertEqual(item1.unit_price, Decimal('250.00'))

        item2 = items.filter(row_number=2).first()
        self.assertEqual(item2.item_name, "Permanent Marker Blue")
        self.assertEqual(item2.quantity, 5)
        self.assertEqual(item2.unit_price, Decimal('30.00'))

    def test_quotation_spreadsheet_multiple_invalid_rows_returns_structured_errors(self):
        """
        Multiple invalid rows in spreadsheet return all structured errors together in res.data['errors'],
        and no partial records are written to the database.
        """
        from django.core.files.uploadedfile import SimpleUploadedFile

        csv_content = (
            "Item Name,Qty,Price\n"
            "A4 Copier paper eco rise 70gsm,0,250.00\n"  # Invalid Qty 0
            "Gel Pens Box,-2,100.00\n"  # Invalid Qty -2
            "Whiteboard Marker,5,-45.00\n"  # Negative price
        )
        uploaded_file = SimpleUploadedFile("multi_err.csv", csv_content.encode('utf-8'), content_type="text/csv")

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Office Stationery',
            quantity=15,
            estimated_unit_cost=Decimal('200.00'),
            business_justification='Stationery for office staff.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-MULTI-ERR',
            'vendor': self.vendor.id,
            'attachment': uploaded_file,
        }, format='multipart')

        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('errors', res.data)
        errors = res.data['errors']
        self.assertEqual(len(errors), 3)

        # Verify structured attributes
        self.assertEqual(errors[0]['row'], 2)
        self.assertEqual(errors[0]['item'], "A4 Copier paper eco rise 70gsm")
        self.assertEqual(errors[0]['field'], "quantity")

        self.assertEqual(errors[1]['row'], 3)
        self.assertEqual(errors[1]['item'], "Gel Pens Box")
        self.assertEqual(errors[1]['field'], "quantity")

        self.assertEqual(errors[2]['row'], 4)
        self.assertEqual(errors[2]['item'], "Whiteboard Marker")
        self.assertEqual(errors[2]['field'], "unit_price")

        # Verify atomic rollback: no quotation created
        self.assertEqual(ProcurementQuotation.objects.filter(quotation_number='Q-MULTI-ERR').count(), 0)

    def test_quotation_unit_vs_quantity_column_mapping_taski_cleaner(self):
        """
        Verify that Excel columns containing Unit/UOM values ('Can', 'Box', 'Nos', 'Bottle', 'Pack')
        are NOT mapped to Quantity. Quantity must be mapped to numeric values (2, 4, 10, etc.).
        """
        import io
        import openpyxl
        from django.core.files.uploadedfile import SimpleUploadedFile

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Quotation"
        # Standard commercial invoice/quotation format with Unit column before Quantity
        ws.append(["S.No", "Description of Material", "Unit", "Quantity", "Unit Rate", "Total Amount"])
        ws.append([1, "TASKI R1 5 LTR BATHROOM CLEANER", "Can", 2, 500.00, 1000.00])
        ws.append([2, "TASKI R2 5 LTR HARD SURFACE CLEANER", "Can", 4, 450.00, 1800.00])
        ws.append([3, "Floor Wiper 24 inch", "Nos", 10, 180.00, 1800.00])
        ws.append([4, "Hand Wash Liquid 5 Ltr", "Bottle", 3, 350.00, 1050.00])
        ws.append([5, "Microfiber Cloth Pack of 4", "Pack", 6, 120.00, 720.00])
        ws.append([6, "Garbage Bags Medium 30 Pcs", "Box", 15, 90.00, 1350.00])

        excel_io = io.BytesIO()
        wb.save(excel_io)
        excel_io.seek(0)

        uploaded_file = SimpleUploadedFile(
            "cleaning_supplies_quotation.xlsx",
            excel_io.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Cleaning Supplies & Housekeeping',
            quantity=40,
            estimated_unit_cost=Decimal('200.00'),
            business_justification='Monthly housekeeping materials.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)
        res = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-CLEAN-01',
            'vendor': self.vendor.id,
            'attachment': uploaded_file,
        }, format='multipart')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(res.data['total_amount'])), Decimal('7720.00'))

        quotation_id = res.data['id']
        items = ProcurementQuotation.objects.get(pk=quotation_id).items.all().order_by('row_number')
        self.assertEqual(items.count(), 6)

        # Row 1: TASKI R1
        it1 = items[0]
        self.assertEqual(it1.item_name, "TASKI R1 5 LTR BATHROOM CLEANER")
        self.assertEqual(it1.quantity, 2)  # Strictly numeric, NOT 'Can'
        self.assertEqual(it1.unit_price, Decimal('500.00'))
        self.assertEqual(it1.line_total, Decimal('1000.00'))
        self.assertIn("Unit: Can", it1.description)

        # Row 2: TASKI R2
        it2 = items[1]
        self.assertEqual(it2.item_name, "TASKI R2 5 LTR HARD SURFACE CLEANER")
        self.assertEqual(it2.quantity, 4)  # Strictly numeric, NOT 'Can'
        self.assertEqual(it2.unit_price, Decimal('450.00'))
        self.assertEqual(it2.line_total, Decimal('1800.00'))
        self.assertIn("Unit: Can", it2.description)

        # Row 3: Floor Wiper (Nos)
        it3 = items[2]
        self.assertEqual(it3.item_name, "Floor Wiper 24 inch")
        self.assertEqual(it3.quantity, 10)
        self.assertEqual(it3.unit_price, Decimal('180.00'))
        self.assertIn("Unit: Nos", it3.description)

        # Row 4: Hand Wash (Bottle)
        it4 = items[3]
        self.assertEqual(it4.item_name, "Hand Wash Liquid 5 Ltr")
        self.assertEqual(it4.quantity, 3)
        self.assertIn("Unit: Bottle", it4.description)

        # Row 5: Microfiber Cloth (Pack)
        it5 = items[4]
        self.assertEqual(it5.item_name, "Microfiber Cloth Pack of 4")
        self.assertEqual(it5.quantity, 6)
        self.assertIn("Unit: Pack", it5.description)

        # Row 6: Garbage Bags (Box)
        it6 = items[5]
        self.assertEqual(it6.item_name, "Garbage Bags Medium 30 Pcs")
        self.assertEqual(it6.quantity, 15)
        self.assertIn("Unit: Box", it6.description)

    def test_quotation_uom_before_and_after_quantity_permutations(self):
        """
        Verify column detection across various header permutations (UOM before Qty, Qty before Unit, etc.).
        """
        from django.core.files.uploadedfile import SimpleUploadedFile

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Office Goods',
            quantity=10,
            estimated_unit_cost=Decimal('100.00'),
            business_justification='Supplies',
            status=ProcurementStatus.SUBMITTED,
        )
        self.client.force_authenticate(user=self.it_admin)

        # Permutation 1: UOM before Qty
        csv1 = "Item Description,UOM,Qty,Rate,Amount\nA4 Paper,Box,5,500.00,2500.00\n"
        f1 = SimpleUploadedFile("uom_first.csv", csv1.encode('utf-8'), content_type="text/csv")
        res1 = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-UOM-FIRST',
            'vendor': self.vendor.id,
            'attachment': f1,
        }, format='multipart')
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)
        it1 = ProcurementQuotation.objects.get(pk=res1.data['id']).items.first()
        self.assertEqual(it1.quantity, 5)
        self.assertEqual(it1.unit_price, Decimal('500.00'))
        self.assertIn("Unit: Box", it1.description)

        # Permutation 2: Qty before Unit
        csv2 = "Item,Quantity,Unit,Price,Total\nBall Pen,10,Box,100.00,1000.00\n"
        f2 = SimpleUploadedFile("qty_first.csv", csv2.encode('utf-8'), content_type="text/csv")
        res2 = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-QTY-FIRST',
            'vendor': self.vendor.id,
            'attachment': f2,
        }, format='multipart')
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)
        it2 = ProcurementQuotation.objects.get(pk=res2.data['id']).items.first()
        self.assertEqual(it2.quantity, 10)
        self.assertEqual(it2.unit_price, Decimal('100.00'))
        self.assertIn("Unit: Box", it2.description)

        # Permutation 3: Pack Unit and Order Qty with basic rate
        csv3 = "Product Name,Pack Unit,Order Qty,Basic Rate,Line Total\nNotebook,5,Nos,200.00,1000.00\n"
        f3 = SimpleUploadedFile("pack_unit.csv", csv3.encode('utf-8'), content_type="text/csv")
        res3 = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-PACK-UNIT',
            'vendor': self.vendor.id,
            'attachment': f3,
        }, format='multipart')
        self.assertEqual(res3.status_code, status.HTTP_201_CREATED)
        it3 = ProcurementQuotation.objects.get(pk=res3.data['id']).items.first()
        self.assertEqual(it3.quantity, 5)
        self.assertEqual(it3.unit_price, Decimal('200.00'))

    def test_housekeeping_multi_vendor_comparison_requirement_38(self):
        """
        Real-world test case from Specification Requirement #38:
        Request: Housekeeping Supplies (Floor Cleaner 10, Tissue Box 20, Garbage Bags 10)
        Vendor A:
          - Floor Cleaner 5 L: 10 @ ₹120 = ₹1,200
          - Tissue Box: 20 @ ₹80 = ₹1,600
          - Garbage Bags: 10 @ ₹150 = ₹1,500
          - Total: ₹4,300
        Vendor B:
          - Floor Cleaner 5 L: 10 @ ₹110 = ₹1,100
          - Tissue Box: 20 @ ₹75 = ₹1,500
          - Garbage Bags: 10 @ ₹160 = ₹1,600
          - Hand Wash 500 ml: 10 @ ₹90 = ₹900
          - Total: ₹5,100
        Assertions:
          - Matched common items: Floor Cleaner, Tissue Box, Garbage Bags
          - Extra item for Vendor B: Hand Wash (Vendor B only, status VENDOR_SPECIFIC)
          - Hand Wash status for Vendor A: NOT_QUOTED (not ₹0)
          - Vendor A: Comparable Total = ₹4,300, Extra = ₹0, Full Quote = ₹4,300
          - Vendor B: Comparable Total = ₹4,200, Extra = ₹900, Full Quote = ₹5,100
          - Vendor B is ₹100 cheaper on comparable like-for-like items (Comparable Total: ₹4,200 vs ₹4,300)
        """
        import io
        import openpyxl
        from django.core.files.uploadedfile import SimpleUploadedFile

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Housekeeping Supplies',
            quantity=10,
            estimated_unit_cost=Decimal('450.00'),
            estimated_total_cost=Decimal('4500.00'),
            business_justification='Monthly office housekeeping supplies replenishment.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)

        # 1. Vendor A spreadsheet (Excel .xlsx)
        wb_a = openpyxl.Workbook()
        ws_a = wb_a.active
        ws_a.title = "Quote A"
        ws_a.append(["Item Name", "Quantity", "Unit Rate", "Total Amount"])
        ws_a.append(["Floor Cleaner 5 L", 10, 120.00, 1200.00])
        ws_a.append(["Tissue Box", 20, 80.00, 1600.00])
        ws_a.append(["Garbage Bags", 10, 150.00, 1500.00])

        io_a = io.BytesIO()
        wb_a.save(io_a)
        io_a.seek(0)
        file_a = SimpleUploadedFile("vendor_a_quote.xlsx", io_a.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        res_a = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-VND-A',
            'vendor': self.vendor.id,
            'quotation_date': '2026-09-16',
            'delivery_timeline': '3 business days',
            'payment_terms': 'Net 30 days',
            'attachment': file_a,
        }, format='multipart')
        self.assertEqual(res_a.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(res_a.data['total_amount'])), Decimal('4300.00'))
        qid_a = res_a.data['id']

        # 2. Vendor B spreadsheet (CSV .csv with extra item: Hand Wash 500 ml)
        csv_b = (
            "Item,Qty,Price,Amount\n"
            "Floor Cleaner 5 L,10,110.00,1100.00\n"
            "Tissue Box,20,75.00,1500.00\n"
            "Garbage Bags,10,160.00,1600.00\n"
            "Hand Wash 500 ml,10,90.00,900.00\n"
        )
        file_b = SimpleUploadedFile("vendor_b_quote.csv", csv_b.encode('utf-8'), content_type="text/csv")

        res_b = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-VND-B',
            'vendor': self.vendor_lenovo.id,
            'quotation_date': '2026-09-16',
            'delivery_timeline': '2 business days',
            'payment_terms': 'Net 15 days',
            'attachment': file_b,
        }, format='multipart')
        self.assertEqual(res_b.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(str(res_b.data['total_amount'])), Decimal('5100.00'))
        qid_b = res_b.data['id']

        # 3. Call Comparison View
        comp_res = self.client.get(f'/api/v1/procurement/{req.id}/quotations/compare/')
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)
        data = comp_res.data

        self.assertTrue(data['is_comparable'])
        self.assertEqual(data['vendors_count'], 2)
        self.assertEqual(data['common_items_count'], 3)
        self.assertEqual(data['total_items_quoted'], 4)
        self.assertEqual(Decimal(str(data['max_savings'])), Decimal('100.00'))

        # Check vendor summaries
        summaries = {s['quotation_id']: s for s in data['vendor_summaries']}
        summary_a = summaries[qid_a]
        summary_b = summaries[qid_b]

        # Vendor A: Comparable = ₹4,300, Extra = ₹0, Full = ₹4,300
        self.assertEqual(Decimal(str(summary_a['comparable_total'])), Decimal('4300.00'))
        self.assertEqual(Decimal(str(summary_a['extra_items_total'])), Decimal('0.00'))
        self.assertEqual(Decimal(str(summary_a['full_quoted_total'])), Decimal('4300.00'))
        self.assertFalse(summary_a['is_lowest_comparable'])
        self.assertEqual(Decimal(str(summary_a['price_variance_from_lowest'])), Decimal('100.00'))

        # Vendor B: Comparable = ₹4,200, Extra = ₹900, Full = ₹5,100
        self.assertEqual(Decimal(str(summary_b['comparable_total'])), Decimal('4200.00'))
        self.assertEqual(Decimal(str(summary_b['extra_items_total'])), Decimal('900.00'))
        self.assertEqual(Decimal(str(summary_b['full_quoted_total'])), Decimal('5100.00'))
        self.assertTrue(summary_b['is_lowest_comparable'])
        self.assertEqual(Decimal(str(summary_b['price_variance_from_lowest'])), Decimal('0.00'))

        # Check item comparison rows
        items_by_name = {it['match_key']: it for it in data['items']}

        # Floor cleaner
        floor_cleaner = items_by_name.get('floor cleaner 5l')
        self.assertIsNotNone(floor_cleaner)
        self.assertEqual(floor_cleaner['match_status'], 'MATCHED')
        self.assertEqual(floor_cleaner['lowest_unit_price'], '110.00')
        self.assertEqual(floor_cleaner['price_difference'], '10.00')
        self.assertTrue(floor_cleaner['vendor_offers'][str(qid_b)]['is_lowest_price'])
        self.assertFalse(floor_cleaner['vendor_offers'][str(qid_a)]['is_lowest_price'])

        # Tissue box
        tissue_box = items_by_name.get('tissue box')
        self.assertIsNotNone(tissue_box)
        self.assertEqual(tissue_box['match_status'], 'MATCHED')
        self.assertEqual(tissue_box['lowest_unit_price'], '75.00')
        self.assertEqual(tissue_box['price_difference'], '5.00')
        self.assertTrue(tissue_box['vendor_offers'][str(qid_b)]['is_lowest_price'])

        # Garbage bags
        garbage_bags = items_by_name.get('garbage bag') or items_by_name.get('garbage bags')
        self.assertIsNotNone(garbage_bags)
        self.assertEqual(garbage_bags['match_status'], 'MATCHED')
        self.assertEqual(garbage_bags['lowest_unit_price'], '150.00')
        self.assertEqual(garbage_bags['price_difference'], '10.00')
        self.assertTrue(garbage_bags['vendor_offers'][str(qid_a)]['is_lowest_price'])

        # Hand wash (extra item)
        hand_wash = items_by_name.get('hand wash 500ml')
        self.assertIsNotNone(hand_wash)
        self.assertEqual(hand_wash['match_status'], 'VENDOR_SPECIFIC')
        self.assertTrue(hand_wash['vendor_offers'][str(qid_b)]['is_quoted'])
        self.assertFalse(hand_wash['vendor_offers'][str(qid_a)]['is_quoted'])
        self.assertEqual(hand_wash['vendor_offers'][str(qid_a)]['status'], 'NOT_QUOTED')
        self.assertEqual(hand_wash['vendor_offers'][str(qid_a)]['label'], 'Not Quoted')

        # 4. Explicit Vendor Selection (Vendor B selected with justification)
        select_res = self.client.post(f'/api/v1/procurement/{req.id}/select-quotation/', {
            'quotation_id': qid_b,
            'selection_reason': 'Selected Vendor B due to lowest comparable total on core items (₹4,200) and essential hand wash inclusion.',
        })
        self.assertEqual(select_res.status_code, status.HTTP_200_OK)
        self.assertEqual(select_res.data['selected_quotation'], qid_b)
        self.assertEqual(select_res.data['actual_vendor'], self.vendor_lenovo.id)
        self.assertEqual(Decimal(str(select_res.data['actual_total_cost'])), Decimal('5100.00'))

        # Check Audit Log
        audit = AuditLog.objects.filter(target_id=req.request_id, action='Vendor Selected').first()
        self.assertIsNotNone(audit)
        self.assertIn('Lenovo Enterprise Solutions', audit.description)
        self.assertIn('₹5100.00', audit.description)

    def test_single_quotation_comparison_state(self):
        """When fewer than 2 quotations exist, compare endpoint returns is_comparable: False with guidance."""
        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Single Quote Item',
            quantity=1,
            estimated_unit_cost=Decimal('1000.00'),
            business_justification='Test single',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)

        # 0 quotes
        res_0 = self.client.get(f'/api/v1/procurement/{req.id}/quotations/compare/')
        self.assertEqual(res_0.status_code, status.HTTP_200_OK)
        self.assertFalse(res_0.data['is_comparable'])
        self.assertIn('Add at least one more vendor quotation to compare', res_0.data['message'])

        # 1 quote
        ProcurementQuotation.objects.create(
            procurement=req,
            quotation_number='Q-ONLY-1',
            vendor=self.vendor,
            total_amount=Decimal('1000.00'),
            uploaded_by=self.it_admin,
        )
        res_1 = self.client.get(f'/api/v1/procurement/{req.id}/quotations/compare/')
        self.assertEqual(res_1.status_code, status.HTTP_200_OK)
        self.assertFalse(res_1.data['is_comparable'])
        self.assertEqual(res_1.data['vendors_count'], 1)

    def test_step2_tests_1_to_8_normalization_ordering_and_differing_counts(self):
        """
        Tests 1 through 8 from User Request Specification:
        - TEST 1: Two quotations with identical items
        - TEST 2: Same items with different prices
        - TEST 3: Quotation A = 5 items, Quotation B = 3 items
        - TEST 4: Extra item only in Vendor A (Stapler, File Folder)
        - TEST 5: Extra item only in Vendor B (Whiteboard Marker)
        - TEST 6: Different item ordering (Vendor A vs Vendor B have reverse/mixed orders)
        - TEST 7: Different capitalization ("A4 PAPER" vs "a4 paper")
        - TEST 8: Different spacing (" A4  Copier  Paper " vs "A4 Copier Paper")
        """
        from django.core.files.uploadedfile import SimpleUploadedFile

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Office Stationery Replenishment',
            quantity=5,
            estimated_unit_cost=Decimal('500.00'),
            business_justification='Quarterly supplies.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)

        # Vendor A: 5 items (A4 Paper, Ball Pen, Notebook, Stapler, File Folder)
        csv_a = (
            "Item Name,Quantity,Unit Rate,Total Price\n"
            "A4 Copier Paper,5,500.00,2500.00\n"
            "Ball Pen,10,100.00,1000.00\n"
            "Notebook,8,200.00,1600.00\n"
            "Stapler,2,150.00,300.00\n"
            "File Folder,15,100.00,1500.00\n"
        )
        file_a = SimpleUploadedFile("quote_vendor_a.csv", csv_a.encode('utf-8'), content_type="text/csv")
        res_a = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-STAT-VND-A',
            'vendor': self.vendor.id,
            'attachment': file_a,
        }, format='multipart')
        self.assertEqual(res_a.status_code, status.HTTP_201_CREATED)
        qid_a = res_a.data['id']

        # Vendor B: 4 items (Different order, different casing, spacing, Notebook, A4 Copier Paper, Ball Pens, Whiteboard Marker)
        csv_b = (
            "Product,Qty,Price,Amount\n"
            "notebook,8,250.00,2000.00\n"
            "  A4   COPIER   PAPER  ,5,550.00,2750.00\n"
            "Whiteboard Marker,4,120.00,480.00\n"
            "Ball Pens,10,90.00,900.00\n"
        )
        file_b = SimpleUploadedFile("quote_vendor_b.csv", csv_b.encode('utf-8'), content_type="text/csv")
        res_b = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-STAT-VND-B',
            'vendor': self.vendor_lenovo.id,
            'attachment': file_b,
        }, format='multipart')
        self.assertEqual(res_b.status_code, status.HTTP_201_CREATED)
        qid_b = res_b.data['id']

        # Compare
        comp_res = self.client.get(f'/api/v1/procurement/{req.id}/quotations/compare/')
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)
        data = comp_res.data

        self.assertTrue(data['is_comparable'])
        self.assertEqual(data['vendors_count'], 2)
        # 3 Common items: a4 copier paper, ball pen, notebook
        self.assertEqual(data['common_items_count'], 3)
        # Total 6 unique items across both quotes: a4 copier paper, ball pen, notebook, stapler, file folder, whiteboard marker
        self.assertEqual(data['total_items_quoted'], 6)

        items_by_key = {it['match_key']: it for it in data['items']}

        # 1. A4 Copier Paper (Matched despite ordering, casing, spacing)
        a4 = items_by_key['a4 copier paper']
        self.assertEqual(a4['match_status'], 'MATCHED')
        self.assertEqual(a4['lowest_unit_price'], '500.00')
        self.assertEqual(a4['highest_unit_price'], '550.00')
        self.assertEqual(a4['price_difference'], '50.00')
        self.assertTrue(a4['vendor_offers'][str(qid_a)]['is_lowest_price'])
        self.assertFalse(a4['vendor_offers'][str(qid_b)]['is_lowest_price'])
        self.assertIn('cheaper by ₹50.00 / unit', a4['comparison_remark'])

        # 2. Ball Pen (Matched despite plural 'Ball Pens')
        pen = items_by_key['ball pen']
        self.assertEqual(pen['match_status'], 'MATCHED')
        self.assertEqual(pen['lowest_unit_price'], '90.00')
        self.assertEqual(pen['price_difference'], '10.00')
        self.assertTrue(pen['vendor_offers'][str(qid_b)]['is_lowest_price'])
        self.assertIn('cheaper by ₹10.00 / unit', pen['comparison_remark'])

        # 3. Notebook (Matched despite different row order)
        notebook = items_by_key['notebook']
        self.assertEqual(notebook['match_status'], 'MATCHED')
        self.assertEqual(notebook['lowest_unit_price'], '200.00')
        self.assertEqual(notebook['price_difference'], '50.00')
        self.assertTrue(notebook['vendor_offers'][str(qid_a)]['is_lowest_price'])

        # 4. Stapler (Extra in Vendor A, Not Quoted by Vendor B)
        stapler = items_by_key['stapler']
        self.assertEqual(stapler['match_status'], 'VENDOR_SPECIFIC')
        self.assertTrue(stapler['vendor_offers'][str(qid_a)]['is_quoted'])
        self.assertFalse(stapler['vendor_offers'][str(qid_b)]['is_quoted'])
        self.assertEqual(stapler['vendor_offers'][str(qid_b)]['status'], 'NOT_QUOTED')
        self.assertEqual(stapler['vendor_offers'][str(qid_b)]['remark'], 'Not Quoted')

        # 5. File Folder (Extra in Vendor A, Not Quoted by Vendor B)
        folder = items_by_key['file folder']
        self.assertEqual(folder['match_status'], 'VENDOR_SPECIFIC')
        self.assertTrue(folder['vendor_offers'][str(qid_a)]['is_quoted'])
        self.assertFalse(folder['vendor_offers'][str(qid_b)]['is_quoted'])

        # 6. Whiteboard Marker (Extra in Vendor B, Not Quoted by Vendor A)
        marker = items_by_key['whiteboard marker']
        self.assertEqual(marker['match_status'], 'VENDOR_SPECIFIC')
        self.assertFalse(marker['vendor_offers'][str(qid_a)]['is_quoted'])
        self.assertTrue(marker['vendor_offers'][str(qid_b)]['is_quoted'])
        self.assertEqual(marker['vendor_offers'][str(qid_a)]['status'], 'NOT_QUOTED')

    def test_step2_test_9_quantity_and_unit_price_differentiation(self):
        """
        TEST 9: Quantity must be considered correctly.
        Vendor A: Paper Qty: 5 @ ₹100 = ₹500
        Vendor B: Paper Qty: 3 @ ₹120 = ₹360
        Assert lowest unit price is Vendor A (₹100 vs ₹120), not fooled by ₹360 line total.
        """
        from django.core.files.uploadedfile import SimpleUploadedFile

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Paper Bundles',
            quantity=5,
            estimated_unit_cost=Decimal('100.00'),
            business_justification='Paper supply.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)

        # Vendor A: Qty 5 @ ₹100 = ₹500
        csv_a = "Item,Qty,Unit Price,Total\nPaper,5,100.00,500.00\n"
        file_a = SimpleUploadedFile("quote_a.csv", csv_a.encode('utf-8'), content_type="text/csv")
        res_a = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-QTY-A',
            'vendor': self.vendor.id,
            'attachment': file_a,
        }, format='multipart')
        qid_a = res_a.data['id']

        # Vendor B: Qty 3 @ ₹120 = ₹360
        csv_b = "Item,Qty,Unit Price,Total\nPaper,3,120.00,360.00\n"
        file_b = SimpleUploadedFile("quote_b.csv", csv_b.encode('utf-8'), content_type="text/csv")
        res_b = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-QTY-B',
            'vendor': self.vendor_lenovo.id,
            'attachment': file_b,
        }, format='multipart')
        qid_b = res_b.data['id']

        comp_res = self.client.get(f'/api/v1/procurement/{req.id}/quotations/compare/')
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)
        data = comp_res.data

        item_row = data['items'][0]
        self.assertEqual(item_row['lowest_unit_price'], '100.00')
        self.assertEqual(item_row['highest_unit_price'], '120.00')
        self.assertEqual(item_row['price_difference'], '20.00')

        # Vendor A is the lowest unit price offer (₹100 vs ₹120)
        self.assertTrue(item_row['vendor_offers'][str(qid_a)]['is_lowest_price'])
        self.assertFalse(item_row['vendor_offers'][str(qid_b)]['is_lowest_price'])
        self.assertEqual(item_row['vendor_offers'][str(qid_b)]['price_delta_from_lowest'], '20.00')

    def test_step2_test_13_three_vendors_comparison(self):
        """
        TEST 13: Comparison dynamically supports 3 or more vendors (Vendor A, Vendor B, Vendor C).
        """
        from django.core.files.uploadedfile import SimpleUploadedFile

        req = ProcurementRequest.objects.create(
            requester=self.it_admin,
            item_name='Network Switches',
            quantity=2,
            estimated_unit_cost=Decimal('25000.00'),
            business_justification='Switch upgrade.',
            status=ProcurementStatus.SUBMITTED,
        )

        self.client.force_authenticate(user=self.it_admin)

        # Quote A (Dell - ₹24,000)
        csv_a = "Item,Qty,Rate\n24-Port Gigabit Switch,2,24000.00\n"
        file_a = SimpleUploadedFile("quote_3a.csv", csv_a.encode('utf-8'), content_type="text/csv")
        res_a = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-3V-A',
            'vendor': self.vendor.id,
            'attachment': file_a,
        }, format='multipart')
        qid_a = res_a.data['id']

        # Quote B (Lenovo - ₹22,500) -> Lowest
        csv_b = "Item,Qty,Rate\n24-Port Gigabit Switch,2,22500.00\n"
        file_b = SimpleUploadedFile("quote_3b.csv", csv_b.encode('utf-8'), content_type="text/csv")
        res_b = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-3V-B',
            'vendor': self.vendor_lenovo.id,
            'attachment': file_b,
        }, format='multipart')
        qid_b = res_b.data['id']

        # Quote C (HP - ₹26,000)
        csv_c = "Item,Qty,Rate\n24-Port Gigabit Switch,2,26000.00\n"
        file_c = SimpleUploadedFile("quote_3c.csv", csv_c.encode('utf-8'), content_type="text/csv")
        res_c = self.client.post(f'/api/v1/procurement/{req.id}/quotations/', {
            'quotation_number': 'Q-3V-C',
            'vendor': self.vendor_hp.id,
            'attachment': file_c,
        }, format='multipart')
        qid_c = res_c.data['id']

        comp_res = self.client.get(f'/api/v1/procurement/{req.id}/quotations/compare/')
        self.assertEqual(comp_res.status_code, status.HTTP_200_OK)
        data = comp_res.data

        self.assertEqual(data['vendors_count'], 3)
        self.assertEqual(len(data['vendors']), 3)

        item = data['items'][0]
        self.assertEqual(item['lowest_unit_price'], '22500.00')
        self.assertEqual(item['highest_unit_price'], '26000.00')
        self.assertEqual(item['price_difference'], '3500.00')

        # Vendor B is lowest
        self.assertTrue(item['vendor_offers'][str(qid_b)]['is_lowest_price'])
        self.assertFalse(item['vendor_offers'][str(qid_a)]['is_lowest_price'])
        self.assertFalse(item['vendor_offers'][str(qid_c)]['is_lowest_price'])

        self.assertEqual(item['vendor_offers'][str(qid_a)]['price_delta_from_lowest'], '1500.00')
        self.assertEqual(item['vendor_offers'][str(qid_c)]['price_delta_from_lowest'], '3500.00')

