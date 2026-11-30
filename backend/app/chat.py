"""Streaming conversation with the companion. No tools yet: it only talks."""
from __future__ import annotations

import json
from typing import Iterator

import httpx

from app.config import Settings
from app.engine.errors import StepError
from app.nodes.ai import URL as ANTHROPIC_URL, VERSION as ANTHROPIC_VERSION, _raise_for, _raise_for_openai
from app.prompt import assemble, lint_novice, retry_note

MAX_HISTORY = 20
MAX_MESSAGE_CHARS = 4000
FALLBACK = ("I want to explain this in plain words, but I got tangled up. "
            "Could you ask me again in a slightly different way?")


def _sse_lines(r: httpx.Response) -> Iterator[dict]:
    for line in r.iter_lines():
        if line.startswith("data:"):
            data = line[5:].strip()
            if data == "[DONE]":
                return
            try:
                yield json.loads(data)
            except ValueError:
                continue


def stream_openai(http: httpx.Client, cfg: Settings, model: str, system: str, messages: list[dict]) -> Iterator[str]:
    if not cfg.nvidia_api_key:
        raise StepError("nvidia.no_key", "permission", "NVIDIA_API_KEY is not set in .env, so the companion cannot answer.")
    body = {"model": model, "stream": True, "temperature": 0.6, "max_tokens": 600,
            "messages": [{"role": "system", "content": system}, *messages]}
    try:
        with http.stream("POST", f"{cfg.nvidia_base_url.rstrip('/')}/chat/completions",
                         headers={"Authorization": f"Bearer {cfg.nvidia_api_key}"}, json=body) as r:
            if r.status_code >= 400:
                r.read()
                _raise_for_openai(r, "nvidia", "NVIDIA_API_KEY", "NVIDIA_CHAT_MODEL")
            for ev in _sse_lines(r):
                try:
                    delta = ev["choices"][0].get("delta", {}).get("content")
                except (KeyError, IndexError, TypeError):
                    continue
                if delta:
                    yield delta
    except httpx.TransportError as exc:
        raise StepError("network.unreachable", "transient", "Could not reach NVIDIA", raw={"type": type(exc).__name__}) from None


def stream_anthropic(http: httpx.Client, cfg: Settings, model: str, system: str, messages: list[dict]) -> Iterator[str]:
    if not cfg.anthropic_api_key:
        raise StepError("anthropic.no_key", "permission", "ANTHROPIC_API_KEY is not set in .env, so the companion cannot answer.")
    body = {"model": model, "max_tokens": 600, "stream": True, "system": system, "messages": messages}
    try:
        with http.stream("POST", ANTHROPIC_URL, headers={"x-api-key": cfg.anthropic_api_key, "anthropic-version": ANTHROPIC_VERSION},
                         json=body) as r:
            if r.status_code >= 400:
                r.read()
                _raise_for(r)
            for ev in _sse_lines(r):
                if ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
                    if ev["delta"].get("text"):
                        yield ev["delta"]["text"]
    except httpx.TransportError as exc:
        raise StepError("network.unreachable", "transient", "Could not reach Anthropic", raw={"type": type(exc).__name__}) from None


def provider_stream(http: httpx.Client, cfg: Settings, system: str, messages: list[dict]) -> tuple[str, Iterator[str]]:
    if cfg.ai_provider == "nvidia":
        model = cfg.nvidia_chat_model or cfg.nvidia_model
        return model, stream_openai(http, cfg, model, system, messages)
    if cfg.ai_provider == "anthropic":
        return cfg.anthropic_model, stream_anthropic(http, cfg, cfg.anthropic_model, system, messages)
    raise StepError("ai.bad_provider", "permission", f"AI_PROVIDER must be anthropic or nvidia, not '{cfg.ai_provider}'.")


def _chunks(text: str, size: int = 24) -> Iterator[str]:
    for i in range(0, len(text), size):
        yield text[i:i + size]


def converse(http: httpx.Client, cfg: Settings, companion: dict, profile: dict, history: list[dict], user_text: str) -> Iterator[dict]:
    """Yields events: state, token, done. Raises StepError on provider trouble.

    Novice users get the whole reply buffered and linted before anything is shown, so a banned word is never on screen.
    Everyone else sees tokens as they arrive."""
    system = assemble(companion, profile).text
    messages = [*history[-MAX_HISTORY:], {"role": "user", "content": user_text}]
    yield {"event": "state", "data": {"state": "thinking"}}
    novice = profile["tech_level_effective"] == "novice"
    model, stream = provider_stream(http, cfg, system, messages)
    hits: list[str] = []
    if not novice:
        parts = []
        for piece in stream:
            parts.append(piece)
            yield {"event": "token", "data": {"text": piece}}
        text = "".join(parts)
    else:
        text = "".join(stream)
        hits = lint_novice(text, profile["known_terms"])
        if hits:
            _, again = provider_stream(http, cfg, system + "\n\n" + retry_note(hits), messages)
            text = "".join(again)
            hits = lint_novice(text, profile["known_terms"])
            if hits:
                text, hits = FALLBACK, []
        for piece in _chunks(text):
            yield {"event": "token", "data": {"text": piece}}
    yield {"event": "done", "data": {"state": "idle", "text": text, "model": model}}
