from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class LoginThrottle(AnonRateThrottle):
    scope = 'login'


class OTPVerifyThrottle(AnonRateThrottle):
    scope = 'otp_verify'


class OTPResendThrottle(AnonRateThrottle):
    scope = 'otp_resend'


class ForgotPasswordThrottle(AnonRateThrottle):
    scope = 'forgot_password'


class PasswordResetThrottle(AnonRateThrottle):
    scope = 'password_reset'
