from django.urls import path
from .views import (
    AuditLogListView,
    NotificationListView,
    NotificationMarkReadView,
    NotificationMarkAllReadView,
    NotificationClearReadView,
    DashboardStatsView,
    PublicBrandingView,
    CompanySettingView,
)

urlpatterns = [
    path('branding/', PublicBrandingView.as_view(), name='public-branding'),
    path('core/branding/', PublicBrandingView.as_view(), name='core-public-branding'),
    path('company-settings/', CompanySettingView.as_view(), name='company-settings'),
    path('core/company-settings/', CompanySettingView.as_view(), name='core-company-settings'),
    path('dashboard/stats/', DashboardStatsView.as_view(), name='dashboard-stats'),
    path('audit-logs/', AuditLogListView.as_view(), name='audit-logs-list'),
    path('notifications/', NotificationListView.as_view(), name='notifications-list'),
    path('notifications/<int:pk>/read/', NotificationMarkReadView.as_view(), name='notification-mark-read'),
    path('notifications/mark-all-read/', NotificationMarkAllReadView.as_view(), name='notification-mark-all-read'),
    path('notifications/clear-read/', NotificationClearReadView.as_view(), name='notification-clear-read'),
]


