from django.db import migrations, models


class Migration(migrations.Migration):
    """Roadmap #4: remember what a scan photo shows. Additive; every existing scan is a prescription."""

    dependencies = [
        ("clinical", "0003_scan_private_storage_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="prescriptionscan",
            name="mode",
            field=models.CharField(
                choices=[("prescription", "Prescription"), ("strip", "Medicine strip")],
                default="prescription",
                max_length=12,
            ),
        ),
    ]
