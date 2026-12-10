"""Feature 1 (B1.1-B1.5): the same generic drug entered twice. All data synthetic."""
import uuid

import pytest
from django.utils import timezone

from apps.analysis import notices, patient_card, results
from apps.analysis.models import AnalysisRun, RiskSummary
from apps.clinical.models import Medication
from apps.drugs.duplicates import group_duplicates
from apps.patients import family, services
from apps.patients.models import Consent, FamilyLink, Patient
from ai.guardrails.output_checks import DISCLAIMER_BN, claims_safety, contains_dosing_language
from tests.factories import DrugFactory


def _entry(mid, drug_id, name="x", generic="testdrug"):
    return {"medication_id": mid, "drug_id": drug_id, "generic_name": generic, "name": name}


def _run(patient, medications, status="completed"):
    snapshot = {"medication_ids": [m["medication_id"] for m in medications], "medications": medications}
    return AnalysisRun.objects.create(
        patient=patient, requested_by=patient.owner, idempotency_key=f"dup-{uuid.uuid4().hex[:12]}",
        status=status, input_snapshot=snapshot, finished_at=timezone.now(),
    )


@pytest.fixture
def patient(doctor):
    return Patient.objects.create(owner=doctor, patient_code="PX-DUP00001")


# ------------------------------------------------------------------------------------------------ grouping rule
class TestGrouping:
    def test_same_drug_twice_is_a_duplicate(self):
        groups = group_duplicates([_entry(1, 7, "Napa"), _entry(2, 7, "Ace"), _entry(3, 8, "Other")])
        assert len(groups) == 1
        assert groups[0]["drug_id"] == 7 and groups[0]["count"] == 2
        assert groups[0]["medication_ids"] == [1, 2]
        assert groups[0]["entered_names"] == ["Napa", "Ace"]

    def test_fuzzy_unconfirmed_entry_without_a_drug_never_makes_a_duplicate(self):
        # one linked row + one unresolved row (only a fuzzy hint exists): drug_id is None -> not counted
        assert group_duplicates([_entry(1, 7), _entry(2, None, "napaa")]) == []

    def test_same_medication_id_twice_is_one_entry(self):
        assert group_duplicates([_entry(1, 7), _entry(1, 7)]) == []

    def test_single_entry_is_not_a_duplicate(self):
        assert group_duplicates([_entry(1, 7)]) == []


class TestRunDuplicateGroups:
    @pytest.mark.django_db
    def test_gaps_stay_separate_from_duplicates(self, patient):
        meds = [
            {"medication_id": 1, "raw_text": "napa", "brand_name": "Napa", "drug_id": 5, "generic_name": "testdrug5"},
            {"medication_id": 2, "raw_text": "napa 500", "brand_name": "", "drug_id": 5, "generic_name": "testdrug5"},
            {"medication_id": 3, "raw_text": "napaa", "brand_name": "", "drug_id": None, "generic_name": None},
        ]
        run = _run(patient, meds)
        run.model_info = {"result_meta": {"gap_medication_ids": [3]}}
        groups = results.duplicate_groups(run)
        assert [g["drug_id"] for g in groups] == [5]
        assert groups[0]["medication_ids"] == [1, 2]  # the gap (3) is not in the group
        assert [g["medication_id"] for g in results.gap_list(run)] == [3]

    @pytest.mark.django_db
    def test_detail_endpoint_has_additive_field(self, auth_client, doctor, patient):
        meds = [
            {"medication_id": 1, "raw_text": "a", "brand_name": "Napa", "drug_id": 5, "generic_name": "testdrug5"},
            {"medication_id": 2, "raw_text": "b", "brand_name": "Ace", "drug_id": 5, "generic_name": "testdrug5"},
        ]
        run = _run(patient, meds)
        body = auth_client(doctor).get(f"/api/analysis/{run.id}/").json()
        assert body["duplicate_therapy"][0]["entered_names"] == ["Napa", "Ace"]
        assert "findings" in body and "gaps" in body  # existing fields are still there

    @pytest.mark.django_db
    def test_not_completed_run_has_null(self, auth_client, doctor, patient):
        run = _run(patient, [], status="queued")
        assert auth_client(doctor).get(f"/api/analysis/{run.id}/").json()["duplicate_therapy"] is None


