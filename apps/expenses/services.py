import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum, Count, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.services import record_audit
from .models import (
    ExpenseTransaction,
    ExpenseCategory,
    CashReconciliation,
    TransactionType,
    TransactionStatus,
    PaymentMethod,
)

logger = logging.getLogger('apps.expenses')


def generate_voucher_number(transaction_type: str, transaction_date: date) -> str:
    """
    Generate unique, concurrency-safe sequential voucher number.
    Format:
      CASH_IN:  VCH-IN-YYYY-XXXX   (e.g. VCH-IN-2026-0001)
      CASH_OUT: VCH-EXP-YYYY-XXXX  (e.g. VCH-EXP-2026-0001)

    Sequence gaps resulting from rolled-back transactions are acceptable;
    duplicate voucher numbers are strictly prohibited.
    """
    prefix = 'VCH-IN' if transaction_type == TransactionType.CASH_IN else 'VCH-EXP'
    year_str = transaction_date.strftime('%Y')
    pattern = f"{prefix}-{year_str}-"

    # Query latest voucher for this prefix and year with lock
    last_tx = (
        ExpenseTransaction.objects.select_for_update()
        .filter(voucher_number__startswith=pattern)
        .order_by('-voucher_number')
        .first()
    )

    if last_tx:
        try:
            last_seq = int(last_tx.voucher_number.split('-')[-1])
            new_seq = last_seq + 1
        except (ValueError, IndexError):
            new_seq = 1
    else:
        new_seq = 1

    candidate = f"{pattern}{new_seq:04d}"
    # Guard against collision
    while ExpenseTransaction.objects.filter(voucher_number=candidate).exists():
        new_seq += 1
        candidate = f"{pattern}{new_seq:04d}"

    return candidate


def get_available_balance(as_of_date=None) -> Decimal:
    """
    Calculate live available cash balance from all POSTED transactions.
    Invariant: Balance = Sum(POSTED Cash In) - Sum(POSTED Cash Out)
    """
    qs = ExpenseTransaction.objects.filter(status=TransactionStatus.POSTED)
    if as_of_date:
        qs = qs.filter(transaction_date__lte=as_of_date)

    total_in = qs.filter(transaction_type=TransactionType.CASH_IN).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']

    total_out = qs.filter(transaction_type=TransactionType.CASH_OUT).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']

    return Decimal(str(total_in)) - Decimal(str(total_out))


def recalculate_ledger_balances_atomic() -> Decimal:
    """
    Recalculate running balance across all transactions in deterministic chronological order:
    (transaction_date ASC, created_at ASC, id ASC).

    Must be called inside an active transaction.atomic() block.
    """
    txs = (
        ExpenseTransaction.objects.select_for_update()
        .order_by('transaction_date', 'created_at', 'id')
    )

    running_acc = Decimal('0.00')
    for tx in txs:
        if tx.status == TransactionStatus.POSTED:
            if tx.transaction_type == TransactionType.CASH_IN:
                running_acc += tx.amount
            else:
                running_acc -= tx.amount

        if tx.running_balance != running_acc:
            tx.running_balance = running_acc
            tx.save(update_fields=['running_balance', 'updated_at'])

    return running_acc


def record_transaction(data: dict, recorded_by, receipt_file=None) -> ExpenseTransaction:
    """
    Atomically record a new ExpenseTransaction with concurrency lock and balance verification.
    """
    with transaction.atomic():
        # Lock active records to prevent dirty reads during concurrent creation
        list(ExpenseTransaction.objects.select_for_update().filter(status=TransactionStatus.POSTED))

        current_balance = get_available_balance()
        tx_type = data['transaction_type']
        amount = Decimal(str(data['amount']))

        if amount <= Decimal('0.00'):
            raise ValidationError({'amount': 'Transaction amount must be strictly greater than ₹0.00.'})

        # Enforce negative balance protection for Cash Outflows
        if tx_type == TransactionType.CASH_OUT:
            if amount > current_balance:
                raise ValidationError({
                    'amount': f"Insufficient cash balance. Current available balance is ₹{current_balance:.2f}, but requested expense is ₹{amount:.2f}."
                })
            expected_balance = current_balance - amount
        else:
            expected_balance = current_balance + amount

        tx_date = data.get('transaction_date') or timezone.now().date()
        voucher_num = generate_voucher_number(tx_type, tx_date)

        category = data.get('category')
        if category and not category.is_active:
            raise ValidationError({'category': f"Category '{category.name}' is inactive and cannot be selected."})

        tx = ExpenseTransaction.objects.create(
            voucher_number=voucher_num,
            transaction_type=tx_type,
            transaction_date=tx_date,
            category=category,
            amount=amount,
            running_balance=expected_balance,
            payee_or_source=data['payee_or_source'],
            payment_method=data.get('payment_method', PaymentMethod.CASH),
            description=data.get('description', ''),
            authorized_by=data['authorized_by'],
            recorded_by=recorded_by,
            receipt_attachment=receipt_file,
            status=TransactionStatus.POSTED,
            record_type=data.get('record_type', 'REAL'),
        )

        # Recalculate downstream balances in case of backdated entry
        recalculate_ledger_balances_atomic()
        tx.refresh_from_db()

        # Audit logging
        action_name = "Cash Top-Up Added" if tx_type == TransactionType.CASH_IN else "Expense Recorded"
        cat_name = tx.category.name if tx.category else 'No Category'
        record_audit(
            actor=recorded_by,
            action=action_name,
            target_type="ExpenseTransaction",
            target_id=tx.voucher_number,
            description=f"{action_name}: ₹{tx.amount:.2f} for '{tx.payee_or_source}' [{cat_name}]"
        )

        return tx


