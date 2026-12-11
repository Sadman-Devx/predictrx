"""The duplicate-medicine scorer (apps/evaluation/duplicate_eval.py + run_duplicate_eval). Synthetic names only: these tests
check the SCORING, they are not the pharmacist's test set."""
import csv
import json
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.drugs.models import BrandMapping
from apps.evaluation import duplicate_eval as ev
from tests.factories import DrugFactory

# ------------------------------------------------------------------------------------------------ pure scoring
CATALOGUE = {
    "brand a": (1, "gen1", "exact"), "brand b": (1, "gen1", "exact"), "gen1": (1, "gen1", "generic"),
    "look a": (2, "gen2", "exact"), "look b": (3, "gen3", "exact"), "gen2": (2, "gen2", "generic"),
    "spelled": (1, "gen1", "fuzzy"),
}


def resolve(name, strength=None):
    hit = CATALOGUE.get((name or "").strip().lower())
    if hit is None:
        return {"status": "unresolved", "reason": "no_match"}
    return {"status": "resolved", "drug_id": hit[0], "generic": hit[1], "match_type": hit[2]}


def confirmed(_entry):
    return "confirmed"


def _row(scenario, meds, generics="", kinds="", case_id="c1", split="dev"):
    return {"case_id": case_id, "scenario_type": scenario, "medications": meds,
            "expected_duplicate_generics": generics, "expected_kinds": kinds, "split": split}


def test_parse_entries_and_expected():
    assert ev.parse_entries("Brand A@500 mg | Brand B ||") == [("Brand A", "500 mg"), ("Brand B", "")]
    assert ev.parse_expected("gen1|gen2", "gen1:same_entry+different_brand|gen2:different_strength") == [
        ("gen1", {"same_entry", "different_brand"}), ("gen2", {"different_strength"})]
    assert ev.parse_expected("", "") == []


def test_two_brands_of_one_generic_is_found_with_the_right_kind():
    o = ev.score_case(_row("multi_brand_same_generic", "Brand A|Brand B", "gen1", "gen1:different_brand"), resolve, confirmed)
    assert o["detected"] is True and o["kinds_ok"] is True and o["extra_groups"] == 0 and o["n_unlinked"] == 0


def test_a_wrong_kind_is_counted_as_found_but_not_right():
    o = ev.score_case(_row("multi_brand_same_generic", "Brand A|Brand B", "gen1", "gen1:same_entry"), resolve, confirmed)
    assert o["detected"] is True and o["kinds_ok"] is False


def test_strength_kind_comes_from_the_entries():
    o = ev.score_case(_row("same_generic_different_strength", "Brand A@500 mg|Brand A@650 mg", "gen1",
                           "gen1:different_strength"), resolve, confirmed)
    assert o["detected"] and o["kinds_ok"]


def test_look_alike_names_of_different_generics_are_no_false_alarm():
    o = ev.score_case(_row("lookalike_different_generic", "Look A|Look B"), resolve, confirmed)
    assert o["false_alarm"] is False and o["predicted_groups"] == []


def test_a_group_on_a_negative_list_is_a_false_alarm():
    o = ev.score_case(_row("no_duplicate", "Brand A|Brand B"), resolve, confirmed)
    assert o["false_alarm"] is True


def test_an_unknown_name_and_a_spelling_match_are_unlinked_and_never_form_a_group():
    o = ev.score_case(_row("unresolved_or_fuzzy_entry", "Brand A|Nothing known|Spelled"), resolve, confirmed)
    assert o["n_unlinked"] == 2 and o["false_alarm"] is False


def test_an_expected_generic_that_is_not_in_the_drug_table_is_a_data_problem_not_a_miss():
    o = ev.score_case(_row("multi_brand_same_generic", "Brand A|Brand B", "nogeneric", "nogeneric:different_brand"),
                      resolve, confirmed)
    assert o["data_problem"] and o["detected"] is None
    assert ev.summarise([o])["recall"]["n"] == 0


def test_missing_a_real_repeat_lowers_recall_and_known_limits_stay_apart():
    outcomes = [
        ev.score_case(_row("multi_brand_same_generic", "Brand A|Brand B", "gen1", "gen1:different_brand", "c1"), resolve, confirmed),
        ev.score_case(_row("multi_brand_same_generic", "Brand A|Look A", "gen1", "gen1:different_brand", "c2"), resolve, confirmed),
        ev.score_case(_row("lookalike_different_generic", "Look A|Look B", case_id="c3"), resolve, confirmed),
        ev.score_case(_row("known_limit", "Brand A|Look A", "gen1", "gen1:different_brand", "c4"), resolve, confirmed),
    ]
    s = ev.summarise(outcomes)
    assert (s["recall"]["k"], s["recall"]["n"]) == (1, 2)
    assert (s["false_alarm"]["k"], s["false_alarm"]["n"]) == (0, 1)
    assert (s["known_limit"]["k"], s["known_limit"]["n"]) == (0, 1)
    assert s["found_groups_by_certainty"] == {"confirmed": 1, "possible": 0}
    assert any("Recall" in line for line in ev.format_report(s))


