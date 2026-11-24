"""
Ticket services: SLA calculation, ticket number generation, history recording,
audit logging, and in-app notifications.
"""
from django.utils import timezone
from .models import SLA_HOURS, TicketHistory, HistoryAction
from apps.core.services import record_audit, create_notification


# ──────────────────────────────────────────────
# SLA
# ──────────────────────────────────────────────

def calculate_due_date(priority: str) -> timezone.datetime:
    """Return the SLA due datetime for a given priority string."""
    hours = SLA_HOURS.get(priority, 48)
    return timezone.now() + timezone.timedelta(hours=hours)


# ──────────────────────────────────────────────
# HISTORY & AUDIT RECORDING
# ──────────────────────────────────────────────

def record_history(ticket, actor, action, field_name='', old_value='', new_value='', note=''):
    """Create a TicketHistory entry. Always call this after significant changes."""
    return TicketHistory.objects.create(
        ticket=ticket,
        actor=actor,
        action=action,
        field_name=field_name,
        old_value=str(old_value) if old_value is not None else '',
        new_value=str(new_value) if new_value is not None else '',
        note=note,
    )


def record_ticket_created(ticket, actor):
    record_history(ticket, actor, HistoryAction.CREATED,
                   note=f'Ticket {ticket.ticket_number} created.')
    record_audit(
        actor=actor,
        action='Ticket Created',
        target_type='Ticket',
        target_id=ticket.ticket_number,
        description=f'Created ticket "{ticket.subject[:50]}" with {ticket.priority} priority',
    )


def record_status_change(ticket, actor, old_status, new_status):
    record_history(ticket, actor, HistoryAction.STATUS_CHANGED,
                   field_name='status', old_value=old_status, new_value=new_status)
    record_audit(
        actor=actor,
        action='Ticket Status Changed',
        target_type='Ticket',
        target_id=ticket.ticket_number,
        description=f'Status changed from {old_status} to {new_status}',
    )


def record_priority_change(ticket, actor, old_priority, new_priority):
    record_history(ticket, actor, HistoryAction.PRIORITY_CHANGED,
                   field_name='priority', old_value=old_priority, new_value=new_priority)
    record_audit(
        actor=actor,
        action='Ticket Priority Changed',
        target_type='Ticket',
        target_id=ticket.ticket_number,
        description=f'Priority changed from {old_priority} to {new_priority}',
    )


def record_assignment(ticket, actor, old_assignee, new_assignee):
    if old_assignee is None:
        action = HistoryAction.ASSIGNED
        audit_action = 'Ticket Assigned'
    elif new_assignee is None:
        action = HistoryAction.UNASSIGNED
        audit_action = 'Ticket Unassigned'
    else:
        action = HistoryAction.REASSIGNED
        audit_action = 'Ticket Reassigned'

    old_val = old_assignee.full_name if old_assignee else 'Unassigned'
    new_val = new_assignee.full_name if new_assignee else 'Unassigned'

    record_history(ticket, actor, action,
                   field_name='assigned_to', old_value=old_val, new_value=new_val)
    record_audit(
        actor=actor,
        action=audit_action,
        target_type='Ticket',
        target_id=ticket.ticket_number,
        description=f'{old_val} → {new_val}',
    )


def record_comment_added(ticket, actor, comment_type):
    if comment_type == 'internal':
        action = HistoryAction.INTERNAL_NOTE_ADDED
    else:
        action = HistoryAction.COMMENT_ADDED
    record_history(ticket, actor, action)


def record_resolved(ticket, actor):
    record_history(ticket, actor, HistoryAction.RESOLVED,
                   note=f'Ticket resolved. Summary: {ticket.resolution_summary[:100]}')
    record_audit(
        actor=actor,
        action='Ticket Resolved',
        target_type='Ticket',
        target_id=ticket.ticket_number,
        description=f'Resolution: {ticket.resolution_summary[:80]}',
    )


