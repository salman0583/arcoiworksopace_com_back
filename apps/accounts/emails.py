from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from email.mime.image import MIMEImage
from .models import OTPPurpose
import logging
import os

logger = logging.getLogger('apps.accounts')

OTP_EXPIRY_MINUTES = 5


def send_otp_email(user, raw_otp: str, purpose: str) -> bool:
    """
    Sends a professional enterprise security OTP verification email to the user's registered email address.
    Attaches the official ARCO logo as an inline MIME part (cid:arco_logo) for 100% reliable rendering in Gmail and Outlook.
    Adheres strictly to corporate security standards without mentioning 2FA or two-step verification.
    Never logs the raw_otp value.
    """
    raw_otp_str = str(raw_otp).strip()
    spaced_otp = ' '.join(raw_otp_str)

    if purpose == OTPPurpose.PASSWORD_RESET:
        subject = '[ARCO Workplace] Your Password Reset Code'
        action_text = "Use the verification code below to securely reset your password."
        security_text = "If you did not request a password reset, please contact your IT Support team immediately."
    else:
        subject = 'Your ARCO Workplace verification code'
        action_text = "Use the verification code below to securely complete your sign-in."
        security_text = "If you did not request this code, please contact your IT Support team immediately."

    expiry_text = f"This code expires in {OTP_EXPIRY_MINUTES} minutes and can be used only once."
    user_display = user.first_name or (user.full_name if hasattr(user, 'full_name') and user.full_name else 'there')

    plain_content = f"""Hello {user_display},

{action_text}

[  {spaced_otp}  ]

{expiry_text}

{security_text}

Regards,
ARCO Team

Automated security notification — please do not reply.
"""

    logo_path = os.path.join(os.path.dirname(__file__), 'static', 'arco-logo.jpg')
    has_logo_file = os.path.exists(logo_path)

    if has_logo_file:
        logo_html = '<img src="cid:arco_logo" alt="ARCO Workplace" style="height: 38px; width: auto; max-width: 180px; display: block; border: 0;" />'
    else:
        logo_html = '<div style="font-size: 20px; font-weight: 700; color: #071A3B; letter-spacing: -0.5px;">ARCO Workplace</div>'

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{subject}</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      background-color: #F4F6F9;
      margin: 0;
      padding: 32px 16px;
      color: #0F172A;
      -webkit-font-smoothing: antialiased;
    }}
    .wrapper {{
      max-width: 480px;
      margin: 0 auto;
      background: #ffffff;
      border-radius: 8px;
      padding: 32px;
      border: 1px solid #E2E8F0;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
    }}
    .header {{
      border-bottom: 1px solid #E2E8F0;
      padding-bottom: 20px;
      margin-bottom: 24px;
    }}
    .brand-name {{
      font-size: 14px;
      font-weight: 700;
      color: #071A3B;
      letter-spacing: 0.3px;
      margin: 0 0 2px 0;
      text-transform: uppercase;
    }}
    .brand-sub {{
      font-size: 11px;
      color: #64748B;
      margin: 0;
      font-weight: 500;
    }}
    .greeting {{
      font-size: 15px;
      font-weight: 600;
      color: #0F172A;
      margin: 0 0 16px 0;
    }}
    .message-text {{
      font-size: 14px;
      line-height: 1.5;
      color: #334155;
      margin: 0 0 8px 0;
    }}
    .otp-container {{
      background-color: #F8FAFC;
      border: 1px solid #CBD5E1;
      border-radius: 6px;
      padding: 16px 20px;
      text-align: center;
      margin: 22px 0;
    }}
    .otp-digits {{
      font-size: 28px;
      font-weight: 700;
      letter-spacing: 8px;
      color: #071A3B;
      font-family: Consolas, 'Liberation Mono', Menlo, Courier, monospace;
      margin: 0;
      padding: 0;
    }}
    .security-notice {{
      font-size: 12px;
      color: #64748B;
      line-height: 1.5;
      margin: 20px 0 0 0;
      padding-top: 16px;
      border-top: 1px solid #F1F5F9;
    }}
    .footer {{
      margin-top: 24px;
      padding-top: 16px;
      border-top: 1px solid #E2E8F0;
      font-size: 12px;
      color: #64748B;
      line-height: 1.5;
    }}
    .footer-brand {{
      font-weight: 600;
      color: #071A3B;
    }}
    .footer-auto {{
      font-size: 11px;
      color: #94A3B8;
      margin-top: 6px;
    }}
  </style>
</head>
<body>
  <div class="wrapper">
    <div class="header">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
        <tr>
          <td align="left" valign="middle">
            {logo_html}
          </td>
          <td align="right" valign="middle">
            <div class="brand-name">ARCO WORKPLACE</div>
            <div class="brand-sub">Workplace Operations Platform</div>
          </td>
        </tr>
      </table>
    </div>

    <div class="greeting">Hello {user_display},</div>
    <p class="message-text">{action_text}</p>

    <div class="otp-container">
      <div class="otp-digits">{raw_otp_str}</div>
    </div>

    <p class="message-text" style="font-size: 13px; color: #64748B;">{expiry_text}</p>

    <div class="security-notice">
      {security_text}
    </div>

    <div class="footer">
      <div>Regards,</div>
      <div class="footer-brand">ARCO Team</div>
      <div class="footer-auto">Automated security notification — please do not reply.</div>
    </div>
  </div>
</body>
</html>"""

    if getattr(settings, 'DEBUG', False) and getattr(settings, 'OTP_TEST_MODE', False):
        border = "=" * 70
        print(f"\n{border}", flush=True)
        print(f" [ARCO SECURITY OTP] {purpose.upper()} VERIFICATION CODE", flush=True)
        print(f" Target User : {user.email}", flush=True)
        print(f" >>> CODE    : {raw_otp_str} <<< (Valid for {OTP_EXPIRY_MINUTES} mins)", flush=True)
        print(f"{border}\n", flush=True)

    try:
        # When using console, locmem, or dummy backends in development/demo mode,
        # the clean OTP banner printed above is sufficient. Avoid dumping raw multipart
        # MIME streams, full HTML markup, and large base64 image strings to the terminal.
        if settings.EMAIL_BACKEND in (
            'django.core.mail.backends.console.EmailBackend',
            'django.core.mail.backends.locmem.EmailBackend',
            'django.core.mail.backends.dummy.EmailBackend',
        ):
            logger.info("OTP verification code delivered to terminal for user_id=%s, purpose=%s", user.id, purpose)
            return True

        msg = EmailMultiAlternatives(
            subject=subject,
            body=plain_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email],
        )
        msg.attach_alternative(html_content, "text/html")

        if has_logo_file:
            try:
                with open(logo_path, 'rb') as f:
                    logo_img = MIMEImage(f.read(), _subtype='jpeg')
                    logo_img.add_header('Content-ID', '<arco_logo>')
                    logo_img.add_header('Content-Disposition', 'inline', filename='arco-logo.jpg')
                    msg.attach(logo_img)
            except Exception as img_err:
                logger.warning("Could not attach inline logo image to email: %s", img_err)

        msg.send(fail_silently=False)
        logger.info("OTP email sent for user_id=%s, purpose=%s", user.id, purpose)
        return True
    except Exception as e:
        logger.error("Failed to send OTP email for user_id=%s: %s", user.id, e)
        if getattr(settings, 'DEBUG', False) and getattr(settings, 'OTP_TEST_MODE', False):
            logger.warning("OTP_TEST_MODE: Email delivery failed (%s), but OTP was displayed in console for testing.", e)
            return True
        return False

