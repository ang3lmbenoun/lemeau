import pytest

from app.spec import WorkflowSpec, spec_hash, validate_spec

GOOD_CREDS = {
    "cred_gmail_main": {"provider": "google", "status": "healthy"},
    "cred_google_main": {"provider": "google", "status": "healthy"},
    "cred_slack_main": {"provider": "slack", "status": "healthy"},
}


def codes(issues, severity="error"):
    return {i.code for i in issues if i.severity == severity}


def test_workflow_1_is_valid(wf1):
    spec = WorkflowSpec.model_validate(wf1)
    assert validate_spec(spec) == []
    assert validate_spec(spec, credentials=GOOD_CREDS) == []


def test_extra_keys_rejected(mutate):
    d = mutate(lambda d: d["steps"][0].update({"shell": "rm -rf /"}))
    with pytest.raises(Exception):
        WorkflowSpec.model_validate(d)


def test_unknown_node_type(mutate):
    d = mutate(lambda d: d["steps"][1].update({"type": "sheets.delete_everything"}))
    assert "node.unknown_type" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_missing_required_param(mutate):
    d = mutate(lambda d: d["steps"][1]["params"].pop("key_column"))
    assert "param.missing" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_effect_step_needs_idempotency_key(mutate):
    d = mutate(lambda d: d["steps"][1].pop("idempotency_key"))
    assert "effect.no_idempotency_key" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_dangling_edge(mutate):
    d = mutate(lambda d: d["edges"].append({"from": "slack_ping", "to": "ghost"}))
    assert "edge.dangling" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_cycle(mutate):
    d = mutate(lambda d: d["edges"].append({"from": "slack_ping", "to": "extract"}))
    assert "graph.cycle" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_unreachable_step(mutate):
    d = mutate(lambda d: d["edges"].pop())
    assert "graph.unreachable" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_duplicate_and_reserved_ids(mutate):
    d = mutate(lambda d: d["steps"][1].update({"id": "extract"}))
    assert "id.duplicate" in codes(validate_spec(WorkflowSpec.model_validate(d)))
    d = mutate(lambda d: d["steps"][2].update({"id": "run"}))
    assert "id.reserved" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_bad_expression_syntax(mutate):
    d = mutate(lambda d: d["steps"][2]["params"].update({"text": "{{ extract.status( }}"}))
    assert "expr.invalid" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_cannot_reference_a_later_step(mutate):
    d = mutate(lambda d: d["steps"][0]["params"].update({"input": "{{ slack_ping.ok }}"}))
    assert "expr.unknown_reference" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_trigger_id_is_not_a_valid_root(mutate):
    d = mutate(lambda d: d["steps"][0]["params"].update({"input": "{{ t_gmail.message.subject }}"}))
    assert "expr.unknown_reference" in codes(validate_spec(WorkflowSpec.model_validate(d)))


def test_send_requires_matching_approval(mutate):
    def make_send(d):
        d["steps"][2]["risk"] = {"sends_to_third_party": True}
    d = mutate(make_send)
    spec = WorkflowSpec.model_validate(d)
    assert "send.needs_approval" in codes(validate_spec(spec, send_policy="ask_always"))
    assert "send.needs_approval" not in codes(validate_spec(spec, send_policy="never_ask"))
    d["steps"][2]["approval"] = "ask_always"
    assert "send.needs_approval" not in codes(validate_spec(WorkflowSpec.model_validate(d), send_policy="ask_always"))
    d["steps"][2]["approval"] = "ask_first_time"
    assert "send.needs_approval" in codes(validate_spec(WorkflowSpec.model_validate(d), send_policy="ask_always"))
    assert "send.needs_approval" not in codes(validate_spec(WorkflowSpec.model_validate(d), send_policy="ask_first_time"))


def test_credentials(wf1):
    spec = WorkflowSpec.model_validate(wf1)
    creds = {**GOOD_CREDS, "cred_google_main": {"provider": "google", "status": "needs_reconnect"}}
    assert "credential.unhealthy" in codes(validate_spec(spec, credentials=creds))
    creds = {**GOOD_CREDS, "cred_google_main": {"provider": "google", "status": "expiring"}}
    assert "credential.expiring" in codes(validate_spec(spec, credentials=creds), "warning")
    creds = {**GOOD_CREDS, "cred_slack_main": {"provider": "google", "status": "healthy"}}
    assert "credential.wrong_provider" in codes(validate_spec(spec, credentials=creds))
    creds = {k: v for k, v in GOOD_CREDS.items() if k != "cred_slack_main"}
    assert "credential.unknown" in codes(validate_spec(spec, credentials=creds))


def test_spec_hash_ignores_layout_only(wf1):
    a = WorkflowSpec.model_validate(wf1)
    wf1["ui"]["extract"] = {"x": 1, "y": 2}
    b = WorkflowSpec.model_validate(wf1)
    assert spec_hash(a) == spec_hash(b)
    wf1["steps"][2]["params"]["channel"] = "#other"
    assert spec_hash(a) != spec_hash(WorkflowSpec.model_validate(wf1))
