import logging
from decimal import Decimal
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.utils import timezone
from apps.accounts.models import User, Role
from apps.core.services import record_audit, create_notification
from .models import (
    Reimbursement,
    ReimbursementItem,
    ReimbursementStatus,
    ExpenseTransaction,
    ExpenseCategory,
    TransactionType,
    PaymentMethod,
)

logger = logging.getLogger('apps.expenses')


def generate_reimbursement_number() -> str:
    """
    Generate sequential unique reimbursement ID: RMB-YYYY-XXXX
    e.g. RMB-2026-0001
    """
    year = timezone.now().year
    prefix = f"RMB-{year}-"
    last_r = (
        Reimbursement.objects.filter(reimbursement_number__startswith=prefix)
        .order_by('-reimbursement_number')
        .first()
    )
    if not last_r:
        return f"{prefix}0001"
    try:
        last_seq = int(last_r.reimbursement_number.split('-')[-1])
        next_seq = last_seq + 1
    except (ValueError, IndexError):
        next_seq = Reimbursement.objects.filter(reimbursement_number__startswith=prefix).count() + 1
    return f"{prefix}{next_seq:04d}"


def send_reimbursement_email(recipient_email: str, subject: str, headline: str, details_dict: dict, action_text: str = '') -> bool:
    """
    Send standard branded notification email for reimbursement workflow events.
    """
    if not recipient_email:
        return False

    rows_html = "".join([
        f'<tr><td style="padding: 8px 12px; color: #64748B; font-weight: 500; font-size: 13px; width: 140px; border-bottom: 1px solid #F1F5F9;">{k}</td>'
        f'<td style="padding: 8px 12px; color: #0F172A; font-weight: 600; font-size: 13px; border-bottom: 1px solid #F1F5F9;">{v}</td></tr>'
        for k, v in details_dict.items()
    ])

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{subject}</title>
</head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #F4F6F9; margin: 0; padding: 32px 16px; color: #0F172A;">
  <div style="max-width: 520px; margin: 0 auto; background: #ffffff; border-radius: 8px; padding: 32px; border: 1px solid #E2E8F0; box-shadow: 0 1px 3px rgba(0,0,0,0.08);">
    <div style="border-bottom: 1px solid #E2E8F0; padding-bottom: 16px; margin-bottom: 20px;">
      <div style="font-size: 13px; font-weight: 700; color: #071A3B; letter-spacing: 0.5px; text-transform: uppercase;">ARCO WORKPLACE &bull; REIMBURSEMENT</div>
      <div style="font-size: 11px; color: #64748B; margin-top: 2px;">Finance &amp; Operations</div>
    </div>
    <div style="font-size: 16px; font-weight: 700; color: #071A3B; margin-bottom: 12px;">{headline}</div>
    {f'<p style="font-size: 14px; color: #334155; line-height: 1.5; margin-bottom: 20px;">{action_text}</p>' if action_text else ''}
    <div style="background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; overflow: hidden; margin-bottom: 24px;">
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse: collapse;">
        {rows_html}
      </table>
    </div>
    <div style="font-size: 12px; color: #64748B; line-height: 1.5; border-top: 1px solid #E2E8F0; padding-top: 16px; margin-top: 24px;">
      <div>Regards,</div>
      <div style="font-weight: 600; color: #071A3B;">ARCO Workplace Operations</div>
      <div style="font-size: 11px; color: #94A3B8; margin-top: 4px;">Automated notification &bull; Please do not reply.</div>
    </div>
  </div>
