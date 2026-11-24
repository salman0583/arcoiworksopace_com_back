from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    ExpenseTransactionViewSet,
    ExpenseCategoryListCreateView,
    ExpenseCategoryDetailView,
    ExpenseExportExcelView,
    ExpenseExportCsvView,
    CashReconciliationPreviewView,
    CashReconciliationListCreateView,
)
from .reimbursement_views import ReimbursementViewSet

router = DefaultRouter()
router.register(r'reimbursements', ReimbursementViewSet, basename='reimbursement')
router.register(r'', ExpenseTransactionViewSet, basename='expense-transaction')

urlpatterns = [
    path('reconciliation/preview/', CashReconciliationPreviewView.as_view(), name='expense-reconciliation-preview'),
    path('reconciliation/', CashReconciliationListCreateView.as_view(), name='expense-reconciliation-list-create'),
    path('categories/', ExpenseCategoryListCreateView.as_view(), name='expense-category-list'),
    path('categories/<int:pk>/', ExpenseCategoryDetailView.as_view(), name='expense-category-detail'),
    path('reports/export/excel/', ExpenseExportExcelView.as_view(), name='expense-export-excel'),
    path('reports/export/csv/', ExpenseExportCsvView.as_view(), name='expense-export-csv'),
    path('', include(router.urls)),
]
