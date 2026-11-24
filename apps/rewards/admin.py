from django.contrib import admin
from .models import EngagementProgram, RewardItem, RewardDistribution


class RewardItemInline(admin.TabularInline):
    model = RewardItem
    extra = 1
    fields = ['reward_name', 'category', 'quantity_received', 'unit_cost', 'available_date']


@admin.register(EngagementProgram)
class EngagementProgramAdmin(admin.ModelAdmin):
    list_display = ['program_id', 'program_name', 'program_type', 'program_date', 'status', 'total_quantity_received', 'total_quantity_distributed', 'total_quantity_remaining']
    list_filter = ['program_type', 'status', 'program_date']
    search_fields = ['program_id', 'program_name', 'description']
    inlines = [RewardItemInline]


@admin.register(RewardItem)
class RewardItemAdmin(admin.ModelAdmin):
    list_display = ['item_id', 'reward_name', 'program', 'category', 'quantity_received', 'distributed_quantity', 'remaining_quantity', 'is_exhausted']
    list_filter = ['category', 'program__program_type']
    search_fields = ['item_id', 'reward_name', 'program__program_name', 'procurement_reference']


@admin.register(RewardDistribution)
class RewardDistributionAdmin(admin.ModelAdmin):
    list_display = ['distribution_id', 'item', 'program', 'employee', 'quantity', 'distribution_date', 'distributed_by']
    list_filter = ['distribution_date', 'program__program_type', 'item__category']
    search_fields = ['distribution_id', 'item__reward_name', 'employee__full_name', 'employee__employee_id']
