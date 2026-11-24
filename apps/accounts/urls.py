from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    LoginView,
    VerifyOTPView,
    ResendOTPView,
    ForgotPasswordView,
    VerifyResetOTPView,
    ResetPasswordView,
    LogoutView,
    MeView,
    ChangePasswordView,
)

urlpatterns = [
    path('login/', LoginView.as_view(), name='auth-login'),
    path('verify-otp/', VerifyOTPView.as_view(), name='auth-verify-otp'),
    path('resend-otp/', ResendOTPView.as_view(), name='auth-resend-otp'),
    path('forgot-password/', ForgotPasswordView.as_view(), name='auth-forgot-password'),
    path('verify-reset-otp/', VerifyResetOTPView.as_view(), name='auth-verify-reset-otp'),
    path('reset-password/', ResetPasswordView.as_view(), name='auth-reset-password'),
    path('logout/', LogoutView.as_view(), name='auth-logout'),
    path('refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('me/', MeView.as_view(), name='auth-me'),
    path('change-password/', ChangePasswordView.as_view(), name='auth-change-password'),
]
