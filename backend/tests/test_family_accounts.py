"""Roadmap #11 (family can register, role reaches the social endpoint) and #12 (family security guard)."""
import re

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.accounts import social
from apps.accounts.models import User
from apps.patients.family import get_usable_link, usable_links
from apps.patients.models import Consent, FamilyLink, Patient
from tests.conftest import TEST_PASSWORD

REGISTER = "/api/auth/register/"
LOGIN = "/api/auth/login/"
VERIFY = "/api/auth/verify-email/"
GOOGLE = "/api/auth/social/google/"
FACEBOOK = "/api/auth/social/facebook/"


def _register_family(client, email="fam.new@example.test"):
    return client.post(
        REGISTER, {"email": email, "password": TEST_PASSWORD, "display_name": "Fam New", "role": "family"},
        format="json",
    )


# ------------------------------------------------------------------------------------------------ #11 + #12 password flow
@pytest.mark.django_db
class TestFamilyRegisterAndLogin:
    def test_family_can_self_register(self, api_client):
        response = _register_family(api_client)
        assert response.status_code == 201
        assert response.json()["role"] == "family"
        assert User.objects.get(email="fam.new@example.test").role == "family"

    def test_admin_still_cannot_self_register(self, api_client):
        response = api_client.post(
            REGISTER, {"email": "root@example.test", "password": TEST_PASSWORD, "role": "admin"}, format="json"
        )
        assert response.status_code == 400
        assert not User.objects.filter(email="root@example.test").exists()

    @pytest.mark.parametrize("require_setting", [True, False])
    def test_unverified_family_cannot_log_in_whatever_the_setting(self, api_client, settings, require_setting):
        settings.REQUIRE_EMAIL_VERIFICATION = require_setting
        _register_family(api_client)
        blocked = api_client.post(LOGIN, {"email": "fam.new@example.test", "password": TEST_PASSWORD}, format="json")
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "email_not_verified"

    def test_family_can_log_in_after_verifying_the_email(self, api_client):
        _register_family(api_client)
        codes = re.findall(r"\b\d{6}\b", mail.outbox[-1].body)
        assert len(codes) == 1
        assert api_client.post(
            VERIFY, {"email": "fam.new@example.test", "code": codes[0]}, format="json"
        ).status_code == 200
        ok = api_client.post(LOGIN, {"email": "fam.new@example.test", "password": TEST_PASSWORD}, format="json")
        assert ok.status_code == 200

    def test_same_mailbox_cannot_register_as_family_when_a_doctor_has_it(self, api_client, make_user):
        make_user("doctor", email="ab@gmail.com", email_verified=True)
        response = _register_family(api_client, email="a.b+family@gmail.com")
        assert response.status_code == 400
        assert User.objects.count() == 1


# ------------------------------------------------------------------------------------------------ #11 + #12 social
@pytest.fixture
def provider(monkeypatch):
    """provider(name, email) -> the next sign-in through `name` is verified as `email` (no network)."""

    def _set(name, email):
        monkeypatch.setitem(social._VERIFIERS, name, lambda data: social.Profile(email=email, name="Fam Member"))

    return _set


@pytest.fixture(autouse=True)
def _social_on(settings):
    settings.SOCIAL_AUTO_CREATE = True


