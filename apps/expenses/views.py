from datetime import datetime
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, ValidationError
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.services import record_audit
from .models import ExpenseCategory, ExpenseTransaction, CashReconciliation
from .permissions import IsOfficeExpensesViewer, IsOfficeExpensesOperator
from .serializers import (
    ExpenseCategorySerializer,
    ExpenseTransactionListSerializer,
    ExpenseTransactionDetailSerializer,
    ExpenseTransactionCreateSerializer,
    VoidTransactionSerializer,
    CashReconciliationSerializer,
    ReconciliationCreateSerializer,
)
from .filters import ExpenseTransactionFilter
from .services import (
    get_expense_summary,
    void_transaction,
    calculate_reconciliation_preview,
    record_reconciliation,
)
from .reports import generate_expense_excel_report, generate_expense_csv_report


class ExpenseCategoryListCreateView(APIView):
    """
    GET  /api/v1/expenses/categories/ -> List all expense categories (Viewer)
    POST /api/v1/expenses/categories/ -> Create new category (Operator)
    """
    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), IsOfficeExpensesViewer()]
        return [IsAuthenticated(), IsOfficeExpensesOperator()]

    def get(self, request):
        qs = ExpenseCategory.objects.all()
        is_active = request.query_params.get('is_active')
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() == 'true')
        cat_type = request.query_params.get('category_type')
        if cat_type:
            qs = qs.filter(category_type=cat_type)

        serializer = ExpenseCategorySerializer(qs, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = ExpenseCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = serializer.save()

        # Audit log
        record_audit(
            actor=request.user,
            action="Category Created",
            target_type="ExpenseCategory",
            target_id=str(category.id),
            description=f"Created expense category '{category.name}' ({category.get_category_type_display()})"
        )

        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ExpenseCategoryDetailView(APIView):
    """
    GET   /api/v1/expenses/categories/{id}/ -> Detail (Viewer)
    PATCH /api/v1/expenses/categories/{id}/ -> Update status/description (Operator)
    """
    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), IsOfficeExpensesViewer()]
        return [IsAuthenticated(), IsOfficeExpensesOperator()]

    def get_object(self, pk):
        try:
            return ExpenseCategory.objects.get(pk=pk)
        except ExpenseCategory.DoesNotExist:
            raise ValidationError({'detail': f'Expense category {pk} not found.'})

    def get(self, request, pk):
        category = self.get_object(pk)
        serializer = ExpenseCategorySerializer(category)
        return Response(serializer.data)

    def patch(self, request, pk):
        category = self.get_object(pk)
        serializer = ExpenseCategorySerializer(category, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated_category = serializer.save()

        record_audit(
            actor=request.user,
            action="Category Updated",
            target_type="ExpenseCategory",
            target_id=str(updated_category.id),
            description=f"Updated expense category '{updated_category.name}' (Active: {updated_category.is_active})"
        )

        return Response(serializer.data)


class ExpenseExportExcelView(APIView):
    """
    GET /api/v1/expenses/reports/export/excel/ — Stream formatted .xlsx workbook.
    Respects all active filters (date range, type, category, status, search).
    """
    permission_classes = [IsAuthenticated, IsOfficeExpensesViewer]

    def get(self, request):
        filterset = ExpenseTransactionFilter(
            request.query_params,
            queryset=ExpenseTransaction.objects.select_related(
                'category', 'recorded_by', 'authorized_by'
            ).all()
        )
        qs = filterset.qs
        user_name = request.user.full_name or request.user.email

        filters_meta = []
        if request.query_params.get('start_date'):
            filters_meta.append(f"From: {request.query_params.get('start_date')}")
        if request.query_params.get('end_date'):
            filters_meta.append(f"To: {request.query_params.get('end_date')}")
        if request.query_params.get('transaction_type'):
            filters_meta.append(f"Type: {request.query_params.get('transaction_type')}")
        if request.query_params.get('category'):
            filters_meta.append(f"Category ID: {request.query_params.get('category')}")
        if request.query_params.get('payment_method'):
            filters_meta.append(f"Payment: {request.query_params.get('payment_method')}")
        if request.query_params.get('status'):
            filters_meta.append(f"Status: {request.query_params.get('status')}")
        if request.query_params.get('search'):
            filters_meta.append(f"Search: '{request.query_params.get('search')}'")

        stream = generate_expense_excel_report(
            qs,
            generated_by=user_name,
            filters_meta=", ".join(filters_meta) if filters_meta else "All Records",
        )

        record_audit(
            actor=request.user,
            action="Office Expenses Exported - Excel",
            target_type="ExpenseReport",
            target_id="office_expenses_ledger",
            description=f"Exported office expenses ledger to Excel ({qs.count()} records)"
        )

        filename = f"ARCO_Expenses_Ledger_{timezone.now().strftime('%Y%m%d_%H%M')}.xlsx"
        response = HttpResponse(
            stream.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response


class ExpenseExportCsvView(APIView):
    """
    GET /api/v1/expenses/reports/export/csv/ — Stream RFC-4180 CSV export.
    Respects all active filters (date range, type, category, status, search).
    """
    permission_classes = [IsAuthenticated, IsOfficeExpensesViewer]

    def get(self, request):
        filterset = ExpenseTransactionFilter(
            request.query_params,
            queryset=ExpenseTransaction.objects.select_related(
                'category', 'recorded_by', 'authorized_by'
            ).all()
        )
        qs = filterset.qs

        stream = generate_expense_csv_report(qs)

        record_audit(
            actor=request.user,
            action="Office Expenses Exported - CSV",
            target_type="ExpenseReport",
            target_id="office_expenses_ledger",
            description=f"Exported office expenses ledger to CSV ({qs.count()} records)"
        )

        filename = f"ARCO_Expenses_Ledger_{timezone.now().strftime('%Y%m%d_%H%M')}.csv"
        response = HttpResponse(
            stream.getvalue(),
            content_type='text/csv; charset=utf-8'
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response


class ExpenseTransactionViewSet(viewsets.ModelViewSet):
    """
    ViewSet for Office Expenses financial transactions.
    Supports list, create, detail, void, and summary operations.
    Direct modification (PUT/PATCH) and hard deletion (DELETE) are prohibited.
    """
    queryset = ExpenseTransaction.objects.select_related(
        'category',
        'authorized_by',
        'recorded_by',
        'voided_by'
    ).all()
    filterset_class = ExpenseTransactionFilter
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.action in ['create', 'void']:
            return [IsAuthenticated(), IsOfficeExpensesOperator()]
        return [IsAuthenticated(), IsOfficeExpensesViewer()]

    def get_serializer_class(self):
        if self.action == 'create':
            return ExpenseTransactionCreateSerializer
        if self.action in ['retrieve', 'void']:
            return ExpenseTransactionDetailSerializer
        return ExpenseTransactionListSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        detail_serializer = ExpenseTransactionDetailSerializer(instance)
        return Response(detail_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='void')
    def void(self, request, pk=None):
        """
        POST /api/v1/expenses/{id}/void/
        Void an existing POSTED transaction with mandatory reason and recalculate ledger balances.
        """
        serializer = VoidTransactionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            voided_tx = void_transaction(
                tx_id=pk,
                user=request.user,
                void_reason=serializer.validated_data['void_reason']
            )
        except Exception as exc:
            if hasattr(exc, 'message_dict'):
                return Response(exc.message_dict, status=status.HTTP_400_BAD_REQUEST)
            elif hasattr(exc, 'messages'):
                return Response({'detail': exc.messages}, status=status.HTTP_400_BAD_REQUEST)
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        detail_serializer = ExpenseTransactionDetailSerializer(voided_tx)
        return Response(detail_serializer.data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], url_path='summary')
    def summary(self, request):
        """
        GET /api/v1/expenses/summary/
        Returns live calculated financial KPIs and category analytics.
        """
        start_date_str = request.query_params.get('start_date')
        end_date_str = request.query_params.get('end_date')

        start_date = None
        end_date = None
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response({'start_date': 'Invalid date format. Expected YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)
        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response({'end_date': 'Invalid date format. Expected YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)

        summary_data = get_expense_summary(start_date=start_date, end_date=end_date)
        return Response(summary_data, status=status.HTTP_200_OK)

    def update(self, request, *args, **kwargs):
        raise MethodNotAllowed(
            'PUT',
            detail='Direct modification of posted financial records is prohibited. If needed, void the transaction and enter a corrected record.'
        )

    def partial_update(self, request, *args, **kwargs):
        raise MethodNotAllowed(
            'PATCH',
            detail='Direct modification of posted financial records is prohibited. If needed, void the transaction and enter a corrected record.'
        )

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed(
            'DELETE',
            detail='Hard deletion of financial records is prohibited. Use the void endpoint to reverse transactions with an audit trail.'
        )


class CashReconciliationPreviewView(APIView):
    """
    GET /api/v1/expenses/reconciliation/preview/ — Preview expected closing balance and cash flow for reconciliation.
    """
    permission_classes = [IsAuthenticated, IsOfficeExpensesViewer]

    def get(self, request):
        as_of_date_str = request.query_params.get('as_of_date')
        period_start_str = request.query_params.get('period_start')
        period_end_str = request.query_params.get('period_end')

        as_of_date = None
        period_start = None
        period_end = None

        if as_of_date_str:
            try:
                as_of_date = datetime.strptime(as_of_date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response({'as_of_date': 'Invalid date format. Expected YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)
        if period_start_str:
            try:
                period_start = datetime.strptime(period_start_str, '%Y-%m-%d').date()
            except ValueError:
                return Response({'period_start': 'Invalid date format. Expected YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)
        if period_end_str:
            try:
                period_end = datetime.strptime(period_end_str, '%Y-%m-%d').date()
            except ValueError:
                return Response({'period_end': 'Invalid date format. Expected YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)

        preview = calculate_reconciliation_preview(
            as_of_date=as_of_date,
            period_start=period_start,
            period_end=period_end
        )
        return Response(preview, status=status.HTTP_200_OK)


class CashReconciliationListCreateView(APIView):
    """
    GET  /api/v1/expenses/reconciliation/ — List past reconciliation records.
    POST /api/v1/expenses/reconciliation/ — Record a physical cash count verification.
    """
    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), IsOfficeExpensesViewer()]
        return [IsAuthenticated(), IsOfficeExpensesOperator()]

    def get(self, request):
        qs = CashReconciliation.objects.select_related('reconciled_by').all()
        serializer = CashReconciliationSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = ReconciliationCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        rec = serializer.save()
        detail_serializer = CashReconciliationSerializer(rec)
        return Response(detail_serializer.data, status=status.HTTP_201_CREATED)

