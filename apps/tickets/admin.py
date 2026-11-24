from django.contrib import admin
from .models import TicketCategory, TicketSubcategory, Ticket, TicketComment, TicketHistory, TicketAttachment


@admin.register(TicketCategory)
class TicketCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active', 'created_at']
    list_filter = ['is_active']


@admin.register(TicketSubcategory)
class TicketSubcategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'is_active']
    list_filter = ['category', 'is_active']


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ['ticket_number', 'subject', 'requester', 'priority', 'status', 'assigned_to', 'created_at']
    list_filter = ['status', 'priority', 'category']
    search_fields = ['ticket_number', 'subject', 'requester__email']
    readonly_fields = ['ticket_number', 'created_at', 'updated_at']


@admin.register(TicketComment)
class TicketCommentAdmin(admin.ModelAdmin):
    list_display = ['ticket', 'author', 'comment_type', 'created_at']
    list_filter = ['comment_type']


@admin.register(TicketHistory)
class TicketHistoryAdmin(admin.ModelAdmin):
    list_display = ['ticket', 'actor', 'action', 'created_at']
    list_filter = ['action']
    readonly_fields = ['created_at']


@admin.register(TicketAttachment)
class TicketAttachmentAdmin(admin.ModelAdmin):
    list_display = ['ticket', 'original_filename', 'uploaded_by', 'file_size', 'created_at']
