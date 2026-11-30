"""Streaming conversation with the companion. No tools yet: it only talks."""
from __future__ import annotations

import json
import logging
from typing import Iterator

import httpx

from app.config import Settings
from app.engine.errors import StepError
from app.nodes.ai import URL as ANTHROPIC_URL, VERSION as ANTHROPIC_VERSION, _raise_for, _raise_for_openai
from app.prompt import assemble, lint_novice, retry_note

log = logging.getLogger(__name__)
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


def _delta_text(delta: dict) -> str:
    c = delta.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):       # some providers send content as a list of parts
        return "".join(p.get("text", "") for p in c if isinstance(p, dict))
    return ""


def stream_openai(http: httpx.Client, cfg: Settings, model: str, system: str, messages: list[dict], *,
                  base_url: str | None = None, api_key: str | None = None, label: str = "nvidia",
                  key_env: str = "NVIDIA_API_KEY", model_env: str = "NVIDIA_CHAT_MODEL") -> Iterator[str]:
    base_url = base_url or cfg.nvidia_base_url
    api_key = cfg.nvidia_api_key if api_key is None else api_key
    if not api_key:
        raise StepError(f"{label}.no_key", "permission", f"{key_env} is not set in .env, so the companion cannot answer.")
    body = {"model": model, "stream": True, "temperature": 0.6, "max_tokens": cfg.chat_max_tokens,
            "messages": [{"role": "system", "content": system}, *messages]}
    sample: list[str] = []          # first raw events, kept only to explain an empty reply
    got = False
    thought = False                 # the model sent reasoning but no answer text
    try:
        with http.stream("POST", f"{base_url.rstrip('/')}/chat/completions",
                         headers={"Authorization": f"Bearer {api_key}"}, json=body) as r:
            if r.status_code >= 400:
                r.read()
                log.warning("%s answered %s for model %s: %s", label, r.status_code, model, r.text[:500])
                _raise_for_openai(r, label, key_env, model_env)
            if "application/json" in r.headers.get("content-type", ""):     # provider ignored stream=true
                r.read()
                try:
                    msg = r.json()["choices"][0]["message"]
                    text = _delta_text(msg)
                except Exception:
                    text = ""
                if text:
                    yield text
                    return
                sample.append(r.text[:300])
            else:
                for ev in _sse_lines(r):
                    if len(sample) < 3:
                        sample.append(json.dumps(ev)[:300])
                    try:
                        d = ev["choices"][0].get("delta", {})
                        piece = _delta_text(d)
                        thought = thought or bool(d.get("reasoning_content") or d.get("reasoning"))
                    except (KeyError, IndexError, TypeError, AttributeError):
                        continue
                    if piece:
                        got = True
                        yield piece
    except httpx.TransportError as exc:
        raise StepError("network.unreachable", "transient", f"Could not reach {label}", raw={"type": type(exc).__name__}) from None
    if not got:
        log.warning("%s returned no text for model %s; first events: %s", label, model, sample)
        why = (f"It spent its whole token budget thinking. Raise CHAT_MAX_TOKENS in .env, or pick a model that does not think, in {model_env}."
               if thought else f"Try another model in {model_env}.")
        raise StepError("ai.empty_reply", "unknown", f"The model {model} sent back an empty reply. {why}", raw=sample)


def stream_anthropic(http: httpx.Client, cfg: Settings, model: str, system: str, messages: list[dict]) -> Iterator[str]:
    if not cfg.anthropic_api_key:
        raise StepError("anthropic.no_key", "permission", "ANTHROPIC_API_KEY is not set in .env, so the companion cannot answer.")
    body = {"model": model, "max_tokens": cfg.chat_max_tokens, "stream": True, "system": system, "messages": messages}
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
    if cfg.ai_provider == "gemini":
        model = cfg.gemini_chat_model or cfg.gemini_model
        return model, stream_openai(http, cfg, model, system, messages, base_url=cfg.gemini_base_url, api_key=cfg.gemini_api_key,
                                    label="gemini", key_env="GEMINI_API_KEY", model_env="GEMINI_CHAT_MODEL")
    if cfg.ai_provider == "anthropic":
        return cfg.anthropic_model, stream_anthropic(http, cfg, cfg.anthropic_model, system, messages)
    raise StepError("ai.bad_provider", "permission", f"AI_PROVIDER must be gemini, anthropic or nvidia, not '{cfg.ai_provider}'.")


def _chunks(text: str, size: int = 24) -> Iterator[str]:
    for i in range(0, len(text), size):
        yield text[i:i + size]


def normalize_history(messages: list[dict]) -> list[dict]:
    """Many providers (Mistral on NVIDIA among them) reject two messages in a row from the same side, or a first message from
    the assistant. A failed reply leaves a lone user message behind, so merge runs of the same role and drop a leading assistant."""
    out: list[dict] = []
    for m in messages:
        if not m["content"].strip():        # an empty message (an old blank reply) is rejected by the provider
            continue
        if out and out[-1]["role"] == m["role"]:
            out[-1] = {"role": m["role"], "content": out[-1]["content"] + "\n\n" + m["content"]}
        else:
            out.append({"role": m["role"], "content": m["content"]})
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def converse(http: httpx.Client, cfg: Settings, companion: dict, profile: dict, history: list[dict], user_text: str) -> Iterator[dict]:
    """Yields events: state, token, done. Raises StepError on provider trouble.

    Novice users get the whole reply buffered and linted before anything is shown, so a banned word is never on screen.
    Everyone else sees tokens as they arrive."""
    system = assemble(companion, profile).text
    messages = normalize_history([*history[-MAX_HISTORY:], {"role": "user", "content": user_text}])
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
