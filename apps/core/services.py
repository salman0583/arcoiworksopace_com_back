import logging
from .models import AuditLog, Notification

logger = logging.getLogger('apps.core')


def record_audit(actor, action: str, target_type: str, target_id: str, description: str = '') -> AuditLog:
    """
    Append an audit log record.
    actor can be a User instance or None (for system/automated actions).
    """
    actor_name = 'System'
    if actor:
        actor_name = getattr(actor, 'full_name', '') or getattr(actor, 'email', str(actor))

    audit_entry = AuditLog.objects.create(
        actor=actor if getattr(actor, 'is_authenticated', False) else None,
        actor_name=actor_name,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        description=description,
    )
    logger.info("Audit: [%s] %s by %s on %s %s", action, description, actor_name, target_type, target_id)
    return audit_entry


def create_notification(recipient, title: str, message: str, ticket=None) -> Notification:
    """
    Create an in-app notification for a recipient.
    Includes a 5-second deduplication guard to prevent duplicate notifications.
    """
    if not recipient:
        return None

    from django.utils import timezone
    from datetime import timedelta

    # Deduplication guard: ignore identical notification sent within 5 seconds
    cutoff = timezone.now() - timedelta(seconds=5)
    existing = Notification.objects.filter(
        recipient=recipient,
        title=title,
        ticket=ticket,
        created_at__gte=cutoff,
    ).first()
    if existing:
        logger.info("Skipped duplicate notification for %s: %s", getattr(recipient, 'email', str(recipient)), title)
        return existing

    notification = Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        ticket=ticket,
    )
    logger.info("Notification created for %s: %s", getattr(recipient, 'email', str(recipient)), title)
    return notification

