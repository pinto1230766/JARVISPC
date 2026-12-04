"""Plugin Jarvis : accès sécurisé aux fichiers et dossiers du PC."""

import hashlib
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

_MAX_SEARCH_DEPTH = 8
_SEARCH_TIMEOUT_SECONDS = 10.0
_CONFIRM_TTL_SECONDS = 90.0
_CONFIRM_LOCK = threading.Lock()
_PENDING_CONFIRMATIONS: dict[str, dict[str, Any]] = {}

_SENSITIVE_FILENAMES = {
    "config.json",
    ".webui_secret_key",
    ".env",
    "id_rsa",
    "id_ed25519",
    "id_dsa",
    "id_ecdsa",
    "authorized_keys",
    "known_hosts",
    "login data",
}
_SENSITIVE_DIR_NAMES = {".ssh", "startup"}
_SENSITIVE_SUBPATHS = (
    "windows/system32",
    "start menu/programs/startup",
    "menu démarrer/programmes/démarrage",
)


def _is_allowed_write_path(path: Path) -> bool:
    """N'autorise l'écriture que dans les espaces de travail prévus pour Jarvis."""
    try:
        candidate = path.expanduser().resolve(strict=False)
        project_root = Path(__file__).resolve().parent.parent
        allowed_roots = (
            project_root,
            project_root / "notes",
            project_root / "documents",
            project_root / "skills",
        )
        for root in allowed_roots:
            resolved_root = root.resolve(strict=False)
            try:
                candidate.relative_to(resolved_root)
                return True
            except ValueError:
                continue
    except (OSError, RuntimeError, ValueError):
        return False
    return False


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


def _is_sensitive_path(path: Path) -> bool:
    """Retourne True si le chemin cible un fichier ou dossier système/sensible protégé."""
    try:
        resolved = path.expanduser().resolve(strict=False)
    except Exception:
        resolved = path.expanduser()

    candidates = [path.expanduser(), resolved]
    for cand in candidates:
        name_low = cand.name.lower()
        if name_low in _SENSITIVE_FILENAMES or name_low.startswith(".env."):
            return True
        parts_low = [part.lower() for part in cand.parts]
        if any(part in _SENSITIVE_DIR_NAMES for part in parts_low):
            return True
        norm = cand.as_posix().lower()
        for sub in _SENSITIVE_SUBPATHS:
            if sub in norm:
                return True
    return False


def _list_dir(args: dict[str, Any]) -> dict[str, Any]:
    raw_path = str(args.get("path", "C:\\") or "C:\\")
    try:
        limit = max(1, min(int(args.get("limit", 60)), 300))
    except (ValueError, TypeError):
        limit = 60
    p = Path(raw_path).expanduser()
    if _is_sensitive_path(p):
        return {"ok": False, "error": f"Accès refusé : dossier sensible protégé ({p})."}
    if not p.exists():
        return {"ok": False, "error": f"Chemin introuvable : {p}"}
    if not p.is_dir():
        return {"ok": False, "error": f"Ce n'est pas un dossier : {p}"}

    entries = []
    try:
        for idx, item in enumerate(sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))):
            if idx >= limit:
                break
            if _is_sensitive_path(item):
                continue
            try:
                size = item.stat().st_size if item.is_file() else None
            except OSError:
                size = None
            entries.append(
                {
                    "name": item.name,
                    "type": "dir" if item.is_dir() else "file",
                    "size_bytes": size,
                }
            )
    except PermissionError as exc:
        return {"ok": False, "error": f"Accès refusé : {exc}"}

    return {"ok": True, "path": str(p), "count": len(entries), "entries": entries}


def _search_files(args: dict[str, Any]) -> dict[str, Any]:
    root = Path(str(args.get("root", "E:\\") or "E:\\")).expanduser()
    pattern = str(args.get("pattern", "*")).strip() or "*"
    try:
        limit = max(1, min(int(args.get("limit", 30)), 200))
    except (ValueError, TypeError):
        limit = 30
    try:
        max_depth = max(1, min(int(args.get("max_depth", _MAX_SEARCH_DEPTH)), _MAX_SEARCH_DEPTH))
    except (ValueError, TypeError):
        max_depth = _MAX_SEARCH_DEPTH

    if _is_sensitive_path(root):
        return {"ok": False, "error": f"Accès refusé : dossier sensible protégé ({root})."}
    if not root.exists():
        return {"ok": False, "error": f"Dossier racine introuvable : {root}"}

    root_resolved = root.resolve(strict=False)
    matches = []
    pattern_lower = pattern.lower()
    started = time.monotonic()
    timed_out = False

    for dirpath, dirnames, filenames in os.walk(root):
        if (time.monotonic() - started) >= _SEARCH_TIMEOUT_SECONDS:
            timed_out = True
            break

        cur_dir = Path(dirpath)
        if _is_sensitive_path(cur_dir):
            dirnames[:] = []
            continue

        try:
            depth = len(cur_dir.resolve(strict=False).relative_to(root_resolved).parts)
        except Exception:
            depth = 0

        if depth >= max_depth:
            dirnames[:] = []
        else:
            # Éviter les dossiers système lourds ou sensibles
            dirnames[:] = [
                d
                for d in dirnames
                if d.lower() not in {"$recycle.bin", "system volume information", "node_modules", ".git", "__pycache__", ".ssh", "startup"}
                and not _is_sensitive_path(cur_dir / d)
            ]

        for fname in filenames:
            if (time.monotonic() - started) >= _SEARCH_TIMEOUT_SECONDS:
                timed_out = True
                break
            fpath = cur_dir / fname
            if _is_sensitive_path(fpath):
                continue
            if pattern_lower in fname.lower() or fpath.match(pattern):
                matches.append(str(fpath))
                if len(matches) >= limit:
                    return {
                        "ok": True,
                        "root": str(root),
                        "pattern": pattern,
                        "matches": matches,
                        "truncated": True,
                        "timed_out": False,
                    }
        if timed_out:
            break

    return {
        "ok": True,
        "root": str(root),
        "pattern": pattern,
        "matches": matches,
        "truncated": timed_out,
        "timed_out": timed_out,
    }


