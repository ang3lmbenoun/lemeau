import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import routes_chat
from app.config import get_settings
from app.main import app
from app.auth import throttle
from app.prompt import assemble
from app.routes_oauth import get_db

PW = "correct horse battery"


def openai_sse(*pieces):
    body = "".join("data: " + json.dumps({"choices": [{"delta": {"content": p}}]}) + "\n\n" for p in pieces)
    return httpx.Response(200, content=(body + "data: [DONE]\n\n").encode(), headers={"content-type": "text/event-stream"})


def anthropic_sse(*pieces):
    body = "event: message_start\ndata: " + json.dumps({"type": "message_start"}) + "\n\n"
    body += "".join("event: content_block_delta\ndata: " + json.dumps(
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": p}}) + "\n\n" for p in pieces)
    return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})


class Fake:
    """Scripted model: each call pops the next response and records the request body."""
    def __init__(self, *responses):
        self.responses, self.requests = list(responses), []

    def handler(self, request: httpx.Request):
        self.requests.append(json.loads(request.content))
        r = self.responses.pop(0)
        return r(request) if callable(r) else r


@pytest.fixture
def env(migrated):
    engine, _ = migrated
    fake = Fake()
    cfg = get_settings().model_copy(update={"ai_provider": "nvidia", "nvidia_api_key": "nvapi-test", "nvidia_model": "big/model",
                                            "nvidia_chat_model": "small/chat"})
    app.dependency_overrides[get_db] = lambda: engine
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[routes_chat.get_chat_client] = lambda: (lambda: httpx.Client(transport=httpx.MockTransport(fake.handler)))
    throttle.clear()
    routes_chat._sent.clear()
    yield TestClient(app), fake, cfg
    app.dependency_overrides.clear()


def signup(c, email="dana@bakery.io", level="a", terms=None):
    r = c.post("/auth/register", json={"email": email, "password": PW})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    c.put("/companion", headers=h, json={"name": "Ava", "tone": "bestie", "avatar": {"portrait": "ava_01"}})
    c.patch("/profile", headers=h, json={"preferred_name": "Dana", "scenario_answer": level, "known_terms": terms or ["spreadsheet"]})
    return h


