"""Duplicate therapy follow-up (docs/duplicate-therapy-rule-spec.md sections 3 and 5): the KIND of a repeat and how
SURE the link to the generic is. Also the counter `checks_flagged` number and the `seed_sample_brands` import.
All data synthetic."""
import importlib
import uuid
from decimal import Decimal

import pytest
from django.utils import timezone

from ai.guardrails.output_checks import DISCLAIMER_BN
from apps.analysis import notices, patient_card
from apps.analysis.models import AnalysisRun, RiskSummary
from apps.clinical.models import Medication
from apps.counter.models import CounterCheck
from apps.counter.summary import build_my_summary, build_summary
from apps.drugs import services as drug_services
from apps.drugs.duplicates import group_duplicates
from apps.drugs.models import BrandMapping
from apps.patients import services
from apps.patients.models import Patient
from tests.factories import DrugFactory

URL = "/api/counter/check/"


def _e(mid, name, strength="", drug_id=5):
    return {"medication_id": mid, "drug_id": drug_id, "generic_name": "testdrug", "name": name, "strength": strength}


def _brand(drug, name, verified):
    return BrandMapping.objects.create(brand_name=name, strength="", dosage_form="", drug=drug, source="test",
                                       verified=verified, confidence=Decimal("0.90"))


# ------------------------------------------------------------------------------------------------ kinds (pure rule)
class TestKinds:
    def test_same_name_twice_is_same_entry(self):
        [g] = group_duplicates([_e(1, "Napa"), _e(2, "napa")])
        assert g["kinds"] == ["same_entry"]

    def test_two_names_is_different_brand(self):
        [g] = group_duplicates([_e(1, "Napa"), _e(2, "Ace")])
        assert g["kinds"] == ["different_brand"]

    def test_same_name_different_strength_is_different_strength_only(self):
        [g] = group_duplicates([_e(1, "Napa", "500 mg"), _e(2, "Napa", "650 mg")])
        assert g["kinds"] == ["different_strength"]

    def test_strength_written_inside_the_name_counts(self):
        [g] = group_duplicates([_e(1, "Napa 500mg"), _e(2, "Napa 650 mg")])
        assert g["kinds"] == ["different_strength"]

    def test_the_same_strength_in_other_units_is_not_a_conflict(self):
        [g] = group_duplicates([_e(1, "Napa", "0.5 g"), _e(2, "Napa", "500 mg")])
        assert g["kinds"] == ["same_entry"]

    def test_a_missing_strength_is_never_a_conflict(self):
        [g] = group_duplicates([_e(1, "Napa", "500 mg"), _e(2, "Napa")])
        assert g["kinds"] == ["same_entry"]

    def test_a_bare_number_inside_a_name_is_not_a_strength(self):
        [g] = group_duplicates([_e(1, "Vitamin B12"), _e(2, "Vitamin B12")])
        assert g["kinds"] == ["same_entry"]

    def test_a_group_can_carry_several_kinds_in_a_fixed_order(self):
        [g] = group_duplicates([_e(1, "Napa"), _e(2, "Napa"), _e(3, "Ace")])
        assert g["kinds"] == ["same_entry", "different_brand"]

    def test_certainty_is_possible_when_nobody_checked(self):
        [g] = group_duplicates([_e(1, "Napa"), _e(2, "Ace")])
        assert g["certainty"] == "possible"

    def test_one_possible_entry_makes_the_whole_group_possible(self):
        def certainty_of(entry):
            return "possible" if entry["name"] == "Ace" else "confirmed"

        [g] = group_duplicates([_e(1, "Napa"), _e(2, "Ace")], certainty_of=certainty_of)
        assert g["certainty"] == "possible"
        [g] = group_duplicates([_e(1, "Napa"), _e(2, "Ace")], certainty_of=lambda entry: "confirmed")
        assert g["certainty"] == "confirmed"

    def test_the_certainty_check_is_only_asked_for_real_groups(self):
        asked = []
        group_duplicates([_e(1, "Napa", drug_id=5), _e(2, "Zed", drug_id=6)],
                         certainty_of=lambda entry: asked.append(entry) or "confirmed")
        assert asked == []


