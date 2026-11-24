from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.accounts.models import User, Role
from apps.employees.models import Department, Employee
from apps.procurement.models import (
    ProcurementRequest,
    RequestType,
    ProcurementStatus,
    ProcurementPriority,
)
from apps.core.services import record_audit


class Command(BaseCommand):
    help = 'Seed the 2 real purchasing requests for ARCO IT HUB'

    def handle(self, *args, **options):
        self.stdout.write('Seeding real IT procurement requests...')

        # 1. Fetch real employees & departments
        abdul_rahim_emp = Employee.objects.filter(employee_id='1007').first()
        if not abdul_rahim_emp:
            self.stderr.write(self.style.ERROR('Employee 1007 (Abdul Rahim Sayyed) not found.'))
            return

        abdul_rahim_user = abdul_rahim_emp.user
        if not abdul_rahim_user:
            abdul_rahim_user = User.objects.filter(email='a.sayyed@arcofintech.com').first()

        it_dept = Department.objects.filter(name='IT').first() or abdul_rahim_emp.department
        admin_dept = Department.objects.filter(name='Administration').first()

        admin_user = User.objects.filter(role__in=[Role.SUPER_ADMIN, Role.IT_ADMIN]).first()
        if not admin_user:
            self.stderr.write(self.style.ERROR('Admin user not found.'))
            return

        # ----------------------------------------------------
        # Record 1: Employee-Specific Purchase (Dell Laptop Charger)
        # ----------------------------------------------------
        pr1, created1 = ProcurementRequest.objects.get_or_create(
            request_id='PR-2026-0001',
            defaults={
                'requester': abdul_rahim_user,
                'requested_for': abdul_rahim_emp,
                'department': it_dept,
                'request_type': RequestType.ACCESSORIES,
                'item_name': 'Dell Laptop Charger',
                'description': 'Dell original power adapter replacement for assigned laptop.',
                'quantity': 1,
                'received_quantity': 0,
                'estimated_unit_cost': Decimal('0.00'),
                'estimated_total_cost': Decimal('0.00'),
                'priority': ProcurementPriority.MEDIUM,
                'business_justification': "The employee's current laptop charger is damaged and a replacement is required for regular work.",
                'status': ProcurementStatus.SUBMITTED,
            }
        )
        if not created1:
            pr1.requester = abdul_rahim_user
            pr1.requested_for = abdul_rahim_emp
            pr1.department = it_dept
            pr1.request_type = RequestType.ACCESSORIES
            pr1.item_name = 'Dell Laptop Charger'
            pr1.description = 'Dell original power adapter replacement for assigned laptop.'
            pr1.quantity = 1
            pr1.priority = ProcurementPriority.MEDIUM
            pr1.business_justification = "The employee's current laptop charger is damaged and a replacement is required for regular work."
            pr1.status = ProcurementStatus.SUBMITTED
            pr1.save()

        record_audit(
            actor=abdul_rahim_user,
            action='Procurement Created',
            target_type='Procurement',
            target_id=pr1.request_id,
            description=f'Created procurement request {pr1.request_id} for {pr1.item_name} (Qty: {pr1.quantity})',
        )
        self.stdout.write(self.style.SUCCESS(f'✓ Created/Updated Request 1: {pr1.request_id} — {pr1.item_name} for {abdul_rahim_emp.full_name}'))

        # ----------------------------------------------------
        # Record 2: Company-Wide Office Requirement (Office Supplies)
        # ----------------------------------------------------
        pr2, created2 = ProcurementRequest.objects.get_or_create(
            request_id='PR-2026-0002',
            defaults={
                'requester': admin_user,
                'requested_for': None,  # Company-wide, not an individual employee
                'department': admin_dept or it_dept,
                'request_type': RequestType.OFFICE_SUPPLIES,
                'item_name': 'Office Supplies & Stationery (A4 Copier Paper, Ball Pens, Notebooks)',
                'description': 'Bulk office stationery supplies for daily workplace administration and company operations.',
                'quantity': 1,
                'received_quantity': 0,
                'estimated_unit_cost': Decimal('0.00'),
                'estimated_total_cost': Decimal('0.00'),
                'priority': ProcurementPriority.MEDIUM,
                'business_justification': 'Regular office stationery requirement for daily company operations.',
                'status': ProcurementStatus.SUBMITTED,
            }
        )
        if not created2:
            pr2.requester = admin_user
            pr2.requested_for = None
            pr2.department = admin_dept or it_dept
            pr2.request_type = RequestType.OFFICE_SUPPLIES
            pr2.item_name = 'Office Supplies & Stationery (A4 Copier Paper, Ball Pens, Notebooks)'
            pr2.description = 'Bulk office stationery supplies for daily workplace administration and company operations.'
            pr2.quantity = 1
            pr2.priority = ProcurementPriority.MEDIUM
            pr2.business_justification = 'Regular office stationery requirement for daily company operations.'
            pr2.status = ProcurementStatus.SUBMITTED
            pr2.save()

        record_audit(
            actor=admin_user,
            action='Procurement Created',
            target_type='Procurement',
            target_id=pr2.request_id,
            description=f'Created procurement request {pr2.request_id} for {pr2.item_name} (Qty: {pr2.quantity})',
        )
        self.stdout.write(self.style.SUCCESS(f'✓ Created/Updated Request 2: {pr2.request_id} — {pr2.item_name} (Company-Wide)'))

        self.stdout.write(self.style.SUCCESS('\nAll 2 real purchasing requests successfully imported and audited.'))
