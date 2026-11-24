from django.urls import path
from .views import (
    ServiceRequestListView,
    ServiceRequestStatsView,
    ServiceRequestDetailView,
    ServiceRequestApproveView,
    ServiceRequestRejectView,
    ServiceRequestAssignView,
    ServiceRequestStatusView,
    ServiceRequestCompleteView,
    ServiceRequestCancelView,
    ServiceRequestRespondView,
    ServiceRequestCommentListView,
    ServiceRequestAttachmentView,
    ServiceRequestLinkView,
)

urlpatterns = [
    path('', ServiceRequestListView.as_view(), name='service-request-list'),
    path('stats/', ServiceRequestStatsView.as_view(), name='service-request-stats'),
    path('<str:pk>/', ServiceRequestDetailView.as_view(), name='service-request-detail'),
    path('<str:pk>/approve/', ServiceRequestApproveView.as_view(), name='service-request-approve'),
    path('<str:pk>/reject/', ServiceRequestRejectView.as_view(), name='service-request-reject'),
    path('<str:pk>/assign/', ServiceRequestAssignView.as_view(), name='service-request-assign'),
    path('<str:pk>/status/', ServiceRequestStatusView.as_view(), name='service-request-status'),
    path('<str:pk>/complete/', ServiceRequestCompleteView.as_view(), name='service-request-complete'),
    path('<str:pk>/cancel/', ServiceRequestCancelView.as_view(), name='service-request-cancel'),
    path('<str:pk>/respond/', ServiceRequestRespondView.as_view(), name='service-request-respond'),
    path('<str:pk>/comments/', ServiceRequestCommentListView.as_view(), name='service-request-comments'),
    path('<str:pk>/attachments/', ServiceRequestAttachmentView.as_view(), name='service-request-attachments'),
    path('<str:pk>/link/', ServiceRequestLinkView.as_view(), name='service-request-link'),
]

