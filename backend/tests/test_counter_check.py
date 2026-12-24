"""Feature 2 (B2.1-B2.3, B2.6): POST /api/counter/check/. All data synthetic."""
import pytest

from apps.audit.models import AuditLog
from apps.counter.models import CounterCheck
from apps.drugs.services import check_interaction
from tests.factories import DrugFactory, make_interaction

URL = "/api/counter/check/"


@pytest.fixture
def drugs():
    return DrugFactory(), DrugFactory(), DrugFactory()


def _items(*ids, typed="t"):
    return {"items": [{"drug_id": i, "typed": f"{typed}{n}", "strength": ""} for n, i in enumerate(ids)]}


@pytest.mark.django_db
class TestRoleGate:
    @pytest.mark.parametrize("role", ["doctor", "pharmacist", "admin"])
    def test_staff_roles_pass(self, auth_client, make_user, drugs, role):
        user = make_user(role, email_verified=True)
        assert auth_client(user).post(URL, _items(drugs[0].id), format="json").status_code == 200

    def test_family_is_refused(self, auth_client, make_user, drugs):
        user = make_user("family", email_verified=True)
        assert auth_client(user).post(URL, _items(drugs[0].id), format="json").status_code == 403

    def test_anonymous_is_refused(self, api_client, drugs):
        assert api_client.post(URL, _items(drugs[0].id), format="json").status_code in (401, 403)

    def test_summary_is_admin_only(self, auth_client, make_user, doctor):
        assert auth_client(doctor).get("/api/counter/summary/").status_code == 403
        admin = make_user("admin", email_verified=True)
        assert auth_client(admin).get("/api/counter/summary/").status_code == 200


@pytest.mark.django_db
class TestCheck:
    def test_pair_with_record_has_evidence_and_no_record_is_not_safe(self, auth_client, make_user, drugs):
        a, b, c = drugs
        make_interaction(a, b, severity="major", mechanism="Synthetic mechanism sentence about both drugs.")
        user = make_user("pharmacist", email_verified=True)
        response = auth_client(user).post(URL, _items(a.id, b.id, c.id), format="json")
        body = response.json()
        assert response["Cache-Control"] == "no-store"
        assert body["n_pairs_checked"] == 3 and body["n_pairs"] == 1 and body["max_severity"] == "major"
        assert body["pairs"][0]["severity"] == "major" and body["pairs"][0]["evidence"]
        assert len(body["no_record"]) == 2
        assert all("not mean" in n["note"] or "not" in n["note"] for n in body["no_record"])
        assert "safe" not in {p["severity"] for p in body["pairs"]}

    def test_duplicate_and_not_checked(self, auth_client, make_user, drugs):
        a, b, _ = drugs
        user = make_user("doctor", email_verified=True)
        payload = {"items": [{"drug_id": a.id, "typed": "napa"}, {"drug_id": a.id, "typed": "ace"},
                             {"drug_id": None, "typed": "mystery"}, {"drug_id": 999999, "typed": "stale"}]}
        body = auth_client(user).post(URL, payload, format="json").json()
        assert body["duplicates"][0]["count"] == 2
        assert {n["reason"] for n in body["not_checked"]} == {"no_drug_selected", "unknown_drug"}
        assert body["max_severity"] is None

    def test_too_many_items(self, auth_client, make_user, drugs, settings):
        settings.COUNTER_CHECK_MAX_ITEMS = 2
        user = make_user("doctor", email_verified=True)
        response = auth_client(user).post(URL, _items(drugs[0].id, drugs[1].id, drugs[2].id), format="json")
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "too_many_items"

    def test_empty_item_rejected(self, auth_client, make_user):
        user = make_user("doctor", email_verified=True)
        assert auth_client(user).post(URL, {"items": [{"typed": "  "}]}, format="json").status_code == 400


@pytest.mark.django_db
class TestNoPiiStored:
    def test_only_numbers_are_saved_and_audit_is_count_only(self, auth_client, make_user, drugs):
        a, b, _ = drugs
        make_interaction(a, b, severity="moderate")
        user = make_user("pharmacist", email_verified=True)
        payload = {"items": [{"drug_id": a.id, "typed": "SECRETBRAND", "strength": "SECRET500"},
                             {"drug_id": b.id, "typed": "other"}]}
        assert auth_client(user).post(URL, payload, format="json").status_code == 200
        row = CounterCheck.objects.get()
        assert (row.n_meds, row.n_pairs, row.max_severity, row.duplicate, row.user_id) == (2, 1, "moderate", False, user.id)
        fields = {f.name for f in CounterCheck._meta.get_fields()}
        assert not {"typed", "name", "drug", "patient", "text"} & fields
        entry = AuditLog.objects.get(action="counter_check")
        assert entry.meta == {"count": 2}
        assert "SECRET" not in str(entry.meta) and entry.patient_id is None

    def test_summary_numbers(self, auth_client, make_user, drugs):
        user = make_user("pharmacist", email_verified=True)
        auth_client(user).post(URL, _items(drugs[0].id), format="json")
        body = auth_client(make_user("admin", email_verified=True)).get("/api/counter/summary/?days=7").json()
        assert body["checks"] == 1 and body["by_max_severity"] == {"no_record": 1}
        # An aggregate count (`distinct_users`) is allowed and documented in docs/pilot; per-person data is not.
        assert not {"user", "users", "user_id", "user_ids", "email", "emails", "staff"} & set(body)
        assert user.email not in str(body) and "@" not in str(body)
        assert body["distinct_users"] == 1


@pytest.mark.django_db
class TestPipelineConsistency:
    """The counter reads the same table through the same tools as the pipeline's Verifier."""

    def test_severity_matches_check_interaction(self, auth_client, make_user, drugs):
        a, b, _ = drugs
        make_interaction(a, b, severity="moderate")
        user = make_user("doctor", email_verified=True)
        body = auth_client(user).post(URL, _items(a.id, b.id), format="json").json()
        assert body["pairs"][0]["severity"] == check_interaction(a.generic_name, b.generic_name)["severity"]

    def test_excerpt_goes_through_the_same_guardrail(self, auth_client, make_user, drugs):
        a, b, _ = drugs
        make_interaction(a, b, severity="major", mechanism="Take 500 mg less of it. This pair is safe.",
                         management="Both drugs are listed together.")
        user = make_user("doctor", email_verified=True)
        evidence = auth_client(user).post(URL, _items(a.id, b.id), format="json").json()["pairs"][0]["evidence"]
        excerpt = evidence[0]["excerpt"]
        assert "500" not in excerpt and "safe" not in excerpt.lower()
