"""Minimal Ollama client (local LLM). Everything degrades gracefully if Ollama is absent."""
from __future__ import annotations

import json
import logging

import requests

from .config import LLM_TIMEOUT, OLLAMA_MODEL, OLLAMA_URL

log = logging.getLogger(__name__)


def available_model() -> str | None:
    """Return the model to use, or None if Ollama isn't running / has no models.

    Uses OLLAMA_MODEL if it is pulled, otherwise the first installed model.
    """
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        r.raise_for_status()
        models = [m["name"] for m in r.json().get("models", [])]
    except (requests.RequestException, ValueError):
        return None
    if not models:
        return None
    for name in models:
        if name == OLLAMA_MODEL or name.split(":")[0] == OLLAMA_MODEL.split(":")[0]:
            return name
    return models[0]


def chat_json(model: str, system: str, user: str, retries: int = 1) -> dict | None:
    """Ask the model for a JSON object. Returns None on any failure (after `retries` retries)."""
    for _ in range(retries + 1):
        out = _chat_json_once(model, system, user)
        if out is not None:
            return out
    return None


def _chat_json_once(model: str, system: str, user: str) -> dict | None:
    try:
        r = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": model,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.2, "num_ctx": 4096},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
            timeout=LLM_TIMEOUT,
        )
        r.raise_for_status()
        return json.loads(r.json()["message"]["content"])
    except (requests.RequestException, ValueError, KeyError) as exc:
        log.warning("LLM call failed: %s", exc)
        return None
