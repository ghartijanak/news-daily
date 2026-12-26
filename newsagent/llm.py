"""Minimal Ollama client (local install or Ollama Cloud). Everything degrades gracefully if Ollama is absent."""
from __future__ import annotations

import json
import logging

import requests

from .config import LLM_TIMEOUT, OLLAMA_API_KEY, OLLAMA_IS_REMOTE, OLLAMA_MODEL, OLLAMA_URL

log = logging.getLogger(__name__)

_HEADERS = {"Authorization": f"Bearer {OLLAMA_API_KEY}"} if OLLAMA_API_KEY else {}


def available_model() -> str | None:
    """Return the model to use, or None if Ollama isn't running / has no models.

    Uses OLLAMA_MODEL if it is pulled, otherwise the first installed model.
    """
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", headers=_HEADERS, timeout=10 if OLLAMA_IS_REMOTE else 3)
        r.raise_for_status()
        models = [m["name"] for m in r.json().get("models", [])]
        if OLLAMA_IS_REMOTE:  # the cloud model list is public, so check the API key separately
            requests.get(f"{OLLAMA_URL}/api/usage", params={"range": "24h"}, headers=_HEADERS, timeout=10).raise_for_status()
    except (requests.RequestException, ValueError):
        log.warning("Ollama not reachable at %s (or API key rejected)", OLLAMA_URL)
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
        body = {
            "model": model,
            "stream": False,
            "options": {"temperature": 0.2, "num_ctx": 4096},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if not OLLAMA_IS_REMOTE:  # Ollama Cloud models don't support structured output
            body["format"] = "json"
        r = requests.post(f"{OLLAMA_URL}/api/chat", json=body, headers=_HEADERS, timeout=LLM_TIMEOUT)
        r.raise_for_status()
        return _parse_json(r.json()["message"]["content"])
    except (requests.RequestException, ValueError, KeyError) as exc:
        log.warning("LLM call failed: %s", exc)
        return None


def _parse_json(text: str) -> dict:
    """Parse a JSON object, tolerating code fences or chatter around it."""
    try:
        out = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        out = json.loads(text[start : end + 1])
    if not isinstance(out, dict):
        raise ValueError("model reply is not a JSON object")
    return out
