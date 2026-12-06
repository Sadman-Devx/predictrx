"""Roadmap #1: GET /api/eval/summary/ is public, read-only and never shows per-case data."""
import json

import pytest

from apps.evaluation.models import EvalRun

SUMMARY = "/api/eval/summary/"
DASHBOARD = "/api/eval/dashboard/"


def _completed(split, **metrics):
    return EvalRun.objects.create(
        kind="pairs", split=split, status="completed", n_cases=2,
        metrics={"negatives": 0, "positives": 2, **metrics}, config={},
    )


@pytest.mark.django_db
class TestPublicEvalSummary:
    def test_open_to_anonymous_callers_and_empty_before_any_run(self, api_client):
        response = api_client.get(SUMMARY)
        assert response.status_code == 200
        body = response.json()
        assert body["pairs"] == {"dev": None, "test": None}
        assert {"generated_at", "set", "guardrail_audit"} <= set(body)

    def test_a_stale_token_header_does_not_cause_a_401(self, api_client):
        api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
        assert api_client.get(SUMMARY).status_code == 200

    def test_dev_run_is_summarised_without_its_per_case_table(self, api_client):
        _completed("dev", case_results=[{"drug_a": "secret-a", "drug_b": "secret-b", "outcome": "match"}])
        body = api_client.get(SUMMARY).json()
        dev = body["pairs"]["dev"]
        assert dev is not None and dev["n_cases"] == 2
        assert "cases" not in dev and dev["cases_hidden"] is True
        assert "secret-a" not in json.dumps(body) and "case_results" not in json.dumps(body)

    def test_test_run_is_summarised_and_marked_hidden(self, api_client):
        _completed("test")
        test = api_client.get(SUMMARY).json()["pairs"]["test"]
        assert test is not None and test["cases_hidden"] is True and "cases" not in test

    def test_no_run_history_is_exposed(self, api_client):
        _completed("dev")
        assert "history" not in api_client.get(SUMMARY).json()

    def test_it_is_read_only(self, api_client):
        assert api_client.post(SUMMARY, {}, format="json").status_code == 405

    def test_admin_dashboard_is_still_admin_only(self, api_client):
        assert api_client.get(DASHBOARD).status_code == 401
