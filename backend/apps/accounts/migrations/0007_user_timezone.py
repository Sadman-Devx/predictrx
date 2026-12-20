from django.db import migrations, models


class Migration(migrations.Migration):
    """Roadmap B3.6: the user's own IANA time zone. Blank = not chosen (settings.TIME_ZONE is used)."""

    dependencies = [
        ("accounts", "0006_user_email_canonical_unique"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="timezone",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
    ]
