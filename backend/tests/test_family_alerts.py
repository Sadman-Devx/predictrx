"""Feature 3 (B3.1-B3.7): family alerts, opt-in, e-mail, timeline, time zone. All data synthetic."""
import uuid

import pytest
from django.core import mail
from django.utils import timezone

from apps.accounts import timezones
from apps.analysis.models import AnalysisRun, RiskFinding
from apps.notifications import emails
from apps.notifications.models import Notification
from apps.notifications.services import record_family_notifications, schedule_family_notifications
from apps.patients.models import Consent, FamilyLink, Patient
from tests.factories import DrugFactory, make_interaction


@pytest.fixture
def patient(doctor):
    return Patient.objects.create(owner=doctor, patient_code="PX-FAM00001")


def _link(patient, family_user, notify=True):
    consent = Consent.objects.create(patient=patient, scope="family_view", granted_by="test", granted_at=timezone.now())
    return FamilyLink.objects.create(patient=patient, family_user=family_user, relationship="son", consent=consent,
                                     notify_enabled=notify)


def _run(patient, severity="major", medications=None):
    run = AnalysisRun.objects.create(
        patient=patient, requested_by=patient.owner, idempotency_key=f"fam-{uuid.uuid4().hex[:12]}",
        status="completed", finished_at=timezone.now(),
        input_snapshot={"medications": medications or [], "medication_ids": []},
    )
    if severity:
        a, b = DrugFactory(), DrugFactory()
        ix = make_interaction(a, b, severity=severity)
        RiskFinding.objects.create(run=run, drug_a=a, drug_b=b, severity=severity,
                                   evidence=[{"type": "interaction", "id": ix.id, "source": "testsource"}])
    return run


@pytest.fixture
def family_user(make_user):
    return make_user("family", email_verified=True)


@pytest.mark.django_db
class TestRecording:
    def test_attention_alert_created_once_for_opted_in_usable_link(self, patient, family_user):
        link = _link(patient, family_user)
        run = _run(patient)
        created = record_family_notifications(run)
        assert [n.event for n in created] == ["family_attention"]
        assert created[0].deduplication_key == f"family:{run.id}:{link.id}:family_attention"
        assert created[0].recipient_id == family_user.id

    def test_dedup(self, patient, family_user):
        _link(patient, family_user)
        run = _run(patient)
        record_family_notifications(run)
        assert record_family_notifications(run) == []
        assert Notification.objects.filter(recipient=family_user).count() == 1

    def test_not_opted_in_gets_nothing(self, patient, family_user):
        _link(patient, family_user, notify=False)
        assert record_family_notifications(_run(patient)) == []

    def test_unverified_email_gets_nothing(self, patient, make_user):
        _link(patient, make_user("family"))  # email_verified False
        assert record_family_notifications(_run(patient)) == []

    def test_revoked_consent_gets_nothing(self, patient, family_user):
        link = _link(patient, family_user)
        Consent.objects.filter(pk=link.consent_id).update(revoked_at=timezone.now())
        assert record_family_notifications(_run(patient)) == []

    def test_minor_only_run_sends_nothing(self, patient, family_user):
        _link(patient, family_user)
        assert record_family_notifications(_run(patient, severity="minor")) == []

    def test_duplicate_only_run_is_a_notice(self, patient, family_user):
        _link(patient, family_user)
        meds = [{"medication_id": i, "drug_id": 5, "generic_name": "testdrug5", "raw_text": "x"} for i in (1, 2)]
        created = record_family_notifications(_run(patient, severity=None, medications=meds))
        assert [n.event for n in created] == ["family_notice"]


@pytest.mark.django_db
class TestFailureIsolation:
    def test_schedule_never_raises(self, patient, family_user, monkeypatch, django_capture_on_commit_callbacks):
        _link(patient, family_user)
        run = _run(patient)

        def boom(_run):
            raise RuntimeError("synthetic failure")

        monkeypatch.setattr("apps.notifications.services.record_family_notifications", boom)
        with django_capture_on_commit_callbacks(execute=True):
            schedule_family_notifications(run)  # must not raise

    def test_analysis_task_still_completes(self, patient, monkeypatch):
        run = _run(patient)
        monkeypatch.setattr("apps.analysis.tasks.runner.execute_run", lambda rid: "completed")

        def boom(_run):
            raise RuntimeError("synthetic failure")

        monkeypatch.setattr("apps.analysis.tasks.schedule_family_notifications", boom)
        from apps.analysis.tasks import run_analysis

        assert run_analysis.run(run.id) == "completed"