# ------------------------------------------------------------------------------------------------ certainty of ONE entry
@pytest.mark.django_db
class TestEntryCertainty:
    def test_a_generic_name_is_confirmed(self):
        drug = DrugFactory()
        assert drug_services.duplicate_certainty({"drug_id": drug.id, "name": drug.generic_name}) == "confirmed"

    def test_an_unverified_brand_is_possible(self):
        drug = DrugFactory()
        _brand(drug, "Brandone", verified=False)
        assert drug_services.duplicate_certainty({"drug_id": drug.id, "name": "Brandone"}) == "possible"

    def test_a_verified_exact_brand_is_confirmed(self):
        drug = DrugFactory()
        _brand(drug, "Brandone", verified=True)
        assert drug_services.duplicate_certainty({"drug_id": drug.id, "name": "Brandone"}) == "confirmed"

    def test_a_spelling_match_is_never_confirmed(self, monkeypatch):
        drug = DrugFactory()
        monkeypatch.setattr(drug_services, "resolve_brand", lambda name, strength=None: {
            "status": "resolved", "drug_id": drug.id, "match_type": "fuzzy", "verified": True})
        assert drug_services.duplicate_certainty({"drug_id": drug.id, "name": "Brandonee"}) == "possible"

    def test_a_name_that_resolves_to_another_drug_is_possible(self):
        a, b = DrugFactory(), DrugFactory()
        _brand(a, "Brandone", verified=True)
        assert drug_services.duplicate_certainty({"drug_id": b.id, "name": "Brandone"}) == "possible"

    def test_a_name_that_no_longer_resolves_or_is_empty_is_possible(self):
        drug = DrugFactory()
        assert drug_services.duplicate_certainty({"drug_id": drug.id, "name": "Nothingknown"}) == "possible"
        assert drug_services.duplicate_certainty({"drug_id": drug.id, "name": ""}) == "possible"
        assert drug_services.duplicate_certainty({"drug_id": None, "name": "x"}) == "possible"

    def test_verifying_a_row_changes_the_tier_at_once(self):
        drug = DrugFactory()
        row = _brand(drug, "Brandone", verified=False)
        entry = {"drug_id": drug.id, "name": "Brandone"}
        assert drug_services.duplicate_certainty(entry) == "possible"
        row.verified = True
        row.save()  # the post-save signal invalidates the cached index
        assert drug_services.duplicate_certainty(entry) == "confirmed"


# ------------------------------------------------------------------------------------------------ where it shows up
def _med(patient, name, drug, strength=""):
    return Medication.objects.create(patient=patient, raw_text=name, brand_name=name, strength=strength, drug=drug,
                                     resolution_status="resolved")


@pytest.fixture
def patient(doctor):
    return Patient.objects.create(owner=doctor, patient_code=f"PX-{uuid.uuid4().hex[:8].upper()}")


@pytest.mark.django_db
class TestWhereItShowsUp:
    def test_medication_list_group_is_confirmed_only_when_every_entry_is(self, patient):
        drug = DrugFactory()
        _brand(drug, "Brandone", verified=True)
        _brand(drug, "Brandtwo", verified=False)
        _med(patient, "Brandone", drug)
        _med(patient, drug.generic_name, drug)
        [g] = services.find_duplicates(patient)
        assert g["certainty"] == "confirmed" and g["kinds"] == ["different_brand"]
        _med(patient, "Brandtwo", drug)
        [g] = services.find_duplicates(patient)
        assert g["certainty"] == "possible"

    def test_counter_check_returns_kinds_and_certainty(self, auth_client, make_user):
        drug = DrugFactory()
        _brand(drug, "Brandone", verified=True)
        _brand(drug, "Brandtwo", verified=False)
        client = auth_client(make_user("pharmacist", email_verified=True))
        body = client.post(URL, {"items": [{"drug_id": drug.id, "typed": "Brandone", "strength": ""},
                                           {"drug_id": drug.id, "typed": "Brandtwo", "strength": ""}]},
                           format="json").json()
        [g] = body["duplicates"]
        assert g["kinds"] == ["different_brand"] and g["certainty"] == "possible"
        body = client.post(URL, {"items": [{"drug_id": drug.id, "typed": "Brandone", "strength": "500 mg"},
                                           {"drug_id": drug.id, "typed": "Brandone", "strength": "650 mg"}]},
                           format="json").json()
        [g] = body["duplicates"]
        assert g["kinds"] == ["different_strength"] and g["certainty"] == "confirmed"
        assert "medication_ids" not in g

    def test_the_medication_list_marks_each_row_with_its_groups_tier(self, auth_client, doctor, patient):
        a, b = DrugFactory(), DrugFactory()
        _brand(a, "Brandone", verified=False)
        _med(patient, "Brandone", a)
        _med(patient, a.generic_name, a)
        lone = _med(patient, b.generic_name, b)
        rows = auth_client(doctor).get(f"/api/patients/{patient.id}/medications/").json()
        rows = rows["results"] if isinstance(rows, dict) else rows
        tiers = {r["id"]: r["duplicate_certainty"] for r in rows}
        assert tiers[lone.id] is None
        assert sorted(v for k, v in tiers.items() if k != lone.id) == ["possible", "possible"]

    def test_the_add_medication_hint_carries_both_fields(self, auth_client, doctor, patient):
        drug = DrugFactory()
        client = auth_client(doctor)
        url = f"/api/patients/{patient.id}/medications/"
        client.post(url, {"raw_text": drug.generic_name, "drug_id": drug.id}, format="json")
        hint = client.post(url, {"raw_text": drug.generic_name, "drug_id": drug.id}, format="json").json()["duplicate_hint"]
        assert hint["kinds"] == ["same_entry"] and hint["certainty"] == "confirmed"


