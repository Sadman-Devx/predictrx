"""Celery task for family alert e-mails (roadmap B3.4). The logic lives in emails.py so it is testable without Celery."""
from celery import shared_task

from . import emails


@shared_task
def send_family_notification_email(notification_id: int) -> str:
    """No automatic retry on purpose: a retry after a half-finished SMTP call could send the same mail twice."""
    return emails.deliver_family_notification(notification_id)
