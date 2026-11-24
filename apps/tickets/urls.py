from django.urls import path
from .views import (
    TicketCategoryListView,

    TicketListCreateView,
    TicketDetailView,
    AssignTicketView,
    ChangeStatusView,
    ResolveTicketView,
    CloseTicketView,
    TicketCommentListCreateView,
    TicketHistoryView,
    TicketAttachmentListCreateView,
    TicketAttachmentDownloadView,
    TechniciansListView,
    TicketVendorSupportView,
)


urlpatterns = [
    # Technicians (IT Staff & Workload)
    path('tickets/technicians/', TechniciansListView.as_view()),

    # Categories
    path('tickets/categories/', TicketCategoryListView.as_view()),


    # Ticket CRUD
    path('tickets/', TicketListCreateView.as_view()),
    path('tickets/<int:pk>/', TicketDetailView.as_view()),

    # Actions
    path('tickets/<int:pk>/assign/', AssignTicketView.as_view()),
    path('tickets/<int:pk>/status/', ChangeStatusView.as_view()),
    path('tickets/<int:pk>/resolve/', ResolveTicketView.as_view()),
    path('tickets/<int:pk>/close/', CloseTicketView.as_view()),

    # Comments
    path('tickets/<int:pk>/comments/', TicketCommentListCreateView.as_view()),

    # History
    path('tickets/<int:pk>/history/', TicketHistoryView.as_view()),

    # Vendor External Support Reference
    path('tickets/<int:pk>/vendor-support/', TicketVendorSupportView.as_view()),

    # Attachments
    path('tickets/<int:pk>/attachments/', TicketAttachmentListCreateView.as_view()),
    path('tickets/<int:pk>/attachments/<int:att_id>/', TicketAttachmentDownloadView.as_view()),
]

