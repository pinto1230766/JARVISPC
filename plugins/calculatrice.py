"""Plugin Jarvis : calculatrice locale sécurisée par AST Python (sans eval)."""

import ast
import math
import operator
from typing import Any

ROUTING_KEYWORDS = [
    "calcul",
    "calcule",
    "calculatrice",
    "combien font",
    "addition",
    "soustraction",
    "multiplication",
    "division",
    "modulo",
    "puissance",
    "racine carrée",
    "racine carree",
    "sqrt",
    "sinus",
    "cosinus",
    "pourcentage",
]

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_CONSTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}

_SAFE_FUNCS: dict[str, Any] = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "abs": abs,
    "round": round,
    "floor": math.floor,
    "ceil": math.ceil,
    "log": math.log,
    "log10": math.log10,
    "min": min,
    "max": max,
    "pow": pow,
}

_MAX_EXPONENT = 1000.0
_MAX_BASE_FOR_LARGE_EXP = 1e6


def _eval_ast_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("Seuls les nombres réels sont autorisés.")
        return node.value

    if isinstance(node, ast.Name):
        ident = node.id.lower()
        if ident in _SAFE_CONSTS:
            return _SAFE_CONSTS[ident]
        raise ValueError(f"Symbole non autorisé : {node.id}")

    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError("Opérateur unaire non autorisé.")
        return op_fn(_eval_ast_node(node.operand))

    if isinstance(node, ast.BinOp):
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError("Opérateur binaire non autorisé.")
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > _MAX_EXPONENT or (abs(left) > _MAX_BASE_FOR_LARGE_EXP and abs(right) > 10):
                raise ValueError("Exposant trop grand.")
        return op_fn(left, right)

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ValueError("Appel de fonction non autorisé.")
        fn_name = node.func.id.lower()
        fn = _SAFE_FUNCS.get(fn_name)
        if fn is None:
            raise ValueError(f"Fonction mathématique non autorisée : {node.func.id}")
        args = [_eval_ast_node(arg) for arg in node.args]
        if fn_name == "pow" and len(args) >= 2:
            if abs(args[1]) > _MAX_EXPONENT or (abs(args[0]) > _MAX_BASE_FOR_LARGE_EXP and abs(args[1]) > 10):
                raise ValueError("Exposant trop grand.")
        return fn(*args)

    raise ValueError(f"Construction syntaxique non autorisée : {type(node).__name__}")


def _normalize_expression(expression: str) -> str:
    expr = str(expression or "").strip()
    expr = expr.replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-")
    return expr


def evaluate_expression(expression: str) -> float | int:
    """Évalue de façon sûre une expression mathématique via ast.parse."""
    expr = _normalize_expression(expression)
    if not expr or len(expr) > 400:
        raise ValueError("Expression vide ou trop longue (max 400 caractères).")
    tree = ast.parse(expr, mode="eval")
    result = _eval_ast_node(tree)
    if isinstance(result, float):
        if math.isnan(result) or math.isinf(result):
            raise ValueError("Résultat numérique non fini.")
        if result.is_integer() and abs(result) < 1e15:
            return int(result)
        return round(result, 12)
    return result


def calculatrice(expression: str) -> str:
    """Compatibilité : évalue une expression et retourne le résultat en chaîne."""
    try:
        return str(evaluate_expression(expression))
    except ZeroDivisionError:
        return "Erreur : division par zéro."
    except Exception as exc:
        return f"Erreur de calcul : {exc}"


def _calculatrice_tool(args: dict[str, Any]) -> dict[str, Any]:
    expr = str(args.get("expression", "")).strip()
    if not expr:
        return {"ok": False, "error": "Paramètre 'expression' requis."}
    try:
        res = evaluate_expression(expr)
        return {"ok": True, "expression": expr, "result": res}
    except ZeroDivisionError:
        return {"ok": False, "expression": expr, "error": "Division par zéro."}
    except SyntaxError as exc:
        return {"ok": False, "expression": expr, "error": f"Syntaxe mathématique invalide : {exc.msg}"}
    except Exception as exc:
        return {"ok": False, "expression": expr, "error": str(exc)}


TOOLS = [
    {
        "name": "calculatrice",
        "description": (
            "Calcule de manière sécurisée une expression mathématique (+, -, *, /, //, %, **, parenthèses, "
            "décimaux, négatifs) avec fonctions sûres (sqrt, sin, cos, tan, abs, round, floor, ceil, log, log10, min, max, pow, pi, e)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Expression mathématique (ex: '(12.5 + 3.5) * 2', 'sqrt(144)', 'round(sin(pi / 4), 4)').",
                }
            },
            "required": ["expression"],
        },
        "execute": _calculatrice_tool,
    }
]
