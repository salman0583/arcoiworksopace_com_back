from django.contrib import admin
from .models import ProcurementRequest, ProcurementQuotation, ProcurementReceivingLog


class ProcurementQuotationInline(admin.TabularInline):
    model = ProcurementQuotation
    extra = 0
    fields = ['quotation_number', 'vendor', 'total_amount', 'delivery_timeline', 'is_selected', 'created_at']
    readonly_fields = ['created_at']


class ProcurementReceivingLogInline(admin.TabularInline):
    model = ProcurementReceivingLog
    extra = 0
    readonly_fields = ['created_at']


@admin.register(ProcurementRequest)
class ProcurementRequestAdmin(admin.ModelAdmin):
    list_display = ['request_id', 'item_name', 'request_type', 'quantity', 'estimated_total_cost', 'priority', 'status', 'actual_vendor', 'created_at']
    list_filter = ['status', 'request_type', 'priority', 'created_at']
    search_fields = ['request_id', 'item_name', 'description', 'order_number']
    inlines = [ProcurementQuotationInline, ProcurementReceivingLogInline]


@admin.register(ProcurementQuotation)
class ProcurementQuotationAdmin(admin.ModelAdmin):
    list_display = ['quotation_number', 'procurement', 'vendor', 'total_amount', 'currency', 'is_selected', 'created_at']
    list_filter = ['is_selected', 'currency', 'created_at']
    search_fields = ['quotation_number', 'vendor__name', 'procurement__request_id']


@admin.register(ProcurementReceivingLog)
class ProcurementReceivingLogAdmin(admin.ModelAdmin):
    list_display = ['procurement', 'quantity_received', 'condition', 'received_date', 'received_by']
    list_filter = ['condition', 'received_date']