def void_transaction(tx_id: int, user, void_reason: str) -> ExpenseTransaction:
    """
    Atomically void an existing POSTED transaction, record audit trail, and recalculate balances.
    """
    if not void_reason or len(void_reason.strip()) < 3:
        raise ValidationError({'void_reason': 'A meaningful void justification of at least 3 characters is mandatory.'})

    with transaction.atomic():
        try:
            tx = ExpenseTransaction.objects.select_for_update().get(pk=tx_id)
        except ExpenseTransaction.DoesNotExist:
            raise ValidationError({'detail': f'Expense transaction with ID {tx_id} does not exist.'})

        if tx.status == TransactionStatus.VOIDED:
            raise ValidationError({'detail': f'Transaction {tx.voucher_number} is already voided.'})

        # Pre-check: If voiding a CASH_IN, verify that subsequent expenses will not cause negative balance
        if tx.transaction_type == TransactionType.CASH_IN:
            # Simulate balance timeline without this CASH_IN
            txs = (
                ExpenseTransaction.objects.select_for_update()
                .filter(status=TransactionStatus.POSTED)
                .exclude(pk=tx.id)
                .order_by('transaction_date', 'created_at', 'id')
            )
            sim_balance = Decimal('0.00')
            for item in txs:
                if item.transaction_type == TransactionType.CASH_IN:
                    sim_balance += item.amount
                else:
                    sim_balance -= item.amount
                    if sim_balance < Decimal('0.00'):
                        raise ValidationError({
                            'detail': f"Cannot void this Cash Top-Up ({tx.voucher_number}). Subsequent expenses depend on this cash and voiding it would result in a negative cash position (₹{sim_balance:.2f})."
                        })

        tx.status = TransactionStatus.VOIDED
        tx.void_reason = void_reason.strip()
        tx.voided_by = user
        tx.voided_at = timezone.now()
        tx.save(update_fields=['status', 'void_reason', 'voided_by', 'voided_at', 'updated_at'])

        # Recalculate all affected downstream balances
        recalculate_ledger_balances_atomic()
        tx.refresh_from_db()

        # Audit logging
        record_audit(
            actor=user,
            action="Transaction Voided",
            target_type="ExpenseTransaction",
            target_id=tx.voucher_number,
            description=f"Voided {tx.voucher_number} (₹{tx.amount:.2f}). Reason: {tx.void_reason}"
        )

        return tx


def get_low_balance_threshold() -> Decimal:
    """Returns configurable low cash balance threshold (defaults to ₹20,000.00)."""
    val = getattr(settings, 'OFFICE_EXPENSES_LOW_BALANCE_THRESHOLD', Decimal('20000.00'))
    return Decimal(str(val))


