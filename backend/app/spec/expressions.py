"""Restricted expression language for {{ ... }} templates.

Allowed: dotted paths (a.b.c), constant subscripts (a["k"], a[0]), literals
(str, int, float, true/false/null), lists/tuples of literals, comparisons
(== != < <= > >= in, not in), and/or/not, unary minus.
Not allowed: calls, lambdas, comprehensions, arithmetic, names or attributes that
start with an underscore. Attribute access is dictionary lookup only, so real
Python attributes are never reachable.
"""
from __future__ import annotations

import ast
import operator
import re
from typing import Any, Mapping, Sequence

MAX_EXPR_LEN = 300
MAX_DEPTH = 20
TEMPLATE_RE = re.compile(r"\{\{(.*?)\}\}", re.S)
_CONSTS = {"true": True, "false": False, "null": None}
_CMP = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne,
    ast.Lt: operator.lt, ast.LtE: operator.le,
    ast.Gt: operator.gt, ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
}


class ExpressionError(ValueError):
    pass


def _parse(src: str) -> ast.AST:
    src = src.strip()
    if not src:
        raise ExpressionError("empty expression")
    if len(src) > MAX_EXPR_LEN:
        raise ExpressionError(f"expression longer than {MAX_EXPR_LEN} characters")
    try:
        tree = ast.parse(src, mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"syntax error: {exc.msg}") from None
    _check(tree.body, 0)
    return tree.body


def _check(node: ast.AST, depth: int) -> None:
    if depth > MAX_DEPTH:
        raise ExpressionError("expression nested too deeply")
    d = depth + 1
    if isinstance(node, ast.BoolOp):
        for v in node.values:
            _check(v, d)
    elif isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.Not, ast.USub)):
            raise ExpressionError("operator not allowed")
        _check(node.operand, d)
    elif isinstance(node, ast.Compare):
        if any(type(op) not in _CMP for op in node.ops):
            raise ExpressionError("comparison not allowed")
        _check(node.left, d)
        for c in node.comparators:
            _check(c, d)
    elif isinstance(node, ast.Name):
        if node.id.startswith("_"):
            raise ExpressionError(f"name not allowed: {node.id}")
    elif isinstance(node, ast.Attribute):
        if node.attr.startswith("_"):
            raise ExpressionError(f"attribute not allowed: {node.attr}")
        _check(node.value, d)
    elif isinstance(node, ast.Subscript):
        sl = node.slice
        if not (isinstance(sl, ast.Constant) and isinstance(sl.value, (str, int)) and not isinstance(sl.value, bool)):
            raise ExpressionError("subscript must be a constant string or integer")
        if isinstance(sl.value, str) and sl.value.startswith("_"):
            raise ExpressionError("subscript key not allowed")
        _check(node.value, d)
    elif isinstance(node, ast.Constant):
        if not isinstance(node.value, (str, int, float, bool, type(None))):
            raise ExpressionError("literal not allowed")
    elif isinstance(node, (ast.List, ast.Tuple)):
        for e in node.elts:
            _check(e, d)
    else:
        raise ExpressionError(f"{type(node).__name__} is not allowed")


def referenced_roots(template_or_expr: str, *, is_template: bool = True) -> set[str]:
    """Root names an expression or template refers to. Raises ExpressionError on bad syntax."""
    roots: set[str] = set()
    sources = [m.group(1) for m in TEMPLATE_RE.finditer(template_or_expr)] if is_template else [template_or_expr]
    for src in sources:
        tree = _parse(src)
        for n in ast.walk(tree):
            if isinstance(n, ast.Name) and n.id not in _CONSTS:
                roots.add(n.id)
    return roots


def _lookup(container: Any, key: Any, path: str) -> Any:
    if isinstance(container, Mapping):
        if key in container:
            return container[key]
        raise ExpressionError(f"{path} is missing")
    if isinstance(container, Sequence) and not isinstance(container, (str, bytes)) and isinstance(key, int):
        try:
            return container[key]
        except IndexError:
            raise ExpressionError(f"{path} is out of range") from None
    raise ExpressionError(f"cannot read {key!r} from {path}")


def _eval(node: ast.AST, ctx: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in _CONSTS:
            return _CONSTS[node.id]
        if node.id not in ctx:
            raise ExpressionError(f"{node.id} is not available here")
        return ctx[node.id]
    if isinstance(node, ast.Attribute):
        return _lookup(_eval(node.value, ctx), node.attr, ast.unparse(node))
    if isinstance(node, ast.Subscript):
        return _lookup(_eval(node.value, ctx), node.slice.value, ast.unparse(node))  # type: ignore[attr-defined]
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, ctx)
        return (not v) if isinstance(node.op, ast.Not) else -v
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            result: Any = True
            for v in node.values:
                result = _eval(v, ctx)
                if not result:
                    return result
            return result
        result = False
        for v in node.values:
            result = _eval(v, ctx)
            if result:
                return result
        return result
    if isinstance(node, ast.Compare):
        left = _eval(node.left, ctx)
        for op, comp in zip(node.ops, node.comparators):
            right = _eval(comp, ctx)
            try:
                ok = _CMP[type(op)](left, right)
            except TypeError:
                raise ExpressionError("cannot compare these values") from None
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval(e, ctx) for e in node.elts]
    raise ExpressionError("unsupported expression")


def evaluate(expr: str, ctx: Mapping[str, Any]) -> Any:
    """Evaluate a bare expression (no braces), e.g. 'sheet_append.ok and extract.status == "offer"'."""
    return _eval(_parse(expr), ctx)


def render(value: Any, ctx: Mapping[str, Any]) -> Any:
    """Render templates inside str / list / dict values. A string that is exactly one {{ expr }}
    keeps the native type; mixed text interpolates str() of each value (None becomes empty)."""
    if isinstance(value, str):
        matches = list(TEMPLATE_RE.finditer(value))
        if not matches:
            return value
        if len(matches) == 1 and matches[0].span() == (0, len(value)):
            return evaluate(matches[0].group(1), ctx)
        out, last = [], 0
        for m in matches:
            out.append(value[last:m.start()])
            v = evaluate(m.group(1), ctx)
            out.append("" if v is None else str(v))
            last = m.end()
        out.append(value[last:])
        return "".join(out)
    if isinstance(value, list):
        return [render(v, ctx) for v in value]
    if isinstance(value, dict):
        return {k: render(v, ctx) for k, v in value.items()}
    return value
