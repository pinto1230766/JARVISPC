"""
Plugin Jarvis — Pile Undo thread-safe pour annuler la dernière action réversible
(écriture de fichier, réglage volume/paramètre, etc.), inspirée de Mark-LVI core/undo.py.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

MAX_DEPTH = 15

ROUTING_KEYWORDS = [
    "annule",
    "annuler",
    "undo",
    "reviens en arrière",
    "historique undo",
    "défaire",
    "defaire",
]


@dataclass
class _UndoEntry:
    label: str
    undo: Callable[[], str]
    at: float = field(default_factory=time.time)


_STACK: list[_UndoEntry] = []
_LOCK = threading.Lock()


def push_undo(label: str, undo_fn: Callable[[], str]) -> None:
    """Enregistre une action réversible dans la pile Undo (microsecondes, ne lève jamais d'exception)."""
    if not callable(undo_fn):
        return
    try:
        with _LOCK:
            _STACK.append(_UndoEntry(label=str(label)[:140], undo=undo_fn))
            while len(_STACK) > MAX_DEPTH:
                _STACK.pop(0)
    except Exception:
        pass


def push_file_undo(path: Path, previous_bytes: bytes | None, label: str | None = None) -> None:
    """Helper prêt à l'emploi pour rendre réversible une écriture ou création de fichier."""
    target = Path(path)
    desc = label or (f"modification de {target.name}" if previous_bytes is not None else f"création de {target.name}")

    def _revert() -> str:
        if previous_bytes is None:
            if target.exists():
                target.unlink()
                return f"Fichier supprimé : {target}"
            return f"Fichier déjà absent : {target}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(previous_bytes)
        return f"Contenu précédent restauré ({len(previous_bytes)} octets) : {target}"

    push_undo(desc, _revert)


def history() -> list[str]:
    with _LOCK:
        return [e.label for e in reversed(_STACK)]


def clear() -> None:
    with _LOCK:
        _STACK.clear()


def _exec_undo_last_action(_args: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        entry = _STACK.pop() if _STACK else None
    if entry is None:
        return {
            "ok": False,
            "error": "Rien à annuler : aucune action réversible récente enregistrée dans cette session.",
        }
    try:
        detail = entry.undo() or ""
        return {
            "ok": True,
            "undone": entry.label,
            "detail": detail,
            "remaining": len(history()),
        }
    except Exception as exc:
        return {"ok": False, "error": f"Impossible d'annuler '{entry.label}' : {exc}"}


def _exec_list_undo_history(_args: dict[str, Any]) -> dict[str, Any]:
    items = history()
    return {"ok": True, "count": len(items), "actions": items}


TOOLS = [
    {
        "name": "undo_last_action",
        "description": "Annule la dernière action réversible effectuée par Jarvis (fichier modifié/créé, réglage ajusté).",
        "parameters": {"type": "object", "properties": {}},
        "execute": _exec_undo_last_action,
    },
    {
        "name": "list_undo_history",
        "description": "Liste les actions réversibles récentes enregistrées dans la pile Undo de Jarvis.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _exec_list_undo_history,
    },
]
