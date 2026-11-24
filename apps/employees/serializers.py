import secrets
import string
from django.db import transaction
from rest_framework import serializers
from .models import Department, Employee
from apps.accounts.models import User, Role


def generate_temp_password(length=12):
    """
    Generate a cryptographically secure random temporary password containing
    uppercase, lowercase, digits, and special characters.
    """
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    while True:
        password = ''.join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in password)
                and any(c.isupper() for c in password)
                and any(c.isdigit() for c in password)
                and any(c in "!@#$%^&*" for c in password)):
            return password


class DepartmentSerializer(serializers.ModelSerializer):
    employee_count = serializers.SerializerMethodField()

    class Meta:
        model = Department
        fields = ['id', 'name', 'description', 'employee_count', 'created_at']

    def get_employee_count(self, obj):
        return obj.employees.count()


class EmployeeListSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    manager_name = serializers.CharField(source='manager.full_name', read_only=True, allow_null=True)
    has_user_account = serializers.SerializerMethodField(read_only=True)
    user_role = serializers.SerializerMethodField(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(source='user.id', read_only=True)

    class Meta:
        model = Employee
        fields = [
            'id', 'employee_id', 'full_name', 'email', 'department', 
            'department_name', 'job_title', 'manager', 'manager_name', 
            'location', 'joining_date', 'status', 'has_user_account',
            'user_role', 'user_id'
        ]

    def get_has_user_account(self, obj):
        return bool(obj.user_id)

    def get_user_role(self, obj):
        return obj.user.role if obj.user else None


class EmployeeDetailSerializer(serializers.ModelSerializer):
    department = DepartmentSerializer(read_only=True)
    department_id = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(),
        source='department',
        write_only=True,
        required=False,
    )
    department_name = serializers.CharField(source='department.name', read_only=True)
    manager = EmployeeListSerializer(read_only=True)
    manager_id = serializers.PrimaryKeyRelatedField(
        queryset=Employee.objects.all(),
        source='manager',
        write_only=True,
        required=False,
        allow_null=True,
    )
    manager_name = serializers.CharField(source='manager.full_name', read_only=True, allow_null=True)
    create_user_account = serializers.BooleanField(write_only=True, required=False, default=True)
    temp_password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    generated_password = serializers.SerializerMethodField(read_only=True)
    has_user_account = serializers.SerializerMethodField(read_only=True)
    user_role = serializers.SerializerMethodField(read_only=True)
    user_email = serializers.SerializerMethodField(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(source='user.id', read_only=True)

    class Meta:
        model = Employee
        fields = [
            'id', 'employee_id', 'user', 'user_id', 'full_name', 'email', 'department', 'department_id',
            'department_name', 'job_title', 'manager', 'manager_id', 'manager_name',
            'location', 'joining_date', 'status', 'create_user_account', 'temp_password',
            'generated_password', 'has_user_account', 'user_role', 'user_email',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at', 'user']

    def get_generated_password(self, obj):
        return getattr(obj, '_generated_password', None)

    def get_has_user_account(self, obj):
        return bool(obj.user_id)

    def get_user_role(self, obj):
        return obj.user.role if obj.user else None

    def get_user_email(self, obj):
        return obj.user.email if obj.user else None

    def validate_employee_id(self, value):
        instance = getattr(self, 'instance', None)
        qs = Employee.objects.filter(employee_id__iexact=value.strip())
        if instance:
            qs = qs.exclude(pk=instance.pk)
        if qs.exists():
            raise serializers.ValidationError('An employee with this Employee ID already exists.')
        return value.strip().upper()

    def validate_email(self, value):
        instance = getattr(self, 'instance', None)
        qs = Employee.objects.filter(email__iexact=value.strip())
        if instance:
            qs = qs.exclude(pk=instance.pk)
        if qs.exists():
            raise serializers.ValidationError('An employee with this email address already exists.')
        return value.strip().lower()

    def create(self, validated_data):
        create_user = validated_data.pop('create_user_account', True)
        custom_password = validated_data.pop('temp_password', None)
        email = validated_data.get('email', '').strip().lower()
        full_name = validated_data.get('full_name', '').strip()

        password_used = None

        with transaction.atomic():
            if create_user:
                names = full_name.split(maxsplit=1)
                first_name = names[0] if names else 'Employee'
                last_name = names[1] if len(names) > 1 else ''

                existing_user = User.objects.filter(email__iexact=email).first()
                if existing_user:
                    # Check if already linked to another employee
                    if hasattr(existing_user, 'employee_profile') and existing_user.employee_profile is not None:
                        raise serializers.ValidationError({
                            'email': f'A user account with email {email} is already linked to employee {existing_user.employee_profile.employee_id}.'
                        })
                    user = existing_user
                else:
                    password_used = custom_password.strip() if custom_password and custom_password.strip() else generate_temp_password()
                    user = User.objects.create_user(
                        email=email,
                        password=password_used,
                        first_name=first_name,
                        last_name=last_name,
                        role=Role.EMPLOYEE,
                        is_active=True,
                    )
                validated_data['user'] = user

            employee = super().create(validated_data)
            if password_used:
                employee._generated_password = password_used
            return employee
