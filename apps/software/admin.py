from django.contrib import admin
from .models import Software, SoftwareAssignment, SoftwareHistory


@admin.register(Software)
class SoftwareAdmin(admin.ModelAdmin):
    list_display = ('software_id', 'name', 'publisher', 'category', 'license_type', 'total_licenses', 'used_licenses', 'status', 'license_expiry_date')
    list_filter = ('category', 'status', 'license_type')
    search_fields = ('software_id', 'name', 'publisher')
    readonly_fields = ('software_id', 'created_at', 'updated_at')


@admin.register(SoftwareAssignment)
class SoftwareAssignmentAdmin(admin.ModelAdmin):
    list_display = ('software', 'employee', 'asset', 'is_active', 'assigned_date', 'revoked_date')
    list_filter = ('is_active',)
    search_fields = ('software__name', 'employee__full_name', 'asset__asset_tag')


@admin.register(SoftwareHistory)
class SoftwareHistoryAdmin(admin.ModelAdmin):
    list_display = ('software', 'action', 'actor_name', 'timestamp')
    search_fields = ('software__name', 'action', 'actor_name')
    readonly_fields = ('software', 'action', 'actor', 'actor_name', 'details', 'timestamp')
