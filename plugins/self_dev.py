"""
Plugin Jarvis : environnement d'auto-développement sécurisé (mode IDE sur E:\\JARVISPC).
Permet à Jarvis (via jarvis-coder) de lire, chercher, modifier et créer du code dans
son propre dossier E:\\JARVISPC avec :
  - Sauvegarde automatique dans .backups/ avant chaque modification
  - Vérification syntaxique Python (compile) avec rollback automatique en cas d'erreur
  - Rechargement à chaud des plugins après modification
"""

import datetime
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKUPS_DIR = PROJECT_ROOT / ".backups"
IGNORED_DIRS = {
    "open-webui-venv",
    "open-webui-data",
    ".backups",
    "__pycache__",
    ".git",
    "captures_screen",
    "uploads",
    "graphify-out",
    "traces",
}
_SENSITIVE_FILENAMES = {
    "config.json",
    ".webui_secret_key",
    ".env",
    "id_rsa",
    "id_ed25519",
}
_SENSITIVE_DIRS = {".ssh"}


def _is_sensitive_path(path: Path) -> bool:
    name_low = path.name.lower()
    if name_low in _SENSITIVE_FILENAMES or name_low.startswith(".env."):
        return True
    return any(part.lower() in _SENSITIVE_DIRS for part in path.parts)


def _iter_project_files() -> list[Path]:
    """Parcourt le projet en élaguant immédiatement les dossiers ignorés."""
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(PROJECT_ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS and d.lower() not in _SENSITIVE_DIRS)
        base = Path(dirpath)
        for fname in sorted(filenames):
            candidate = base / fname
            if _is_sensitive_path(candidate):
                continue
            files.append(candidate)
    return files


def _resolve_in_project(rel_path: str) -> tuple[Path | None, str]:
    clean = str(rel_path or "").strip().lstrip("/\\")
    if not clean:
        return None, "Chemin relatif requis (ex: plugins/mon_plugin.py)."
    candidate = (PROJECT_ROOT / clean).resolve()
    try:
        candidate.relative_to(PROJECT_ROOT.resolve())
    except ValueError:
        return None, "Accès limité au dossier projet E:\\JARVISPC pour l'auto-développement."
    if any(part in IGNORED_DIRS for part in candidate.parts):
        return None, f"Dossier protégé/ignoré : {clean}"
    if _is_sensitive_path(candidate):
        return None, f"Accès refusé : fichier sensible protégé ({candidate.name})."
    return candidate, ""


def _backup_file(path: Path) -> str:
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    rel_flat = path.relative_to(PROJECT_ROOT).as_posix().replace("/", "__")
    bpath = BACKUPS_DIR / f"{stamp}__{rel_flat}"
    shutil.copy2(path, bpath)
    return str(bpath)


def _dev_list_code(_args: dict[str, Any]) -> dict[str, Any]:
    files = []
    for p in _iter_project_files():
        if _is_sensitive_path(p):
            continue
        rel = p.relative_to(PROJECT_ROOT)
        if p.suffix.lower() in {".py", ".json", ".md", ".ps1", ".bat", ".txt"}:
            files.append(rel.as_posix())
    return {"ok": True, "root": str(PROJECT_ROOT), "count": len(files), "files": files[:120]}


def _dev_search_code(args: dict[str, Any]) -> dict[str, Any]:
    pattern = str(args.get("pattern", "")).strip()
    if not pattern:
        return {"ok": False, "error": "Paramètre 'pattern' requis."}
    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        return {"ok": False, "error": f"Expression régulière invalide : {exc}"}
    hits = []
    for p in _iter_project_files():
        if _is_sensitive_path(p):
            continue
        rel = p.relative_to(PROJECT_ROOT)
        if p.suffix.lower() not in {".py", ".json", ".md", ".ps1", ".bat"}:
            continue
        try:
            lines = p.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        except Exception:
            continue
        for idx, line in enumerate(lines, 1):
            if regex.search(line):
                hits.append({"file": rel.as_posix(), "line": idx, "text": line.strip()[:160]})
                if len(hits) >= 40:
                    return {"ok": True, "pattern": pattern, "matches": hits, "truncated": True}
    return {"ok": True, "pattern": pattern, "matches": hits, "truncated": False}