@pytest.mark.django_db
class TestEmail:
    def _notification(self, patient, family_user):
        _link(patient, family_user)
        meds = [{"medication_id": 1, "drug_id": 5, "generic_name": "UNIQUEMEDNAME", "raw_text": "x", "brand_name": "B"}]
        [n] = record_family_notifications(_run(patient, medications=meds))
        return n

    def test_email_has_no_medicine_name_patient_code_or_level(self, patient, family_user):
        n = self._notification(patient, family_user)
        assert emails.deliver_family_notification(n.id) == "sent"
        text = mail.outbox[-1].subject + mail.outbox[-1].body
        for forbidden in ("UNIQUEMEDNAME", patient.patient_code, "major", "moderate", "testdrug"):
            assert forbidden not in text
        assert mail.outbox[-1].to == [family_user.email]

    def test_daily_cap(self, patient, family_user, settings):
        settings.FAMILY_EMAIL_DAILY_CAP = 1
        n = self._notification(patient, family_user)
        assert emails.deliver_family_notification(n.id) == "sent"
        assert emails.deliver_family_notification(n.id) == "daily_cap"
        assert len(mail.outbox) == 1

    def test_revoked_between_alert_and_send(self, patient, family_user):
        n = self._notification(patient, family_user)
        FamilyLink.objects.filter(family_user=family_user).update(is_active=False)
        assert emails.deliver_family_notification(n.id) == "not_allowed"
        assert mail.outbox == []


@pytest.mark.django_db
class TestTimeline:
    def url(self, patient):
        return f"/api/family/patients/{patient.id}/timeline/"

    def test_lists_completed_runs_with_date_and_level_only(self, auth_client, patient, family_user):
        _link(patient, family_user)
        _run(patient, severity="major")
        AnalysisRun.objects.create(patient=patient, idempotency_key="q-1", status="queued")
        response = auth_client(family_user).get(self.url(patient))
        assert response.status_code == 200 and response["Cache-Control"] == "no-store"
        body = response.json()
        assert body["count"] == 1
        item = body["results"][0]
        assert item["level"] == "major" and item["needs_review"] is True and item["date"]
        assert "generic_name" not in str(body) and "testdrug" not in str(body)

    def test_revoked_consent_is_404(self, auth_client, patient, family_user):
        link = _link(patient, family_user)
        Consent.objects.filter(pk=link.consent_id).update(revoked_at=timezone.now())
        assert auth_client(family_user).get(self.url(patient)).status_code == 404

    def test_unverified_email_is_404(self, auth_client, patient, make_user):
        user = make_user("family")
        _link(patient, user)
        assert auth_client(user).get(self.url(patient)).status_code == 404

    def test_doctor_is_refused_and_audit_is_written(self, auth_client, doctor, patient, family_user):
        _link(patient, family_user)
        assert auth_client(doctor).get(self.url(patient)).status_code == 403
        auth_client(family_user).get(self.url(patient))
        from apps.audit.models import AuditLog

        assert AuditLog.objects.filter(action="family_view", meta__surface="timeline").count() == 1


@pytest.mark.django_db
class TestTimezone:
    def test_validation(self):
        assert timezones.is_valid_timezone("Asia/Dhaka")
        assert not timezones.is_valid_timezone("Not/AZone")
        assert not timezones.is_valid_timezone("../etc/passwd")

    def test_profile_update(self, auth_client, doctor):
        client = auth_client(doctor)
        assert client.patch("/api/auth/me/", {"timezone": "Asia/Dhaka"}, format="json").json()["timezone"] == "Asia/Dhaka"
        assert client.patch("/api/auth/me/", {"timezone": "Mars/Base"}, format="json").status_code == 400
        assert client.patch("/api/auth/me/", {"timezone": ""}, format="json").status_code == 200
