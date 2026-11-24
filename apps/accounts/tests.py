from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework import status
from django.utils import timezone
from datetime import timedelta
from django.core import mail
from .models import User, Role, OTPRecord, OTPPurpose
from .otp import (
    create_otp_record,
    generate_pending_token,
    verify_pending_token,
)
from apps.core.models import AuditLog


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    REST_FRAMEWORK={
        'DEFAULT_AUTHENTICATION_CLASSES': [
            'rest_framework_simplejwt.authentication.JWTAuthentication',
        ],
        'DEFAULT_PERMISSION_CLASSES': [
            'rest_framework.permissions.IsAuthenticated',
        ],
        'DEFAULT_THROTTLE_RATES': {
            'anon': '10000/minute',
            'user': '10000/minute',
            'login': '10000/minute',
            'otp_verify': '10000/minute',
            'otp_resend': '10000/minute',
            'forgot_password': '10000/minute',
            'password_reset': '10000/minute',
        },
    }
)
class AuthHardenedTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = APIClient()
        self.user_password = 'Password123!'
        self.user = User.objects.create_user(
            email='test@example.com',
            password=self.user_password,
            first_name='Test',
            last_name='User',
            role=Role.EMPLOYEE
        )
        self.admin_user = User.objects.create_user(
            email='admin@example.com',
            password=self.user_password,
            first_name='Admin',
            last_name='User',
            role=Role.IT_ADMIN
        )
        self.inactive_user = User.objects.create_user(
            email='inactive@example.com',
            password=self.user_password,
            first_name='Inactive',
            last_name='User',
            role=Role.EMPLOYEE,
            is_active=False
        )

        self.login_url = '/api/v1/auth/login/'
        self.verify_otp_url = '/api/v1/auth/verify-otp/'
        self.resend_otp_url = '/api/v1/auth/resend-otp/'
        self.forgot_password_url = '/api/v1/auth/forgot-password/'
        self.verify_reset_otp_url = '/api/v1/auth/verify-reset-otp/'
        self.reset_password_url = '/api/v1/auth/reset-password/'
        self.logout_url = '/api/v1/auth/logout/'
        self.me_url = '/api/v1/auth/me/'
        self.refresh_url = '/api/v1/auth/refresh/'
        self.change_password_url = '/api/v1/auth/change-password/'

    # ── 1. LOGIN CREDENTIAL VERIFICATION & PENDING OTP ─────────────────────────

    def test_login_valid_credentials_requires_otp(self):
        """Valid credentials must NOT directly issue JWT tokens; must return otp_required and temp_token."""
        mail.outbox = []
        response = self.client.post(self.login_url, {
            'email': self.user.email,
            'password': self.user_password,
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'otp_required')
        self.assertIn('temp_token', response.data)
        self.assertIn('te***@example.com', response.data['email'])
        self.assertNotIn('access', response.data)
        self.assertNotIn('refresh', response.data)

        # Check OTP email dispatched
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Your ARCO Workplace verification code', mail.outbox[0].subject)

        # Check audit log recorded
        audit = AuditLog.objects.filter(actor=self.user, action='Login OTP Generated').first()
        self.assertIsNotNone(audit)

    def test_login_invalid_password(self):
        """Wrong password returns 401 and generates no OTP."""
        mail.outbox = []
        response = self.client.post(self.login_url, {
            'email': self.user.email,
            'password': 'WrongPassword999!',
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(OTPRecord.objects.count(), 0)

    def test_login_invalid_email(self):
        """Non-existent email returns 401."""
        response = self.client.post(self.login_url, {
            'email': 'nobody@example.com',
            'password': self.user_password,
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_inactive_user(self):
        """Disabled user account cannot login."""
        response = self.client.post(self.login_url, {
            'email': self.inactive_user.email,
            'password': self.user_password,
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_missing_fields(self):
        """Missing email or password returns 400."""
        response = self.client.post(self.login_url, {'email': self.user.email})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # ── 2. OTP VERIFICATION & JWT ISSUANCE ─────────────────────────────────────

    def test_verify_login_otp_success(self):
        """Correct OTP completes login, issues access/refresh tokens, and records audit."""
        rec, raw_otp = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        temp_token = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec.id)

        response = self.client.post(self.verify_otp_url, {
            'temp_token': temp_token,
            'otp': raw_otp,
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertEqual(response.data['user']['email'], self.user.email)

        # OTP marked as used
        rec.refresh_from_db()
        self.assertTrue(rec.is_used)

        # Check audit log
        audit = AuditLog.objects.filter(actor=self.user, action='User Login').first()
        self.assertIsNotNone(audit)

    def test_verify_login_otp_invalid_code(self):
        """Incorrect OTP is rejected and attempt counter increments."""
        rec, raw_otp = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        temp_token = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec.id)

        response = self.client.post(self.verify_otp_url, {
            'temp_token': temp_token,
            'otp': '000000',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        rec.refresh_from_db()
        self.assertEqual(rec.attempts, 1)
        self.assertFalse(rec.is_used)

    def test_verify_login_otp_expired(self):
        """Expired OTP is rejected."""
        rec, raw_otp = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        rec.expires_at = timezone.now() - timedelta(minutes=1)
        rec.save()

        temp_token = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec.id)
        response = self.client.post(self.verify_otp_url, {
            'temp_token': temp_token,
            'otp': raw_otp,
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('expired', response.data['message'].lower())

    def test_otp_single_use(self):
        """OTP cannot be reused a second time."""
        rec, raw_otp = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        temp_token = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec.id)

        # First verification succeeds
        res1 = self.client.post(self.verify_otp_url, {'temp_token': temp_token, 'otp': raw_otp})
        self.assertEqual(res1.status_code, status.HTTP_200_OK)

        # Second verification fails
        res2 = self.client.post(self.verify_otp_url, {'temp_token': temp_token, 'otp': raw_otp})
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already been used', str(res2.data).lower())

    def test_otp_max_attempts_exhaustion(self):
        """5 consecutive wrong OTP attempts invalidates the record."""
        rec, raw_otp = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        temp_token = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec.id)

        for _ in range(5):
            self.client.post(self.verify_otp_url, {'temp_token': temp_token, 'otp': '000000'})

        rec.refresh_from_db()
        self.assertTrue(rec.is_invalidated)

        # Even correct OTP now fails
        res = self.client.post(self.verify_otp_url, {'temp_token': temp_token, 'otp': raw_otp})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    # ── 3. RESEND OTP & COOLDOWN ───────────────────────────────────────────────

    def test_resend_otp_success_and_invalidates_old(self):
        """Resending OTP generates a fresh code and invalidates the previous record."""
        rec1, raw_otp1 = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        # Simulate last resend was 50 seconds ago to pass 45s cooldown
        rec1.last_resend_at = timezone.now() - timedelta(seconds=50)
        rec1.save()
        temp_token1 = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec1.id)

        mail.outbox = []
        response = self.client.post(self.resend_otp_url, {'temp_token': temp_token1})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('temp_token', response.data)
        temp_token2 = response.data['temp_token']

        # Check old OTP is invalidated
        rec1.refresh_from_db()
        self.assertTrue(rec1.is_invalidated)

        # Old OTP fails with old token
        res_old = self.client.post(self.verify_otp_url, {'temp_token': temp_token1, 'otp': raw_otp1})
        self.assertEqual(res_old.status_code, status.HTTP_400_BAD_REQUEST)

    def test_resend_otp_cooldown_enforced(self):
        """Resend request within cooldown window is rejected with 429."""
        rec, raw_otp = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        rec.last_resend_at = timezone.now() - timedelta(seconds=5)  # only 5 seconds ago
        rec.save()
        temp_token = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec.id)

        response = self.client.post(self.resend_otp_url, {'temp_token': temp_token})
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    # ── 4. PURPOSE ISOLATION ──────────────────────────────────────────────────

    def test_otp_purpose_isolation(self):
        """Login OTP cannot be verified for password reset; reset OTP cannot be verified for login."""
        rec_login, raw_otp_login = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        temp_token_login = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec_login.id)

        # Attempting verify-reset-otp with login token fails
        res1 = self.client.post(self.verify_reset_otp_url, {
            'temp_token': temp_token_login,
            'otp': raw_otp_login,
        })
        self.assertEqual(res1.status_code, status.HTTP_400_BAD_REQUEST)

        rec_reset, raw_otp_reset = create_otp_record(self.user, purpose=OTPPurpose.PASSWORD_RESET)
        temp_token_reset = generate_pending_token(self.user.id, OTPPurpose.PASSWORD_RESET, rec_reset.id)

        # Attempting verify-otp (login) with reset token fails
        res2 = self.client.post(self.verify_otp_url, {
            'temp_token': temp_token_reset,
            'otp': raw_otp_reset,
        })
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)

    # ── 5. FORGOT PASSWORD WORKFLOW ────────────────────────────────────────────

    def test_forgot_password_valid_user(self):
        """Forgot password generates reset OTP and sends email."""
        mail.outbox = []
        response = self.client.post(self.forgot_password_url, {'email': self.user.email})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('verification code has been sent', response.data['message'])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Your Password Reset Code', mail.outbox[0].subject)

    def test_forgot_password_unknown_email_generic_response(self):
        """Unknown email returns identical generic response without user enumeration."""
        mail.outbox = []
        response = self.client.post(self.forgot_password_url, {'email': 'unknown@example.com'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('verification code has been sent', response.data['message'])
        self.assertEqual(len(mail.outbox), 0)

    def test_complete_forgot_password_flow(self):
        """Complete flow: Forgot Password -> Reset OTP -> New Password -> Login with New Password."""
        # Step 1: Request reset
        self.client.post(self.forgot_password_url, {'email': self.user.email})
        rec = OTPRecord.objects.filter(user=self.user, purpose=OTPPurpose.PASSWORD_RESET).latest('created_at')

        # We simulate user reading OTP
        raw_otp = '123456'
        from django.contrib.auth.hashers import make_password
        rec.otp_hash = make_password(raw_otp)
        rec.save()

        temp_token = generate_pending_token(self.user.id, OTPPurpose.PASSWORD_RESET, rec.id)

        # Step 2: Verify reset OTP -> returns reset_token
        res_verify = self.client.post(self.verify_reset_otp_url, {
            'temp_token': temp_token,
            'otp': raw_otp,
        })
        self.assertEqual(res_verify.status_code, status.HTTP_200_OK)
        self.assertIn('reset_token', res_verify.data)
        reset_token = res_verify.data['reset_token']

        # Step 3: Reset password with new password
        new_password = 'BrandNewSecurePassword123!'
        res_reset = self.client.post(self.reset_password_url, {
            'reset_token': reset_token,
            'new_password': new_password,
            'confirm_password': new_password,
        })
        self.assertEqual(res_reset.status_code, status.HTTP_200_OK)

        # Step 4: Old password fails
        res_old = self.client.post(self.login_url, {
            'email': self.user.email,
            'password': self.user_password,
        })
        self.assertEqual(res_old.status_code, status.HTTP_401_UNAUTHORIZED)

        # Step 5: New password succeeds for login
        res_new = self.client.post(self.login_url, {
            'email': self.user.email,
            'password': new_password,
        })
        self.assertEqual(res_new.status_code, status.HTTP_200_OK)
        self.assertEqual(res_new.data['status'], 'otp_required')

    def test_reset_password_validation_enforced(self):
        """Password rules enforced: short password and mismatch rejected."""
        rec, _ = create_otp_record(self.user, purpose=OTPPurpose.PASSWORD_RESET)
        reset_token = generate_pending_token(self.user.id, 'password_reset_authorized', rec.id)

        # Short password
        res1 = self.client.post(self.reset_password_url, {
            'reset_token': reset_token,
            'new_password': 'short',
            'confirm_password': 'short',
        })
        self.assertEqual(res1.status_code, status.HTTP_400_BAD_REQUEST)

        # Mismatch
        res2 = self.client.post(self.reset_password_url, {
            'reset_token': reset_token,
            'new_password': 'ValidPassword123!',
            'confirm_password': 'DifferentPassword123!',
        })
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)

    # ── 6. LOGOUT & TOKEN BLACKLISTING ─────────────────────────────────────────

    def test_logout_blacklists_refresh_token(self):
        """Logout blacklists the refresh token so it cannot be reused."""
        from rest_framework_simplejwt.tokens import RefreshToken
        refresh = RefreshToken.for_user(self.user)
        access = str(refresh.access_token)

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        res_logout = self.client.post(self.logout_url, {'refresh': str(refresh)})
        self.assertEqual(res_logout.status_code, status.HTTP_200_OK)

        # Refresh attempt with blacklisted token fails
        self.client.credentials()  # Clear auth
        res_refresh = self.client.post(self.refresh_url, {'refresh': str(refresh)})
        self.assertEqual(res_refresh.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_authenticated(self):
        """Authenticated user accesses /auth/me/ successfully."""
        from rest_framework_simplejwt.tokens import RefreshToken
        access = str(RefreshToken.for_user(self.user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        res = self.client.get(self.me_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['email'], self.user.email)

    def test_me_unauthenticated(self):
        """Unauthenticated request to /auth/me/ returns 401."""
        res = self.client.get(self.me_url)
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    # ── 7. CHANGE PASSWORD FOR LOGGED IN USERS ─────────────────────────────────

    def test_change_password_success(self):
        """Logged in user can change password."""
        from rest_framework_simplejwt.tokens import RefreshToken
        access = str(RefreshToken.for_user(self.user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')

        res = self.client.post(self.change_password_url, {
            'current_password': self.user_password,
            'new_password': 'NewPassword123!',
            'confirm_password': 'NewPassword123!',
        })
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewPassword123!'))

        res = self.client.post(self.change_password_url, {
            'current_password': 'IncorrectPassword!',
            'new_password': 'NewPassword123!',
            'confirm_password': 'NewPassword123!',
        })
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    # ── 8. EMAIL DELIVERY FAILURE ERROR HANDLING ──────────────────────────────

    def test_login_fails_cleanly_when_email_sending_fails(self):
        """When email sending fails during login, system returns 500 and clean user message."""
        from unittest.mock import patch
        with patch('apps.accounts.views.send_otp_email', return_value=False):
            response = self.client.post(self.login_url, {
                'email': self.user.email,
                'password': self.user_password,
            })
            self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
            self.assertIn("couldn't send the verification code", response.data['message'])

    def test_resend_fails_cleanly_when_email_sending_fails(self):
        """When email sending fails during resend, system returns 500 and clean user message."""
        from unittest.mock import patch
        rec, _ = create_otp_record(self.user, purpose=OTPPurpose.LOGIN)
        rec.last_resend_at = timezone.now() - timedelta(seconds=50)
        rec.save()
        temp_token = generate_pending_token(self.user.id, OTPPurpose.LOGIN, rec.id)

        with patch('apps.accounts.views.send_otp_email', return_value=False):
            response = self.client.post(self.resend_otp_url, {'temp_token': temp_token})
            self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
            self.assertIn("couldn't send the verification code", response.data['message'])

    def test_forgot_password_fails_cleanly_when_email_sending_fails(self):
        """When email sending fails during forgot password, system returns 500."""
        from unittest.mock import patch
        with patch('apps.accounts.views.send_otp_email', return_value=False):
            response = self.client.post(self.forgot_password_url, {'email': self.user.email})
            self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
            self.assertIn("couldn't send the verification code", response.data['message'])

    def test_verify_smtp_management_command(self):
        """Management command verify_smtp executes safely without errors."""
        from django.core.management import call_command
        from io import StringIO
        out = StringIO()
        call_command('verify_smtp', stdout=out)
        output = out.getvalue()
        self.assertIn("EMAIL & SMTP DIAGNOSTICS", output)
        self.assertIn("EMAIL_BACKEND", output)

    # ── 9. PROFESSIONAL EMAIL TEMPLATE RENDERING ──────────────────────────────

    def test_login_otp_email_template_rendering(self):
        """Login OTP email renders concise copy, spaced OTP in plain, letter-spaced in html."""
        from apps.accounts.emails import send_otp_email
        mail.outbox = []
        result = send_otp_email(self.user, '674400', OTPPurpose.LOGIN)
        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        msg = mail.outbox[0]
        self.assertEqual(msg.subject, 'Your ARCO Workplace verification code')
        # Plain text assertions
        self.assertIn("Use the verification code below to securely complete your sign-in.", msg.body)
        self.assertIn("This code expires in 5 minutes and can be used only once.", msg.body)
        self.assertIn("6 7 4 4 0 0", msg.body)
        self.assertIn("If you did not request this code, please contact your IT Support team immediately.", msg.body)
        self.assertIn("ARCO Team", msg.body)

        # HTML body assertions (from alternatives)
        html_content = msg.alternatives[0][0]
        self.assertIn("ARCO WORKPLACE", html_content)
        self.assertIn("Workplace Operations Platform", html_content)
        self.assertIn("Use the verification code below to securely complete your sign-in.", html_content)
        self.assertIn("674400", html_content)
        self.assertIn("ARCO Team", html_content)
        self.assertIn("If you did not request this code, please contact your IT Support team immediately.", html_content)

    def test_password_reset_otp_email_template_rendering(self):
        """Password Reset OTP email renders concise copy and security notice."""
        from apps.accounts.emails import send_otp_email
        mail.outbox = []
        result = send_otp_email(self.user, '987654', OTPPurpose.PASSWORD_RESET)
        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        msg = mail.outbox[0]
        self.assertEqual(msg.subject, '[ARCO Workplace] Your Password Reset Code')
        # Plain text assertions
        self.assertIn("Use the verification code below to securely reset your password.", msg.body)
        self.assertIn("This code expires in 5 minutes and can be used only once.", msg.body)
        self.assertIn("9 8 7 6 5 4", msg.body)
        self.assertIn("If you did not request a password reset, please contact your IT Support team immediately.", msg.body)
        self.assertIn("ARCO Team", msg.body)

        # HTML body assertions
        html_content = msg.alternatives[0][0]
        self.assertIn("Use the verification code below to securely reset your password.", html_content)
        self.assertIn("987654", html_content)
        self.assertIn("ARCO Team", html_content)
        self.assertIn("If you did not request a password reset, please contact your IT Support team immediately.", html_content)

    def test_cleanup_duplicate_accounts_command_dry_run(self):
        """cleanup_duplicate_accounts command runs safely in dry-run mode."""
        from django.core.management import call_command
        from io import StringIO
        out = StringIO()
        call_command('cleanup_duplicate_accounts', '--dry-run', stdout=out)
        self.assertIn("Running Account Cleanup (DRY RUN)", out.getvalue())


