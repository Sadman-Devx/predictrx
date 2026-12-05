"""Roadmap #1 / #8: scan-reading metrics. Pure: no database, no model call."""
import pytest

from apps.evaluation import metrics


def case(expected, predicted, legibility="clear", failure=""):
    return {"expected": expected, "predicted": predicted, "legibility": legibility, "failure": failure}


def test_name_key_drops_form_words_and_strength():
    assert metrics.scan_name_key("Tab. Napa 500mg") == "napa"
    assert metrics.scan_name_key("  NAPA  ") == "napa"
    assert metrics.scan_name_key(None) == ""


def test_name_error_rate():
    assert metrics.name_error_rate("napa", ["napa"]) == 0.0
    assert metrics.name_error_rate("napa", ["nepa"]) == pytest.approx(0.25)
    assert metrics.name_error_rate("napa", []) == 1.0
    assert metrics.name_error_rate("ace", ["something very different"]) == 1.0  # capped
    assert metrics.name_error_rate("napa", ["xxxx", "napo"]) == pytest.approx(0.25)  # closest candidate wins
    with pytest.raises(ValueError):
        metrics.name_error_rate("", ["x"])


def test_counts_recall_precision_and_exact():
    result = metrics.scan_metrics([
        case(["Napa", "Seclo"], ["Napa", "Seclo"]),          # exact
        case(["Napa", "Seclo"], ["Tab. Napa 500", "Ace"]),   # tp1 fp1 fn1
    ])
    o = result["overall"]
    assert o["counts"] == {"tp": 3, "fp": 1, "fn": 1}
    assert o["recall"]["value"] == 0.75 and o["precision"]["value"] == 0.75
    assert o["case_exact"]["k"] == 1 and o["case_exact"]["n"] == 2
    assert o["recall"]["ci95"] is not None
    assert o["n_medicines"] == 4


def test_failed_scan_counts_as_all_missed_and_is_reported_by_code():
    result = metrics.scan_metrics([case(["Napa"], None, failure="no_medications_found"), case(["Seclo"], ["Seclo"])])
    o = result["overall"]
    assert o["scan_failed"]["k"] == 1 and o["scan_failed"]["n"] == 2
    assert o["counts"] == {"tp": 1, "fp": 0, "fn": 1}
    assert result["failures_by_code"] == {"no_medications_found": 1}


def test_an_empty_list_is_not_the_same_as_a_failed_scan():
    result = metrics.scan_metrics([case(["Napa"], [])])
    assert result["overall"]["scan_failed"]["k"] == 0
    assert result["overall"]["counts"]["fn"] == 1


def test_slices_by_legibility_in_a_fixed_order():
    result = metrics.scan_metrics([
        case(["Napa"], ["Napa"], "poor"),
        case(["Napa"], ["Napa"], "clear"),
        case(["Napa"], [], "poor"),
        case(["Napa"], ["Napa"], ""),
        case(["Napa"], ["Napa"], "excellent"),
    ])
    assert list(result["by_legibility"]) == ["clear", "poor", "unknown"]
    assert result["by_legibility"]["poor"]["n_cases"] == 2
    assert result["by_legibility"]["poor"]["recall"]["value"] == 0.5
    assert result["by_legibility"]["unknown"]["n_cases"] == 2
    assert result["n_cases"] == 5


def test_duplicate_names_in_one_image_count_once():
    result = metrics.scan_metrics([case(["Napa", "napa 500"], ["NAPA"])])
    assert result["overall"]["counts"] == {"tp": 1, "fp": 0, "fn": 0}


def test_one_returned_name_answers_only_one_expected_name():
    assert metrics.name_errors({"napa", "napo"}, {"napa"}) == [0.0, 1.0]  # sorted: napa answered, napo unanswered (not a near-match)
    assert metrics.name_errors({"napa"}, set()) == [1.0]
    assert metrics.name_errors({"napa", "seclo"}, {"seclo", "napa"}) == [0.0, 0.0]


def test_name_error_is_averaged_over_labelled_names():
    result = metrics.scan_metrics([case(["napa", "seclo"], ["nepa"])])
    ner = result["overall"]["name_error_rate"]
    assert ner["n"] == 2 and ner["mean"] == pytest.approx((0.25 + 1.0) / 2, abs=1e-4)


def test_empty_input_is_not_measurable_not_zero():
    result = metrics.scan_metrics([])
    assert result["n_cases"] == 0 and result["by_legibility"] == {}
    assert result["overall"]["recall"]["value"] is None and result["overall"]["recall"]["ci95"] is None
    assert result["overall"]["name_error_rate"]["mean"] is None


def test_a_case_without_expected_medicines_is_rejected():
    with pytest.raises(ValueError):
        metrics.scan_metrics([case([], ["Napa"])])
    with pytest.raises(ValueError):
        metrics.scan_metrics([case(["500 mg"], ["Napa"])])  # a strength is not a medicine


def test_report_lines_mention_n_and_the_interval():
    text = "\n".join(metrics.format_scan_report(metrics.scan_metrics([case(["Napa"], ["Napa"], "poor")])))
    assert "poor" in text and "95% CI" in text and "n=1 images" in text
    empty = "\n".join(metrics.format_scan_report(metrics.scan_metrics([])))
    assert "not measurable" in empty


def test_existing_metrics_are_untouched():
    assert metrics.wilson(0, 0) is None
    assert metrics.detection_metrics([("major", "major")])["tp"] == 1


# ---- retry helper: a provider outage is not a reading error ----------------------------------------------------------
import httpx  # noqa: E402

from apps.evaluation.retry import ProviderUnavailable, call_with_retry, is_transient  # noqa: E402


def _status_error(code):
    request = httpx.Request("POST", "https://example.test")
    return httpx.HTTPStatusError("x", request=request, response=httpx.Response(code, request=request))


def test_transient_classification():
    assert is_transient(_status_error(503)) == "http 503"
    assert is_transient(_status_error(429)) == "http 429"
    assert is_transient(httpx.ReadTimeout("slow")) == "ReadTimeout"
    assert is_transient(_status_error(400)) is None
    assert is_transient(ValueError("x")) is None


def test_retry_recovers_after_a_transient_error():
    calls, waits = [], []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise _status_error(503)
        return "ok"

    assert call_with_retry(flaky, delays=(1, 2, 3), sleep=waits.append) == "ok"
    assert waits == [1, 2]


def test_retry_gives_up_as_provider_unavailable():
    waits = []
    with pytest.raises(ProviderUnavailable) as err:
        call_with_retry(lambda: (_ for _ in ()).throw(_status_error(503)), delays=(1, 2), sleep=waits.append)
    assert err.value.reason == "http 503" and waits == [1, 2]


def test_non_transient_errors_are_not_retried():
    calls = []

    def bad():
        calls.append(1)
        raise ValueError("not a provider problem")

    with pytest.raises(ValueError):
        call_with_retry(bad, delays=(1, 2), sleep=lambda s: None)
    assert len(calls) == 1