"""L1.3: shape check for the pharmacist-sourced duplicate-therapy test set (data/fixtures/duplicate_cases.csv).

This test never creates scenarios. It only refuses a file that is malformed or has a row without a pharmacist's name,
a source and a date (docs/duplicate-test-set-guide.md). While the file does not exist yet, the file checks are skipped.
Set DUPLICATE_SET_COMPLETE=1 to also check the size and the mix of the finished set (30 to 40 lists).
"""
import csv
import datetime
import os
from collections import Counter
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parents[2] / "data" / "fixtures"
TEMPLATE = FIXTURES / "duplicate_cases_template.csv"
CASES = FIXTURES / "duplicate_cases.csv"

COLUMNS = ["case_id", "scenario_type", "medications", "expected_duplicate_generics", "expected_kinds",
           "source_ref", "reviewed_by", "reviewed_on", "split", "notes"]
POSITIVE = {"multi_brand_same_generic", "same_entry_twice", "same_generic_different_strength"}
NEGATIVE = {"lookalike_different_generic", "no_duplicate", "unresolved_or_fuzzy_entry"}
OTHER = {"known_limit"}  # a pharmacist-confirmed case the system is documented NOT to detect (reported separately)
SCENARIOS = POSITIVE | NEGATIVE | OTHER
KINDS = {"same_entry", "different_brand", "different_strength"}


def _rows(path):
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return reader.fieldnames, list(reader)


def test_template_header_matches_the_columns_this_check_expects():
    assert TEMPLATE.exists(), "data/fixtures/duplicate_cases_template.csv is missing"
    header, rows = _rows(TEMPLATE)
    assert header == COLUMNS
    assert rows == [], "the template must stay empty: no invented scenarios"


@pytest.mark.skipif(not CASES.exists(), reason="duplicate_cases.csv has not been delivered by the pharmacist yet")
class TestDeliveredFile:
    def test_header(self):
        header, _ = _rows(CASES)
        assert header == COLUMNS

    def test_every_row(self):
        _, rows = _rows(CASES)
        ids = Counter(r["case_id"].strip() for r in rows)
        assert "" not in ids and all(n == 1 for n in ids.values()), "case_id must be filled and unique"
        for r in rows:
            cid = r["case_id"]
            assert r["scenario_type"] in SCENARIOS, f"{cid}: unknown scenario_type {r['scenario_type']!r}"
            entries = [e.strip() for e in r["medications"].split("|") if e.strip()]
            assert len(entries) >= 2, f"{cid}: a list needs at least two medicines"
            assert r["source_ref"].strip(), f"{cid}: source_ref is required (where the pharmacist's scenario comes from)"
            assert r["reviewed_by"].strip(), f"{cid}: reviewed_by is required (a pharmacist, not the author of the code)"
            datetime.date.fromisoformat(r["reviewed_on"].strip())  # raises on a bad date
            assert r["split"].strip() in {"dev", "test"}, f"{cid}: split must be dev or test"

            expected = [e.strip() for e in r["expected_duplicate_generics"].split("|") if e.strip()]
            kinds = [e.strip() for e in r["expected_kinds"].split("|") if e.strip()]
            if r["scenario_type"] in POSITIVE:
                assert expected, f"{cid}: a positive scenario needs expected_duplicate_generics"
            if r["scenario_type"] in NEGATIVE:
                assert not expected and not kinds, f"{cid}: a negative scenario must expect no duplicate group"
            assert len(kinds) == len(expected), f"{cid}: one 'generic:kind+kind' entry per expected generic"
            for entry in kinds:
                generic, _, kind_part = entry.partition(":")
                assert generic.strip() in expected, f"{cid}: kinds refer to a generic that is not in expected_duplicate_generics"
                assert kind_part and set(kind_part.split("+")) <= KINDS, f"{cid}: kinds must be from {sorted(KINDS)}"

    @pytest.mark.skipif(os.environ.get("DUPLICATE_SET_COMPLETE") != "1", reason="set the env var when the set is final")
    def test_size_and_mix_of_the_finished_set(self):
        _, rows = _rows(CASES)
        assert 30 <= len(rows) <= 40
        counts = Counter(r["scenario_type"] for r in rows)
        for needed in POSITIVE | NEGATIVE:
            assert counts[needed] >= 1, f"no row for {needed}"
        assert {r["split"] for r in rows} == {"dev", "test"}
