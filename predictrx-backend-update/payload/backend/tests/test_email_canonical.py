"""Roadmap #13: one email = one account.

Covers the canonical-email function, the User model (field filled in save(), unique constraint) and the
duplicate-checking backfill in migration 0005. Register / social / invite / reset lookups are a separate step
and are not tested here.
"""
import importlib

import pytest
from django.apps import apps as django_apps
from django.db import IntegrityError, transaction

from apps.accounts.email_canonical import canonical_email
from apps.accounts.models import User

BACKFILL_MODULE = "apps.accounts.migrations.0005_backfill_email_canonical"


class TestCanonicalEmail:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("user@example.test", "user@example.test"),
            ("User@Example.TEST", "user@example.test"),
            ("  user@example.test  ", "user@example.test"),
            # Gmail: dots, +tag and the googlemail.com spelling all name the same mailbox.
            ("ab@gmail.com", "ab@gmail.com"),
            ("a.b@gmail.com", "ab@gmail.com"),
            ("AB+x@Gmail.com", "ab@gmail.com"),
            ("a.b+news@gmail.com", "ab@gmail.com"),
            ("ab@googlemail.com", "ab@gmail.com"),
            ("A.B+news@GoogleMail.com", "ab@gmail.com"),
            # Other domains: only trim + lower-case. Dots and "+" may be significant there.
            ("a.b@example.test", "a.b@example.test"),
            ("ab+x@example.test", "ab+x@example.test"),
            # Nothing usable left after stripping: keep the lower-cased value.
            ("+x@gmail.com", "+x@gmail.com"),
            ("..@gmail.com", "..@gmail.com"),
            # Not an address: left to the field validators.
            ("not-an-email", "not-an-email"),
            ("", ""),
            (None, ""),
        ],
    )
    def test_rules(self, raw, expected):
        assert canonical_email(raw) == expected

    def test_all_gmail_spellings_collapse_to_one_value(self):
        variants = ["ab@gmail.com", "a.b@gmail.com", "ab+x@gmail.com", "ab@googlemail.com", "A.B+y@GOOGLEMAIL.COM"]
        assert {canonical_email(v) for v in variants} == {"ab@gmail.com"}

    @pytest.mark.parametrize("raw", ["A.B+x@GoogleMail.com", "User@Example.TEST", "+x@gmail.com", "plain"])
    def test_is_idempotent(self, raw):
        once = canonical_email(raw)
        assert canonical_email(once) == once


@pytest.mark.django_db
class TestUserEmailCanonical:
    def test_field_is_not_editable(self):
        assert User._meta.get_field("email_canonical").editable is False

    def test_create_user_sets_email_canonical(self, make_user):
        user = make_user("doctor", email="A.B+x@Gmail.com")
        user.refresh_from_db()
        assert user.email == "a.b+x@gmail.com"
        assert user.email_canonical == "ab@gmail.com"

    def test_create_superuser_sets_email_canonical(self):
        admin = User.objects.create_superuser(email="Root.Admin@example.test", password=None)
        assert admin.email_canonical == "root.admin@example.test"

    def test_plain_model_save_sets_email_canonical(self):
        # The admin form and any code that does not go through the manager use plain save().
        user = User(email="a.b@googlemail.com", role="pharmacist")
        user.save()
        user.refresh_from_db()
        assert user.email_canonical == "ab@gmail.com"

    def test_save_update_fields_email_also_updates_canonical(self, make_user):
        user = make_user("doctor", email="old@example.test")
        user.email = "new.name@gmail.com"
        user.save(update_fields=["email"])
        user.refresh_from_db()
        assert user.email_canonical == "newname@gmail.com"

    def test_save_update_fields_without_email_keeps_canonical(self, make_user):
        user = make_user("doctor", email="keep.me@gmail.com")
        user.display_name = "Changed"
        user.save(update_fields=["display_name"])
        user.refresh_from_db()
        assert user.email_canonical == "keepme@gmail.com"

    @pytest.mark.parametrize(
        "duplicate",
        ["AB@gmail.com", "a.b@gmail.com", "ab+x@gmail.com", "ab@googlemail.com", "A.B+news@GoogleMail.com"],
    )
    def test_same_mailbox_cannot_be_a_second_account(self, make_user, duplicate):
        make_user("doctor", email="ab@gmail.com")
        with pytest.raises(IntegrityError), transaction.atomic():
            make_user("doctor", email=duplicate)
        assert User.objects.count() == 1

    def test_same_mailbox_cannot_exist_under_two_roles(self, make_user):
        make_user("doctor", email="ab@gmail.com")
        with pytest.raises(IntegrityError), transaction.atomic():
            make_user("family", email="a.b@gmail.com")
        assert User.objects.filter(role="family").count() == 0

    def test_non_gmail_dot_variants_are_different_accounts(self, make_user):
        first = make_user("doctor", email="john.doe@example.test")
        second = make_user("doctor", email="johndoe@example.test")
        assert first.email_canonical != second.email_canonical
        assert User.objects.count() == 2


@pytest.mark.django_db
class TestBackfillMigration:
    """Runs the real backfill() of migration 0005 against the current models.

    Rows are inserted with bulk_create, which skips save(), so they carry a stale placeholder canonical value
    like a row that existed before the column was filled.
    """

    @staticmethod
    def _module():
        return importlib.import_module(BACKFILL_MODULE)

    @staticmethod
    def _insert_stale(emails):
        User.objects.bulk_create(
            [User(email=email, email_canonical=f"stale-{i}") for i, email in enumerate(emails)]
        )

    def test_frozen_copy_matches_live_function(self):
        samples = [
            "user@example.test", "User@Example.TEST", "a.b@gmail.com", "AB+x@Gmail.com", "ab@googlemail.com",
            "a.b+news@googlemail.com", "a.b@example.test", "+x@gmail.com", "..@gmail.com", "not-an-email", "",
        ]
        module = self._module()
        assert [module._canonical(s) for s in samples] == [canonical_email(s) for s in samples]

    def test_fills_every_user(self):
        self._insert_stale(["a.b@gmail.com", "other@example.test", "ab2+x@googlemail.com"])
        self._module().backfill(django_apps, None)
        values = dict(User.objects.values_list("email", "email_canonical"))
        assert values == {
            "a.b@gmail.com": "ab@gmail.com",
            "other@example.test": "other@example.test",
            "ab2+x@googlemail.com": "ab2@gmail.com",
        }

    def test_stops_on_duplicates_lists_them_and_changes_nothing(self):
        self._insert_stale(["ab@gmail.com", "a.b+x@googlemail.com", "solo@example.test"])
        with pytest.raises(RuntimeError) as excinfo:
            self._module().backfill(django_apps, None)
        message = str(excinfo.value)
        assert "ab@gmail.com" in message and "a.b+x@googlemail.com" in message
        assert "solo@example.test" not in message
        assert set(User.objects.values_list("email_canonical", flat=True)) == {"stale-0", "stale-1", "stale-2"}
        assert User.objects.count() == 3  # nothing deleted or merged

    def test_no_users_is_fine(self):
        self._module().backfill(django_apps, None)
        assert User.objects.count() == 0
