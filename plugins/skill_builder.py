"""Plugin Jarvis : auto-création de nouveaux plugins et rechargement à chaud sans redémarrer."""

import ast
import datetime
import hashlib
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any

PLUGINS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PLUGINS_DIR.parent
BACKUPS_DIR = PROJECT_ROOT / ".backups"

_CONFIRM_TTL_SECONDS = 90.0
_CONFIRM_LOCK = threading.Lock()
_PENDING_CONFIRMATIONS: dict[str, dict[str, Any]] = {}

# Callback injecté par server.py au démarrage pour recharger STATE.tools_registry à chaud
_RELOAD_CALLBACK = None

_FORBIDDEN_DIRECT_CALLS = {"eval", "exec", "compile", "__import__", "breakpoint"}
_FORBIDDEN_ATTR_CALLS = {
    ("os", "system"),
    ("os", "popen"),
    ("os", "spawnl"),
    ("os", "spawnle"),
    ("os", "spawnlp"),
    ("os", "spawnlpe"),
    ("os", "spawnv"),
    ("os", "spawnve"),
    ("os", "spawnvp"),
    ("os", "spawnvpe"),
    ("os", "execl"),
    ("os", "execle"),
    ("os", "execlp"),
    ("os", "execlpe"),
    ("os", "execv"),
    ("os", "execve"),
    ("os", "execvp"),
    ("os", "execvpe"),
    ("pty", "spawn"),
    ("pickle", "load"),
    ("pickle", "loads"),
    ("marshal", "loads"),
    ("yaml", "unsafe_load"),
}
_SENSITIVE_STRINGS = (".webui_secret_key", "id_rsa", "id_ed25519", "login data")
_WARN_MODULES = {"subprocess", "ctypes", "socket", "urllib", "http", "shutil", "winreg"}


def set_reload_callback(cb) -> None:
    global _RELOAD_CALLBACK
    _RELOAD_CALLBACK = cb


def _purge_expired_locked(now: float) -> None:
    expired = [k for k, v in _PENDING_CONFIRMATIONS.items() if v["expires_at"] <= now]
    for k in expired:
        _PENDING_CONFIRMATIONS.pop(k, None)


def _issue_confirmation(action_key: str) -> str:
    now = time.monotonic()
    code = secrets.token_hex(3).upper()
    with _CONFIRM_LOCK:
        _purge_expired_locked(now)
        _PENDING_CONFIRMATIONS[code] = {"action_key": action_key, "expires_at": now + _CONFIRM_TTL_SECONDS}
    return code


def _consume_confirmation(code: str, action_key: str, confirm_flag: Any) -> bool:
    if isinstance(confirm_flag, str) and confirm_flag.strip().lower() in ("false", "0", "no", "non"):
        return False
    if confirm_flag is False:
        return False
    clean_code = str(code or "").strip().upper()
    if not clean_code:
        return False
    now = time.monotonic()
    with _CONFIRM_LOCK:
        _purge_expired_locked(now)
        entry = _PENDING_CONFIRMATIONS.get(clean_code)
        if not entry or entry["action_key"] != action_key:
            return False
        _PENDING_CONFIRMATIONS.pop(clean_code, None)
        return True


def _backup_plugin(path: Path) -> str:
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bpath = BACKUPS_DIR / f"{stamp}__plugins__{path.name}"
    shutil.copy2(path, bpath)
    return str(bpath)


