import secrets
from datetime import timedelta
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
from rest_framework.exceptions import ValidationError
from .models import OTPRecord, OTPPurpose
import logging

logger = logging.getLogger('apps.accounts')

OTP_EXPIRY_MINUTES = 5
MAX_OTP_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 45
MAX_RESEND_COUNT = 5

_signer = TimestampSigner(salt='arco-workplace-otp-session')


def generate_secure_otp() -> str:
    """Generate cryptographically secure 6-digit numeric string."""
    return f"{secrets.randbelow(900000) + 100000}"


def create_otp_record(user, purpose: str) -> tuple[OTPRecord, str]:
    """
    Invalidates any existing active OTP for this user/purpose,
    hashes a new 6-digit OTP, and stores an OTPRecord.
    Returns (record, raw_otp).
    """
    now = timezone.now()
    # Invalidate previous unexpired / unused OTPs
    OTPRecord.objects.filter(
        user=user,
        purpose=purpose,
        is_used=False,
        is_invalidated=False,
    ).update(is_invalidated=True, invalidated_at=now)

    raw_otp = generate_secure_otp()
    otp_hash = make_password(raw_otp)
    expires_at = now + timedelta(minutes=OTP_EXPIRY_MINUTES)

    record = OTPRecord.objects.create(
        user=user,
        purpose=purpose,
        otp_hash=otp_hash,
        expires_at=expires_at,
        max_attempts=MAX_OTP_ATTEMPTS,
    )
    return record, raw_otp


def generate_pending_token(user_id: int, purpose: str, otp_record_id: int) -> str:
    """Generate a signed, tamper-proof pending authentication token."""
    payload = f"{user_id}:{purpose}:{otp_record_id}"
    return _signer.sign(payload)


def verify_pending_token(token: str, expected_purpose: str, max_age: int = 600) -> tuple[int, int]:
    """
    Verifies a signed pending authentication token.
    Returns (user_id, otp_record_id).
    """
    if not token:
        raise ValidationError({'temp_token': 'Verification session token is required.'})

    try:
        unsigned = _signer.unsign(token, max_age=max_age)
        parts = unsigned.split(':')
        if len(parts) != 3:
            raise ValidationError({'temp_token': 'Invalid session token format.'})
        user_id_str, purpose, otp_rec_id_str = parts
        if purpose != expected_purpose:
            raise ValidationError({'temp_token': 'Invalid verification session purpose.'})
        return int(user_id_str), int(otp_rec_id_str)
    except SignatureExpired:
        raise ValidationError({'temp_token': 'Verification session has expired. Please try again.'})
    except (BadSignature, ValueError):
        raise ValidationError({'temp_token': 'Invalid or corrupted verification session token.'})


def verify_otp_attempt(record: OTPRecord, raw_otp: str) -> bool:
    """
    Verifies the submitted raw_otp against the hashed record.
    Enforces expiration, attempt limits, single-use, and invalidation state.
    Raises ValidationError if invalid.
    """
    now = timezone.now()

    if record.is_used:
        raise ValidationError({'otp': 'This verification code has already been used.'})

    if record.is_invalidated:
        raise ValidationError({'otp': 'This verification code is no longer valid. Please request a new code.'})

    if now > record.expires_at:
        record.is_invalidated = True
        record.invalidated_at = now
        record.save(update_fields=['is_invalidated', 'invalidated_at'])
        raise ValidationError({'otp': 'Verification code has expired. Please request a new code.'})

    if record.attempts >= record.max_attempts:
        record.is_invalidated = True
        record.invalidated_at = now
        record.save(update_fields=['is_invalidated', 'invalidated_at'])
        raise ValidationError({'otp': 'Too many verification attempts. Please request a new code.'})

    # Increment attempt count
    record.attempts += 1

    # Constant-time comparison using Django's check_password
    is_valid = check_password(raw_otp, record.otp_hash)

    if not is_valid:
        record.save(update_fields=['attempts'])
        remaining = record.max_attempts - record.attempts
        if remaining <= 0:
            record.is_invalidated = True
            record.invalidated_at = now
            record.save(update_fields=['is_invalidated', 'invalidated_at'])
            raise ValidationError({'otp': 'Too many verification attempts. Please request a new code.'})
        raise ValidationError({'otp': f'Invalid verification code. {remaining} attempt(s) remaining.'})

    # Success — mark used
    record.is_used = True
    record.used_at = now
    record.save(update_fields=['attempts', 'is_used', 'used_at'])
    return True


def mask_email(email: str) -> str:
    """Mask email for display, e.g., 'johndoe@example.com' -> 'jo***@example.com'."""
    if not email or '@' not in email:
        return email
    local_part, domain = email.split('@', 1)
    if len(local_part) <= 2:
        masked_local = local_part[0] + '***'
    else:
        masked_local = local_part[:2] + '***'
    return f"{masked_local}@{domain}"
