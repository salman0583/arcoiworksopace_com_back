from rest_framework import serializers
from apps.accounts.models import Role
from apps.vendors.models import (
    Vendor, VendorType, VendorStatus,
    VendorContact, ContactType,
    Contract, ContractType, ContractStatus,
    VendorHistory
)
from apps.assets.models import Asset
from apps.software.models import Software


class VendorContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = VendorContact
        fields = [
            'id',
            'vendor',
            'name',
            'role_title',
            'email',
            'phone',
            'contact_type',
            'is_primary',
            'notes',
            'created_at',
        ]
        read_only_fields = ['id', 'vendor', 'created_at']



class ContractSerializer(serializers.ModelSerializer):
    vendor_name = serializers.CharField(source='vendor.name', read_only=True)
    computed_status = serializers.CharField(read_only=True)
    days_remaining = serializers.IntegerField(read_only=True)

    class Meta:
        model = Contract
        fields = [
            'id',
            'contract_id',
            'name',
            'vendor',
            'vendor_name',
            'contract_type',
            'start_date',
            'end_date',
            'renewal_date',
            'contract_value',
            'currency',
            'status',
            'computed_status',
            'days_remaining',
            'support_notes',
            'notes',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'contract_id', 'computed_status', 'days_remaining', 'created_at', 'updated_at']

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        # Check permissions for financial data
        request = self.context.get('request')
        if request and request.user:
            # Mask contract_value for IT Support
            if request.user.role == Role.IT_SUPPORT:
                ret['contract_value'] = None
        return ret

    def validate(self, data):
        start_date = data.get('start_date') or (self.instance.start_date if self.instance else None)
        end_date = data.get('end_date') or (self.instance.end_date if self.instance else None)
        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({"end_date": "End date cannot be earlier than start date."})
        return data


class VendorHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = VendorHistory
        fields = ['id', 'action', 'actor_name', 'details', 'timestamp']


class VendorListSerializer(serializers.ModelSerializer):
    active_contracts_count = serializers.IntegerField(read_only=True)
    assets_count = serializers.IntegerField(read_only=True)
    software_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Vendor
        fields = [
            'id',
            'vendor_id',
            'name',
            'vendor_type',
            'status',
            'primary_contact_name',
            'primary_contact_email',
            'primary_contact_phone',
            'support_email',
            'support_phone',
            'website',
            'city',
            'country',
            'active_contracts_count',
            'assets_count',
            'software_count',
            'created_at',
        ]


class VendorDetailSerializer(serializers.ModelSerializer):
    contacts = VendorContactSerializer(many=True, read_only=True)
    contracts = ContractSerializer(many=True, read_only=True)
    history = VendorHistorySerializer(many=True, read_only=True)
    supplied_assets = serializers.SerializerMethodField()
    software_licenses = serializers.SerializerMethodField()
    active_contracts_count = serializers.IntegerField(read_only=True)
    assets_count = serializers.IntegerField(read_only=True)
    software_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Vendor
        fields = [
            'id',
            'vendor_id',
            'name',
            'vendor_type',
            'status',
            'primary_contact_name',
            'primary_contact_email',
            'primary_contact_phone',
            'alternate_contact',
            'support_email',
            'support_phone',
            'website',
            'address',
            'city',
            'country',
            'tax_id',
            'notes',
            'created_at',
            'updated_at',
            'contacts',
            'contracts',
            'history',
            'supplied_assets',
            'software_licenses',
            'active_contracts_count',
            'assets_count',
            'software_count',
        ]

    def get_supplied_assets(self, obj):
        assets = obj.supplied_assets.select_related('asset_type').order_by('asset_tag')[:20]
        return [
            {
                'id': a.id,
                'asset_tag': a.asset_tag,
                'name': a.name,
                'asset_type_name': a.asset_type.name if a.asset_type else '—',
                'model': a.model,
                'serial_number': a.serial_number,
                'status': a.status,
                'condition': a.condition,
                'warranty_status': a.warranty_status,
                'warranty_end_date': str(a.warranty_end_date) if a.warranty_end_date else None,
            }
            for a in assets
        ]

    def get_software_licenses(self, obj):
        sw_items = obj.software_licenses.order_by('name')[:20]
        return [
            {
                'id': s.id,
                'software_id': s.software_id,
                'name': s.name,
                'publisher': s.publisher,
                'version': s.version,
                'category': s.category,
                'license_type': s.license_type,
                'status': s.status,
                'total_licenses': s.total_licenses,
                'used_licenses': s.used_licenses,
                'license_expiry_date': str(s.license_expiry_date) if s.license_expiry_date else None,
            }
            for s in sw_items
        ]


class VendorCreateUpdateSerializer(serializers.ModelSerializer):
    website = serializers.CharField(required=False, allow_blank=True, allow_null=True, max_length=300)
    primary_contact_email = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    support_email = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = Vendor
        fields = [
            'id',
            'vendor_id',
            'name',
            'vendor_type',
            'status',
            'primary_contact_name',
            'primary_contact_email',
            'primary_contact_phone',
            'alternate_contact',
            'support_email',
            'support_phone',
            'website',
            'address',
            'city',
            'country',
            'tax_id',
            'notes',
        ]
        read_only_fields = ['id', 'vendor_id']

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Vendor name cannot be blank.")

        # Case-insensitive duplicate check
        qs = Vendor.objects.filter(name__iexact=name)
        if self.instance:
            qs = qs.exclude(id=self.instance.id)
        if qs.exists():
            raise serializers.ValidationError(f"A vendor with the name '{name}' already exists.")
        return name

    def validate_website(self, value):
        if value is None:
            return ''
        val = value.strip()
        if not val:
            return ''

        # If user entered domain without protocol scheme, normalize to https://
        if not (val.startswith('http://') or val.startswith('https://')):
            val = f'https://{val}'

        from django.core.validators import URLValidator
        from django.core.exceptions import ValidationError as DjangoValidationError

        validator = URLValidator(schemes=['http', 'https'])
        try:
            validator(val)
        except DjangoValidationError:
            raise serializers.ValidationError("Enter a valid URL (e.g. https://example.com or example.com).")

        return val

    def validate_primary_contact_email(self, value):
        if not value:
            return ''
        val = value.strip()
        if not val:
            return ''
        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            validate_email(val)
        except DjangoValidationError:
            raise serializers.ValidationError("Enter a valid email address.")
        return val

    def validate_support_email(self, value):
        if not value:
            return ''
        val = value.strip()
        if not val:
            return ''
        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            validate_email(val)
        except DjangoValidationError:
            raise serializers.ValidationError("Enter a valid email address.")
        return val

    def create(self, validated_data):
        # Auto-generate next vendor_id VND-0001
        last = Vendor.objects.order_by('-id').first()
        if last and last.vendor_id and last.vendor_id.startswith('VND-'):
            try:
                seq = int(last.vendor_id.split('-')[-1]) + 1
            except ValueError:
                seq = Vendor.objects.count() + 1
        else:
            seq = Vendor.objects.count() + 1

        vendor_id = f"VND-{str(seq).zfill(4)}"
        # Ensure uniqueness
        while Vendor.objects.filter(vendor_id=vendor_id).exists():
            seq += 1
            vendor_id = f"VND-{str(seq).zfill(4)}"

        validated_data['vendor_id'] = vendor_id
        request = self.context.get('request')
        if request and request.user:
            validated_data['created_by'] = request.user

        return super().create(validated_data)