</body>
</html>"""

    plain_lines = [f"{subject}\n", headline, action_text, ""]
    for k, v in details_dict.items():
        plain_lines.append(f"{k}: {v}")
    plain_content = "\n".join(plain_lines)

    try:
        if settings.EMAIL_BACKEND in (
            'django.core.mail.backends.console.EmailBackend',
            'django.core.mail.backends.locmem.EmailBackend',
            'django.core.mail.backends.dummy.EmailBackend',
        ):
            logger.info("Reimbursement notification simulated for %s: %s", recipient_email, subject)
            return True

        msg = EmailMultiAlternatives(
            subject=subject,
            body=plain_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient_email],
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send(fail_silently=False)
        logger.info("Reimbursement email sent to %s with subject: %s", recipient_email, subject)
        return True
    except Exception as exc:
        logger.warning("Failed to send reimbursement email to %s: %s", recipient_email, exc)
        return False


def submit_reimbursement(user, data: dict, items_data: list, receipt_file=None) -> Reimbursement:
    """
    Creates and submits a new reimbursement request from an employee or admin.
    """
    with transaction.atomic():
        reimbursement_number = generate_reimbursement_number()

        # Resolve employee profile if available
        employee = getattr(user, 'employee_profile', None)
        if not employee:
            from apps.employees.models import Employee
            employee = Employee.objects.filter(email=user.email).first()

        employee_name = data.get('employee_name') or user.full_name or user.email
        employee_id_code = data.get('employee_id_code') or (employee.employee_id if employee else '')
        department_name = data.get('department_name') or (employee.department.name if employee and employee.department else '')
        manager_name = data.get('manager_name') or (employee.manager.full_name if employee and employee.manager else getattr(settings, 'REIMBURSEMENT_APPROVER_NAME', 'System Administrator'))

        application_date = data.get('application_date') or timezone.localdate()
        purpose = data.get('purpose', '').strip()
        employee_signature = data.get('employee_signature', '')

        reimbursement = Reimbursement(
            reimbursement_number=reimbursement_number,
            applicant_user=user,
            employee=employee,
            employee_name=employee_name,
            employee_id_code=employee_id_code,
            department_name=department_name,
            manager_name=manager_name,
            application_date=application_date,
            purpose=purpose,
            status=ReimbursementStatus.PENDING_APPROVAL,
            employee_signature=employee_signature,
            employee_signature_date=timezone.now(),
            approver_name=getattr(settings, 'REIMBURSEMENT_APPROVER_NAME', 'System Administrator'),
        )

        if receipt_file:
            reimbursement.receipt_attachment = receipt_file

        reimbursement.save()

        # Create line items and compute total
        total = Decimal('0.00')
        for idx, it in enumerate(items_data):
            amt = Decimal(str(it.get('amount', 0)))
            total += amt
            ReimbursementItem.objects.create(
                reimbursement=reimbursement,
                item_date=it.get('item_date') or application_date,
                description=it.get('description', '').strip(),
                expense_type=it.get('expense_type', '').strip() or 'General',
                amount=amt,
                order=idx,
            )

        reimbursement.total_amount = total
        reimbursement.save(update_fields=['total_amount'])

        # Centralized Audit Log
        record_audit(
            actor=user,
            action="Reimbursement Submitted",
            target_type="Reimbursement",
            target_id=reimbursement.reimbursement_number,
            description=f"Submitted reimbursement {reimbursement.reimbursement_number} for ₹{total:,.2f} ({purpose})"
        )

        # In-App Notifications for Super Admins and IT Admins
        admin_users = User.objects.filter(role__in=[Role.SUPER_ADMIN, Role.IT_ADMIN], is_active=True)
        for admin in admin_users:
            create_notification(
                recipient=admin,
                title=f"New Reimbursement: {reimbursement.reimbursement_number}",
                message=f"{employee_name} submitted a reimbursement claim for ₹{total:,.2f} ({purpose})."
            )

        # Email notification to configured approver email
        approver_email = getattr(settings, 'REIMBURSEMENT_APPROVER_EMAIL', 'admin@example.com')
        send_reimbursement_email(
            recipient_email=approver_email,
            subject=f"[Reimbursement Form] New Submission {reimbursement.reimbursement_number} from {employee_name}",
            headline="New Reimbursement Form Submitted for Approval",
            details_dict={
                "Voucher #": reimbursement.reimbursement_number,
                "Employee": f"{employee_name} ({employee_id_code})",
                "Department": department_name,
                "Date": str(application_date),
                "Purpose": purpose,
                "Total Amount": f"₹{total:,.2f}",
                "Line Items": str(len(items_data)),
            },
            action_text="Please review and approve or reject this claim in ARCO Workplace."
        )

        return reimbursement


def approve_reimbursement(
    reimbursement: Reimbursement,
    approver: User,
    manager_signature: str = '',
    approver_name: str = ''
) -> Reimbursement:
    """
    Approve a pending reimbursement claim with approver digital signature.
    """
    with transaction.atomic():
        if reimbursement.status != ReimbursementStatus.PENDING_APPROVAL:
            raise ValueError(f"Cannot approve reimbursement in status '{reimbursement.get_status_display()}'.")

        reimbursement.status = ReimbursementStatus.APPROVED
        reimbursement.approved_by = approver
        reimbursement.approved_at = timezone.now()

        update_fields = ['status', 'approved_by', 'approved_at', 'updated_at']

        if manager_signature:
            reimbursement.manager_signature = manager_signature
            update_fields.append('manager_signature')

        if approver_name:
            reimbursement.approver_name = approver_name
            update_fields.append('approver_name')
        elif approver.full_name:
            reimbursement.approver_name = approver.full_name
            update_fields.append('approver_name')

        reimbursement.save(update_fields=update_fields)

        record_audit(
            actor=approver,
            action="Reimbursement Approved",
            target_type="Reimbursement",
            target_id=reimbursement.reimbursement_number,
            description=f"Approved reimbursement {reimbursement.reimbursement_number} (₹{reimbursement.total_amount:,.2f}) by {reimbursement.approver_name}"
        )

        # In-app notification to applicant
        create_notification(
            recipient=reimbursement.applicant_user,
            title=f"Reimbursement Approved: {reimbursement.reimbursement_number}",
            message=f"Your reimbursement claim {reimbursement.reimbursement_number} for ₹{reimbursement.total_amount:,.2f} has been approved."
        )

        # Email notification to applicant
        send_reimbursement_email(
            recipient_email=reimbursement.applicant_user.email,
            subject=f"[Reimbursement Approved] {reimbursement.reimbursement_number}",
            headline="Your Reimbursement Claim Has Been Approved",
            details_dict={
                "Voucher #": reimbursement.reimbursement_number,
                "Purpose": reimbursement.purpose,
                "Total Amount": f"₹{reimbursement.total_amount:,.2f}",
                "Approved By": approver.full_name or approver.email,
                "Approval Date": reimbursement.approved_at.strftime("%d-%b-%Y %H:%M"),
                "Status": "Approved (Pending Payment)",
            },
            action_text="Your claim is now queued for payout processing by the accounts/finance team."
        )

        return reimbursement


def reject_reimbursement(reimbursement: Reimbursement, actor: User, reason: str) -> Reimbursement:
    """
    Reject a pending reimbursement claim with mandatory justification reason.
    """
    reason = reason.strip() if reason else ''
    if not reason:
        raise ValueError("A rejection reason is mandatory.")

    with transaction.atomic():
        if reimbursement.status != ReimbursementStatus.PENDING_APPROVAL:
            raise ValueError(f"Cannot reject reimbursement in status '{reimbursement.get_status_display()}'.")

        reimbursement.status = ReimbursementStatus.REJECTED
        reimbursement.rejected_by = actor
        reimbursement.rejected_at = timezone.now()
        reimbursement.rejection_reason = reason
        reimbursement.save(update_fields=['status', 'rejected_by', 'rejected_at', 'rejection_reason', 'updated_at'])

        record_audit(
            actor=actor,
            action="Reimbursement Rejected",
            target_type="Reimbursement",
            target_id=reimbursement.reimbursement_number,
            description=f"Rejected reimbursement {reimbursement.reimbursement_number}. Reason: {reason}"
        )

        # In-app notification to applicant
        create_notification(
            recipient=reimbursement.applicant_user,
            title=f"Reimbursement Rejected: {reimbursement.reimbursement_number}",
            message=f"Your reimbursement claim {reimbursement.reimbursement_number} was rejected. Reason: {reason}"
        )

        # Email notification to applicant
        send_reimbursement_email(
            recipient_email=reimbursement.applicant_user.email,
            subject=f"[Reimbursement Update] {reimbursement.reimbursement_number} Rejected",
            headline="Reimbursement Claim Rejected",
            details_dict={
                "Voucher #": reimbursement.reimbursement_number,
                "Purpose": reimbursement.purpose,
                "Total Amount": f"₹{reimbursement.total_amount:,.2f}",
                "Rejected By": actor.full_name or actor.email,
                "Reason": reason,
                "Status": "Rejected",
            },
            action_text="Please check the rejection note above. You may submit a corrected claim if applicable."
        )

        return reimbursement


def mark_reimbursement_paid(
    reimbursement: Reimbursement,
    actor: User,
    payment_method: str = PaymentMethod.CASH,
    payment_reference: str = '',
    record_in_cash_ledger: bool = True
) -> Reimbursement:
    """
    Marks an APPROVED reimbursement as PAID, and optionally creates a corresponding
    outflow transaction in the petty cash ledger for seamless accounting.
    """
    with transaction.atomic():
        if reimbursement.status != ReimbursementStatus.APPROVED:
            raise ValueError(f"Cannot mark reimbursement as paid from status '{reimbursement.get_status_display()}'. It must be APPROVED first.")

        reimbursement.status = ReimbursementStatus.PAID
        reimbursement.paid_by = actor
        reimbursement.paid_at = timezone.now()
        reimbursement.payment_reference = payment_reference

        # Optionally create cash ledger entry
        if record_in_cash_ledger:
            from .services import record_transaction
            reimbursement_cat, _ = ExpenseCategory.objects.get_or_create(
                name='Employee Reimbursements',
                defaults={'is_active': True, 'description': 'Reimbursements paid to employees'}
            )

            tx_data = {
                'transaction_type': TransactionType.CASH_OUT,
                'transaction_date': timezone.localdate(),
                'category': reimbursement_cat,
                'amount': reimbursement.total_amount,
                'payee_or_source': reimbursement.employee_name,
                'payment_method': payment_method,
                'description': f"Reimbursement payout for {reimbursement.reimbursement_number}: {reimbursement.purpose}",
                'authorized_by': reimbursement.approved_by or actor,
            }
            tx = record_transaction(
                data=tx_data,
                recorded_by=actor,
                receipt_file=reimbursement.receipt_attachment
            )
            reimbursement.expense_transaction = tx

        reimbursement.save()

        record_audit(
            actor=actor,
            action="Reimbursement Paid",
            target_type="Reimbursement",
            target_id=reimbursement.reimbursement_number,
            description=f"Processed payment for {reimbursement.reimbursement_number} (₹{reimbursement.total_amount:,.2f})"
        )

        # In-app notification to applicant
        create_notification(
            recipient=reimbursement.applicant_user,
            title=f"Reimbursement Paid: {reimbursement.reimbursement_number}",
            message=f"Payment of ₹{reimbursement.total_amount:,.2f} for claim {reimbursement.reimbursement_number} has been disbursed."
        )

        # Email notification to applicant
        send_reimbursement_email(
            recipient_email=reimbursement.applicant_user.email,
            subject=f"[Reimbursement Paid] {reimbursement.reimbursement_number}",
            headline="Your Reimbursement Payment Has Been Disbursed",
            details_dict={
                "Voucher #": reimbursement.reimbursement_number,
                "Purpose": reimbursement.purpose,
                "Disbursed Amount": f"₹{reimbursement.total_amount:,.2f}",
                "Payment Method": payment_method,
                "Reference": payment_reference or "N/A",
                "Disbursed By": actor.full_name or actor.email,
                "Status": "Paid / Disbursed",
            },
            action_text="Funds have been disbursed according to the payment details above."
        )

        return reimbursement
