"""L3.5: `manage.py seed_demo`. All data synthetic; brand rows are created here, the command never invents them."""
import secrets
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.models import User
from apps.analysis.models import AnalysisRun
from apps.clinical.models import Medication
from apps.drugs.models import BrandMapping
from apps.notifications.models import Notification
from apps.patients import family, services
from apps.patients.models import Consent, FamilyLink, Patient
from tests.factories import DrugFactory


@pytest.fixture
def brands(db):
    """Napa and Ace both map to one synthetic generic, unverified (like the real draft sheet)."""
    drug = DrugFactory()
    for name in ("Napa", "Ace"):
        BrandMapping.objects.create(brand_name=name, strength="", dosage_form="", drug=drug, source="test",
                                    verified=False, confidence=0.9)
    return drug


@pytest.fixture
def password():
    return secrets.token_urlsafe(16)


def _seed(**options):
    out = StringIO()
    call_command("seed_demo", stdout=out, **options)
    return out.getvalue()


@pytest.mark.django_db
class TestSeedDemo:
    def test_creates_the_three_accounts_with_the_family_in_london(self, brands, password):
        _seed(password=password)
        roles = {u.role: u for u in User.objects.all()}
        assert set(roles) == {"doctor", "pharmacist", "family"}
        assert all(u.email_verified for u in roles.values())
        assert roles["family"].timezone == "Europe/London"
        assert roles["doctor"].timezone == "" and roles["pharmacist"].timezone == ""
        assert roles["family"].check_password(password)

    def test_patient_has_napa_and_ace_as_one_duplicate_group(self, brands, password):
        _seed(password=password)
        patient = Patient.objects.get()
        assert patient.owner.role == "doctor"
        meds = Medication.objects.filter(patient=patient).order_by("id")
        assert [m.brand_name for m in meds] == ["Napa", "Ace"]
        assert {m.drug_id for m in meds} == {brands.id}
        assert all(m.resolution_status == "resolved" and m.source == "manual" for m in meds)
        groups = services.find_duplicates(patient)
        assert len(groups) == 1 and groups[0]["count"] == 2

    def test_family_link_is_usable_and_the_alert_email_is_off_by_default(self, brands, password):
        _seed(password=password)
        link = FamilyLink.objects.get()
        assert link.notify_enabled is False
        assert link.consent.scope == "family_view" and link.consent.revoked_at is None
        assert family.usable_links(link.family_user).filter(pk=link.pk).exists()

    def test_notify_flag_turns_the_alert_email_on(self, brands, password):
        _seed(password=password, notify=True)
        assert FamilyLink.objects.get().notify_enabled is True

    def test_only_the_family_consent_is_recorded_unless_asked(self, brands, password):
        _seed(password=password)
        assert list(Consent.objects.values_list("scope", flat=True)) == ["family_view"]
        _seed(password=password, grant_analysis=True)
        assert sorted(Consent.objects.values_list("scope", flat=True)) == ["analysis", "family_view"]

    def test_running_twice_creates_nothing_twice(self, brands, password):
        _seed(password=password)
        _seed(password=password)
        assert User.objects.count() == 3
        assert Patient.objects.count() == 1
        assert Medication.objects.count() == 2
        assert FamilyLink.objects.count() == 1
        assert Consent.objects.filter(scope="family_view").count() == 1

    def test_writes_no_analysis_and_no_alert(self, brands, password):
        _seed(password=password, notify=True)
        assert AnalysisRun.objects.count() == 0
        assert Notification.objects.count() == 0

    def test_a_generated_password_is_printed_once_and_works(self, brands):
        out = _seed()
        generated = [line.split("accounts created now: ")[1].split("  (")[0] for line in out.splitlines()
                     if "Password for the accounts created now: " in line and "supplied" not in line]
        assert len(generated) == 1
        assert User.objects.get(role="family").check_password(generated[0])

    def test_an_unresolved_brand_stops_everything_and_writes_nothing(self, db, password):
        # No brand rows at all in this database.
        with pytest.raises(CommandError, match="never invents a brand mapping"):
            _seed(password=password)
        assert User.objects.count() == 0 and Patient.objects.count() == 0

    def test_a_spelling_match_is_refused(self, brands, password, monkeypatch):
        # A fuzzy answer is a hint, never a link. The resolver is stubbed so this does not depend on its thresholds.
        monkeypatch.setattr("apps.drugs.services.resolve_brand", lambda brand, strength=None: {
            "status": "resolved", "input": brand, "generic": brands.generic_name, "drug_id": brands.id,
            "match_type": "fuzzy", "verified": False, "source": "test"})
        with pytest.raises(CommandError, match="spelling"):
            _seed(password=password, brand=["Napaa"])
        assert User.objects.count() == 0 and Patient.objects.count() == 0

    def test_an_existing_account_with_another_role_is_never_changed(self, brands, password, make_user):
        make_user("doctor", email="demo.family@demo.predictrx.test")
        with pytest.raises(CommandError, match="role"):
            _seed(password=password)
        assert User.objects.get(email="demo.family@demo.predictrx.test").role == "doctor"

    def test_the_three_addresses_must_differ(self, brands, password):
        with pytest.raises(CommandError, match="different"):
            _seed(password=password, doctor_email="same@demo.predictrx.test", family_email="same@demo.predictrx.test")

    def test_a_real_family_mailbox_can_be_given(self, brands, password):
        _seed(password=password, family_email="family.person@example.test", notify=True)
        assert User.objects.get(role="family").email == "family.person@example.test"
