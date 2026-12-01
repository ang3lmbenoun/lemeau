"""The brain: turn a sentence into a validated WorkflowSpec.

The model only proposes JSON. Lemeau parses it, validates it with the same deterministic checks every workflow goes through,
and sends the exact problems back for up to MAX_REPAIRS repairs. Nothing is saved here; the user confirms first."""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.engine.errors import StepError
from app.nodes import IMPLEMENTED_NODES
from app.nodes.ai import _raise_for_openai
from app.spec import WorkflowSpec
from app.spec.registry import NODE_TYPES
from app.templates import hints

log = logging.getLogger(__name__)
MAX_REPAIRS = 2
TRANSIENT_RETRIES = 1        # one quiet retry when the provider has a short hiccup (429/5xx)
SLEEP = time.sleep
ASK = "<ASK:"
EXAMPLE_PATH = Path(__file__).resolve().parent / "brain_example.json"

SYSTEM = """You turn a person's plain-language request into one Lemeau workflow, as JSON.
Reply with a single JSON object and nothing else: no prose, no markdown fences.

SHAPE (schema_version "1.0"):
- meta: {name, created_by: "companion", plain_summary: one or two plain sentences saying what happens, no jargon}
- trigger: {id, type, credential, params, event_key}
- steps: list of {id, type, credential, params, idempotency_key, retry, on_error, risk, approval}
- edges: list of {from, to} that connect the trigger and every step in order. Every step must be reachable.
- ids are lowercase letters, digits and underscores, starting with a letter.

NODE TYPES YOU MAY USE (nothing else exists yet). Required params in brackets:
{nodes}

RULES
- Reference earlier output with {{ trigger.message.subject }} or {{ step_id.field }}. Only upstream steps.
- Gmail trigger event_key is "{{ message.id }}". Gmail messages expose trigger.message.id, .subject, .snippet, .sender, .date.
- Every step that changes something outside Lemeau (sheets.upsert_row, slack.post_message) needs an idempotency_key of the form
  "{{ run.workflow_version_id }}:{{ trigger.message.id }}:<step_id>", plus retry {max: 5, backoff: "exp_jitter", base_s: 2, honor_retry_after: true}.
- ai.extract params: {input, schema: {field: "string" or "enum[a, b]"}, defaults: {...}}, on_error "continue_with_defaults".
- Use only these credential refs, matching the provider: {credentials}
- If you need a value you cannot know (a sheet link, a Slack channel, an email filter), write "<ASK: what you need, in plain words>" as the value. Never invent ids.
- ai.agent is for when the person wants an AI to write, summarize or decide something. params {instructions, input}; its credential is an llm connection; its output is {{ step_id.text }}. To pull named fields out of an email use ai.extract instead.
- Keep it as small as the request allows. Do not add steps that were not asked for.
- Never write secrets.

EXAMPLE of a valid workflow:
{example}"""


def target(cfg: Settings) -> tuple[str, str, str, str, str, str]:
    """base_url, api_key, model, label, key_env, model_env for the configured OpenAI-style provider."""
    if cfg.ai_provider == "gemini":
        return cfg.gemini_base_url, cfg.gemini_api_key, cfg.gemini_model, "gemini", "GEMINI_API_KEY", "GEMINI_MODEL"
    if cfg.ai_provider == "nvidia":
        return cfg.nvidia_base_url, cfg.nvidia_api_key, cfg.nvidia_model, "nvidia", "NVIDIA_API_KEY", "NVIDIA_MODEL"
    raise StepError("ai.bad_provider", "permission",
                    "Building workflows from a sentence needs AI_PROVIDER=gemini or nvidia for now.")


def system_prompt(credentials: dict, request: str = "") -> str:
    nodes = "\n".join(f"- {t} ({NODE_TYPES[t].kind}) [{', '.join(sorted(NODE_TYPES[t].required_params))}]"
                      for t in sorted(IMPLEMENTED_NODES) if t in NODE_TYPES)
    creds = ", ".join(f"{ref} ({c['provider']})" for ref, c in credentials.items()) or "none connected yet; leave credential as null"
    example = EXAMPLE_PATH.read_text() if EXAMPLE_PATH.exists() else "{}"
    return SYSTEM.replace("{nodes}", nodes).replace("{credentials}", creds).replace("{example}", example) + hints(request)


