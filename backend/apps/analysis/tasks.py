"""Celery entry point for an analysis run. ADD THIS FILE ONLY IF IT IS MISSING ON YOUR BRANCH:
apps/analysis/services.py imports `run_analysis` from here and the tests patch `apps.analysis.tasks.run_analysis.delay`.

All logic lives in runner.execute_run (claim -> pipeline -> persist, any failure -> `failed`). A duplicate delivery
finds status != queued and returns 'skipped'. soft_time_limit stays below CELERY_TASK_TIME_LIMIT (300 s) so the
runner can still mark the run `failed` with error 'timeout'.
"""
import logging

from celery import shared_task

from apps.notifications.services import record_analysis_notification, schedule_family_notifications

from . import runner
from .models import AnalysisRun

logger = logging.getLogger(__name__)


@shared_task(soft_time_limit=270)
def run_analysis(run_id: int) -> str:
    """Run the analysis, create the owner notification once its status is terminal, and queue the family alerts."""
    result = runner.execute_run(run_id)
    run = AnalysisRun.objects.select_related("patient").filter(pk=run_id).first()
    if run is not None:
        record_analysis_notification(run)
        if run.status == "completed":
            try:  # family alerts are a side effect: whatever happens here must never fail the analysis
                schedule_family_notifications(run)
            except Exception:  # noqa: BLE001
                logger.exception("family notifications could not be scheduled for run %s", run_id)
    return result