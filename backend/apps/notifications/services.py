import logging

from django.db import transaction

from apps.analysis import results
from apps.analysis.models import AnalysisRun
from apps.clinical.models import PrescriptionScan
from apps.patients import family

from .models import Notification

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------------------------------------ family alert policy
# WHEN a family member is alerted. Kept in ONE small function so a change of policy is a one-place edit.
#   * `family_attention` -> the finished analysis has a finding at a level that needs review (major / moderate,
#                           the same `needs_review` rule as the family summary).
#   * `family_notice`    -> no such finding, but the same medicine appears more than once in the list (the family
#                           summary shows that as a notice).
#   * nothing            -> everything else (minor / no record / nothing to report): no mail. "No record" is never
#                           turned into good news.
EVENT_ATTENTION = "family_attention"
EVENT_NOTICE = "family_notice"


def family_event_for(level: str | None, has_duplicate: bool) -> str | None:
    if level in family.NEEDS_REVIEW_LEVELS:
        return EVENT_ATTENTION
    if has_duplicate:
        return EVENT_NOTICE
    return None


def record_scan_notification(scan: PrescriptionScan) -> Notification | None:
    event = {"extracted": "scan_ready", "failed": "scan_failed"}.get(scan.status)
    if event is None:
        return None
    notification, _ = Notification.objects.get_or_create(
        deduplication_key=f"scan:{scan.pk}:{event}",
        defaults={
            "recipient_id": scan.patient.owner_id,
            "event": event,
            "scan": scan,
        },
    )
    return notification


def record_analysis_notification(run: AnalysisRun) -> Notification | None:
    event = {"completed": "analysis_ready", "failed": "analysis_failed"}.get(run.status)
    if event is None:
        return None
    notification, _ = Notification.objects.get_or_create(
        deduplication_key=f"analysis:{run.pk}:{event}",
        defaults={
            "recipient_id": run.patient.owner_id,
            "event": event,
            "analysis_run": run,
        },
    )
    return notification


# ------------------------------------------------------------------------------------------------ family alerts
def _enqueue_family_email(notification_id: int) -> None:
    """After the commit, so the worker can never see a notification that does not exist yet. Never raises."""
    from .tasks import send_family_notification_email

    try:
        send_family_notification_email.delay(notification_id)
    except Exception:  # noqa: BLE001 - broker outage: the alert row exists, only its e-mail is lost
        logger.exception("could not enqueue family notification email %s", notification_id)


def record_family_notifications(run: AnalysisRun) -> list[Notification]:
    """Create the family alerts of one finished analysis run and queue their e-mails. Returns the NEW notifications.

    * Only a `completed` run, and only when the policy (`family_event_for`) says so.
    * Recipients = `family.usable_links_for_patient` (link on, `family_view` consent active, account active, e-mail
      verified) that also opted in (`notify_enabled`). Revoked consent / unverified e-mail -> no alert at all.
    * One alert per (run, link, event): the dedup key `family:{run}:{link}:{event}` makes a re-run of the task a no-op.
    * A failure for one recipient is logged and does not stop the others.
    """
    if run.status != "completed":
        return []
    event = family_event_for(family.run_level(run), bool(results.duplicate_groups(run)))
    if event is None:
        return []

    created: list[Notification] = []
    links = family.usable_links_for_patient(run.patient_id).filter(notify_enabled=True)
    for link in links:
        try:
            with transaction.atomic():  # savepoint: one bad row must not poison the others
                notification, was_created = Notification.objects.get_or_create(
                    deduplication_key=f"family:{run.pk}:{link.pk}:{event}",
                    defaults={"recipient_id": link.family_user_id, "event": event, "analysis_run": run},
                )
        except Exception:  # noqa: BLE001 - isolate the recipient (ids only in the log, no address, no medicine)
            logger.exception("family notification failed for run %s link %s", run.pk, link.pk)
            continue
        if was_created:
            created.append(notification)
            notification_id = notification.pk
            transaction.on_commit(lambda nid=notification_id: _enqueue_family_email(nid))
    return created


def schedule_family_notifications(run: AnalysisRun) -> None:
    """Hook for the analysis task: run `record_family_notifications` after the surrounding transaction commits.

    NEVER raises and never touches the analysis: whatever goes wrong here is logged, the analysis stays `completed`."""
    run_id = run.pk

    def _run() -> None:
        try:
            fresh = AnalysisRun.objects.select_related("patient").filter(pk=run_id).first()
            if fresh is not None:
                record_family_notifications(fresh)
        except Exception:  # noqa: BLE001 - failure isolation (roadmap B3.2)
            logger.exception("family notifications failed for analysis run %s", run_id)

    try:
        transaction.on_commit(_run)
    except Exception:  # noqa: BLE001
        logger.exception("could not schedule family notifications for analysis run %s", run_id)
