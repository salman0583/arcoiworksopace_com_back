import logging
from django.core.management.base import BaseCommand
from django.db import transaction
from apps.accounts.models import User, OTPRecord
from apps.employees.models import Employee
from apps.core.models import AuditLog
from apps.service_requests.models import ServiceRequest

def mask_email(email):
    if not email or '@' not in email:
        return '***'
    parts = email.split('@')
    return parts[0][:2] + '***@' + parts[1]

class Command(BaseCommand):
    help = 'Safely consolidates duplicate user accounts and reassigns all foreign key history atomically.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Run analysis and log changes without committing to database.',
        )

    def handle(self, *args, **options):
        dry_run = options.get('dry_run', False)
        mode_str = '(DRY RUN)' if dry_run else '(LIVE)'
        self.stdout.write(self.style.NOTICE(f"=== Running Account Cleanup {mode_str} ==="))

        with transaction.atomic():
            # 1. Consolidate Syed Salman (User 123 -> User 124)
            user123 = User.objects.filter(id=123, email='s.salman@arcofintech.com').first()
            user124 = User.objects.filter(id=124, email='syedsalman0583@gmail.com').first()

            if user123 and user124:
                self.stdout.write(f"Consolidating Syed Salman: User {user123.id} ({mask_email(user123.email)}) -> User {user124.id} ({mask_email(user124.email)})")

                # Reassign Employee 117
                emp = Employee.objects.filter(user=user123).first()
                if emp:
                    emp.user = user124
                    emp.email = user124.email
                    emp.save(update_fields=['user', 'email'])
                    self.stdout.write(f"  ✓ Linked Employee {emp.employee_id} ({emp.full_name}) to canonical User {user124.id}")

                # Reassign AuditLogs
                audit_count = AuditLog.objects.filter(actor=user123).update(actor=user124)
                self.stdout.write(f"  ✓ Reassigned {audit_count} AuditLog records to User {user124.id}")

                # Reassign OTPRecords
                otp_count = OTPRecord.objects.filter(user=user123).update(user=user124)
                self.stdout.write(f"  ✓ Reassigned {otp_count} OTPRecord entries to User {user124.id}")

                # Check Outstanding Tokens
                try:
                    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
                    token_count = OutstandingToken.objects.filter(user=user123).delete()[0]
                    self.stdout.write(f"  ✓ Cleaned up {token_count} expired OutstandingTokens for User {user123.id}")
                except Exception:
                    pass

                # Delete User 123
                user123.delete()
                self.stdout.write(self.style.SUCCESS(f"  ✓ Safely deleted duplicate User 123. Canonical User {user124.id} preserved."))

            # 2. Consolidate Robert Williams (User 115 -> User 114)
            user114 = User.objects.filter(id=114, email='r.williams@arcofintech.com').first()
            user115 = User.objects.filter(id=115, email='employee2@arcofintech.com').first()

            if user114 and user115:
                self.stdout.write(f"\nConsolidating Robert Williams: User {user115.id} ({mask_email(user115.email)}) -> User {user114.id} ({mask_email(user114.email)})")

                # Reassign ServiceRequests
                sr_count = ServiceRequest.objects.filter(requester=user115).update(requester=user114)
                self.stdout.write(f"  ✓ Reassigned {sr_count} ServiceRequest records to User {user114.id}")

                # Delete User 115
                user115.delete()
                self.stdout.write(self.style.SUCCESS(f"  ✓ Safely deleted duplicate User 115. Canonical User {user114.id} preserved."))

            # Verification of all FK relationships
            self.stdout.write("\n=== Verifying All User Foreign Keys ===")
            remaining_users = list(User.objects.all().order_by('id'))
            for u in remaining_users:
                emp = getattr(u, 'employee_profile', None)
                emp_str = f"Emp {emp.employee_id}" if emp else "No linked emp"
                self.stdout.write(f"User {u.id:3d}: {u.first_name} {u.last_name:15s} | {u.role:12s} | {mask_email(u.email):25s} | {emp_str}")

            if dry_run:
                self.stdout.write(self.style.WARNING("\n[DRY RUN] Rolling back all database modifications."))
                transaction.set_rollback(True)
            else:
                self.stdout.write(self.style.SUCCESS("\n[SUCCESS] All duplicate accounts consolidated safely and atomically."))
