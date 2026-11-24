from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models

class Role(models.TextChoices):
    EMPLOYEE = 'employee', 'Employee'
    HR = 'hr', 'HR'
    IT_SUPPORT = 'it_support', 'IT Support'
    IT_ADMIN = 'it_admin', 'IT Admin'
    SUPER_ADMIN = 'super_admin', 'Super Admin'

class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Users must have an email address')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', Role.SUPER_ADMIN)
        return self.create_user(email, password, **extra_fields)

class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.EMPLOYEE)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)
    last_login = models.DateTimeField(null=True, blank=True)
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']
    
    objects = UserManager()
    
    @property
    def full_name(self):
        return f'{self.first_name} {self.last_name}'.strip()
    
    def __str__(self):
        return self.email


class OTPPurpose(models.TextChoices):
    LOGIN = 'login', 'Login Verification'
    PASSWORD_RESET = 'password_reset', 'Password Reset'


class OTPRecord(models.Model):
    """
    Stores cryptographically hashed, single-use, time-limited OTP tokens.
    Plaintext OTP values are NEVER persisted to the database.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='otp_records')
    purpose = models.CharField(max_length=30, choices=OTPPurpose.choices, default=OTPPurpose.LOGIN)
    otp_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=5)
    is_used = models.BooleanField(default=False)
    used_at = models.DateTimeField(null=True, blank=True)
    is_invalidated = models.BooleanField(default=False)
    invalidated_at = models.DateTimeField(null=True, blank=True)
    resend_count = models.PositiveIntegerField(default=0)
    last_resend_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'purpose', 'is_used', 'is_invalidated']),
            models.Index(fields=['expires_at']),
        ]

    def __str__(self):
        status_str = 'Used' if self.is_used else ('Invalidated' if self.is_invalidated else 'Active')
        return f"OTP for {self.user.email} [{self.purpose}] - {status_str}"
