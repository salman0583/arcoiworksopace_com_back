"""
ARCO Workplace — Safe SMTP & Email Delivery Diagnostic Command
Usage:
    python manage.py verify_smtp
    python manage.py verify_smtp --send-test --recipient=test@example.com

Security Invariant:
    NEVER logs, displays, or exposes raw passwords, secrets, or OTP values.
"""
from django.core.management.base import BaseCommand
from django.conf import settings
from django.core.mail import send_mail, get_connection
import smtplib
import socket
import os


def mask_str(val: str) -> str:
    if not val:
        return "<not configured>"
    if "@" in val:
        parts = val.split("@", 1)
        prefix = parts[0]
        domain = parts[1]
        masked_prefix = prefix[0] + "***" if len(prefix) > 1 else "***"
        return f"{masked_prefix}@{domain}"
    return "CONFIGURED (length={})".format(len(val))


class Command(BaseCommand):
    help = "Safely inspects and verifies SMTP and email backend configuration without exposing secrets."

    def add_arguments(self, parser):
        parser.add_argument(
            "--send-test",
            action="store_true",
            help="Attempt to send a harmless verification email using current Django settings.",
        )
        parser.add_argument(
            "--recipient",
            type=str,
            default=os.environ.get("SMTP_TEST_RECIPIENT", ""),
            help="Recipient email address for the test email.",
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("=================================================="))
        self.stdout.write(self.style.MIGRATE_HEADING("  ARCO WORKPLACE — EMAIL & SMTP DIAGNOSTICS"))
        self.stdout.write(self.style.MIGRATE_HEADING("=================================================="))

        backend = getattr(settings, "EMAIL_BACKEND", "")
        host = getattr(settings, "EMAIL_HOST", "")
        port = getattr(settings, "EMAIL_PORT", 587)
        user = getattr(settings, "EMAIL_HOST_USER", "")
        pwd = getattr(settings, "EMAIL_HOST_PASSWORD", "")
        tls = getattr(settings, "EMAIL_USE_TLS", False)
        ssl = getattr(settings, "EMAIL_USE_SSL", False)
        from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "")

        is_smtp = "smtp" in backend.lower()
        is_console = "console" in backend.lower()

        self.stdout.write(f"EMAIL_BACKEND          : {backend}")
        self.stdout.write(f"Backend Type           : {'SMTP (Real Network Delivery)' if is_smtp else ('Console (Terminal Output Only)' if is_console else backend)}")
        self.stdout.write(f"EMAIL_HOST             : {host if host else '<not configured>'}")
        self.stdout.write(f"EMAIL_PORT             : {port}")
        self.stdout.write(f"EMAIL_USE_TLS          : {tls}")
        self.stdout.write(f"EMAIL_USE_SSL          : {ssl}")
        self.stdout.write(f"EMAIL_HOST_USER loaded : {'YES (' + mask_str(user) + ')' if user else 'NO'}")
        self.stdout.write(f"EMAIL_HOST_PASSWORD    : {'CONFIGURED (YES)' if pwd else 'NO (NOT CONFIGURED)'}")
        self.stdout.write(f"DEFAULT_FROM_EMAIL     : {from_email}")
        self.stdout.write("--------------------------------------------------")

        # Basic validation checks
        if tls and ssl:
            self.stdout.write(self.style.WARNING("[WARNING] Both EMAIL_USE_TLS and EMAIL_USE_SSL are True. They should be mutually exclusive."))

        if is_smtp:
            self.stdout.write(self.style.NOTICE("Testing network socket connectivity to SMTP host..."))
            try:
                s = socket.create_connection((host, int(port)), timeout=5)
                s.close()
                self.stdout.write(self.style.SUCCESS(f"[SUCCESS] Network socket connection to {host}:{port} succeeded."))
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"[FAILED] Network socket connection failed: {e}"))
                return

        send_test = options.get("send_test")
        recipient = options.get("recipient")

        if send_test:
            if not recipient:
                if user and "@" in user:
                    recipient = user
                    self.stdout.write(self.style.NOTICE(f"No --recipient provided. Defaulting to configured user address."))
                else:
                    self.stdout.write(self.style.ERROR("Error: --recipient must be provided when using --send-test."))
                    return

            self.stdout.write(self.style.NOTICE(f"Attempting to send direct test email via configured backend..."))
            try:
                send_mail(
                    subject="[ARCO Workplace] Safe SMTP Verification Test",
                    message="This is an automated verification email confirming that ARCO Workplace SMTP email delivery is functioning correctly.",
                    from_email=from_email,
                    recipient_list=[recipient],
                    fail_silently=False,
                )
                self.stdout.write(self.style.SUCCESS(f"[SUCCESS] Direct Django email test successfully delivered email to: {mask_str(recipient)}"))
            except smtplib.SMTPAuthenticationError as e:
                self.stdout.write(self.style.ERROR(f"[AUTHENTICATION FAILED] SMTP server rejected credentials (535 Authentication Error)."))
                self.stdout.write(self.style.WARNING("Details: Ensure 2-Step Verification is ON, generate a fresh Google App Password, and verify EMAIL_HOST_USER matches the Google account."))
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"[DELIVERY FAILED] Error: {type(e).__name__}: {str(e)}"))
        else:
            self.stdout.write("To test sending an actual email, run: python manage.py verify_smtp --send-test --recipient=<your-email>")
