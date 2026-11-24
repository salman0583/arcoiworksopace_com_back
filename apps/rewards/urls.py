from django.urls import path
from .views import (
    EngagementProgramListView,
    EngagementProgramDetailView,
    RewardItemListView,
    RewardItemDetailView,
    RewardDistributionListView,
    BulkRewardDistributionView,
    RewardDuplicateCheckView,
    MyRewardHistoryView,
    RewardStatsView,
    RewardReportsSummaryView,
    RewardReportsDataView,
    RewardExportExcelView,
    RewardExportWordView,
)

urlpatterns = [
    # KPI Statistics
    path('stats/', RewardStatsView.as_view(), name='rewards-stats'),

    # Reports and Exports
    path('reports/summary/', RewardReportsSummaryView.as_view(), name='rewards-reports-summary'),
    path('reports/data/', RewardReportsDataView.as_view(), name='rewards-reports-data'),
    path('reports/export/excel/', RewardExportExcelView.as_view(), name='rewards-reports-export-excel'),
    path('reports/export/word/', RewardExportWordView.as_view(), name='rewards-reports-export-word'),

    # Programs
    path('programs/', EngagementProgramListView.as_view(), name='rewards-programs-list'),
    path('programs/<int:pk>/', EngagementProgramDetailView.as_view(), name='rewards-programs-detail'),

    # Reward Items
    path('items/', RewardItemListView.as_view(), name='rewards-items-list'),
    path('items/<int:pk>/', RewardItemDetailView.as_view(), name='rewards-items-detail'),

    # Distributions
    path('distributions/', RewardDistributionListView.as_view(), name='rewards-distributions-list'),
    path('distributions/bulk/', BulkRewardDistributionView.as_view(), name='rewards-distributions-bulk'),
    path('check-duplicate/', RewardDuplicateCheckView.as_view(), name='rewards-check-duplicate'),

    # Self-Service Employee Portal
    path('my-rewards/', MyRewardHistoryView.as_view(), name='rewards-my-rewards'),
]
