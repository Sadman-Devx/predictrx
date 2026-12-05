"""LLM router: cloud model for vision/reasoning, local Ollama for sensitive text.

Rules (docs/rule.md):
  * no keys or model names in code: everything comes from settings / environment;
  * sensitive free text NEVER goes to the cloud: `complete(..., sensitive=True)` is local-only and raises
    LLMNotConfigured when Ollama is not set up (it does not fall back to the cloud);
  * everything that does go to the cloud is PII-redacted here again, at the door, whatever the caller did;
  * a non-sensitive call may fall back to the local model when the cloud model is not configured
    (LLM_FALLBACK_TO_LOCAL, default true). Local is always acceptable for privacy; it is just slower/weaker.

Settings / env (all optional except the model names you actually use):
    ANTHROPIC_API_KEY, CLOUD_LLM_MODEL      cloud model
    OLLAMA_BASE_URL, LOCAL_LLM_MODEL        local model (`ollama pull <model>` first)
    LOCAL_LLM_TIMEOUT / CLOUD_LLM_TIMEOUT   seconds (defaults 120 / 60)
    LLM_FALLBACK_TO_LOCAL                   true (default) | false
    SCAN_VISION_LOCAL                       true -> prescription images go to the LOCAL vision model only (never the cloud)
    LLM_PRICING_JSON                        optional {"<model>": {"input": usd_per_1M, "output": usd_per_1M}} for cost tracking

Usage tracking (ai/llm/usage.py): every provider call reports its token counts to the open `usage_scope()`, if any.
It changes no return value and no signature, and it is a no-op when nobody is collecting.
"""
import base64
import logging
from typing import NamedTuple

from django.conf import settings

from ..config import setting
from ..guardrails.pii import redact
from .usage import record as _record_usage

logger = logging.getLogger(__name__)


class LLMNotConfigured(RuntimeError):
    pass


def _anthropic_usage(msg) -> tuple:
    usage = getattr(msg, "usage", None)
    return getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None)


def _ollama_usage(data) -> tuple:
    data = data if isinstance(data, dict) else {}
    return data.get("prompt_eval_count"), data.get("eval_count")


def _gemini_usage(payload) -> tuple:
    meta = (payload or {}).get("usageMetadata") if isinstance(payload, dict) else None
    meta = meta if isinstance(meta, dict) else {}
    out = meta.get("candidatesTokenCount")
    thoughts = meta.get("thoughtsTokenCount")  # billed as output by Gemini
    if isinstance(thoughts, (int, float)) and not isinstance(thoughts, bool):
        out = (out if isinstance(out, (int, float)) and not isinstance(out, bool) else 0) + thoughts
    return meta.get("promptTokenCount"), out


def is_cloud_configured() -> bool:
    return bool(getattr(settings, "ANTHROPIC_API_KEY", "") and getattr(settings, "CLOUD_LLM_MODEL", ""))


def is_local_configured() -> bool:
    return bool(getattr(settings, "LOCAL_LLM_MODEL", ""))


def llm_status() -> dict:
    """What is configured, without any key or model name (safe to log or show in a health check)."""
    return {"cloud_configured": is_cloud_configured(), "local_configured": is_local_configured(),
            "fallback_to_local": bool(setting("LLM_FALLBACK_TO_LOCAL", True))}


