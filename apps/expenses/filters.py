import django_filters
from django.db.models import Q
from .models import ExpenseTransaction, TransactionType, TransactionStatus, PaymentMethod


class ExpenseTransactionFilter(django_filters.FilterSet):
    """
    Filter set for Office Expenses ledger.
    Supports date range filtering, category, type, status, and free-text search.
    """
    start_date = django_filters.DateFilter(
        field_name='transaction_date',
        lookup_expr='gte',
        help_text='Filter transactions on or after this date (YYYY-MM-DD)'
    )
    end_date = django_filters.DateFilter(
        field_name='transaction_date',
        lookup_expr='lte',
        help_text='Filter transactions on or before this date (YYYY-MM-DD)'
    )
    transaction_type = django_filters.ChoiceFilter(
        choices=TransactionType.choices,
        help_text='Filter by CASH_IN or CASH_OUT'
    )
    category = django_filters.NumberFilter(
        field_name='category_id',
        help_text='Filter by ExpenseCategory ID'
    )
    payment_method = django_filters.ChoiceFilter(
        choices=PaymentMethod.choices,
        help_text='Filter by payment method'
    )
    status = django_filters.ChoiceFilter(
        choices=TransactionStatus.choices,
        help_text='Filter by POSTED or VOIDED'
    )
    record_type = django_filters.ChoiceFilter(
        field_name='record_type',
        choices=[('REAL', 'Real / Production'), ('DEMO', 'Demo / Test')],
        help_text='Filter by REAL or DEMO'
    )
    min_amount = django_filters.NumberFilter(
        field_name='amount',
        lookup_expr='gte',
        help_text='Filter transactions with amount >= value'
    )
    max_amount = django_filters.NumberFilter(
        field_name='amount',
        lookup_expr='lte',
        help_text='Filter transactions with amount <= value'
    )
    search = django_filters.CharFilter(
        method='filter_search',
        help_text='Search across voucher number, payee/source, description, and category'
    )

    class Meta:
        model = ExpenseTransaction
        fields = [
            'start_date',
            'end_date',
            'transaction_type',
            'category',
            'payment_method',
            'status',
            'record_type',
            'min_amount',
            'max_amount',
            'search',
        ]

    def filter_search(self, queryset, name, value):
        if not value:
            return queryset
        val = value.strip()
        return queryset.filter(
            Q(voucher_number__icontains=val) |
            Q(payee_or_source__icontains=val) |
            Q(description__icontains=val) |
            Q(category__name__icontains=val)
        )
