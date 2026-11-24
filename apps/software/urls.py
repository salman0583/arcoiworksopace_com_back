from django.urls import path
from .views import (
    SoftwareListView,
    SoftwareDetailView,
    SoftwareAssignView,
    SoftwareRevokeView,
    SoftwareReassignView,
    MySoftwareListView,
    SoftwareStatsView,
)

urlpatterns = [
    path('', SoftwareListView.as_view(), name='software-list'),
    path('stats/', SoftwareStatsView.as_view(), name='software-stats'),
    path('my-software/', MySoftwareListView.as_view(), name='my-software'),
    path('<int:pk>/', SoftwareDetailView.as_view(), name='software-detail'),
    path('<int:pk>/assign/', SoftwareAssignView.as_view(), name='software-assign'),
    path('<int:pk>/revoke/', SoftwareRevokeView.as_view(), name='software-revoke'),
    path('<int:pk>/reassign/', SoftwareReassignView.as_view(), name='software-reassign'),
]