def events(resp):
    out = []
    for block in resp.text.strip().split("\n\n"):
        ev, data = block.split("\n", 1)
        out.append((ev.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


def text_of(evs):
    return "".join(d["text"] for e, d in evs if e == "token")


def test_requires_login_and_companion(env):
    c, fake, _ = env
    assert c.post("/chat", json={"message": "hi"}).status_code == 401
    r = c.post("/auth/register", json={"email": "x@y.io", "password": PW})
    assert c.post("/chat", json={"message": "hi"}, headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 409


def test_streams_thinking_then_tokens_then_done_and_saves_history(env):
    c, fake, _ = env
    h = signup(c, level="c", terms=["api"])                 # technical: streamed as it arrives
    fake.responses = [openai_sse("A trigger ", "starts a ", "workflow.")]
    evs = events(c.post("/chat", json={"message": "what is a trigger?"}, headers=h))
    assert [e for e, _ in evs][0] == "state" and evs[0][1]["state"] == "thinking"
    assert [e for e, _ in evs][-1] == "done" and evs[-1][1]["state"] == "idle"
    assert [d["text"] for e, d in evs if e == "token"] == ["A trigger ", "starts a ", "workflow."]
    hist = c.get("/chat/history", headers=h).json()["messages"]
    assert hist == [{"role": "user", "content": "what is a trigger?"}, {"role": "assistant", "content": "A trigger starts a workflow."}]


def test_model_receives_the_assembled_prompt_history_and_chat_model(env):
    c, fake, cfg = env
    h = signup(c, level="c")
    fake.responses = [openai_sse("one"), openai_sse("two")]
    c.post("/chat", json={"message": "first"}, headers=h)
    c.post("/chat", json={"message": "second"}, headers=h)
    req = fake.requests[1]
    assert req["model"] == "small/chat" and req["stream"] is True
    system = req["messages"][0]
    assert system["role"] == "system" and '"Dana"' in system["content"] and "[VOCAB]" in system["content"]
    assert [(m["role"], m["content"]) for m in req["messages"][1:]] == [("user", "first"), ("assistant", "one"), ("user", "second")]


def test_novice_reply_with_banned_words_is_regenerated_before_anything_is_shown(env):
    c, fake, _ = env
    h = signup(c)
    fake.responses = [openai_sse("Your OAuth ", "token expired."), openai_sse("You need to sign in again.")]
    evs = events(c.post("/chat", json={"message": "why did it stop"}, headers=h))
    shown = text_of(evs)
    assert shown == "You need to sign in again."
    assert "oauth" not in shown.lower() and "token" not in shown.lower()
    assert "oauth" in fake.requests[1]["messages"][0]["content"] and "everyday words" in fake.requests[1]["messages"][0]["content"]


def test_novice_falls_back_to_template_when_retry_is_still_bad(env):
    c, fake, _ = env
    h = signup(c)
    fake.responses = [openai_sse("The JSON payload is bad."), openai_sse("Still a webhook problem.")]
    shown = text_of(events(c.post("/chat", json={"message": "help"}, headers=h)))
    assert "tangled" in shown and "json" not in shown.lower()


def test_known_terms_are_allowed_for_novices(env):
    c, fake, _ = env
    h = signup(c, terms=["spreadsheet", "api"])
    fake.responses = [openai_sse("An API is how apps talk.")]
    assert text_of(events(c.post("/chat", json={"message": "what is an api"}, headers=h))) == "An API is how apps talk."
    assert len(fake.requests) == 1


def test_technical_user_is_not_linted(env):
    c, fake, _ = env
    h = signup(c, level="c")
    fake.responses = [openai_sse("The OAuth token returned 401.")]
    assert text_of(events(c.post("/chat", json={"message": "why"}, headers=h))) == "The OAuth token returned 401."


def test_provider_errors_become_an_error_event_and_no_assistant_message(env):
    c, fake, _ = env
    h = signup(c, level="c")
    fake.responses = [httpx.Response(429, json={"error": {"message": "slow"}})]
    evs = events(c.post("/chat", json={"message": "hi"}, headers=h))
    assert evs[-1][0] == "error" and evs[-1][1]["code"] == "http.429" and evs[-1][1]["state"] == "worried"
    assert [m["role"] for m in c.get("/chat/history", headers=h).json()["messages"]] == ["user"]


def test_missing_key_says_so(env):
    c, fake, cfg = env
    app.dependency_overrides[get_settings] = lambda: cfg.model_copy(update={"nvidia_api_key": ""})
    h = signup(c, level="c")
    evs = events(c.post("/chat", json={"message": "hi"}, headers=h))
    assert evs[-1][1]["code"] == "nvidia.no_key" and not fake.requests


def test_anthropic_stream_is_parsed(env):
    c, fake, cfg = env
    app.dependency_overrides[get_settings] = lambda: cfg.model_copy(update={"ai_provider": "anthropic", "anthropic_api_key": "sk-test"})
    h = signup(c, level="c")
    fake.responses = [anthropic_sse("Hello ", "there")]
    assert text_of(events(c.post("/chat", json={"message": "hi"}, headers=h))) == "Hello there"
    assert fake.requests[0]["system"].startswith("[CORE]") and fake.requests[0]["stream"] is True


def test_input_limits_and_rate_limit(env):
    c, fake, _ = env
    h = signup(c, level="c")
    assert c.post("/chat", json={"message": ""}, headers=h).status_code == 422
    assert c.post("/chat", json={"message": "x" * 4001}, headers=h).status_code == 422
    assert c.post("/chat", json={"message": "hi", "thread_id": "../x"}, headers=h).status_code == 422
    fake.responses = [openai_sse("ok") for _ in range(25)]
    codes = [c.post("/chat", json={"message": "hi"}, headers=h).status_code for _ in range(22)]
    assert codes.count(200) == 20 and codes[-1] == 429


def test_histories_are_private_per_user(env):
    c, fake, _ = env
    a = signup(c, "a@x.io", level="c")
    b = signup(c, "b@x.io", level="c")
    fake.responses = [openai_sse("hi")]
    c.post("/chat", json={"message": "secret"}, headers=a)
    assert c.get("/chat/history", headers=b).json()["messages"] == []


def test_prompt_sent_matches_assembler_exactly(env):
    c, fake, _ = env
    h = signup(c, level="c")
    fake.responses = [openai_sse("ok")]
    c.post("/chat", json={"message": "hi"}, headers=h)
    prof = c.get("/profile", headers=h).json()
    comp = c.get("/companion", headers=h).json()
    assert fake.requests[0]["messages"][0]["content"] == assemble(comp, prof).text


def test_empty_reply_is_an_error_not_a_blank_message(env):
    c, fake, _ = env
    h = signup(c)
    fake.responses = [httpx.Response(200, content=b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\ndata: [DONE]\n\n',
                                     headers={"content-type": "text/event-stream"})]
    evs = events(c.post("/chat", json={"message": "hi"}, headers=h))
    assert evs[-1][0] == "error" and evs[-1][1]["code"] == "ai.empty_reply" and "NVIDIA_CHAT_MODEL" in evs[-1][1]["message"]
    assert [m["role"] for m in c.get("/chat/history", headers=h).json()["messages"]] == ["user"]


def test_provider_that_ignores_streaming_still_works(env):
    c, fake, _ = env
    h = signup(c, level="c")
    fake.responses = [httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "A trigger starts it."}}]})]
    assert text_of(events(c.post("/chat", json={"message": "hi"}, headers=h))) == "A trigger starts it."