def test_certainty_is_reported_for_found_groups():
    o = ev.score_case(_row("multi_brand_same_generic", "Brand A|Brand B", "gen1", "gen1:different_brand"),
                      resolve, lambda entry: "possible")
    assert ev.summarise([o])["found_groups_by_certainty"] == {"confirmed": 0, "possible": 1}


# ------------------------------------------------------------------------------------------------ the command
HEADER = list(("case_id", "scenario_type", "medications", "expected_duplicate_generics", "expected_kinds",
               "source_ref", "reviewed_by", "reviewed_on", "split", "notes"))


def _write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(HEADER)
        for r in rows:
            writer.writerow([r.get(c, "") for c in HEADER])


def _good(case_id, scenario, meds, generics="", kinds="", split="dev", **extra):
    return {"case_id": case_id, "scenario_type": scenario, "medications": meds, "expected_duplicate_generics": generics,
            "expected_kinds": kinds, "source_ref": "worksheet 1", "reviewed_by": "A. Reviewer", "reviewed_on": "2026-12-20",
            "split": split, **extra}


@pytest.fixture
def brands(db):
    one, other = DrugFactory(), DrugFactory()
    for name, drug in (("Brandone", one), ("Brandtwo", one), ("Otherbrand", other)):
        BrandMapping.objects.create(brand_name=name, strength="", dosage_form="", drug=drug, source="test",
                                    verified=False, confidence=Decimal("0.90"))
    return one, other


def _run(path, **opts):
    out = StringIO()
    call_command("run_duplicate_eval", path=path, stdout=out, **opts)
    return out.getvalue()


@pytest.mark.django_db
class TestCommand:
    def test_scores_a_small_set_against_the_real_resolver(self, brands, tmp_path):
        one, _ = brands
        path = tmp_path / "cases.csv"
        _write(path, [
            _good("d1", "multi_brand_same_generic", "Brandone|Brandtwo", one.generic_name, f"{one.generic_name}:different_brand"),
            _good("d2", "lookalike_different_generic", "Brandone|Otherbrand"),
        ])
        out = _run(path)
        assert "n=2 lists" in out and "Recall" in out and "1/1" in out
        assert "possible=1" in out  # both brand rows are unverified, so the found group is only "possible"
        assert "wide" in out        # fewer than 30 lists

    def test_a_row_without_a_reviewer_is_refused(self, brands, tmp_path):
        path = tmp_path / "cases.csv"
        _write(path, [_good("d1", "no_duplicate", "Brandone|Otherbrand", reviewed_by="")])
        with pytest.raises(CommandError, match="reviewed_by"):
            _run(path)

    def test_a_wrong_header_is_refused(self, brands, tmp_path):
        path = tmp_path / "cases.csv"
        path.write_text("case_id,medications\nx,y\n", encoding="utf-8")
        with pytest.raises(CommandError, match="header"):
            _run(path)

    def test_the_test_split_needs_confirmation_prints_no_cases_and_is_written_once(self, brands, tmp_path):
        one, _ = brands
        path = tmp_path / "cases.csv"
        _write(path, [_good("t1", "multi_brand_same_generic", "Brandone|Brandtwo", one.generic_name,
                            f"{one.generic_name}:different_brand", split="test")])
        with pytest.raises(CommandError, match="confirm-test"):
            _run(path, split="test")
        with pytest.raises(CommandError, match="dev only"):
            _run(path, split="test", confirm_test=True, cases=True)
        report = tmp_path / "report.json"
        out = _run(path, split="test", confirm_test=True, json_path=report)
        assert "Per list" not in out
        data = json.loads(report.read_text(encoding="utf-8"))
        assert data["n"] == 1 and data["summary"]["recall"]["k"] == 1 and data["case_fingerprint"]
        with pytest.raises(CommandError, match="already exists"):
            _run(path, split="test", confirm_test=True, json_path=report)

    def test_dev_cases_flag_prints_each_list(self, brands, tmp_path):
        path = tmp_path / "cases.csv"
        _write(path, [_good("d2", "no_duplicate", "Brandone|Otherbrand")])
        assert "d2 [no_duplicate]" in _run(path, cases=True)
