"""
Plugin Jarvis : intégration locale de Graphify (graphe de connaissances code + docs).
Permet à jarvis et jarvis-coder de construire et interroger graphify-out/graph.json
(query, explain, path) 100 % en local.
"""

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _validate_cli_arg(value: str, label: str) -> str | None:
    clean = str(value or "").strip()
    if not clean:
        return f"Paramètre '{label}' requis."
    if "\x00" in clean:
        return f"Paramètre '{label}' invalide."
    if clean.startswith("-"):
        return f"Argument invalide pour '{label}' : ne peut pas commencer par '-'."
    return None


def _find_graphify_exe() -> str | None:
    found = shutil.which("graphify")
    if found:
        return found
    for candidate in (
        Path.home() / ".local" / "bin" / "graphify.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "uv" / "tools" / "graphifyy" / "Scripts" / "graphify.exe",
    ):
        if candidate.exists():
            return str(candidate)
    return None


def _run_graphify(args: list[str], cwd: Path | None = None, timeout: int = 90) -> dict[str, Any]:
    exe = _find_graphify_exe()
    if not exe:
        return {"ok": False, "error": "CLI 'graphify' introuvable. Installez avec : uv tool install graphifyy[ollama,pdf]"}
    try:
        proc = subprocess.run(
            [exe] + args,
            cwd=str(cwd or PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout[:5000],
            "stderr": proc.stderr[:1500],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"graphify expiré après {timeout}s."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _graphify_build(args: dict[str, Any]) -> dict[str, Any]:
    target = str(args.get("path", ".")).strip() or "."
    err = _validate_cli_arg(target, "path")
    if err:
        return {"ok": False, "error": err}
    candidate = (PROJECT_ROOT / target).resolve()
    try:
        candidate.relative_to(PROJECT_ROOT.resolve())
    except ValueError:
        return {"ok": False, "error": "Le paramètre 'path' doit rester dans E:\\JARVISPC."}
    code_only = bool(args.get("code_only", True))
    cmd = ["extract", target]
    if code_only:
        cmd.append("--code-only")
    else:
        cmd.extend(["--backend", "ollama"])
    res = _run_graphify(cmd, timeout=180)
    if res.get("ok"):
        # Générer aussi la vue HTML interactive si absente
        html_path = PROJECT_ROOT / "graphify-out" / "graph.html"
        res["graph_html"] = str(html_path) if html_path.exists() else None
    return res


def _graphify_query(args: dict[str, Any]) -> dict[str, Any]:
    question = str(args.get("question", "")).strip()
    err = _validate_cli_arg(question, "question")
    if err:
        return {"ok": False, "error": err}
    return _run_graphify(["query", question], timeout=30)


def _graphify_explain(args: dict[str, Any]) -> dict[str, Any]:
    symbol = str(args.get("symbol", "")).strip()
    err = _validate_cli_arg(symbol, "symbol")
    if err:
        return {"ok": False, "error": err}
    return _run_graphify(["explain", symbol], timeout=30)


def _graphify_path(args: dict[str, Any]) -> dict[str, Any]:
    src = str(args.get("source", "")).strip()
    dst = str(args.get("target", "")).strip()
    err_src = _validate_cli_arg(src, "source")
    if err_src:
        return {"ok": False, "error": err_src}
    err_dst = _validate_cli_arg(dst, "target")
    if err_dst:
        return {"ok": False, "error": err_dst}
    return _run_graphify(["path", src, dst], timeout=30)


TOOLS = [
    {
        "name": "graphify_build",
        "description": "Construit ou met à jour le graphe de connaissances Graphify (graphify-out/graph.json + graph.html) sur E:\\JARVISPC ou un dossier cible.",
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Dossier cible (défaut '.' pour E:\\JARVISPC)."},
                "code_only": {"type": "boolean", "description": "Analyser uniquement le code en AST ultra-rapide (défaut true)."},
            },
        },
        "execute": _graphify_build,
    },
    {
        "name": "graphify_query",
        "description": "Interroge le graphe de connaissances Graphify en langage naturel au lieu de parcourir tous les fichiers.",
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "Question sur l'architecture, les dépendances ou le code."},
            },
            "required": ["question"],
        },
        "execute": _graphify_query,
    },
    {
        "name": "graphify_explain",
        "description": "Explique un nœud, une fonction ou une classe précise et toutes ses connexions dans le graphe Graphify.",
        "parameters": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "Nom du composant, de la classe ou de la fonction."},
            },
            "required": ["symbol"],
        },
        "execute": _graphify_explain,
    },
    {
        "name": "graphify_path",
        "description": "Trace le plus court chemin de dépendances entre deux composants dans le graphe Graphify.",
        "parameters": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Composant de départ."},
                "target": {"type": "string", "description": "Composant d'arrivée."},
            },
            "required": ["source", "target"],
        },
        "execute": _graphify_path,
    },
]
