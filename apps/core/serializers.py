from rest_framework import serializers
from .models import AuditLog, Notification


class AuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source='actor.email', read_only=True, allow_null=True)

    class Meta:
        model = AuditLog
        fields = [
            'id',
            'timestamp',
            'actor_name',
            'actor_email',
            'action',
            'target_type',
            'target_id',
            'description',
        ]
        read_only_fields = fields


class NotificationSerializer(serializers.ModelSerializer):
    ticket_number = serializers.CharField(source='ticket.ticket_number', read_only=True, allow_null=True)

    class Meta:
        model = Notification
        fields = [
            'id',
            'title',
            'message',
            'ticket',
            'ticket_number',
            'is_read',
            'created_at',
        ]
        read_only_fields = ['id', 'title', 'message', 'ticket', 'ticket_number', 'created_at']


from django.conf import settings
from .models import CompanySetting


class PublicBrandingSerializer(serializers.ModelSerializer):
    """
    Publicly accessible branding attributes for unauthenticated views (login, branding).
    """
    logo_url = serializers.SerializerMethodField()
    demo_mode = serializers.SerializerMethodField()
    demo_restrictions = serializers.SerializerMethodField()

    class Meta:
        model = CompanySetting
        fields = [
            'company_name',
            'tagline',
            'logo_url',
            'primary_color',
            'website',
            'currency_symbol',
            'demo_mode',
            'demo_restrictions',
        ]

    def get_logo_url(self, obj):
        request = self.context.get('request')
        if obj.logo and hasattr(obj.logo, 'url'):
            if request:
                return request.build_absolute_uri(obj.logo.url)
            return obj.logo.url
        return '/arco-icon.png'

    def get_demo_mode(self, obj):
        return getattr(settings, 'DEMO_MODE', False)

    def get_demo_restrictions(self, obj):
        return getattr(settings, 'DEMO_RESTRICTIONS_ENABLED', False)


class CompanySettingSerializer(serializers.ModelSerializer):
    """
    Full organization settings serializer for authorized administration.
    """
    logo_url = serializers.SerializerMethodField()
    demo_mode = serializers.SerializerMethodField()
    demo_restrictions = serializers.SerializerMethodField()

    class Meta:
        model = CompanySetting
        fields = [
            'id',
            'company_name',
            'tagline',
            'logo',
            'logo_url',
            'primary_color',
            'company_email',
            'phone_number',
            'website',
            'address',
            'currency_symbol',
            'demo_mode',
            'demo_restrictions',
            'updated_at',
        ]
        read_only_fields = ['id', 'logo_url', 'demo_mode', 'demo_restrictions', 'updated_at']

    def get_logo_url(self, obj):
        request = self.context.get('request')
        if obj.logo and hasattr(obj.logo, 'url'):
            if request:
                return request.build_absolute_uri(obj.logo.url)
            return obj.logo.url
        return '/arco-icon.png'

    def get_demo_mode(self, obj):
        return getattr(settings, 'DEMO_MODE', False)

    def get_demo_restrictions(self, obj):
        return getattr(settings, 'DEMO_RESTRICTIONS_ENABLED', False)

    def validate_primary_color(self, value):
        import re
        if value and not re.match(r'^#[0-9A-Fa-f]{6}$', value):
            raise serializers.ValidationError('Primary color must be a valid 6-character hex code (e.g. #2563EB).')
        return value

