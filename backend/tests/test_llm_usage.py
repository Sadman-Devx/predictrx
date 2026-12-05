"""Roadmap #5: LLM usage / cost capture. Pure: no database, no network (httpx is faked)."""
import httpx
import pytest

from ai.agents.common import traced
from ai.llm import router, usage


@pytest.fixture(autouse=True)
def no_prices(monkeypatch):
    monkeypatch.setattr(usage, "load_pricing", lambda: {})


# ---- tracker ---------------------------------------------------------------------------------------------------
def test_record_without_a_scope_is_a_noop():
    usage.record("cloud", "m", 10, 5)  # must not raise


def test_scope_collects_and_summarises():
    with usage.usage_scope() as tracker:
        usage.record("cloud", "m", 10, 5)
        usage.record("cloud", "m", 20, 1)
    s = tracker.summary()
    assert s["tool"] == "llm_usage" and s["calls"] == 2
    assert (s["input_tokens"], s["output_tokens"]) == (30, 6)
    assert s["models"] == ["cloud:m"]


def test_empty_scope_has_no_summary():
    with usage.usage_scope() as tracker:
        pass
    assert tracker.summary() is None


def test_inner_scope_hands_its_calls_to_the_outer_scope():
    with usage.usage_scope() as outer:
        usage.record("cloud", "a", 1, 1)
        with usage.usage_scope() as inner:
            usage.record("cloud", "b", 2, 2)
        assert len(inner) == 1
    assert len(outer) == 2


def test_cost_is_unknown_without_a_price_not_zero():
    with usage.usage_scope() as tracker:
        usage.record("cloud", "unpriced", 1000, 1000)
    s = tracker.summary()
    assert s["cost_usd"] is None and s["unpriced_calls"] == 1


def test_cost_uses_the_configured_price(monkeypatch):
    monkeypatch.setattr(usage, "load_pricing", lambda: {"m": {"input": 3.0, "output": 15.0}})  # test numbers only
    with usage.usage_scope() as tracker:
        usage.record("cloud", "m", 1_000_000, 100_000)
        usage.record("cloud", "other", 5, 5)
    s = tracker.summary()
    assert s["cost_usd"] == pytest.approx(4.5)  # only the priced call is summed
    assert s["unpriced_calls"] == 1


def test_local_model_calls_cost_nothing_per_token():
    with usage.usage_scope() as tracker:
        usage.record("local", "ollama-model", 500, 200)
    assert tracker.summary()["cost_usd"] == 0.0


def test_calls_without_token_counts_are_flagged():
    with usage.usage_scope() as tracker:
        usage.record("cloud", "m", None, None)
    s = tracker.summary()
    assert s["calls_without_token_counts"] == 1 and s["input_tokens"] == 0


def test_garbage_token_values_are_ignored():
    with usage.usage_scope() as tracker:
        usage.record("cloud", "m", "ten", True)
    s = tracker.summary()
    assert (s["input_tokens"], s["output_tokens"]) == (0, 0)


def test_load_pricing_parses_env_json_and_survives_bad_input(monkeypatch):
    monkeypatch.undo()  # use the real load_pricing for this test
    monkeypatch.setattr(usage, "setting", lambda name, default=None: '{"m": {"input": 1, "output": 2}, "bad": 5}')
    assert usage.load_pricing() == {"m": {"input": 1.0, "output": 2.0}}
    monkeypatch.setattr(usage, "setting", lambda name, default=None: "{not json")
    assert usage.load_pricing() == {}
    monkeypatch.setattr(usage, "setting", lambda name, default=None: "")
    assert usage.load_pricing() == {}


# ---- provider usage shapes -------------------------------------------------------------------------------------
def test_anthropic_shape():
    class Usage:
        input_tokens, output_tokens = 12, 7

    class Msg:
        usage = Usage()

    assert router._anthropic_usage(Msg()) == (12, 7)
    assert router._anthropic_usage(object()) == (None, None)


def test_ollama_shape():
    assert router._ollama_usage({"prompt_eval_count": 9, "eval_count": 3}) == (9, 3)
    assert router._ollama_usage({}) == (None, None)
    assert router._ollama_usage(None) == (None, None)


