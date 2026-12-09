"""E-mail for a family alert (roadmap B3.4).

PHI-minimal on purpose: an e-mail is not a private channel. The message says only that there is an update to look at
and links to the family page. It contains NO patient code, NO name, NO medicine, NO severity and NO count, and the two
events (`family_attention`, `family_notice`) use the SAME text, so the mail itself does not reveal how serious it is.
Details are shown only after sign-in, where the consent + link checks run again.

Sending follows the same pattern as the invitation and password-reset mails: Django `send_mail`, language from
`User.preferred_language`, never raises (an SMTP outage is logged without the address and reported as False).
"""
import logging

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils import timezone

from apps.accounts import timezones
from apps.patients import family

from .models import Notification

logger = logging.getLogger(__name__)

DAILY_CAP_TTL_SECONDS = 48 * 3600  # longer than a day in any zone; the key also carries the user's local date

_TEXT = {
    "en": (
        "PredictRx: there is an update",
        "Hello{name},\n\nThere is a new update on a family summary you can view on PredictRx. "
        "Please sign in to see it:\n{link}\n\n"
        "This email does not contain any health details. If you were not expecting it, you can ignore it.",
    ),
    "bn": (
        "PredictRx: নতুন আপডেট আছে",
        "হ্যালো{name},\n\nPredictRx-এ আপনি যে পারিবারিক সারসংক্ষেপ দেখতে পারেন, তাতে একটি নতুন আপডেট এসেছে। "
        "দেখতে সাইন ইন করুন:\n{link}\n\n"
        "এই ইমেইলে কোনো স্বাস্থ্য-তথ্য নেই। আপনি এটি আশা না করে থাকলে উপেক্ষা করুন।",
    ),
}


def build_family_link() -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/family"


def send_family_update_email(user) -> bool:
    """E-mail the neutral 'there is an update' message. True if a mail was handed to the mail backend. Never raises."""
    lang = user.preferred_language if user.preferred_language in _TEXT else "en"
    subject, body = _TEXT[lang]
    name = f" {user.display_name}" if user.display_name else ""
    try:
        send_mail(
            subject,
            body.format(name=name, link=build_family_link()),
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
    except Exception:  # noqa: BLE001 - mail failure is logged (without the address) and reported as False
        logger.exception("Could not send family update email")
        return False
    return True


def take_daily_slot(user) -> bool:
    """True if this recipient may still get an alert e-mail today (their own calendar day, see User.timezone).

    The cap is `settings.FAMILY_EMAIL_DAILY_CAP` per recipient (0 = no family e-mail at all). A cache outage fails
    CLOSED (no mail): skipping an alert is safe, spamming a family member is not."""
    cap = settings.FAMILY_EMAIL_DAILY_CAP
    if cap <= 0:
        return False
    local_day = timezone.now().astimezone(timezones.zone_for(user)).date().isoformat()
    key = f"family_email_cap:{user.pk}:{local_day}"
    try:
        cache.add(key, 0, timeout=DAILY_CAP_TTL_SECONDS)
        return cache.incr(key) <= cap
    except Exception:  # noqa: BLE001 - fail closed, see above
        logger.warning("family e-mail cap check failed; not sending", exc_info=True)
        return False


def deliver_family_notification(notification_id: int) -> str:
    """Send the e-mail for one family notification. Returns what happened (for logs / tests):
    missing | not_allowed | daily_cap | sent | failed.

    Access is checked AGAIN here: consent may have been revoked, the link switched off or the opt-in withdrawn between
    the moment the alert was created and the moment the e-mail goes out."""
    notification = (
        Notification.objects.select_related("recipient", "analysis_run")
        .filter(pk=notification_id, event__in=Notification.FAMILY_EVENTS)
        .first()
    )
    if notification is None or notification.analysis_run_id is None:
        return "missing"
    recipient = notification.recipient
    still_allowed = (
        family.usable_links_for_patient(notification.analysis_run.patient_id)
        .filter(family_user_id=recipient.pk, notify_enabled=True)
        .exists()
    )
    if not still_allowed:
        return "not_allowed"
    if not take_daily_slot(recipient):
        return "daily_cap"
    return "sent" if send_family_update_email(recipient) else "failed"
