import logging

from celery import shared_task

from .models import VitalReading

logger = logging.getLogger(__name__)

# Per-patient BP threshold (future: DB). systolic/diastolic as (low, high).
DEFAULT_BP = (90, 140)


def classify(spo2: int, pulse: int, systolic=None, diastolic=None, *, bp=DEFAULT_BP) -> str:
    if spo2 < 90 or pulse < 40 or pulse > 130:
        return "critical"
    if systolic is not None and (systolic > bp[1] or systolic < bp[0]):
        return "critical"
    if diastolic is not None and (diastolic > 90 or diastolic < 60):
        return "critical"
    if spo2 < 95 or pulse < 50 or pulse > 110:
        return "warning"
    return "normal"


def _notify_critical(reading: VitalReading, severity: str) -> None:
    """Best-effort in-app notification hook; delivery channels are handled elsewhere."""
    try:
        from apps.notifications import services as notification_services

        notify = getattr(notification_services, "notify", None)
        if callable(notify):
            notify(
                recipient=reading.patient_id,
                channel="in_app",
                subject="Critical vitals alert",
                body=f"Critical vitals for patient {reading.patient_id}: SpO2={reading.spo2}, pulse={reading.pulse}.",
                related={"reading_id": reading.id, "patient_id": reading.patient_id, "severity": severity},
            )
    except Exception:
        logger.exception("Failed to emit vitals notification for reading %s", reading.pk)


@shared_task(bind=True, max_retries=3)
def check_thresholds(self, reading_id: int):
    try:
        r = VitalReading.objects.select_related("device").get(id=reading_id)
    except VitalReading.DoesNotExist:
        logger.warning("vitals reading %s no longer exists; skipping threshold check", reading_id)
        return {"reading_id": reading_id, "status": "missing"}

    systolic = getattr(r, "systolic", None)
    diastolic = getattr(r, "diastolic", None)
    severity = classify(r.spo2, r.pulse, systolic, diastolic)
    if severity != r.severity:
        r.severity = severity
        r.save(update_fields=["severity"])

    if severity == "critical":
        logger.warning("CRITICAL vitals patient=%s spo2=%s pulse=%s", r.patient_id, r.spo2, r.pulse)
        _notify_critical(r, severity)
    return {"reading_id": r.id, "severity": severity}
