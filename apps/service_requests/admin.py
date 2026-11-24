from django.contrib import admin
from .models import ServiceRequest, ServiceRequestComment, ServiceRequestAttachment


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = ['request_id', 'subject', 'requester', 'request_type', 'priority', 'status', 'assigned_to', 'required_by_date', 'created_at']
    list_filter = ['status', 'request_type', 'priority', 'approval_required']
    search_fields = ['request_id', 'subject', 'description', 'requester__email', 'requester__first_name', 'requester__last_name']
    readonly_fields = ['request_id', 'created_at', 'updated_at']


@admin.register(ServiceRequestComment)
class ServiceRequestCommentAdmin(admin.ModelAdmin):
    list_display = ['service_request', 'author', 'comment_type', 'created_at']
    list_filter = ['comment_type']
    search_fields = ['service_request__request_id', 'message', 'author__email']


@admin.register(ServiceRequestAttachment)
class ServiceRequestAttachmentAdmin(admin.ModelAdmin):
    list_display = ['service_request', 'original_filename', 'uploaded_by', 'file_size', 'created_at']
    search_fields = ['service_request__request_id', 'original_filename', 'uploaded_by__email']
