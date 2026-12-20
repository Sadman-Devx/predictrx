import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CounterCheck",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("n_meds", models.PositiveSmallIntegerField()),
                ("n_pairs", models.PositiveSmallIntegerField(default=0)),
                (
                    "max_severity",
                    models.CharField(
                        blank=True,
                        choices=[("minor", "Minor"), ("moderate", "Moderate"), ("major", "Major"),
                                 ("unknown", "Unknown")],
                        default="",
                        max_length=10,
                    ),
                ),
                ("duplicate", models.BooleanField(default=False)),
                ("ms", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [models.Index(fields=["user", "created_at"], name="counter_user_date_idx")],
            },
        ),
    ]
