"""Optional local Ollama adapter; disabled unless explicitly configured."""
from __future__ import annotations

import asyncio
import json
import os
from urllib.error import URLError, HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from typing import Any


def _configuration() -> tuple[str, str, str] | None:
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if not provider:
        return None
    if provider != "ollama":
        return ("unsupported", "", "")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "").strip()
    parsed = urlparse(base_url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.username or parsed.password:
        return ("invalid_url", base_url, model)
    return (base_url, model, provider)


def get_llm_status(timeout: float = 1.0) -> dict[str, Any]:
    config = _configuration()
    if config is None:
        return {"status": "not_configured", "provider": None, "model": None}
    base_url, model, provider = config
    if base_url == "unsupported":
        return {"status": "unsupported_provider", "provider": provider, "model": None}
    if base_url == "invalid_url":
        return {"status": "invalid_configuration", "provider": "ollama", "model": model or None,
                "message": "OLLAMA_BASE_URL must use local loopback HTTP."}
    if not model:
        return {"status": "model_required", "provider": "ollama", "model": None,
                "message": "Set OLLAMA_MODEL to an installed local model name."}
    try:
        request = Request(base_url + "/api/tags", headers={"Accept": "application/json"})
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        available = {
            str(item.get("name", "")).strip()
            for item in payload.get("models", [])
            if isinstance(item, dict)
        }
        if model not in available:
            return {"status": "model_missing", "provider": "ollama", "model": model,
                    "available_models": sorted(available)}
        return {"status": "connected", "provider": "ollama", "model": model,
                "endpoint": "local loopback"}
    except (OSError, ValueError, TypeError, json.JSONDecodeError, URLError, HTTPError) as exc:
        return {"status": "not_connected", "provider": "ollama", "model": model,
                "message": str(exc)}


def _generate_sync(question: str, context: dict[str, Any], timeout: float) -> dict[str, Any] | None:
    status = get_llm_status(timeout=min(timeout, 2.0))
    if status.get("status") != "connected":
        return None
    config = _configuration()
    if config is None:
        return None
    base_url, model, _ = config
    system_prompt = (
        "You are a cautious market-research explainer for a read-only trading dashboard. "
        "Use only the supplied JSON context. Never invent prices, events, account values, "
        "indicators or trade outcomes. If information is missing, say it is unavailable. "
        "Explain the deterministic rule-based assessment; do not claim a checklist score is "
        "a probability. Do not instruct the user to buy or sell, promise returns, or imply "
        "you can place orders. Mention that broker execution is disabled."
    )
    body = json.dumps({
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "Question: " + question + "\nVerified context JSON: " + json.dumps(context, ensure_ascii=False)},
        ],
        "options": {"temperature": 0.1, "num_predict": 450},
    }).encode("utf-8")
    request = Request(
        base_url + "/api/chat",
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        answer = str((payload.get("message") or {}).get("content", "")).strip()
        if not answer:
            return None
        return {
            "response": answer[:6000],
            "mode": "local_ollama_assisted_context",
            "provider": "ollama",
            "model": model,
            "limitations": [
                "Local language-model output can be inaccurate; verify every value against MT5 and recorded data.",
                "The model is not a calibrated prediction system and cannot establish trading profitability.",
                "Broker execution is disabled.",
            ],
            "broker_execution": {"enabled": False, "orders_enabled": False, "mode": "signal_only"},
        }
    except (OSError, ValueError, TypeError, json.JSONDecodeError, URLError, HTTPError):
        return None


async def generate_llm_answer(
    question: str,
    context: dict[str, Any],
    timeout: float = 25.0,
) -> dict[str, Any] | None:
    """Run the optional local model off the event loop; return None on any provider failure."""
    return await asyncio.to_thread(_generate_sync, question, context, timeout)