def cloud_complete(prompt: str, *, system: str = "", max_tokens: int = 1000) -> str:
    if not is_cloud_configured():
        raise LLMNotConfigured("Set ANTHROPIC_API_KEY and CLOUD_LLM_MODEL in .env")
    import anthropic

    safe_prompt = redact(prompt)
    safe_system = redact(system or "You are a careful clinical decision-support assistant. Cite sources. Never give dosing.")
    if safe_prompt.counts:
        logger.info("PII redacted before the cloud call: %s", safe_prompt.counts)  # label -> count only, never text

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=float(setting("CLOUD_LLM_TIMEOUT", 60.0)))
    msg = client.messages.create(
        model=settings.CLOUD_LLM_MODEL,
        max_tokens=max_tokens,
        system=safe_system.text,
        messages=[{"role": "user", "content": safe_prompt.text}],
    )
    _record_usage("cloud", settings.CLOUD_LLM_MODEL, *_anthropic_usage(msg))
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def local_complete(prompt: str, *, system: str = "", max_tokens: int | None = None) -> str:
    """Ollama on this machine/network. Temperature 0: the same input gives (nearly) the same output."""
    if not is_local_configured():
        raise LLMNotConfigured("Set LOCAL_LLM_MODEL in .env (and `ollama pull` it)")
    import httpx

    options: dict = {"temperature": 0}
    if max_tokens:
        options["num_predict"] = int(max_tokens)
    r = httpx.post(
        f"{str(settings.OLLAMA_BASE_URL).rstrip('/')}/api/generate",
        json={"model": settings.LOCAL_LLM_MODEL, "prompt": prompt, "system": system, "stream": False,
              "options": options},
        timeout=float(setting("LOCAL_LLM_TIMEOUT", 120.0)),
    )
    r.raise_for_status()
    data = r.json()
    _record_usage("local", settings.LOCAL_LLM_MODEL, *_ollama_usage(data))
    return data.get("response", "")


class VisionReply(NamedTuple):
    text: str
    provider: str  # "cloud" | "local"
    model: str  # model name taken from settings (never hard-coded), kept for the "AI tools used" documentation


def _cloud_vision(prompt: str, image: bytes, media_type: str, system: str, max_tokens: int) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=float(setting("CLOUD_LLM_TIMEOUT", 60.0)))
    msg = client.messages.create(
        model=settings.CLOUD_LLM_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                             "data": base64.b64encode(image).decode("ascii")}},
                {"type": "text", "text": prompt},
            ],
        }],
    )
    _record_usage("cloud", settings.CLOUD_LLM_MODEL, *_anthropic_usage(msg))
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def _local_vision(prompt: str, image: bytes, system: str, max_tokens: int) -> str:
    """Ollama vision model (e.g. a llava / qwen-vl class model). LOCAL_LLM_MODEL must be a vision-capable model."""
    import httpx

    r = httpx.post(
        f"{str(settings.OLLAMA_BASE_URL).rstrip('/')}/api/generate",
        json={"model": settings.LOCAL_LLM_MODEL, "prompt": prompt, "system": system, "stream": False,
              "think": False,  # thinking models would spend the whole token budget before writing the JSON
              "images": [base64.b64encode(image).decode("ascii")],
              "options": {"temperature": 0, "num_predict": int(max_tokens)}},
        timeout=float(setting("LOCAL_LLM_TIMEOUT", 120.0)),
    )
    r.raise_for_status()
    data = r.json()
    _record_usage("local", settings.LOCAL_LLM_MODEL, *_ollama_usage(data))
    return data.get("response", "")


