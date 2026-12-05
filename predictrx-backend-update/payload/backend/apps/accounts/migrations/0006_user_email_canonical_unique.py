from django.db import migrations, models


class Migration(migrations.Migration):
    """Step 3 of 3 for roadmap #13. Every row is filled and duplicate-free after 0005, so the column can
    become required and unique. Kept separate from 0005 so PostgreSQL does not mix a data update and an
    ALTER TABLE in one transaction."""

    dependencies = [
        ("accounts", "0005_backfill_email_canonical"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="email_canonical",
            field=models.CharField(editable=False, max_length=254, unique=True),
        ),
    ]
