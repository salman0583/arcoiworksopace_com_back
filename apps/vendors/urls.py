from django.urls import path
from apps.vendors.views import (
    VendorListView,
    VendorDetailView,
    VendorStatsView,
    VendorContactCreateView,
    VendorContactDetailView,
    ContractListView,
    ContractDetailView,
)

urlpatterns = [
    path('', VendorListView.as_view(), name='vendor-list'),
    path('<int:pk>/', VendorDetailView.as_view(), name='vendor-detail'),
    path('stats/', VendorStatsView.as_view(), name='vendor-stats'),
    path('<int:vendor_id>/contacts/', VendorContactCreateView.as_view(), name='vendor-contact-create'),
    path('contacts/<int:pk>/', VendorContactDetailView.as_view(), name='vendor-contact-detail'),
    path('contracts/', ContractListView.as_view(), name='contract-list'),
    path('contracts/<int:pk>/', ContractDetailView.as_view(), name='contract-detail'),
]