def _dev_read_code(args: dict[str, Any]) -> dict[str, Any]:
    path, err = _resolve_in_project(args.get("rel_path", ""))
    if err or path is None:
        return {"ok": False, "error": err}
    if not path.exists() or not path.is_file():
        return {"ok": False, "error": f"Fichier introuvable : {args.get('rel_path')}"}
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    start = max(1, int(args.get("start_line", 1)))
    end = min(len(lines), int(args.get("end_line", start + 140)))
    numbered = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
    return {"ok": True, "file": path.relative_to(PROJECT_ROOT).as_posix(), "total_lines": len(lines), "start": start, "end": end, "content": numbered}


def _dev_edit_code(args: dict[str, Any]) -> dict[str, Any]:
    path, err = _resolve_in_project(args.get("rel_path", ""))
    if err or path is None:
        return {"ok": False, "error": err}
    if not path.exists():
        return {"ok": False, "error": f"Fichier introuvable : {args.get('rel_path')}"}

    target = str(args.get("target", ""))
    replacement = str(args.get("replacement", ""))
    if not target:
        return {"ok": False, "error": "Paramètre 'target' requis."}

    original = path.read_text(encoding="utf-8-sig", errors="replace")
    if target not in original:
        return {"ok": False, "error": "Bloc 'target' introuvable exactement dans le fichier. Lisez d'abord le fichier avec dev_read_code."}

    updated = original.replace(target, replacement, 1)

    # Vérification syntaxique avant d'écraser si fichier Python
    if path.suffix.lower() == ".py":
        try:
            compile(updated, str(path), "exec")
        except SyntaxError as exc:
            return {"ok": False, "error": f"Rollback automatique : erreur de syntaxe Python ligne {exc.lineno} : {exc.msg}"}

    backup_path = _backup_file(path)
    path.write_text(updated, encoding="utf-8")
    return {
        "ok": True,
        "file": path.relative_to(PROJECT_ROOT).as_posix(),
        "backup": backup_path,
        "syntax_checked": path.suffix.lower() == ".py",
    }


def _dev_create_file(args: dict[str, Any]) -> dict[str, Any]:
    path, err = _resolve_in_project(args.get("rel_path", ""))
    if err or path is None:
        return {"ok": False, "error": err}
    content = str(args.get("content", ""))
    if not content.strip():
        return {"ok": False, "error": "Contenu vide."}

    if path.suffix.lower() == ".py":
        try:
            compile(content, str(path), "exec")
        except SyntaxError as exc:
            return {"ok": False, "error": f"Refusé : erreur de syntaxe Python ligne {exc.lineno} : {exc.msg}"}

    backup_path = _backup_file(path) if path.exists() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return {
        "ok": True,
        "file": path.relative_to(PROJECT_ROOT).as_posix(),
        "backup": backup_path,
        "syntax_checked": path.suffix.lower() == ".py",
    }


def _dev_rollback(args: dict[str, Any]) -> dict[str, Any]:
    path, err = _resolve_in_project(args.get("rel_path", ""))
    if err or path is None:
        return {"ok": False, "error": err}
    if not BACKUPS_DIR.exists():
        return {"ok": False, "error": "Aucune sauvegarde disponible dans .backups/."}

    rel_flat = path.relative_to(PROJECT_ROOT).as_posix().replace("/", "__")
    matches = sorted(BACKUPS_DIR.glob(f"*__{rel_flat}"), reverse=True)
    if not matches:
        return {"ok": False, "error": f"Aucune sauvegarde trouvée pour {args.get('rel_path')}."}

    latest = matches[0]
    shutil.copy2(latest, path)
    return {"ok": True, "restored": path.relative_to(PROJECT_ROOT).as_posix(), "from_backup": latest.name}


