"""LLM token / cost capture (roadmap task #5). Pure Python: no database, no network.

How it works
  * `ai/llm/router.py` calls `record(...)` after every provider call (Anthropic, Gemini, Ollama).
  * `record` does nothing unless a `usage_scope()` is open, so existing callers and tests are unaffected.
  * `ai/agents/common.traced()` opens one scope per agent and appends ONE entry to that agent's `tool_calls`
    (a JSON list that already exists on `AgentTrace`: no migration):

        {"tool": "llm_usage", "calls": 2, "input_tokens": 812, "output_tokens": 240,
         "cost_usd": 0.00123, "unpriced_calls": 0, "models": ["cloud:<model>"]}

  * Scopes nest: an inner scope hands its calls to the outer one when it closes, so a management command can wrap
    a whole run and still see every call.

Prices (docs/rule.md: no model names or numbers in code)
  `LLM_PRICING_JSON` in .env, USD per 1M tokens, keyed by the exact model name the provider reports:

      LLM_PRICING_JSON={"<model-name>": {"input": 0.0, "output": 0.0}}

  A model with no price gives `cost_usd = null` for that call. A number is never guessed.
  Calls served by the local Ollama model are reported with cost 0.0: there is no per-token bill (the machine's own
  power and hardware are not counted).
"""
from __future__ import annotations

import contextvars
import json
import logging
import threading
from contextlib import contextmanager
from typing import Any, Optional

from ..config import setting

logger = logging.getLogger(__name__)

TOOL_NAME = "llm_usage"
_CURRENT: contextvars.ContextVar[Optional["UsageTracker"]] = contextvars.ContextVar("predictrx_llm_usage", default=None)


def _as_count(value: Any) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, int(value))


def load_pricing() -> dict:
    """{model: {"input": usd_per_1M, "output": usd_per_1M}} from LLM_PRICING_JSON. Bad input -> {} (never raises)."""
    raw = setting("LLM_PRICING_JSON", "")
    if isinstance(raw, str):
        raw = raw.strip()
        if not raw:
            return {}
        try:
            raw = json.loads(raw)
        except ValueError:
            logger.warning("LLM_PRICING_JSON is not valid JSON; costs will be reported as unknown")
            return {}
    prices: dict = {}
    if isinstance(raw, dict):
        for model, entry in raw.items():
            if not isinstance(entry, dict):
                continue
            try:
                prices[str(model)] = {"input": float(entry["input"]), "output": float(entry["output"])}
            except (KeyError, TypeError, ValueError):
                continue
    return prices


def estimate_cost(provider: str, model: str, input_tokens: Optional[int], output_tokens: Optional[int],
                  prices: Optional[dict] = None) -> Optional[float]:
    """USD for one call, or None when it cannot be priced honestly."""
    if provider == "local":
        return 0.0
    if input_tokens is None and output_tokens is None:
        return None
    prices = load_pricing() if prices is None else prices
    price = prices.get(model)
    if price is None:
        return None
    return ((input_tokens or 0) * price["input"] + (output_tokens or 0) * price["output"]) / 1_000_000


class UsageTracker:
    """Collects the LLM calls of one scope. Thread-safe (a pipeline step may call from a worker thread)."""

    def __init__(self) -> None:
        self._calls: list = []
        self._lock = threading.Lock()

    def add(self, provider: str, model: str, input_tokens: Optional[int], output_tokens: Optional[int]) -> None:
        with self._lock:
            self._calls.append({"provider": str(provider or ""), "model": str(model or ""),
                                "input_tokens": _as_count(input_tokens), "output_tokens": _as_count(output_tokens)})

    def extend(self, calls: list) -> None:
        with self._lock:
            self._calls.extend(calls)

    @property
    def calls(self) -> list:
        with self._lock:
            return list(self._calls)

    def __len__(self) -> int:
        return len(self.calls)

    def summary(self) -> Optional[dict]:
        """One JSON-safe dict for `AgentTrace.tool_calls`, or None when no call was recorded."""
        calls = self.calls
        if not calls:
            return None
        prices = load_pricing()
        costs = [estimate_cost(c["provider"], c["model"], c["input_tokens"], c["output_tokens"], prices) for c in calls]
        priced = [c for c in costs if c is not None]
        return {
            "tool": TOOL_NAME,
            "calls": len(calls),
            "input_tokens": sum(c["input_tokens"] or 0 for c in calls),
            "output_tokens": sum(c["output_tokens"] or 0 for c in calls),
            "calls_without_token_counts": sum(1 for c in calls if c["input_tokens"] is None and c["output_tokens"] is None),
            "cost_usd": round(sum(priced), 6) if priced else None,  # None, not 0: "unknown" is not "free"
            "unpriced_calls": len(costs) - len(priced),
            "models": sorted({f"{c['provider']}:{c['model']}" for c in calls if c["model"]}),
        }


@contextmanager
def usage_scope():
    """Collect every router call made inside the `with` block (same thread / context)."""
    parent = _CURRENT.get()
    tracker = UsageTracker()
    token = _CURRENT.set(tracker)
    try:
        yield tracker
    finally:
        _CURRENT.reset(token)
        if parent is not None:
            parent.extend(tracker.calls)


def record(provider: str, model: str, input_tokens: Any = None, output_tokens: Any = None) -> None:
    """Called by the router after a provider call. A no-op when nobody is collecting. Never raises."""
    tracker = _CURRENT.get()
    if tracker is None:
        return
    try:
        tracker.add(provider, model, _as_count(input_tokens), _as_count(output_tokens))
    except Exception:  # noqa: BLE001 — accounting must never break a clinical call
        logger.warning("could not record LLM usage")