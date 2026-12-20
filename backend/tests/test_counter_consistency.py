"""L2.3: the counter endpoint and the full analysis pipeline must tell the same story for the same drug list.

For one list of medicines this test runs BOTH:
  * POST /api/counter/check/        (database only, no LLM),
  * POST /api/analysis/ + runner.execute_run (the real LangGraph pipeline: Resolver, Clinical Notes, Drug Interaction,
    Advisory, Verifier), with the drug tools called directly (AI_TOOL_TRANSPORT=direct), no MCP server, no LLM, no
    vector search.
and compares what they have to agree on:
  * the same pairs were looked at,
  * a pair with a record has the same severity in both, a pair without a record is `unknown` in the analysis,
  * the same duplicate groups (generic drug and how many entries),
  * the overall level (counter `max_severity`, None = no record found, equals the analysis level `unknown`).

What is NOT compared on purpose (the two paths are allowed to differ here, see docs/counter-mode.md):
  * the analysis may also use label text (RAG): a pair with no table record but a label that names the other drug is a
    `label_only` finding with severity `unknown`; the counter has no label search and lists it as `no_record`.
    Both are "unknown", so the severity comparison above still holds. This test has no label text loaded.
  * evidence wording, confidence, verification status, summaries and the agent trace (counter has none of them).

All data is synthetic (`testdrugN`). If langgraph is not installed the module is skipped, like the pipeline itself.
"""
import uuid
from unittest import mock

import pytest

pytest.importorskip("langgraph")

from ai import mcp_client  # noqa: E402
from apps.analysis import results, runner  # noqa: E402
from apps.analysis.models import AnalysisRun, RiskFinding  # noqa: E402
from apps.clinical.models import Medication  # noqa: E402
from apps.patients import family  # noqa: E402
from apps.patients.models import Patient  # noqa: E402
from tests.factories import DrugFactory, make_interaction  # noqa: E402

ANALYSIS_URL = "/api/analysis/"
COUNTER_URL = "/api/counter/check/"

# Each scenario: entries = [(drug key, name as entered)], interactions = [(key, key, severity, source)].
SCENARIOS = {
    "record_norecord_and_duplicate": {
        "entries": [("a", "Brand A1"), ("a", "Brand A2"), ("b", "Brand B"), ("c", "Brand C")],
        "interactions": [("a", "b", "major", "srcone")],
    },
    "no_record_for_any_pair": {
        "entries": [("a", "Brand A"), ("b", "Brand B"), ("c", "Brand C")],
        "interactions": [],
    },
    "every_pair_has_a_record_different_levels": {
        "entries": [("a", "Brand A"), ("b", "Brand B"), ("c", "Brand C")],
        "interactions": [("a", "b", "minor", "srcone"), ("a", "c", "moderate", "srcone"), ("b", "c", "major", "srcone")],
    },
    "two_sources_disagree": {
        "entries": [("a", "Brand A"), ("b", "Brand B"), ("c", "Brand C")],
        "interactions": [("a", "b", "minor", "srcone"), ("a", "b", "major", "srctwo")],
    },
    "two_duplicate_groups": {
        "entries": [("a", "A1"), ("a", "A2"), ("b", "B1"), ("b", "B2"), ("c", "C1")],
        "interactions": [("a", "c", "moderate", "srcone")],
    },
    "same_generic_three_times": {
        "entries": [("a", "A1"), ("a", "A2"), ("a", "A3"), ("b", "B1")],
        "interactions": [("a", "b", "minor", "srcone")],
    },
}


@pytest.fixture(autouse=True)
def direct_pipeline(settings, monkeypatch):
    """No MCP server, no vector search, no LLM: only the database and the deterministic agents."""
    settings.AI_TOOL_TRANSPORT = "direct"
    monkeypatch.setattr("ai.rag.embeddings.is_configured", lambda: False)
    mcp_client.reset_circuit()