def extract_json(text_: str) -> dict:
    s = (text_ or "").strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    try:
        v = json.loads(s)
    except ValueError:
        m = re.search(r"\{.*\}", s, re.S)
        if not m:
            raise ValueError("the reply had no JSON object") from None
        v = json.loads(m.group(0))
    if not isinstance(v, dict):
        raise ValueError("the reply was not a JSON object")
    return v


def complete(http: httpx.Client, cfg: Settings, messages: list[dict]) -> str:
    base, key, model, label, key_env, model_env = target(cfg)
    if not key:
        raise StepError(f"{label}.no_key", "permission", f"{key_env} is not set in .env, so I cannot build workflows.")
    body = {"model": model, "temperature": 0.2, "max_tokens": 6000, "messages": messages,
            "response_format": {"type": "json_object"}}
    r = None
    for n in range(TRANSIENT_RETRIES + 1):
        try:
            r = http.post(f"{base.rstrip('/')}/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=body, timeout=90)
        except httpx.TransportError as exc:
            if n < TRANSIENT_RETRIES:
                SLEEP(2)
                continue
            raise StepError("network.unreachable", "transient", f"Could not reach {label}", raw={"type": type(exc).__name__}) from None
        if (r.status_code == 429 or r.status_code >= 500) and n < TRANSIENT_RETRIES:
            log.warning("%s answered %s for brain, retrying once: %s", label, r.status_code, r.text[:300])
            SLEEP(2)
            continue
        break
    if r.status_code >= 400:
        log.warning("%s answered %s for brain: %s", label, r.status_code, r.text[:400])
        _raise_for_openai(r, label, key_env, model_env)
    try:
        return r.json()["choices"][0]["message"]["content"] or ""
    except Exception:
        raise StepError("ai.bad_output", "unknown", "The AI sent a reply I could not read") from None


def find_needs(value: Any, path: str = "") -> list[dict]:
    """Every '<ASK: ...>' the model left, with where it sits, so the app can ask the person in plain words."""
    out: list[dict] = []
    if isinstance(value, str):
        if ASK in value:
            out.append({"path": path, "question": re.sub(r"^.*?<ASK:\s*|>.*$", "", value).strip()})
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out += find_needs(v, f"{path}[{i}]")
    elif isinstance(value, dict):
        for k, v in value.items():
            out += find_needs(v, f"{path}.{k}" if path else k)
    return out


def _problems(issues: list[dict]) -> str:
    return "\n".join(f"- {i['path']}: {i['message']} ({i['code']})" for i in issues if i["severity"] == "error")


def propose(http: httpx.Client, cfg: Settings, request: str, credentials: dict, issues_for) -> dict:
    """issues_for(spec) -> list of issue dicts. Returns {ok, spec, plain_summary, issues, needs, tries, problems}."""
    messages = [{"role": "system", "content": system_prompt(credentials, request)}, {"role": "user", "content": request}]
    last: dict = {"ok": False, "spec": None, "plain_summary": "", "issues": [], "needs": [], "tries": 0, "problems": []}
    for attempt in range(MAX_REPAIRS + 1):
        raw = complete(http, cfg, messages)
        last["tries"] = attempt + 1
        try:
            data = extract_json(raw)
            spec = WorkflowSpec.model_validate(data)
        except Exception as exc:                          # bad JSON or wrong shape: tell the model exactly why
            msg = str(exc)[:1200]
            last["problems"] = [msg]
            messages += [{"role": "assistant", "content": raw[:6000]},
                         {"role": "user", "content": f"That was not a valid workflow: {msg}\nReturn the corrected JSON object only."}]
            continue
        issues = issues_for(spec)
        needs = find_needs(data)
        hard = [i for i in issues if i["severity"] == "error" and i["code"] not in ("credential.missing", "credential.unhealthy")]
        last.update(spec=data, plain_summary=spec.meta.plain_summary, issues=issues, needs=needs, problems=[])
        if not hard:
            last["ok"] = True
            return last
        last["problems"] = [i["message"] for i in hard]
        messages += [{"role": "assistant", "content": raw[:6000]},
                     {"role": "user", "content": "Lemeau's checks found these problems:\n" + _problems(hard)
                      + "\nReturn the corrected JSON object only."}]
    return last