@pytest.mark.django_db
class TestSocialRole:
    def test_google_can_create_a_family_account(self, api_client, provider):
        provider("google", "g.family@example.test")
        response = api_client.post(GOOGLE, {"id_token": "x", "role": "family"}, format="json")
        assert response.status_code == 200
        user = User.objects.get(email="g.family@example.test")
        assert user.role == "family" and user.email_verified is True

    def test_role_defaults_to_doctor(self, api_client, provider):
        provider("google", "g.default@example.test")
        assert api_client.post(GOOGLE, {"id_token": "x"}, format="json").status_code == 200
        assert User.objects.get(email="g.default@example.test").role == "doctor"

    def test_existing_account_keeps_its_role(self, api_client, provider, make_user):
        make_user("doctor", email="g.exists@example.test", email_verified=True)
        provider("google", "g.exists@example.test")
        assert api_client.post(GOOGLE, {"id_token": "x", "role": "family"}, format="json").status_code == 200
        assert User.objects.get(email="g.exists@example.test").role == "doctor"

    @pytest.mark.parametrize("role", ["admin", "superuser", ""])
    def test_privileged_or_unknown_role_is_rejected(self, api_client, provider, role):
        provider("google", "g.bad@example.test")
        response = api_client.post(GOOGLE, {"id_token": "x", "role": role}, format="json")
        assert response.status_code == 400
        assert not User.objects.filter(email="g.bad@example.test").exists()

    def test_gmail_variant_matches_the_existing_account(self, api_client, provider, make_user):
        make_user("doctor", email="ab@gmail.com", email_verified=True)
        provider("google", "A.B+news@gmail.com")
        assert api_client.post(GOOGLE, {"id_token": "x"}, format="json").status_code == 200
        assert User.objects.count() == 1


@pytest.mark.django_db
class TestSocialFamilyGuard:
    def test_facebook_cannot_create_a_family_account(self, api_client, provider):
        provider("facebook", "fb.family@example.test")
        response = api_client.post(FACEBOOK, {"access_token": "x", "role": "family"}, format="json")
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "email_not_verified"
        assert not User.objects.filter(email="fb.family@example.test").exists()

    def test_facebook_cannot_open_an_unverified_family_account(self, api_client, provider, make_user):
        make_user("family", email="fb.exists@example.test")  # email_verified defaults to False
        provider("facebook", "fb.exists@example.test")
        response = api_client.post(FACEBOOK, {"access_token": "x"}, format="json")
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "email_not_verified"

    def test_google_proves_the_mailbox_of_an_unverified_family_account(self, api_client, provider, make_user):
        make_user("family", email="g.exists2@example.test")
        provider("google", "g.exists2@example.test")
        assert api_client.post(GOOGLE, {"id_token": "x"}, format="json").status_code == 200
        assert User.objects.get(email="g.exists2@example.test").email_verified is True


# ------------------------------------------------------------------------------------------------ #12 usable_links()
def _link(doctor, family_user, code="PX-FAMILY01"):
    patient = Patient.objects.create(owner=doctor, patient_code=code)
    consent = Consent.objects.create(
        patient=patient, scope="family_view", granted_by="family consent test", granted_at=timezone.now()
    )
    link = FamilyLink.objects.create(patient=patient, family_user=family_user, relationship="daughter", consent=consent)
    return patient, consent, link


@pytest.mark.django_db
class TestUsableLinks:
    def test_verified_family_user_has_a_usable_link(self, doctor, make_user):
        family = make_user("family", email_verified=True)
        patient, _, link = _link(doctor, family)
        assert list(usable_links(family)) == [link]
        assert get_usable_link(family, patient.id) == link

    def test_unverified_family_user_has_none(self, doctor, make_user):
        family = make_user("family")  # email_verified False
        patient, _, _ = _link(doctor, family)
        assert list(usable_links(family)) == []
        with pytest.raises(NotFound):
            get_usable_link(family, patient.id)

    def test_revoked_consent_closes_access(self, doctor, make_user):
        family = make_user("family", email_verified=True)
        _, consent, _ = _link(doctor, family)
        Consent.objects.filter(pk=consent.pk).update(revoked_at=timezone.now())
        assert list(usable_links(family)) == []

    def test_inactive_account_has_none(self, doctor, make_user):
        family = make_user("family", email_verified=True)
        _link(doctor, family)
        User.objects.filter(pk=family.pk).update(is_active=False)
        assert list(usable_links(family)) == []

    def test_link_held_by_a_non_family_account_is_not_usable(self, doctor, make_user):
        other = make_user("doctor", email_verified=True)
        _link(doctor, other)
        assert list(usable_links(other)) == []