def get_expense_summary(start_date=None, end_date=None) -> dict:
    """
    Generate real-time executive and operational summary metrics for Office Expenses.
    No dummy/fake numbers: all figures derived directly from database transactions.
    """
    today = timezone.now().date()
    month_start = start_date or date(today.year, today.month, 1)
    month_end = end_date or today

    current_balance = get_available_balance()
    low_balance_threshold = get_low_balance_threshold()
    is_low_balance = current_balance < low_balance_threshold

    # All-time statistics
    all_posted = ExpenseTransaction.objects.filter(status=TransactionStatus.POSTED)
    total_cash_in_all = all_posted.filter(transaction_type=TransactionType.CASH_IN).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']
    total_cash_out_all = all_posted.filter(transaction_type=TransactionType.CASH_OUT).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']
    total_transactions_count = all_posted.count()

    # Most recent Cash In / Top-up
    last_topup_tx = (
        ExpenseTransaction.objects.filter(
            transaction_type=TransactionType.CASH_IN,
            status=TransactionStatus.POSTED
        )
        .order_by('-transaction_date', '-created_at', '-id')
        .first()
    )
    last_top_up = None
    if last_topup_tx:
        last_top_up = {
            'amount': f"{last_topup_tx.amount:.2f}",
            'transaction_date': last_topup_tx.transaction_date.strftime('%Y-%m-%d'),
            'voucher_number': last_topup_tx.voucher_number,
            'payee_or_source': last_topup_tx.payee_or_source,
            'authorized_by_name': last_topup_tx.authorized_by.full_name if last_topup_tx.authorized_by else '',
        }

    # Filtered / period transactions
    period_qs = ExpenseTransaction.objects.filter(
        transaction_date__gte=month_start,
        transaction_date__lte=month_end
    )
    period_posted = period_qs.filter(status=TransactionStatus.POSTED)
    period_cash_in = period_posted.filter(transaction_type=TransactionType.CASH_IN).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']
    period_cash_out = period_posted.filter(transaction_type=TransactionType.CASH_OUT).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']

    # Opening balance prior to month_start
    prior_posted = ExpenseTransaction.objects.filter(
        status=TransactionStatus.POSTED,
        transaction_date__lt=month_start
    )
    prior_in = prior_posted.filter(transaction_type=TransactionType.CASH_IN).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']
    prior_out = prior_posted.filter(transaction_type=TransactionType.CASH_OUT).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']
    period_opening_balance = Decimal(str(prior_in)) - Decimal(str(prior_out))
    period_closing_balance = period_opening_balance + Decimal(str(period_cash_in)) - Decimal(str(period_cash_out))
    period_net_change = Decimal(str(period_cash_in)) - Decimal(str(period_cash_out))

    if start_date or end_date:
        voided_count = period_qs.filter(status=TransactionStatus.VOIDED).count()
    else:
        voided_count = ExpenseTransaction.objects.filter(status=TransactionStatus.VOIDED).count()


    # Top 5 expense categories by spend
    top_categories_qs = (
        period_posted.filter(
            transaction_type=TransactionType.CASH_OUT,
            category__isnull=False
        )
        .values('category__id', 'category__name')
        .annotate(
            total_spent=Sum('amount'),
            count=Count('id')
        )
        .order_by('-total_spent')[:5]
    )

    top_categories = [
        {
            'category_id': item['category__id'],
            'category_name': item['category__name'],
            'total_spent': str(item['total_spent']),
            'count': item['count']
        }
        for item in top_categories_qs
    ]

    # Historical 6-month trend
    monthly_trend = []
    for i in range(5, -1, -1):
        m = today.month - i
        y = today.year
        while m <= 0:
            m += 12
            y -= 1
        m_start = date(y, m, 1)
        if m == 12:
            m_end = date(y + 1, 1, 1)
        else:
            m_end = date(y, m + 1, 1)

        t_qs = ExpenseTransaction.objects.filter(
            transaction_date__gte=m_start,
            transaction_date__lt=m_end,
            status=TransactionStatus.POSTED
        )
        t_in = t_qs.filter(transaction_type=TransactionType.CASH_IN).aggregate(
            total=Coalesce(Sum('amount'), Decimal('0.00'))
        )['total']
        t_out = t_qs.filter(transaction_type=TransactionType.CASH_OUT).aggregate(
            total=Coalesce(Sum('amount'), Decimal('0.00'))
        )['total']

        monthly_trend.append({
            'month': f"{y:04d}-{m:02d}",
            'inflow': str(t_in),
            'outflow': str(t_out)
        })

    return {
        'current_balance': f"{Decimal(str(current_balance)):.2f}",
        'low_balance_threshold': f"{Decimal(str(low_balance_threshold)):.2f}",
        'is_low_balance': is_low_balance,
        'last_top_up': last_top_up,
        'total_cash_in_all_time': f"{Decimal(str(total_cash_in_all)):.2f}",
        'total_cash_out_all_time': f"{Decimal(str(total_cash_out_all)):.2f}",
        'total_transactions_count': total_transactions_count,
        'total_cash_in_month': f"{Decimal(str(period_cash_in)):.2f}",
        'total_cash_out_month': f"{Decimal(str(period_cash_out)):.2f}",
        'active_transactions_count': total_transactions_count,
        'posted_vouchers_count': total_transactions_count,
        'voided_transactions_count': voided_count,
        'period_summary': {
            'opening_balance': f"{period_opening_balance:.2f}",
            'period_cash_in': f"{Decimal(str(period_cash_in)):.2f}",
            'period_cash_out': f"{Decimal(str(period_cash_out)):.2f}",
            'closing_balance': f"{period_closing_balance:.2f}",
            'net_change': f"{period_net_change:.2f}",
        },
        'top_categories': top_categories,
        'monthly_trend': monthly_trend
    }


