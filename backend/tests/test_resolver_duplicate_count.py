"""L1.4: the Resolver trace summary reports the number of duplicate groups. Nothing else about the Resolver changes.

All data is synthetic. No database and no MCP server: the tool call is replaced by a fixed answer.
"""
import pytest

from ai import mcp_client
from ai.agents import resolver


def _med(medication_id, drug_id, generic, name):
    return {"medication_id": medication_id, "raw_text": name, "brand_name": name, "strength": "",
            "drug_id": drug_id, "generic_name": generic}


@pytest.fixture
def run_resolver(monkeypatch):
    def _run(meds):
        def fake_call_tools(calls):
            # One answer per call, in order. The cross-check result is not what these tests are about.
            return mcp_client.ToolBatch(results=[{"status": "unresolved", "reason": "no_match"} for _ in calls],
                                        transport="direct", note="test")

        monkeypatch.setattr(mcp_client, "call_tools", fake_call_tools)
        return resolver.run({"medications": meds})

    return _run


def _summary(out):
    return out["trace"][0]["output_summary"]


def test_two_entries_of_one_drug_count_as_one_duplicate_group(run_resolver):
    out = run_resolver([_med(1, 5, "testdrug5", "A"), _med(2, 5, "testdrug5", "B"), _med(3, 6, "testdrug6", "C")])
    assert "duplicate_groups=1" in _summary(out)
    # Behaviour is unchanged: the two entries are still grouped under one drug, the other drug stands alone.
    assert [(d["drug_id"], d["medication_ids"]) for d in out["resolved_drugs"]] == [(5, [1, 2]), (6, [3])]
    assert out["gaps"] == []


def test_no_repeat_means_zero_groups(run_resolver):
    out = run_resolver([_med(1, 5, "testdrug5", "A"), _med(2, 6, "testdrug6", "B")])
    assert "duplicate_groups=0" in _summary(out)


def test_two_different_repeated_drugs_count_as_two_groups(run_resolver):
    out = run_resolver([
        _med(1, 5, "testdrug5", "A"), _med(2, 5, "testdrug5", "B"),
        _med(3, 6, "testdrug6", "C"), _med(4, 6, "testdrug6", "D"),
    ])
    assert "duplicate_groups=2" in _summary(out)


def test_an_entry_without_a_drug_link_never_forms_a_group_and_stays_a_gap(run_resolver):
    out = run_resolver([_med(1, 5, "testdrug5", "A"), _med(2, None, None, "A-ish")])
    assert "duplicate_groups=0" in _summary(out)
    assert [g["medication_id"] for g in out["gaps"]] == [2]


def test_the_same_medication_id_twice_is_one_entry(run_resolver):
    out = run_resolver([_med(1, 5, "testdrug5", "A"), _med(1, 5, "testdrug5", "A")])
    assert "duplicate_groups=0" in _summary(out)


def test_the_count_matches_the_function_the_screens_use(run_resolver):
    from apps.drugs.duplicates import group_duplicates

    meds = [_med(1, 5, "testdrug5", "A"), _med(2, 5, "testdrug5", "B"), _med(3, 6, "testdrug6", "C")]
    expected = len(group_duplicates(
        {"medication_id": m["medication_id"], "drug_id": m["drug_id"], "generic_name": m["generic_name"],
         "name": m["brand_name"]} for m in meds
    ))
    assert f"duplicate_groups={expected}" in _summary(run_resolver(meds))