# ------------------------------------------------------------------------------------------------ entry time
@pytest.mark.django_db
class TestEntryTimeHint:
    def test_find_duplicates_ignores_rows_without_a_drug(self, patient):
        drug = DrugFactory()
        Medication.objects.create(patient=patient, raw_text="napa", drug=drug, resolution_status="resolved")
        Medication.objects.create(patient=patient, raw_text="napaa", resolution_status="unresolved")
        assert services.find_duplicates(patient) == []
        Medication.objects.create(patient=patient, raw_text="ace", drug=drug, resolution_status="resolved")
        found = services.find_duplicates(patient)
        assert len(found) == 1 and found[0]["count"] == 2

    def test_add_medication_response_carries_the_hint(self, auth_client, doctor, patient):
        drug = DrugFactory()
        client = auth_client(doctor)
        url = f"/api/patients/{patient.id}/medications/"
        first = client.post(url, {"raw_text": "napa", "drug_id": drug.id}, format="json")
        assert first.status_code == 201 and first.json()["duplicate_hint"] is None
        second = client.post(url, {"raw_text": "ace", "drug_id": drug.id}, format="json")
        assert second.status_code == 201
        assert second.json()["duplicate_hint"]["count"] == 2
        assert second.json()["raw_text"] == "ace"  # the normal fields are unchanged


# ------------------------------------------------------------------------------------------------ fixed templates
class TestTemplates:
    def test_fixed_texts_pass_the_guardrail(self):
        texts = [notices.DUPLICATE_CARD_LINE_BN]
        for n in notices.family_duplicate_notices([{"generic_name": "testdrug5"}, {"generic_name": None}]):
            texts += [n["message_bn"], n["message_en"]]
        assert texts and notices.passes_guardrail(*texts)
        assert not any(contains_dosing_language(t) or claims_safety(t) for t in texts)

    def test_name_that_would_break_the_guardrail_falls_back_to_no_name(self):
        [n] = notices.family_duplicate_notices([{"generic_name": "stop medicine 500 mg"}])
        assert n["medicine"] is None and "500" not in n["message_en"]

    def test_notice_has_no_strength_or_frequency(self):
        [n] = notices.family_duplicate_notices([{"generic_name": "testdrug5", "strength": "500 mg", "count": 2}])
        assert set(n) == {"kind", "medicine", "message_bn", "message_en"}
        assert "mg" not in n["message_en"]


@pytest.mark.django_db
class TestFamilyAndCard:
    def _two_same(self, patient):
        return [
            {"medication_id": 1, "raw_text": "a", "brand_name": "Napa", "strength": "500 mg", "drug_id": 5,
             "generic_name": "testdrug5"},
            {"medication_id": 2, "raw_text": "b", "brand_name": "Ace", "strength": "650 mg", "drug_id": 5,
             "generic_name": "testdrug5"},
        ]

    def test_family_summary_notice_uses_generic_name_only(self, doctor, make_user, patient):
        fam = make_user("family", email_verified=True)
        consent = Consent.objects.create(patient=patient, scope="family_view", granted_by="test",
                                         granted_at=timezone.now())
        link = FamilyLink.objects.create(patient=patient, family_user=fam, relationship="son", consent=consent)
        _run(patient, self._two_same(patient))
        body = family.summary_for_family(link)
        assert [n["medicine"] for n in body["notices"]] == ["testdrug5"]
        text = " ".join(n["message_bn"] + n["message_en"] for n in body["notices"])
        assert "Napa" not in text and "500" not in text and "650" not in text

    def test_patient_card_gets_one_fixed_line_before_the_disclaimer(self, patient):
        run = _run(patient, self._two_same(patient))
        RiskSummary.objects.create(run=run, patient_card_bn="সারসংক্ষেপ।")
        text = patient_card.build_payload(AnalysisRun.objects.select_related("patient").get(pk=run.pk))["patient_card_bn"]
        # These brand names are in no verified mapping, so the link is only "possible": the "may appear" line is used.
        # (The plain line for a confirmed link is tested in test_duplicate_kinds_certainty.py.)
        line = notices.DUPLICATE_CARD_POSSIBLE_LINE_BN
        assert text.count(line) == 1
        assert text.index(line) < text.index(DISCLAIMER_BN)

    def test_patient_card_unchanged_without_duplicates(self, patient):
        run = _run(patient, self._two_same(patient)[:1])
        RiskSummary.objects.create(run=run, patient_card_bn="সারসংক্ষেপ।")
        text = patient_card.build_payload(AnalysisRun.objects.select_related("patient").get(pk=run.pk))["patient_card_bn"]
        assert notices.DUPLICATE_CARD_LINE_BN not in text
        assert notices.DUPLICATE_CARD_POSSIBLE_LINE_BN not in text
