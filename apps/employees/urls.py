from django.urls import path
from .views import (
    DepartmentListView,
    EmployeeListView,
    EmployeeDetailView,
    EmployeeCreateUserView,
    EmployeeResetPasswordView,
    Employee360OverviewView,
)

urlpatterns = [
    path('departments/', DepartmentListView.as_view(), name='department-list'),
    path('employees/', EmployeeListView.as_view(), name='employee-list'),
    path('employees/<int:pk>/', EmployeeDetailView.as_view(), name='employee-detail'),
    path('employees/<int:pk>/overview-360/', Employee360OverviewView.as_view(), name='employee-overview-360'),
    path('employees/<int:pk>/create-user/', EmployeeCreateUserView.as_view(), name='employee-create-user'),
    path('employees/<int:pk>/reset-password/', EmployeeResetPasswordView.as_view(), name='employee-reset-password'),
]