def _dev_verify_and_reload(_args: dict[str, Any]) -> dict[str, Any]:
    errors = []
    checked = 0
    for py in _iter_project_files():
        if py.suffix.lower() != ".py":
            continue
        rel = py.relative_to(PROJECT_ROOT)
        checked += 1
        try:
            compile(py.read_text(encoding="utf-8-sig", errors="replace"), str(py), "exec")
        except SyntaxError as exc:
            errors.append(f"{rel.as_posix()}:{exc.lineno}: {exc.msg}")

    reloaded = None
    sb = sys.modules.get("jarvis_plugin_skill_builder")
    reload_cb = getattr(sb, "_RELOAD_CALLBACK", None) if sb is not None else None
    if callable(reload_cb) and not errors:
        plugins, count = reload_cb()
        reloaded = {"plugins_count": len(plugins), "tools_count": count, "plugins": plugins}

    return {"ok": len(errors) == 0, "files_checked": checked, "syntax_errors": errors, "reloaded": reloaded}


TOOLS = [
    {
        "name": "dev_list_code",
        "description": "Liste tous les fichiers de code du projet Jarvis (E:\\JARVISPC).",
        "parameters": {"type": "object", "properties": {}},
        "execute": _dev_list_code,
    },
    {
        "name": "dev_search_code",
        "description": "Recherche un motif ou une fonction dans tout le code source de Jarvis (comme grep).",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Mot-clé ou regex à chercher dans le code."},
            },
            "required": ["pattern"],
        },
        "execute": _dev_search_code,
    },
    {
        "name": "dev_read_code",
        "description": "Lit un fichier source de Jarvis avec les numéros de ligne.",
        "parameters": {
            "type": "object",
            "properties": {
                "rel_path": {"type": "string", "description": "Chemin relatif dans E:\\JARVISPC (ex: server.py ou plugins/home_assistant.py)."},
                "start_line": {"type": "integer", "description": "Ligne de début (défaut 1)."},
                "end_line": {"type": "integer", "description": "Ligne de fin (défaut start+140)."},
            },
            "required": ["rel_path"],
        },
        "execute": _dev_read_code,
    },
    {
        "name": "dev_edit_code",
        "description": "Modifie précisément un fichier source de Jarvis avec sauvegarde automatique et vérification syntaxique Python (rollback auto si erreur).",
        "requires_write": True,
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "rel_path": {"type": "string", "description": "Chemin relatif dans E:\\JARVISPC."},
                "target": {"type": "string", "description": "Texte exact existant à remplacer."},
                "replacement": {"type": "string", "description": "Nouveau code de remplacement."},
            },
            "required": ["rel_path", "target", "replacement"],
        },
        "execute": _dev_edit_code,
    },
    {
        "name": "dev_create_file",
        "description": "Crée un nouveau fichier (plugin, script, skill) dans E:\\JARVISPC avec vérification syntaxique Python.",
        "requires_write": True,
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "rel_path": {"type": "string", "description": "Chemin relatif dans E:\\JARVISPC (ex: plugins/meteo.py)."},
                "content": {"type": "string", "description": "Contenu complet du fichier."},
            },
            "required": ["rel_path", "content"],
        },
        "execute": _dev_create_file,
    },
    {
        "name": "dev_rollback",
        "description": "Restaure la dernière sauvegarde automatique (.backups/) d'un fichier modifié.",
        "requires_write": True,
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "rel_path": {"type": "string", "description": "Chemin relatif du fichier à restaurer."},
            },
            "required": ["rel_path"],
        },
        "execute": _dev_rollback,
    },
    {
        "name": "dev_verify_and_reload",
        "description": "Vérifie la syntaxe Python de tout le projet Jarvis et recharge les plugins à chaud sans redémarrer.",
        "requires_shell": True,
        "parameters": {"type": "object", "properties": {}},
        "execute": _dev_verify_and_reload,
    },
]