def record_closed(ticket, actor):
    record_history(ticket, actor, HistoryAction.CLOSED)
    record_audit(
        actor=actor,
        action='Ticket Closed',
        target_type='Ticket',
        target_id=ticket.ticket_number,
        description='Ticket closed',
    )


def record_reopened(ticket, actor):
    record_history(ticket, actor, HistoryAction.REOPENED)
    record_audit(
        actor=actor,
        action='Ticket Reopened',
        target_type='Ticket',
        target_id=ticket.ticket_number,
        description='Ticket reopened',
    )


def record_attachment_added(ticket, actor, filename):
    record_history(ticket, actor, HistoryAction.ATTACHMENT_ADDED,
                   note=f'Attachment added: {filename}')


# ──────────────────────────────────────────────
# IN-APP NOTIFICATIONS
# ──────────────────────────────────────────────

def notify_ticket_created(ticket):
    """Called when ticket created. Requester is the author, no notification needed for self."""
    pass


def notify_ticket_assigned(ticket):
    """Notify the newly assigned technician."""
    if ticket.assigned_to:
        create_notification(
            recipient=ticket.assigned_to,
            title=f'Ticket Assigned: {ticket.ticket_number}',
            message=f'You have been assigned to ticket {ticket.ticket_number}: "{ticket.subject[:60]}".',
            ticket=ticket,
        )


def notify_status_changed(ticket, old_status, actor=None):
    """
    Notify strictly authorized parties when status changes:
    1. The requester (if requester != actor who triggered the change).
    2. The assigned technician (if assigned_to != actor and assigned_to != requester).
    No other employee receives notifications for this ticket.
    """
    if ticket.requester and ticket.requester != actor:
        create_notification(
            recipient=ticket.requester,
            title=f'Ticket {ticket.ticket_number} Status Updated',
            message=f'Ticket status changed from {old_status.replace("_", " ")} to {ticket.status.replace("_", " ")}.',
            ticket=ticket,
        )

    if ticket.assigned_to and ticket.assigned_to != actor and ticket.assigned_to != ticket.requester:
        actor_name = getattr(actor, 'full_name', '') or getattr(actor, 'email', 'IT Team')
        create_notification(
            recipient=ticket.assigned_to,
            title=f'Ticket {ticket.ticket_number} Status Updated',
            message=f'Ticket status changed from {old_status.replace("_", " ")} to {ticket.status.replace("_", " ")} by {actor_name}.',
            ticket=ticket,
        )


def notify_comment_added(ticket, comment):
    """Notify requester of IT reply, or notify technician of requester reply."""
    if comment.comment_type == 'public':
        if comment.author == ticket.requester and ticket.assigned_to:
            create_notification(
                recipient=ticket.assigned_to,
                title=f'New reply on {ticket.ticket_number}',
                message=f'{comment.author.full_name} replied on ticket {ticket.ticket_number}.',
                ticket=ticket,
            )
        elif comment.author != ticket.requester and ticket.requester:
            create_notification(
                recipient=ticket.requester,
                title=f'New reply on {ticket.ticket_number}',
                message=f'IT Support replied on ticket {ticket.ticket_number}: "{comment.message[:80]}..."',
                ticket=ticket,
            )


def notify_ticket_resolved(ticket, actor=None):
    """Notify requester when their ticket is resolved (if not resolved by themselves)."""
    if ticket.requester and ticket.requester != actor:
        create_notification(
            recipient=ticket.requester,
            title=f'Ticket {ticket.ticket_number} Resolved',
            message=f'Your ticket {ticket.ticket_number} has been marked as Resolved. Summary: {ticket.resolution_summary[:100]}',
            ticket=ticket,
        )


def notify_ticket_closed(ticket, actor=None):
    """Notify requester when their ticket is closed (if not closed by themselves)."""
    if ticket.requester and ticket.requester != actor:
        create_notification(
            recipient=ticket.requester,
            title=f'Ticket {ticket.ticket_number} Closed',
            message=f'Your ticket {ticket.ticket_number} has been closed.',
            ticket=ticket,
        )