def _read_file(args: dict[str, Any]) -> dict[str, Any]:
    raw_path = str(args.get("path", "")).strip()
    if not raw_path:
        return {"ok": False, "error": "Paramètre 'path' requis."}
    try:
        max_chars = max(100, min(int(args.get("max_chars", 6000)), 50000))
    except (ValueError, TypeError):
        max_chars = 6000
    p = Path(raw_path).expanduser()
    if _is_sensitive_path(p):
        return {"ok": False, "error": f"Accès refusé : fichier sensible protégé ({p.name})."}
    if not p.exists() or not p.is_file():
        return {"ok": False, "error": f"Fichier introuvable : {p}"}
    try:
        content = p.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return {"ok": False, "error": f"Lecture impossible : {exc}"}
    truncated = len(content) > max_chars
    return {"ok": True, "path": str(p), "truncated": truncated, "content": content[:max_chars]}


def _write_file(args: dict[str, Any]) -> dict[str, Any]:
    raw_path = str(args.get("path", "")).strip()
    content = str(args.get("content", ""))
    append = bool(args.get("append", False))
    if not raw_path:
        return {"ok": False, "error": "Paramètre 'path' requis."}
    p = Path(raw_path).expanduser()
    if _is_sensitive_path(p):
        return {"ok": False, "error": f"Écriture refusée : chemin sensible protégé ({p})."}
    if not _is_allowed_write_path(p):
        return {
            "ok": False,
            "error": "Écriture refusée : seuls E:\\JARVISPC et ses dossiers de travail sont autorisés.",
        }

    if p.exists() and not append:
        try:
            canon = str(p.resolve(strict=False)).lower()
        except Exception:
            canon = str(p).lower()
        action_key = "overwrite:" + hashlib.sha256(canon.encode("utf-8")).hexdigest()[:20]
        if not _consume_confirmation(args.get("confirmation_code", ""), action_key, args.get("confirm")):
            conf_code = _issue_confirmation(action_key)
            return {
                "ok": False,
                "needs_confirmation": True,
                "confirmation_code": conf_code,
                "expires_in_seconds": int(_CONFIRM_TTL_SECONDS),
                "path": str(p),
                "reason": (
                    f"Le fichier '{p}' existe déjà. Confirmation requise avant écrasement : "
                    f"relancez avec confirm=true et confirmation_code='{conf_code}'."
                ),
            }

    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        mode = "a" if append else "w"
        with p.open(mode, encoding="utf-8") as f:
            f.write(content)
    except Exception as exc:
        return {"ok": False, "error": f"Écriture impossible : {exc}"}
    return {"ok": True, "path": str(p), "bytes_written": len(content.encode("utf-8")), "append": append}


TOOLS = [
    {
        "name": "list_dir",
        "description": "Liste les fichiers et sous-dossiers d'un répertoire sur le PC.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Chemin complet du dossier (ex: E:\\JARVISPC ou C:\\Users\\FP123\\Desktop)."},
                "limit": {"type": "integer", "description": "Nombre maximal d'entrées à retourner (défaut 60)."},
            },
            "required": ["path"],
        },
        "execute": _list_dir,
    },
    {
        "name": "search_files",
        "description": "Recherche des fichiers par nom ou motif dans un dossier du PC (profondeur max 8, timeout 10s).",
        "parameters": {
            "type": "object",
            "properties": {
                "root": {"type": "string", "description": "Dossier racine où chercher (ex: E:\\ ou C:\\Users\\FP123\\Documents)."},
                "pattern": {"type": "string", "description": "Mot-clé ou motif (ex: *.pdf ou facture)."},
                "limit": {"type": "integer", "description": "Nombre max de résultats (défaut 30)."},
                "max_depth": {"type": "integer", "description": "Profondeur maximale de recherche (défaut 8, max 8)."},
            },
            "required": ["root", "pattern"],
        },
        "execute": _search_files,
    },
    {
        "name": "read_file",
        "description": "Lit le contenu d'un fichier texte sur le PC (fichiers système/secrets bloqués).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Chemin complet du fichier à lire."},
                "max_chars": {"type": "integer", "description": "Nombre max de caractères (défaut 6000)."},
            },
            "required": ["path"],
        },
        "execute": _read_file,
    },
    {
        "name": "write_file",
        "description": "Crée ou modifie un fichier texte dans E:\\JARVISPC (confirmation 2 étapes requise avant écrasement d'un fichier existant).",
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Chemin complet du fichier."},
                "content": {"type": "string", "description": "Contenu texte à écrire."},
                "append": {"type": "boolean", "description": "Ajouter à la fin au lieu d'écraser (défaut false)."},
                "confirm": {"type": "boolean", "description": "Confirmation explicite avec confirmation_code avant écrasement."},
                "confirmation_code": {"type": "string", "description": "Code de confirmation temporaire retourné par le serveur."},
            },
            "required": ["path", "content"],
        },
        "execute": _write_file,
    },
]

