from django.db import migrations, models


class Migration(migrations.Migration):
    """Step 1 of 3 for roadmap #13. Adds the column as nullable and NOT unique, so existing rows stay valid.
    0005 fills it (and stops on duplicates); 0006 makes it required and unique."""

    dependencies = [
        ("accounts", "0003_user_email_otp_attempts_user_email_otp_expires_at_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="email_canonical",
            field=models.CharField(blank=True, editable=False, max_length=254, null=True),
        ),
    ]
