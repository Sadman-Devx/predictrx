from django.db import migrations, models


class Migration(migrations.Migration):
    """Roadmap B3.1: two new events for FAMILY recipients. The target rule is widened (a family event points at an
    analysis run, like the clinician's analysis events), so the check constraint is dropped and re-added around the
    choices change. Every existing row still satisfies the new rule."""

    dependencies = [
        ("notifications", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="notification",
            name="notification_target_matches_event",
        ),
        migrations.AlterField(
            model_name="notification",
            name="event",
            field=models.CharField(
                choices=[
                    ("scan_ready", "Prescription scan ready for review"),
                    ("scan_failed", "Prescription scan failed"),
                    ("analysis_ready", "Analysis finished"),
                    ("analysis_failed", "Analysis failed"),
                    ("family_attention", "Family: a finished analysis needs attention"),
                    ("family_notice", "Family: a finished analysis has a notice"),
                ],
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name="notification",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("analysis_run__isnull", True),
                        ("event__in", ["scan_ready", "scan_failed"]),
                        ("scan__isnull", False),
                    ),
                    models.Q(
                        ("analysis_run__isnull", False),
                        (
                            "event__in",
                            ["analysis_ready", "analysis_failed", "family_attention", "family_notice"],
                        ),
                        ("scan__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="notification_target_matches_event",
            ),
        ),
    ]
