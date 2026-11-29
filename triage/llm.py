"""Tiny client for a local Ollama server (chat + embeddings). No API key, no cost."""

import json

import httpx
import numpy as np

from . import config

_client = httpx.Client(timeout=300)


def chat(system: str, user: str, json_mode: bool = False, temperature: float = 0.0,
         max_tokens: int = 300) -> str:
    body = {
        "model": config.CHAT_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "stream": False,
        "options": {"temperature": temperature, "num_predict": max_tokens, "seed": config.SEED},
    }
    if json_mode:
        body["format"] = "json"
    r = _client.post(f"{config.OLLAMA_URL}/api/chat", json=body)
    r.raise_for_status()
    return r.json()["message"]["content"]


def chat_json(system: str, user: str, max_tokens: int = 200) -> dict:
    raw = chat(system, user, json_mode=True, max_tokens=max_tokens)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"_parse_error": raw}


def embed(texts: list[str], prefix: str, batch: int = 64) -> np.ndarray:
    """nomic-embed-text expects a task prefix: 'search_query: ' or 'search_document: '."""
    out = []
    for i in range(0, len(texts), batch):
        chunk = [prefix + t for t in texts[i:i + batch]]
        r = _client.post(f"{config.OLLAMA_URL}/api/embed", json={"model": config.EMBED_MODEL, "input": chunk})
        r.raise_for_status()
        out.append(np.asarray(r.json()["embeddings"], dtype=np.float32))
    v = np.vstack(out)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def is_up() -> bool:
    try:
        return _client.get(f"{config.OLLAMA_URL}/api/tags", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False
