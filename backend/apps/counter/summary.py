"""Pilot summary of counter checks (admin only): counts and timings, no names, no users, no patient data."""
from datetime import timedelta

from django.db.models import Avg, Count, Max, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import CounterCheck


# "Flagged" = at least one interaction record was found OR the same generic was entered twice. The two counts overlap,
# so this is NOT their sum; it is counted once per check (docs/pilot/pharmacy-pilot-plan.md section 1).
FLAGGED = Q(n_pairs__gt=0) | Q(duplicate=True)


def build_summary(days: int = 30) -> dict:
    since = timezone.now() - timedelta(days=days)
    qs = CounterCheck.objects.filter(created_at__gte=since)
    totals = qs.aggregate(
        checks=Count("id"),
        distinct_users=Count("user", distinct=True),
        avg_meds=Avg("n_meds"),
        avg_ms=Avg("ms"),
        max_ms=Max("ms"),
        with_pairs=Count("id", filter=Q(n_pairs__gt=0)),
        with_duplicate=Count("id", filter=Q(duplicate=True)),
        flagged=Count("id", filter=FLAGGED),
    )
    by_severity = {row["max_severity"] or "no_record": row["n"]
                   for row in qs.values("max_severity").annotate(n=Count("id"))}
    by_role = {row["user__role"] or "deleted_user": row["n"] for row in qs.values("user__role").annotate(n=Count("id"))}
    by_day = [{"date": row["day"], "checks": row["n"]}
              for row in qs.annotate(day=TruncDate("created_at")).values("day").annotate(n=Count("id")).order_by("day")]

    def rounded(value):
        return round(float(value), 1) if value is not None else None

    return {
        "period_days": days,
        "since": since,
        "checks": totals["checks"],
        "distinct_users": totals["distinct_users"],
        "checks_with_pairs_found": totals["with_pairs"],
        "checks_with_duplicate": totals["with_duplicate"],
        "checks_flagged": totals["flagged"],  # an interaction record found OR a repeated generic (the two overlap)
        "avg_medicines": rounded(totals["avg_meds"]),
        "avg_ms": rounded(totals["avg_ms"]),
        "max_ms": totals["max_ms"],
        "by_max_severity": by_severity,  # "no_record" = no record found for any pair (never "safe")
        "by_role": by_role,
        "by_day": by_day,
    }


def build_my_summary(user, days: int = 30) -> dict:
    """The signed-in user's OWN counter numbers: counts only, no medicine names, nothing about other users.
    `no_record` in the severity mix means no record was found for any pair, never "safe"."""
    since = timezone.now() - timedelta(days=days)
    qs = CounterCheck.objects.filter(user=user, created_at__gte=since)
    totals = qs.aggregate(
        checks=Count("id"),
        with_pairs=Count("id", filter=Q(n_pairs__gt=0)),
        with_duplicate=Count("id", filter=Q(duplicate=True)),
        flagged=Count("id", filter=FLAGGED),
        avg_ms=Avg("ms"),
    )
    today = timezone.localdate()
    by_severity = {row["max_severity"] or "no_record": row["n"]
                   for row in qs.values("max_severity").annotate(n=Count("id"))}
    return {
        "period_days": days,
        "checks": totals["checks"],
        "checks_today": CounterCheck.objects.filter(user=user, created_at__date=today).count(),
        "checks_with_pairs_found": totals["with_pairs"],
        "checks_with_duplicate": totals["with_duplicate"],
        "checks_flagged": totals["flagged"],
        "avg_ms": round(float(totals["avg_ms"]), 1) if totals["avg_ms"] is not None else None,
        "by_max_severity": by_severity,
    }