def _gemini_vision(prompt: str, image: bytes, media_type: str, system: str, max_tokens: int) -> tuple[str, str]:
    """Return generated text and the Gemini model that served the request."""
    import time

    import httpx

    model = setting("GEMINI_MODEL", "")
    fallback_model = setting("GEMINI_FALLBACK_MODEL", "")
    if fallback_model and fallback_model == model:
        raise LLMNotConfigured("GEMINI_FALLBACK_MODEL must differ from GEMINI_MODEL")

    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [
            {"inline_data": {"mime_type": media_type, "data": base64.b64encode(image).decode("ascii")}},
            {"text": prompt},
        ]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": int(max_tokens)},
    }
    headers = {"x-goog-api-key": setting("GEMINI_API_KEY", "")}  # header, not URL: keeps the key out of error logs

    retry_delays = (3, 8, 15)
    retryable_statuses = {408, 429, 500, 502, 503, 504}
    failover_statuses = retryable_statuses | {404}
    models = [model] + ([fallback_model] if fallback_model else [])

    for model_index, active_model in enumerate(models):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{active_model}:generateContent"
        attempt_limit = 1 if fallback_model else len(retry_delays) + 1
        for attempt in range(attempt_limit):
            try:
                response = httpx.post(
                    url, headers=headers, json=body, timeout=float(setting("CLOUD_LLM_TIMEOUT", 60.0))
                )
            except httpx.TransportError:
                if model_index == 0 and fallback_model:
                    logger.warning("gemini primary transport failed; switching to fallback model %s", fallback_model)
                    break
                if attempt < attempt_limit - 1:
                    logger.warning("gemini transport failed, retrying in %ss", retry_delays[attempt])
                    time.sleep(retry_delays[attempt])
                    continue
                raise

            if response.status_code in failover_statuses and model_index == 0 and fallback_model:
                logger.warning(
                    "gemini primary returned %s; switching to fallback model %s",
                    response.status_code, fallback_model,
                )
                break
            if response.status_code in retryable_statuses and attempt < attempt_limit - 1:
                logger.warning("gemini returned %s, retrying in %ss", response.status_code, retry_delays[attempt])
                time.sleep(retry_delays[attempt])
                continue

            response.raise_for_status()
            payload = response.json()
            _record_usage("cloud", active_model, *_gemini_usage(payload))
            parts = (payload.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            return "".join(part.get("text", "") for part in parts), active_model

    raise LLMNotConfigured("Gemini request ended without a response")


def vision_complete(prompt: str, *, image: bytes, media_type: str, system: str = "", max_tokens: int = 1500) -> VisionReply:
    """Read an image. The prompt must be static text (no patient data): the image itself cannot be redacted, which is why
    the API only starts a scan after the patient's `analysis` consent (apps/clinical/services.py).

    SCAN_VISION_LOCAL=true keeps the image on this network (local Ollama only, no cloud fallback).
    Otherwise: cloud model if configured, else the local model when LLM_FALLBACK_TO_LOCAL allows it.
    """
    if setting("SCAN_VISION_LOCAL", False):
        if not is_local_configured():
            raise LLMNotConfigured("SCAN_VISION_LOCAL is on but LOCAL_LLM_MODEL is not set")
        return VisionReply(_local_vision(prompt, image, system, max_tokens), "local", settings.LOCAL_LLM_MODEL)

    if setting("GEMINI_API_KEY", "") and setting("GEMINI_MODEL", ""):
        text, model = _gemini_vision(prompt, image, media_type, system, max_tokens)
        return VisionReply(text, "cloud", model)

    if is_cloud_configured():
        return VisionReply(_cloud_vision(prompt, image, media_type, system, max_tokens), "cloud", settings.CLOUD_LLM_MODEL)
    if setting("LLM_FALLBACK_TO_LOCAL", True) and is_local_configured():
        logger.info("cloud vision model not configured; using the local model")
        return VisionReply(_local_vision(prompt, image, system, max_tokens), "local", settings.LOCAL_LLM_MODEL)
    raise LLMNotConfigured("No vision model configured: set CLOUD_LLM_MODEL + ANTHROPIC_API_KEY, or a vision LOCAL_LLM_MODEL")


def complete(prompt: str, *, sensitive: bool, **kw) -> str:
    """Sensitive free text stays local; everything else may use the cloud model (after PII redaction)."""
    if sensitive:
        return local_complete(prompt, **kw)  # never falls back to the cloud
    if is_cloud_configured():
        return cloud_complete(prompt, **kw)
    if setting("LLM_FALLBACK_TO_LOCAL", True) and is_local_configured():
        logger.info("cloud model not configured; using the local model")
        return local_complete(prompt, **kw)
    raise LLMNotConfigured("No model configured: set CLOUD_LLM_MODEL + ANTHROPIC_API_KEY, or LOCAL_LLM_MODEL")