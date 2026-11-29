import pytest

from app.spec.expressions import ExpressionError, evaluate, referenced_roots, render

CTX = {
    "trigger": {"message": {"id": "m1", "subject": "Interview", "labels": ["a", "b"]}},
    "extract": {"status": "interview", "n": 3},
    "run": {"workflow_version_id": "v9"},
}


def test_path_and_native_type():
    assert render("{{ extract.n }}", CTX) == 3
    assert render("{{ trigger.message.labels[1] }}", CTX) == "b"
    assert render("{{ trigger.message.labels }}", CTX) == ["a", "b"]


def test_interpolation():
    assert render("{{ run.workflow_version_id }}:{{ trigger.message.id }}:x", CTX) == "v9:m1:x"


def test_nested_render():
    out = render({"a": ["{{ extract.status }}", 5], "b": {"c": "{{ trigger.message.id }}"}}, CTX)
    assert out == {"a": ["interview", 5], "b": {"c": "m1"}}


def test_logic():
    assert evaluate('extract.status == "interview" and extract.n >= 3', CTX) is True
    assert evaluate('extract.status in ["offer", "rejected"]', CTX) is False
    assert evaluate("not false", CTX) is True
    assert evaluate("1 < extract.n < 5", CTX) is True


def test_missing_value_is_an_error_not_empty():
    with pytest.raises(ExpressionError):
        render("{{ extract.company }}", CTX)
    with pytest.raises(ExpressionError):
        render("{{ nope.x }}", CTX)


@pytest.mark.parametrize("src", [
    "__import__('os').system('id')",
    "trigger.__class__",
    "trigger.message._x",
    "trigger['__class__']",
    "extract.n + 1",
    "len(trigger)",
    "(lambda: 1)()",
    "[x for x in trigger]",
    "trigger.message[extract.n]",
    "a if b else c",
    "f'{x}'",
    "",
    "x" * 400,
    "not " * 30 + "true",
])
def test_rejects_unsafe_or_unsupported(src):
    with pytest.raises(ExpressionError):
        evaluate(src, CTX)


def test_referenced_roots():
    assert referenced_roots("{{ a.b }} and {{ c[0] == true }}") == {"a", "c"}
