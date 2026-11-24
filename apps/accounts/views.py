from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken, TokenError
from django.utils import timezone
from django.conf import settings
from datetime import timedelta
import logging

from .models import User, OTPRecord, OTPPurpose
from .serializers import (
    LoginSerializer,
    UserSerializer,
    ChangePasswordSerializer,
    OTPVerifySerializer,
    OTPResendSerializer,
    ForgotPasswordSerializer,
    VerifyResetOTPSerializer,
    ResetPasswordSerializer,
)
from .otp import (
    create_otp_record,
    generate_pending_token,
    mask_email,
    RESEND_COOLDOWN_SECONDS,
    MAX_RESEND_COUNT,
)
from .emails import send_otp_email
from .throttles import (
    LoginThrottle,
    OTPVerifyThrottle,
    OTPResendThrottle,
    ForgotPasswordThrottle,
    PasswordResetThrottle,
)
from apps.core.services import record_audit

logger = logging.getLogger('apps.accounts')


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request, *args, **kwargs):
        # Distinguish between missing fields (400) and wrong credentials (401)
        email = request.data.get('email')
        password = request.data.get('password')
        if not email or not password:
            logger.warning("Login rejected: Missing email or password")
            return Response(
                {'message': 'Email and password are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        serializer = LoginSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            logger.warning("Failed login attempt for email: %s", email)
            return Response(
                {'message': 'Invalid email or password'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        user = serializer.validated_data['user']

        # Generate secure single-use Login OTP (hashed in DB)
        record, raw_otp = create_otp_record(user, purpose=OTPPurpose.LOGIN)

        # Dispatch email
        email_sent = send_otp_email(user, raw_otp, purpose=OTPPurpose.LOGIN)
        if not email_sent:
            logger.error("Failed to deliver Login OTP email for user_id=%s", user.id)
            return Response(
                {'message': "We couldn't send the verification code right now. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        # Generate signed pending authentication token
        temp_token = generate_pending_token(user.id, OTPPurpose.LOGIN, record.id)

        record_audit(
            actor=user,
            action='Login OTP Generated',
            target_type='User',
            target_id=str(user.id),
            description=f'Login verification code generated for {user.email}',
        )

        logger.info("Login credentials verified; OTP sent for user_id=%s, email=%s", user.id, user.email)

        resp_data = {
            'status': 'otp_required',
            'message': 'Verification code sent to your registered email.',
            'temp_token': temp_token,
            'email': mask_email(user.email),
            'expires_in': 300,
        }
        if getattr(settings, 'DEBUG', False) and getattr(settings, 'OTP_TEST_MODE', False):
            resp_data['dev_otp'] = raw_otp

        return Response(resp_data, status=status.HTTP_200_OK)


class VerifyOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [OTPVerifyThrottle]

    def post(self, request, *args, **kwargs):
        serializer = OTPVerifySerializer(data=request.data)
        if not serializer.is_valid():
            errors = serializer.errors
            first_err = next(iter(errors.values()))
            msg = first_err[0] if isinstance(first_err, list) and len(first_err) > 0 else str(first_err)
            return Response({'message': msg, 'errors': errors}, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.validated_data['user']

        # Issue SimpleJWT Access and Refresh tokens
        refresh = RefreshToken.for_user(user)
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])

        record_audit(
            actor=user,
            action='User Login',
            target_type='User',
            target_id=str(user.id),
            description=f'User {user.email} successfully logged in via OTP verification',
        )

        logger.info("Successful login with OTP verification for user: %s (role: %s)", user.email, user.role)

        return Response({
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': UserSerializer(user).data
        }, status=status.HTTP_200_OK)


class ResendOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [OTPResendThrottle]

    def post(self, request, *args, **kwargs):
        purpose = request.data.get('purpose', OTPPurpose.LOGIN)
        serializer = OTPResendSerializer(data=request.data, context={'purpose': purpose})
        if not serializer.is_valid():
            errors = serializer.errors
            first_err = next(iter(errors.values()))
            msg = first_err[0] if isinstance(first_err, list) and len(first_err) > 0 else str(first_err)
            return Response({'message': msg, 'errors': errors}, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.validated_data['user']
        old_record = serializer.validated_data['otp_record']

        now = timezone.now()

        # Enforce cooldown
        if old_record.last_resend_at:
            elapsed = (now - old_record.last_resend_at).total_seconds()
            if elapsed < RESEND_COOLDOWN_SECONDS:
                remaining = int(RESEND_COOLDOWN_SECONDS - elapsed)
                return Response(
                    {'message': f'Please wait {remaining} seconds before requesting a new verification code.'},
                    status=status.HTTP_429_TOO_MANY_REQUESTS
                )

        # Enforce max resend limit
        if old_record.resend_count >= MAX_RESEND_COUNT:
            old_record.is_invalidated = True
            old_record.invalidated_at = now
            old_record.save(update_fields=['is_invalidated', 'invalidated_at'])
            return Response(
                {'message': 'Maximum resend attempts reached. Please start over.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Create fresh OTP record
        new_record, raw_otp = create_otp_record(user, purpose=purpose)
        new_record.resend_count = old_record.resend_count + 1
        new_record.last_resend_at = now
        new_record.save(update_fields=['resend_count', 'last_resend_at'])

        email_sent = send_otp_email(user, raw_otp, purpose=purpose)
        if not email_sent:
            logger.error("Failed to deliver Resend OTP email for user_id=%s, purpose=%s", user.id, purpose)
            return Response(
                {'message': "We couldn't send the verification code right now. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        new_temp_token = generate_pending_token(user.id, purpose, new_record.id)

        record_audit(
            actor=user,
            action='OTP Resent',
            target_type='User',
            target_id=str(user.id),
            description=f'Verification code resent for {user.email} [{purpose}]',
        )

        resp_data = {
            'message': 'Verification code sent to your registered email.',
            'temp_token': new_temp_token,
            'email': mask_email(user.email),
            'expires_in': 300,
        }
        if getattr(settings, 'DEBUG', False) and getattr(settings, 'OTP_TEST_MODE', False):
            resp_data['dev_otp'] = raw_otp

        return Response(resp_data, status=status.HTTP_200_OK)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ForgotPasswordThrottle]

    def post(self, request, *args, **kwargs):
        serializer = ForgotPasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'message': 'Please provide a valid email address.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        email = serializer.validated_data['email'].strip().lower()
        user = User.objects.filter(email=email, is_active=True).first()

        temp_token = None
        dev_otp = None
        if user:
            record, raw_otp = create_otp_record(user, purpose=OTPPurpose.PASSWORD_RESET)
            email_sent = send_otp_email(user, raw_otp, purpose=OTPPurpose.PASSWORD_RESET)
            if not email_sent:
                logger.error("Failed to deliver Password Reset OTP email for user_id=%s", user.id)
                return Response(
                    {'message': "We couldn't send the verification code right now. Please try again later."},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            temp_token = generate_pending_token(user.id, OTPPurpose.PASSWORD_RESET, record.id)
            if getattr(settings, 'DEBUG', False) and getattr(settings, 'OTP_TEST_MODE', False):
                dev_otp = raw_otp

            record_audit(
                actor=user,
                action='Password Reset Requested',
                target_type='User',
                target_id=str(user.id),
                description=f'Password reset code requested for {user.email}',
            )
            logger.info("Password reset code sent for user_id=%s, email=%s", user.id, user.email)
        else:
            logger.info("Forgot password requested for non-existent/inactive email: %s", email)

        resp_data = {
            'message': 'If the account exists, a verification code has been sent to your registered email.',
            'temp_token': temp_token,
            'email': mask_email(email),
            'expires_in': 300,
        }
        if dev_otp:
            resp_data['dev_otp'] = dev_otp

        return Response(resp_data, status=status.HTTP_200_OK)


class VerifyResetOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [OTPVerifyThrottle]

    def post(self, request, *args, **kwargs):
        serializer = VerifyResetOTPSerializer(data=request.data)
        if not serializer.is_valid():
            errors = serializer.errors
            first_err = next(iter(errors.values()))
            msg = first_err[0] if isinstance(first_err, list) and len(first_err) > 0 else str(first_err)
            return Response({'message': msg, 'errors': errors}, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.validated_data['user']
        otp_record = serializer.validated_data['otp_record']

        # Issue signed reset_token authorizing the password update step
        reset_token = generate_pending_token(user.id, 'password_reset_authorized', otp_record.id)

        record_audit(
            actor=user,
            action='Password Reset OTP Verified',
            target_type='User',
            target_id=str(user.id),
            description=f'Password reset verification code verified for {user.email}',
        )

        return Response({
            'message': 'Verification code verified successfully.',
            'reset_token': reset_token,
        }, status=status.HTTP_200_OK)


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetThrottle]

    def post(self, request, *args, **kwargs):
        serializer = ResetPasswordSerializer(data=request.data)
        if not serializer.is_valid():
            errors = serializer.errors
            first_err = next(iter(errors.values()))
            msg = first_err[0] if isinstance(first_err, list) and len(first_err) > 0 else str(first_err)
            return Response({'message': msg, 'errors': errors}, status=status.HTTP_400_BAD_REQUEST)

        user = serializer.validated_data['user']
        new_password = serializer.validated_data['validated_new_password']

        user.set_password(new_password)
        user.save(update_fields=['password'])

        record_audit(
            actor=user,
            action='Password Reset Completed',
            target_type='User',
            target_id=str(user.id),
            description=f'User {user.email} successfully reset their account password',
        )

        logger.info("Password reset completed successfully for user_id=%s", user.id)

        return Response({
            'message': 'Password reset successfully. Please sign in with your new password.',
        }, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        refresh_token = request.data.get('refresh')
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except TokenError:
                logger.warning("Attempted to blacklist an invalid or already blacklisted token on logout")
            except Exception as e:
                logger.warning("Error during token blacklisting on logout: %s", e)

        record_audit(
            actor=request.user,
            action='User Logout',
            target_type='User',
            target_id=str(request.user.id),
            description=f'User {request.user.email} logged out',
        )

        logger.info("User logged out: %s", request.user.email)
        return Response({'message': 'Logged out successfully'}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        user = request.user
        logger.info("Password change requested for user_id=%s, role=%s", user.id, user.role)

        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            errors = serializer.errors
            first_err = next(iter(errors.values()))
            msg = first_err[0] if isinstance(first_err, list) and len(first_err) > 0 else str(first_err)
            logger.warning("Password change failed for user_id=%s - Reason: %s", user.id, msg)
            return Response({'message': msg, 'errors': errors}, status=status.HTTP_400_BAD_REQUEST)

        new_password = serializer.validated_data['validated_new_password']
        user.set_password(new_password)
        user.save(update_fields=['password'])

        logger.info("Password change successful for user_id=%s", user.id)
        record_audit(
            actor=user,
            action='Password Changed',
            target_type='User',
            target_id=str(user.id),
            description=f'User {user.email} changed their account password',
        )

        return Response({'message': 'Password changed successfully.'}, status=status.HTTP_200_OK)