def _both(doctor, auth_client, scenario):
    """Run the counter check and the full analysis for one scenario. Returns (analysis run, counter body)."""
    drugs = {key: DrugFactory() for key in sorted({k for k, _ in scenario["entries"]})}
    for x, y, severity, source in scenario["interactions"]:
        make_interaction(drugs[x], drugs[y], severity=severity, source=source)

    patient = Patient.objects.create(owner=doctor, patient_code=f"PX-{uuid.uuid4().hex[:8].upper()}")
    medications = [
        Medication.objects.create(patient=patient, raw_text=name, brand_name=name, drug=drugs[key],
                                  resolution_status="resolved")
        for key, name in scenario["entries"]
    ]
    client = auth_client(doctor)

    with mock.patch("apps.analysis.tasks.run_analysis.delay"):
        started = client.post(ANALYSIS_URL, {
            "patient_id": patient.id, "medication_ids": [m.id for m in medications],
            "idempotency_key": f"consist-{uuid.uuid4().hex}",
        }, format="json")
    assert started.status_code == 202, started.content
    run = AnalysisRun.objects.get(pk=started.json()["run_id"])
    assert runner.execute_run(run.id) == "completed", AnalysisRun.objects.get(pk=run.id).model_info
    run.refresh_from_db()

    counter = client.post(COUNTER_URL, {
        "items": [{"drug_id": drugs[key].id, "typed": name, "strength": ""} for key, name in scenario["entries"]],
    }, format="json")
    assert counter.status_code == 200, counter.content
    return run, counter.json()


def _key(a_id, b_id):
    return (min(a_id, b_id), max(a_id, b_id))


@pytest.mark.django_db
@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_counter_and_analysis_agree(name, doctor, auth_client):
    run, body = _both(doctor, auth_client, SCENARIOS[name])
    findings = {_key(f.drug_a_id, f.drug_b_id): f for f in RiskFinding.objects.filter(run=run)}

    with_record = {_key(p["drug_a"]["id"], p["drug_b"]["id"]): p for p in body["pairs"]}
    without_record = {_key(p["drug_a"]["id"], p["drug_b"]["id"]) for p in body["no_record"]}

    # 1. the same pairs were looked at, and each pair is in exactly one of the counter's two lists
    assert not (set(with_record) & without_record)
    assert set(findings) == set(with_record) | without_record
    assert body["n_pairs_checked"] == len(findings)

    # 2. same severity where a record exists (and the same "sources disagree" flag, which the counter shows)
    for key, pair in with_record.items():
        assert findings[key].severity == pair["severity"], (name, key)
    # 3. no record -> never a severity in the analysis either: "unknown", not "safe"
    for key in without_record:
        assert findings[key].severity == "unknown", (name, key)

    # 4. same duplicate groups: the same generic drug and the same number of entries
    from_analysis = sorted((g["drug_id"], g["count"]) for g in results.duplicate_groups(run))
    from_counter = sorted((g["drug_id"], g["count"]) for g in body["duplicates"])
    assert from_analysis == from_counter

    # 5. same overall level (the counter's None = "no record found" is the analysis level "unknown")
    assert (body["max_severity"] or "unknown") == family.run_level(run)


@pytest.mark.django_db
def test_disagreeing_sources_show_the_higher_severity_in_both(doctor, auth_client):
    run, body = _both(doctor, auth_client, SCENARIOS["two_sources_disagree"])
    [pair] = body["pairs"]
    assert pair["severity"] == "major" and pair["severity_conflict"] is True
    assert RiskFinding.objects.get(run=run, severity="major")


@pytest.mark.django_db
def test_neither_path_ever_calls_a_pair_safe(doctor, auth_client):
    run, body = _both(doctor, auth_client, SCENARIOS["no_record_for_any_pair"])
    assert body["max_severity"] is None and body["pairs"] == []
    assert {f.severity for f in RiskFinding.objects.filter(run=run)} == {"unknown"}
    assert "safe" not in {p["severity"] for p in body["pairs"]}
