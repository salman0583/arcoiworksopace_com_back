from django.contrib import admin
from django.urls import path, include

from apps.vendors.views import ContractListView, ContractDetailView
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/auth/', include('apps.accounts.urls')),
    path('api/v1/', include('apps.employees.urls')),
    path('api/v1/', include('apps.tickets.urls')),
    path('api/v1/', include('apps.core.urls')),
    path('api/v1/assets/', include('apps.assets.urls')),
    path('api/v1/software/', include('apps.software.urls')),
    path('api/v1/vendors/', include('apps.vendors.urls')),
    path('api/v1/contracts/', ContractListView.as_view(), name='contracts-list'),
    path('api/v1/contracts/<int:pk>/', ContractDetailView.as_view(), name='contracts-detail'),
    path('api/v1/', include('apps.procurement.urls')),
    path('api/v1/service-requests/', include('apps.service_requests.urls')),
    path('api/v1/rewards/', include('apps.rewards.urls')),
    path('api/v1/expenses/', include('apps.expenses.urls')),
]

if settings.DEBUG or getattr(settings, 'DEMO_MODE', False):
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)