def test_content_given_as_parts_is_joined(env):
    c, fake, _ = env
    h = signup(c, level="c")
    body = "data: " + json.dumps({"choices": [{"delta": {"content": [{"type": "text", "text": "Hello "}, {"type": "text", "text": "Dana"}]}}]}) + "\n\ndata: [DONE]\n\n"
    fake.responses = [httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})]
    assert text_of(events(c.post("/chat", json={"message": "hi"}, headers=h))) == "Hello Dana"


def test_failed_turn_does_not_break_the_next_request(env):
    c, fake, _ = env
    h = signup(c, level="c")
    fake.responses = [httpx.Response(429, json={}), openai_sse("fine")]
    c.post("/chat", json={"message": "first try"}, headers=h)        # fails: leaves a lone user message
    evs = events(c.post("/chat", json={"message": "second try"}, headers=h))
    assert text_of(evs) == "fine"
    sent = fake.requests[1]["messages"][1:]
    assert [m["role"] for m in sent] == ["user"] and "first try" in sent[0]["content"] and "second try" in sent[0]["content"]


def test_normalize_history_alternates_and_starts_with_user():
    from app.chat import normalize_history
    msgs = [{"role": "assistant", "content": "old"}, {"role": "user", "content": "a"}, {"role": "user", "content": "b"},
            {"role": "assistant", "content": "c"}, {"role": "user", "content": "d"}]
    assert normalize_history(msgs) == [{"role": "user", "content": "a\n\nb"}, {"role": "assistant", "content": "c"},
                                       {"role": "user", "content": "d"}]


def test_old_blank_assistant_message_is_not_sent(env):
    from app.chat import normalize_history
    msgs = [{"role": "user", "content": "a"}, {"role": "assistant", "content": ""}, {"role": "user", "content": "b"}]
    assert normalize_history(msgs) == [{"role": "user", "content": "a\n\nb"}]


def test_thinking_only_reply_explains_itself_and_budget_comes_from_config(env):
    c, fake, cfg = env
    h = signup(c, level="c")
    think = "data: " + json.dumps({"choices": [{"delta": {"reasoning_content": "The user is asking"}}]}) + "\n\ndata: [DONE]\n\n"
    fake.responses = [httpx.Response(200, content=think.encode(), headers={"content-type": "text/event-stream"})]
    evs = events(c.post("/chat", json={"message": "hi"}, headers=h))
    assert evs[-1][1]["code"] == "ai.empty_reply" and "CHAT_MAX_TOKENS" in evs[-1][1]["message"]
    assert fake.requests[0]["max_tokens"] == cfg.chat_max_tokens == 2500


def test_reasoning_text_is_never_shown(env):
    c, fake, _ = env
    h = signup(c, level="c")
    ev = lambda d: "data: " + json.dumps({"choices": [{"delta": d}]}) + "\n\n"
    body = ev({"reasoning_content": "secret thoughts"}) + ev({"content": "Answer."}) + "data: [DONE]\n\n"
    fake.responses = [httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})]
    shown = text_of(events(c.post("/chat", json={"message": "hi"}, headers=h)))
    assert shown == "Answer." and "secret" not in shown


def test_gemini_provider_uses_google_endpoint_key_and_model(env):
    c, fake, cfg = env
    seen = {}

    def h(request: httpx.Request):
        seen["url"], seen["auth"] = str(request.url), request.headers["authorization"]
        return openai_sse("hello ", "there")(request) if callable(openai_sse("x")) else openai_sse("hello ", "there")
    fake.responses = [h]
    app.dependency_overrides[get_settings] = lambda: cfg.model_copy(update={"ai_provider": "gemini", "gemini_api_key": "AIza-test"})
    hdr = signup(c, level="c")
    evs = events(c.post("/chat", json={"message": "hi"}, headers=hdr))
    assert text_of(evs) == "hello there"
    assert seen["url"].startswith("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
    assert seen["auth"] == "Bearer AIza-test"
    assert fake.requests[0]["model"] == "gemini-3.5-flash-lite"


def test_gemini_without_key_says_which_variable_to_set(env):
    c, fake, cfg = env
    app.dependency_overrides[get_settings] = lambda: cfg.model_copy(update={"ai_provider": "gemini", "gemini_api_key": ""})
    hdr = signup(c, level="c")
    evs = events(c.post("/chat", json={"message": "hi"}, headers=hdr))
    assert evs[-1][1]["code"] == "gemini.no_key" and not fake.requests


def test_new_thread_starts_clean_and_threads_are_listed(env):
    c, fake, _ = env
    h = signup(c, level="c")
    fake.responses = [openai_sse("one"), openai_sse("two")]
    c.post("/chat", json={"message": "first chat"}, headers=h)
    c.post("/chat", json={"message": "second chat", "thread_id": "t2"}, headers=h)
    assert [m["content"] for m in fake.requests[1]["messages"] if m["role"] == "user"] == ["second chat"]
    assert len(c.get("/chat/history?thread_id=t2", headers=h).json()["messages"]) == 2
    ts = c.get("/chat/threads", headers=h).json()["threads"]
    assert {t["id"]: t["title"] for t in ts} == {"main": "first chat", "t2": "second chat"}
