from django.contrib import admin
from apps.vendors.models import Vendor, VendorContact, Contract, VendorHistory


class VendorContactInline(admin.TabularInline):
    model = VendorContact
    extra = 1


class ContractInline(admin.TabularInline):
    model = Contract
    extra = 0
    readonly_fields = ['contract_id', 'created_at']


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):
    list_display = ['vendor_id', 'name', 'vendor_type', 'status', 'primary_contact_name', 'primary_contact_phone', 'city']
    list_filter = ['vendor_type', 'status', 'city', 'country']
    search_fields = ['name', 'vendor_id', 'primary_contact_name', 'primary_contact_email']
    inlines = [VendorContactInline, ContractInline]


@admin.register(VendorContact)
class VendorContactAdmin(admin.ModelAdmin):
    list_display = ['name', 'vendor', 'role_title', 'contact_type', 'email', 'phone', 'is_primary']
    list_filter = ['contact_type', 'is_primary']
    search_fields = ['name', 'email', 'vendor__name']


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ['contract_id', 'name', 'vendor', 'contract_type', 'start_date', 'end_date', 'status', 'contract_value', 'currency']
    list_filter = ['contract_type', 'status']
    search_fields = ['contract_id', 'name', 'vendor__name']


@admin.register(VendorHistory)
class VendorHistoryAdmin(admin.ModelAdmin):
    list_display = ['vendor', 'action', 'actor_name', 'timestamp']
    list_filter = ['action']
    search_fields = ['vendor__name', 'action', 'details']
    readonly_fields = ['vendor', 'action', 'actor', 'actor_name', 'details', 'timestamp']