def _analyze_plugin_ast(code: str, filename: str) -> tuple[list[str], list[str]]:
    """Analyse AST basique : bloque les patterns manifestement dangereux et avertit sur les capacités sensibles."""
    tree = ast.parse(code, filename=filename)
    errors: list[str] = []
    warnings: list[str] = []

    has_tools = False
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "TOOLS":
                    has_tools = True
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id == "TOOLS":
                has_tools = True
    if not has_tools:
        errors.append("Le plugin doit définir une variable globale TOOLS = [...].")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in _WARN_MODULES:
                    warnings.append(f"Import sensible détecté : {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0]
            if root_mod in _WARN_MODULES:
                warnings.append(f"Import sensible détecté : {node.module}")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                if node.func.id in _FORBIDDEN_DIRECT_CALLS:
                    errors.append(f"Appel interdit détecté : {node.func.id}()")
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                pair = (node.func.value.id, node.func.attr)
                if pair in _FORBIDDEN_ATTR_CALLS:
                    errors.append(f"Appel système interdit : {pair[0]}.{pair[1]}()")
                if pair[0] == "subprocess":
                    for kw in node.keywords:
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and bool(kw.value.value):
                            errors.append("subprocess avec shell=True est interdit.")
                if pair in {("os", "remove"), ("os", "unlink"), ("shutil", "rmtree")}:
                    warnings.append(f"Opération de suppression de fichiers détectée : {pair[0]}.{pair[1]}()")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = node.value.lower()
            for tok in _SENSITIVE_STRINGS:
                if tok in low:
                    errors.append(f"Référence à un chemin/fichier sensible interdite : {tok}")

    # Dédupliquer en conservant l'ordre
    errors = list(dict.fromkeys(errors))
    warnings = list(dict.fromkeys(warnings))
    return errors, warnings


def _reload_plugins(_args: dict[str, Any]) -> dict[str, Any]:
    if _RELOAD_CALLBACK is None:
        return {"ok": False, "error": "Callback de rechargement non initialisé."}
    plugins, count = _RELOAD_CALLBACK()
    return {"ok": True, "plugins": plugins, "tools_count": count}


def _create_plugin(args: dict[str, Any]) -> dict[str, Any]:
    raw_name = str(args.get("name", "")).strip().lower()
    code = str(args.get("code", "")).strip()
    safe_name = re.sub(r"[^a-z0-9_]", "_", raw_name).strip("_")
    if not safe_name or safe_name.startswith("_"):
        return {"ok": False, "error": "Nom de plugin invalide (utilisez lettres minuscules, chiffres et _)."}
    if not code or "TOOLS" not in code:
        return {"ok": False, "error": "Le code du plugin doit définir une liste TOOLS."}

    # Vérification syntaxique et AST avant écriture
    try:
        compile(code, f"{safe_name}.py", "exec")
        ast_errors, ast_warnings = _analyze_plugin_ast(code, f"{safe_name}.py")
    except SyntaxError as exc:
        return {"ok": False, "error": f"Erreur de syntaxe Python ligne {exc.lineno} : {exc.msg}"}

    if ast_errors:
        return {
            "ok": False,
            "error": "Code refusé par l'analyse de sécurité AST : " + " ; ".join(ast_errors),
            "security_issues": ast_errors,
        }

    target = PLUGINS_DIR / f"{safe_name}.py"
    backup_path = None
    if target.exists():
        code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()[:16]
        action_key = f"overwrite_plugin:{safe_name}:{code_hash}"
        if not _consume_confirmation(args.get("confirmation_code", ""), action_key, args.get("confirm")):
            conf_code = _issue_confirmation(action_key)
            return {
                "ok": False,
                "needs_confirmation": True,
                "confirmation_code": conf_code,
                "expires_in_seconds": int(_CONFIRM_TTL_SECONDS),
                "existing_file": str(target),
                "reason": (
                    f"Le plugin '{safe_name}.py' existe déjà. Confirmation requise pour l'écraser "
                    f"(sauvegarde auto dans .backups/) : relancez avec confirm=true et confirmation_code='{conf_code}'."
                ),
            }
        backup_path = _backup_plugin(target)

    target.write_text(code + "\n", encoding="utf-8")

    reloaded = None
    if _RELOAD_CALLBACK is not None:
        plugins, count = _RELOAD_CALLBACK()
        reloaded = {"plugins": plugins, "tools_count": count}

    res: dict[str, Any] = {"ok": True, "file": str(target), "reloaded": reloaded}
    if backup_path:
        res["backup"] = backup_path
    if ast_warnings:
        res["warnings"] = ast_warnings
    return res


TOOLS = [
    {
        "name": "reload_plugins",
        "description": "Recharge à chaud tous les plugins du dossier E:\\JARVISPC\\plugins\\ sans redémarrer Jarvis.",
        "requires_shell": True,
        "parameters": {"type": "object", "properties": {}},
        "execute": _reload_plugins,
    },
    {
        "name": "create_plugin",
        "description": "Crée un nouveau plugin Python dans E:\\JARVISPC\\plugins\\ (après validation AST/syntaxique et confirmation si écrasement) et le recharge à chaud.",
        "requires_write": True,
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Nom du fichier plugin sans .py (ex: meteo_locale)."},
                "code": {"type": "string", "description": "Code Python complet du plugin définissant TOOLS = [...]."},
                "confirm": {"type": "boolean", "description": "Mettre à true uniquement avec confirmation_code lors d'un écrasement."},
                "confirmation_code": {"type": "string", "description": "Code de confirmation temporaire fourni par le serveur en cas d'écrasement."},
            },
            "required": ["name", "code"],
        },
        "execute": _create_plugin,
    },
]

