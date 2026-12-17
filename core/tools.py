"""Small built-in abilities the model gets as context.

Nothing here talks to the network and nothing stores anything. The point is
that a maths question gets a correct number instead of a guess, and a
question about today gets today's date.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from datetime import datetime
from zoneinfo import ZoneInfo

_BIN = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log, "log10": math.log10, "exp": math.exp, "abs": abs,
    "floor": math.floor, "ceil": math.ceil, "round": round, "factorial": math.factorial,
}
_CONSTS = {"pi": math.pi, "e": math.e}

MATH_HINT = re.compile(
    r"(\d+\s*[\+\-\*/^%]\s*\d+|=\s*\?|\bاحسب\b|\bcalculate\b|\bsolve\b|\bكام\b|\bكم\b)",
    re.IGNORECASE,
)


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError("only numbers")
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        return _BIN[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError("unsupported expression")


def calculate(expression: str) -> str:
    """Evaluate an arithmetic expression safely. Returns "" when it cannot."""
    cleaned = expression.replace("^", "**").replace("×", "*").replace("÷", "/").strip()
    cleaned = re.sub(r"[^0-9\.\+\-\*/%\(\)\s,a-zA-Z_]", "", cleaned)
    if not cleaned or len(cleaned) > 120:
        return ""
    try:
        value = _eval(ast.parse(cleaned, mode="eval"))
    except Exception:  # noqa: BLE001 - a bad expression is not an error worth surfacing
        return ""
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return ""
        if value.is_integer():
            return str(int(value))
        return f"{value:.10g}"
    return str(value)


def now_line(timezone: str) -> str:
    try:
        moment = datetime.now(ZoneInfo(timezone))
    except Exception:  # noqa: BLE001 - unknown timezone falls back to UTC
        moment = datetime.utcnow()
        timezone = "UTC"
    return moment.strftime(f"It is %A, %d %B %Y, %H:%M ({timezone}).")


def compute_hint(message: str, timezone: str = "Africa/Cairo") -> str:
    """Extra context handed to the model for this turn, or "" when nothing applies."""
    parts: list[str] = []
    if MATH_HINT.search(message or ""):
        expr = re.sub(r"[^0-9\.\+\-\*/%\(\)\s\^]", "", message or "").strip()
        if expr and re.search(r"\d", expr):
            result = calculate(expr)
            if result:
                parts.append(f"calculator: {expr} = {result} (use this exact number).")
    if re.search(r"\b(النهاردة|اليوم|دلوقتي|today|now|date|التاريخ|الساعة)\b", message or "", re.IGNORECASE):
        parts.append(now_line(timezone))
    return " ".join(parts)


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))
