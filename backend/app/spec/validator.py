"""Deterministic validation of a WorkflowSpec. No LLM, no network.

Checks: unique ids, known node types, required params, graph (dangling edges, cycles,
unreachable steps), expression syntax and references (only upstream steps), credentials
(exist, right provider, healthy), effect steps carry idempotency keys, third-party sends carry
an approval policy that matches the user's send_policy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from app.spec.expressions import ExpressionError, referenced_roots
from app.spec.models import WorkflowSpec
from app.spec.registry import NODE_TYPES

RESERVED = {"trigger", "run"}
APPROVAL_RANK = {"none": 0, "ask_first_time": 1, "ask_always": 2}
REQUIRED_APPROVAL = {"ask_always": 2, "ask_first_time": 1, "never_ask": 0}


@dataclass(frozen=True)
class Issue:
    code: str
    path: str
    message: str
    severity: str = "error"   # "error" | "warning"


def _strings(value: Any, path: str) -> Iterable[tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, f"{path}[{i}]")
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, f"{path}.{k}")


def validate_spec(
    spec: WorkflowSpec,
    *,
    credentials: Mapping[str, Mapping[str, str]] | None = None,
    send_policy: str = "ask_always",
) -> list[Issue]:
    """credentials: {credential_id: {"provider": "google", "status": "healthy"}}. When None, credential
    checks are skipped (structure-only validation)."""
    issues: list[Issue] = []
    err = lambda code, path, msg: issues.append(Issue(code, path, msg))  # noqa: E731
    warn = lambda code, path, msg: issues.append(Issue(code, path, msg, "warning"))  # noqa: E731

    # ids
    ids = [spec.trigger.id] + [s.id for s in spec.steps]
    seen: set[str] = set()
    for i in ids:
        if i in seen:
            err("id.duplicate", i, f"id '{i}' is used more than once")
        seen.add(i)
        if i in RESERVED:
            err("id.reserved", i, f"'{i}' is reserved")

    # node types and params
    trig = NODE_TYPES.get(spec.trigger.type)
    if trig is None:
        err("node.unknown_type", "trigger.type", f"unknown node type '{spec.trigger.type}'")
    elif trig.kind != "trigger":
        err("node.not_a_trigger", "trigger.type", f"'{spec.trigger.type}' cannot start a workflow")
    else:
        for p in sorted(trig.required_params - spec.trigger.params.keys()):
            err("param.missing", f"trigger.params.{p}", f"'{p}' is required")

    step_types = {}
    for s in spec.steps:
        nt = NODE_TYPES.get(s.type)
        step_types[s.id] = nt
        path = f"steps.{s.id}"
        if nt is None:
            err("node.unknown_type", f"{path}.type", f"unknown node type '{s.type}'")
            continue
        if nt.kind == "trigger":
            err("node.trigger_as_step", f"{path}.type", f"'{s.type}' is a trigger, not a step")
        for p in sorted(nt.required_params - s.params.keys()):
            err("param.missing", f"{path}.params.{p}", f"'{p}' is required")
        if nt.effect and not s.idempotency_key:
            err("effect.no_idempotency_key", path, f"'{s.id}' changes something outside Lemeau and needs an idempotency_key")
        if s.risk and s.risk.sends_to_third_party:
            need = REQUIRED_APPROVAL.get(send_policy, 2)
            have = APPROVAL_RANK.get(s.approval or "none", 0)
            if have < need:
                err("send.needs_approval", path,
                    f"'{s.id}' sends to someone else and needs approval '{send_policy}' (has '{s.approval or 'none'}')")

    # graph
    node_ids = set(ids)
    adj: dict[str, list[str]] = {i: [] for i in ids}
    radj: dict[str, list[str]] = {i: [] for i in ids}
    for n, e in enumerate(spec.edges):
        p = f"edges[{n}]"
        ok = True
        for end, label in ((e.from_, "from"), (e.to, "to")):
            if end not in node_ids:
                err("edge.dangling", f"{p}.{label}", f"'{end}' does not exist")
                ok = False
        if ok and e.to == spec.trigger.id:
            err("edge.into_trigger", f"{p}.to", "nothing can feed the trigger")
            ok = False
        if ok:
            adj[e.from_].append(e.to)
            radj[e.to].append(e.from_)

    # cycles (Kahn)
    indeg = {i: len(radj[i]) for i in ids}
    queue = [i for i, d in indeg.items() if d == 0]
    visited = 0
    while queue:
        cur = queue.pop()
        visited += 1
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if visited != len(ids):
        err("graph.cycle", "edges", "the steps form a loop")

    # reachability from trigger
    reach, stack = set(), [spec.trigger.id]
    while stack:
        cur = stack.pop()
        if cur in reach:
            continue
        reach.add(cur)
        stack.extend(adj[cur])
    for s in spec.steps:
        if s.id not in reach:
            err("graph.unreachable", f"steps.{s.id}", f"'{s.id}' is never reached from the trigger")

    # ancestors
    def ancestors(node: str) -> set[str]:
        out, st = set(), list(radj.get(node, []))
        while st:
            cur = st.pop()
            if cur not in out:
                out.add(cur)
                st.extend(radj.get(cur, []))
        return out

    def check_refs(text: str, path: str, allowed: set[str]) -> None:
        try:
            roots = referenced_roots(text)
        except ExpressionError as exc:
            err("expr.invalid", path, str(exc))
            return
        for r in sorted(roots - allowed):
            err("expr.unknown_reference", path, f"'{r}' is not available here (only earlier steps, trigger and run)")

    # trigger expressions: syntax only (event payload shape is not known statically)
    for p, txt in list(_strings(spec.trigger.params, "trigger.params")) + [("trigger.event_key", spec.trigger.event_key)]:
        try:
            referenced_roots(txt)
        except ExpressionError as exc:
            err("expr.invalid", p, str(exc))

    for s in spec.steps:
        allowed = RESERVED | ancestors(s.id)
        allowed.discard(spec.trigger.id)
        for p, txt in _strings(s.params, f"steps.{s.id}.params"):
            check_refs(txt, p, allowed)
        if s.idempotency_key:
            check_refs(s.idempotency_key, f"steps.{s.id}.idempotency_key", allowed)

    for n, e in enumerate(spec.edges):
        if e.when and e.from_ in node_ids:
            allowed = (RESERVED | ancestors(e.from_) | {e.from_}) - {spec.trigger.id}
            try:
                roots = referenced_roots(e.when, is_template=False) if "{{" not in e.when else referenced_roots(e.when)
            except ExpressionError as exc:
                err("expr.invalid", f"edges[{n}].when", str(exc))
                continue
            for r in sorted(roots - allowed):
                err("expr.unknown_reference", f"edges[{n}].when", f"'{r}' is not available here")

    # credentials
    if credentials is not None:
        pairs = [("trigger", spec.trigger.credential, trig)] + [(f"steps.{s.id}", s.credential, step_types.get(s.id)) for s in spec.steps]
        for path, cred, nt in pairs:
            if nt is None:
                continue
            if nt.provider and nt.provider != "postgres" and not cred:
                err("credential.missing", path, f"needs a {nt.provider} connection")
                continue
            if not cred:
                continue
            info = credentials.get(cred)
            if info is None:
                err("credential.unknown", f"{path}.credential", f"connection '{cred}' does not exist")
                continue
            if nt.provider and info.get("provider") != nt.provider:
                err("credential.wrong_provider", f"{path}.credential", f"'{cred}' is a {info.get('provider')} connection, need {nt.provider}")
            status = info.get("status", "healthy")
            if status in ("needs_reconnect", "revoked"):
                err("credential.unhealthy", f"{path}.credential", f"'{cred}' must be reconnected first")
            elif status == "expiring":
                warn("credential.expiring", f"{path}.credential", f"'{cred}' expires soon")

    return issues