def test_gemini_shape_counts_thinking_tokens_as_output():
    payload = {"usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20, "thoughtsTokenCount": 30}}
    assert router._gemini_usage(payload) == (100, 50)
    assert router._gemini_usage({"usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2}}) == (4, 2)
    assert router._gemini_usage({}) == (None, None)


# ---- router records, return values unchanged ---------------------------------------------------------------------
def _gemini_response(with_usage=True):
    body = {"candidates": [{"content": {"parts": [{"text": "scan result"}]}}]}
    if with_usage:
        body["usageMetadata"] = {"promptTokenCount": 11, "candidatesTokenCount": 4}
    return httpx.Response(200, json=body, request=httpx.Request("POST", "https://generativelanguage.googleapis.com"))


def _configure_gemini(monkeypatch):
    values = {"SCAN_VISION_LOCAL": False, "GEMINI_API_KEY": "k", "GEMINI_MODEL": "gm-primary", "GEMINI_FALLBACK_MODEL": ""}
    monkeypatch.setattr(router, "setting", lambda name, default=None: values.get(name, default))


def test_gemini_call_is_recorded_in_an_open_scope(monkeypatch):
    _configure_gemini(monkeypatch)
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _gemini_response())
    with usage.usage_scope() as tracker:
        reply = router.vision_complete("p", image=b"i", media_type="image/jpeg")
    assert reply.text == "scan result" and reply.model == "gm-primary"  # return value unchanged
    s = tracker.summary()
    assert (s["input_tokens"], s["output_tokens"]) == (11, 4) and s["models"] == ["cloud:gm-primary"]


def test_gemini_call_without_a_scope_still_works(monkeypatch):
    _configure_gemini(monkeypatch)
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _gemini_response(with_usage=False))
    assert router.vision_complete("p", image=b"i", media_type="image/jpeg").text == "scan result"


def test_local_complete_is_recorded(monkeypatch):
    monkeypatch.setattr(router, "is_local_configured", lambda: True)
    monkeypatch.setattr(router.settings, "LOCAL_LLM_MODEL", "local-m", raising=False)
    monkeypatch.setattr(router.settings, "OLLAMA_BASE_URL", "http://ollama", raising=False)
    fake = httpx.Response(200, json={"response": "hi", "prompt_eval_count": 8, "eval_count": 2},
                          request=httpx.Request("POST", "http://ollama/api/generate"))
    monkeypatch.setattr(httpx, "post", lambda url, **kw: fake)
    with usage.usage_scope() as tracker:
        assert router.local_complete("p") == "hi"
    s = tracker.summary()
    assert (s["input_tokens"], s["output_tokens"], s["cost_usd"]) == (8, 2, 0.0)


# ---- traced() writes ONE tool_calls entry only when an LLM was used --------------------------------------------
def test_traced_adds_a_usage_entry_when_an_agent_called_a_model():
    trace = []
    with traced(trace, "advisory", 4, "in") as t:
        usage.record("cloud", "m", 10, 5)
        t["tool_calls"].append({"tool": "llm.polish", "accepted": True})
    entry = trace[0]
    assert [c["tool"] for c in entry["tool_calls"]] == ["llm.polish", "llm_usage"]
    assert entry["tool_calls"][1]["input_tokens"] == 10


def test_traced_leaves_deterministic_agents_untouched():
    trace = []
    with traced(trace, "resolver", 1, "in") as t:
        t["output_summary"] = "done"
    assert trace[0]["tool_calls"] == [] and trace[0]["output_summary"] == "done"


def test_traced_keeps_the_entry_even_if_the_agent_raises():
    trace = []
    with pytest.raises(RuntimeError):
        with traced(trace, "advisory", 4):
            usage.record("cloud", "m", 1, 1)
            raise RuntimeError("boom")
    assert trace[0]["tool_calls"][-1]["tool"] == "llm_usage"


def test_usage_is_per_agent_not_cumulative():
    trace = []
    with traced(trace, "clinical_notes", 2):
        usage.record("local", "m", 5, 5)
    with traced(trace, "advisory", 4):
        usage.record("cloud", "m", 7, 7)
    assert trace[0]["tool_calls"][0]["input_tokens"] == 5
    assert trace[1]["tool_calls"][0]["input_tokens"] == 7