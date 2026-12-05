from collections import defaultdict

from django.db import migrations

# Frozen copy of apps.accounts.email_canonical.canonical_email as it was when this migration was written.
# A migration must not change meaning if the app code changes later, so it does not import the live function.
_GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


def _canonical(email):
    value = (email or "").strip().lower()
    local, sep, domain = value.rpartition("@")
    if not sep or not local or not domain:
        return value
    if domain in _GMAIL_DOMAINS:
        stripped = local.split("+", 1)[0].replace(".", "")
        if not stripped:
            return value
        local, domain = stripped, "gmail.com"
    return f"{local}@{domain}"


def backfill(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    users = list(User.objects.order_by("id").only("id", "email"))

    groups = defaultdict(list)
    for user in users:
        user.email_canonical = _canonical(user.email)
        groups[user.email_canonical].append(user)

    duplicates = {key: group for key, group in groups.items() if len(group) > 1}
    if duplicates:
        lines = [
            f"  {key}: " + ", ".join(f"id={u.id} <{u.email}>" for u in group)
            for key, group in sorted(duplicates.items())
        ]
        raise RuntimeError(
            "Cannot add the one-email-one-account rule: these existing accounts are the same mailbox.\n"
            + "\n".join(lines)
            + "\nNothing was changed. Merge or deactivate/rename the extra accounts by hand "
            "(this migration never deletes or merges users), then run migrate again."
        )

    User.objects.bulk_update(users, ["email_canonical"], batch_size=500)


class Migration(migrations.Migration):
    """Step 2 of 3 for roadmap #13. Fills email_canonical for every existing user.
    Duplicate check: if two existing accounts canonicalise to the same address, it stops with the list and
    changes nothing (the transaction rolls back)."""

    dependencies = [
        ("accounts", "0004_user_email_canonical"),
    ]

    operations = [
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