class TestFixedWording:
    def test_possible_and_plain_family_notices_both_pass_the_guardrail(self):
        groups = [{"generic_name": "testdrug5", "certainty": "confirmed"},
                  {"generic_name": "testdrug6", "certainty": "possible"},
                  {"generic_name": None, "certainty": "possible"}, {"generic_name": None}]
        texts = []
        for n in notices.family_duplicate_notices(groups):
            texts += [n["message_bn"], n["message_en"]]
        texts.append(notices.DUPLICATE_CARD_POSSIBLE_LINE_BN)
        assert notices.passes_guardrail(*texts)

    def test_the_tier_changes_the_words_but_not_the_shape(self):
        plain, possible, unknown = notices.family_duplicate_notices([
            {"generic_name": "testdrug5", "certainty": "confirmed"},
            {"generic_name": "testdrug5", "certainty": "possible"},
            {"generic_name": "testdrug5"},
        ])
        assert "appears more than once" in plain["message_en"]
        assert "may appear more than once" in possible["message_en"]
        assert unknown["message_en"] == possible["message_en"]  # no certainty given = never stated as certain
        assert set(plain) == set(possible) == {"kind", "medicine", "message_bn", "message_en"}
        assert possible["medicine"] == "testdrug5"

    def test_card_line_is_plain_only_if_every_group_is_confirmed(self):
        assert notices.card_line_for([{"certainty": "confirmed"}]) == notices.DUPLICATE_CARD_LINE_BN
        assert notices.card_line_for([{"certainty": "confirmed"}, {"certainty": "possible"}]) == \
            notices.DUPLICATE_CARD_POSSIBLE_LINE_BN
        assert notices.card_line_for([{}]) == notices.DUPLICATE_CARD_POSSIBLE_LINE_BN


@pytest.mark.django_db
class TestPatientCardTier:
    def _card(self, patient, meds):
        snapshot = {"medication_ids": [m["medication_id"] for m in meds], "medications": meds}
        run = AnalysisRun.objects.create(
            patient=patient, requested_by=patient.owner, idempotency_key=f"tier-{uuid.uuid4().hex[:12]}",
            status="completed", input_snapshot=snapshot, finished_at=timezone.now())
        RiskSummary.objects.create(run=run, patient_card_bn="সারসংক্ষেপ।")
        return patient_card.build_payload(AnalysisRun.objects.select_related("patient").get(pk=run.pk))["patient_card_bn"]

    def _meds(self, drug, names):
        return [{"medication_id": i, "raw_text": n, "brand_name": "", "strength": "", "drug_id": drug.id,
                 "generic_name": drug.generic_name} for i, n in enumerate(names, start=1)]

    def test_confirmed_group_gets_the_plain_line(self, patient):
        drug = DrugFactory()
        text = self._card(patient, self._meds(drug, [drug.generic_name, drug.generic_name]))
        assert text.count(notices.DUPLICATE_CARD_LINE_BN) == 1
        assert notices.DUPLICATE_CARD_POSSIBLE_LINE_BN not in text
        assert text.index(notices.DUPLICATE_CARD_LINE_BN) < text.index(DISCLAIMER_BN)

    def test_possible_group_gets_the_may_appear_line(self, patient):
        drug = DrugFactory()
        _brand(drug, "Brandone", verified=False)
        text = self._card(patient, self._meds(drug, ["Brandone", drug.generic_name]))
        assert text.count(notices.DUPLICATE_CARD_POSSIBLE_LINE_BN) == 1
        assert notices.DUPLICATE_CARD_LINE_BN not in text


# ------------------------------------------------------------------------------------------------ small items
@pytest.mark.django_db
class TestFlagged:
    def test_flagged_counts_a_check_once_even_if_it_has_both(self, make_user):
        user = make_user("pharmacist", email_verified=True)
        for pairs, dup in [(1, True), (1, False), (0, True), (0, False)]:
            CounterCheck.objects.create(user=user, n_meds=2, n_pairs=pairs, duplicate=dup,
                                        max_severity="major" if pairs else "")
        total = build_summary(30)
        assert (total["checks"], total["checks_with_pairs_found"], total["checks_with_duplicate"]) == (4, 2, 2)
        assert total["checks_flagged"] == 3  # not 2 + 2
        assert build_my_summary(user, 30)["checks_flagged"] == 3


def test_seed_sample_brands_imports_a_function_that_exists():
    module = importlib.import_module("apps.drugs.management.commands.seed_sample_brands")
    assert module.invalidate_cache is drug_services.invalidate_cache