def calculate_reconciliation_preview(as_of_date=None, period_start=None, period_end=None) -> dict:
    """
    Computes theoretical expected cash balance for a given date or period.
    Formula: Opening Balance + Period Inflows - Period Outflows = Expected Closing Balance.
    """
    target_date = as_of_date or timezone.now().date()

    if period_start:
        opening = get_available_balance(as_of_date=period_start - timedelta(days=1))
        qs = ExpenseTransaction.objects.filter(
            status=TransactionStatus.POSTED,
            transaction_date__gte=period_start,
            transaction_date__lte=period_end or target_date
        )
    else:
        opening = Decimal('0.00')
        qs = ExpenseTransaction.objects.filter(
            status=TransactionStatus.POSTED,
            transaction_date__lte=target_date
        )

    cash_in = qs.filter(transaction_type=TransactionType.CASH_IN).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']

    cash_out = qs.filter(transaction_type=TransactionType.CASH_OUT).aggregate(
        total=Coalesce(Sum('amount'), Decimal('0.00'))
    )['total']

    expected_closing = Decimal(str(opening)) + Decimal(str(cash_in)) - Decimal(str(cash_out))
    current_system_balance = get_available_balance()

    return {
        'as_of_date': target_date.strftime('%Y-%m-%d'),
        'period_start': period_start.strftime('%Y-%m-%d') if period_start else None,
        'period_end': period_end.strftime('%Y-%m-%d') if period_end else target_date.strftime('%Y-%m-%d'),
        'opening_balance': f"{Decimal(str(opening)):.2f}",
        'total_cash_in': f"{Decimal(str(cash_in)):.2f}",
        'total_cash_out': f"{Decimal(str(cash_out)):.2f}",
        'expected_closing_balance': f"{expected_closing:.2f}",
        'current_system_balance': f"{current_system_balance:.2f}",
        'transactions_count': qs.count(),
    }


def record_reconciliation(data: dict, user) -> CashReconciliation:
    """
    Atomically records a physical cash count reconciliation and logs audit trail.
    """
    rec_date = data.get('reconciliation_date') or timezone.now().date()
    period_start = data.get('period_start')
    period_end = data.get('period_end') or rec_date
    physical_count = Decimal(str(data['physical_cash_count']))
    notes = data.get('notes', '').strip()

    preview = calculate_reconciliation_preview(
        as_of_date=rec_date,
        period_start=period_start,
        period_end=period_end
    )

    expected_closing = Decimal(preview['expected_closing_balance'])
    opening_bal = Decimal(preview['opening_balance'])
    tot_in = Decimal(preview['total_cash_in'])
    tot_out = Decimal(preview['total_cash_out'])
    discrepancy = physical_count - expected_closing

    if discrepancy != Decimal('0.00') and not notes:
        raise ValidationError({
            'notes': f'A variance/discrepancy of ₹{discrepancy:.2f} was detected. An explanatory note is mandatory.'
        })

    rec = CashReconciliation.objects.create(
        reconciliation_date=rec_date,
        period_start=period_start,
        period_end=period_end,
        opening_balance=opening_bal,
        total_cash_in=tot_in,
        total_cash_out=tot_out,
        expected_closing_balance=expected_closing,
        physical_cash_count=physical_count,
        discrepancy=discrepancy,
        status='MATCHED' if discrepancy == Decimal('0.00') else 'DISCREPANCY',
        reconciled_by=user,
        notes=notes
    )

    record_audit(
        actor=user,
        action="Cash Reconciliation Recorded",
        target_type="CashReconciliation",
        target_id=str(rec.id),
        description=f"Cash reconciliation on {rec.reconciliation_date}: Expected ₹{expected_closing:.2f} vs Actual ₹{physical_count:.2f} (Variance: ₹{discrepancy:.2f}) [{rec.status}]"
    )

    return rec

