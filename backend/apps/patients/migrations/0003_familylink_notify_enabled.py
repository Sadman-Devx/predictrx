from django.db import migrations, models


class Migration(migrations.Migration):
    """Roadmap B3.3: opt-in flag for family e-mail alerts. Default False, so no existing link starts sending mail."""

    dependencies = [
        ("patients", "0002_patient_name"),
    ]

    operations = [
        migrations.AddField(
            model_name="familylink",
            name="notify_enabled",
            field=models.BooleanField(default=False),
        ),
    ]
