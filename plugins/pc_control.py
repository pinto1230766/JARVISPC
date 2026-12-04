"""Plugin Jarvis : contrôle du bureau Windows (presse-papiers, fenêtres, raccourcis clavier)."""

import json
import re
import subprocess
from typing import Any

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _escape_ps_wildcard(text: str) -> str:
    """Échappe les jokers PowerShell (-like : *, ?, [, ], `) puis les apostrophes."""
    escaped = re.sub(r"([`*?\[\]])", r"`\1", str(text))
    return escaped.replace("'", "''")


def _run_ps(script: str, timeout: int = 12) -> tuple[bool, str, str]:
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        return proc.returncode == 0, proc.stdout.strip(), proc.stderr.strip()
    except Exception as exc:
        return False, "", str(exc)


def _get_clipboard(_args: dict[str, Any]) -> dict[str, Any]:
    ok, out, err = _run_ps("Get-Clipboard -Raw")
    if not ok:
        return {"ok": False, "error": err or "Impossible de lire le presse-papiers."}
    return {"ok": True, "text": out[:5000]}


def _set_clipboard(args: dict[str, Any]) -> dict[str, Any]:
    text = str(args.get("text", ""))
    escaped = text.replace("'", "''")
    ok, _, err = _run_ps(f"Set-Clipboard -Value '{escaped}'")
    if not ok:
        return {"ok": False, "error": err or "Impossible d'écrire dans le presse-papiers."}
    return {"ok": True, "chars": len(text)}


def _list_windows(_args: dict[str, Any]) -> dict[str, Any]:
    script = (
        "Get-Process | Where-Object { $_.MainWindowTitle -ne '' } | "
        "Select-Object Id, ProcessName, MainWindowTitle | ConvertTo-Json -Compress"
    )
    ok, out, err = _run_ps(script)
    if not ok:
        return {"ok": False, "error": err}
    if not out:
        return {"ok": True, "windows": []}
    try:
        parsed = json.loads(out)
        if isinstance(parsed, dict):
            parsed = [parsed]
        return {"ok": True, "count": len(parsed), "windows": parsed[:40]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _focus_window(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("title_or_process", "")).strip()
    if not query:
        return {"ok": False, "error": "Paramètre 'title_or_process' requis."}
    escaped = _escape_ps_wildcard(query)
    script = f"""
$wshell = New-Object -ComObject WScript.Shell
$p = Get-Process | Where-Object {{ $_.MainWindowTitle -like '*{escaped}*' -or $_.ProcessName -like '*{escaped}*' }} | Select-Object -First 1
if (-not $p) {{ Write-Output "NOT_FOUND"; exit 1 }}
$ok = $wshell.AppActivate($p.Id)
if ($ok) {{ Write-Output ("FOCUSED:" + $p.ProcessName + " - " + $p.MainWindowTitle) }} else {{ Write-Output "ACTIVATE_FAILED"; exit 1 }}
"""
    ok, out, err = _run_ps(script)
    if ok and out.startswith("FOCUSED:"):
        return {"ok": True, "window": out.replace("FOCUSED:", "", 1)}
    return {"ok": False, "error": out or err or f"Fenêtre '{query}' introuvable."}


def _send_keys(args: dict[str, Any]) -> dict[str, Any]:
    keys = str(args.get("keys", "")).strip()
    if not keys:
        return {"ok": False, "error": "Paramètre 'keys' requis."}
    escaped = keys.replace("'", "''")
    script = f"$wshell = New-Object -ComObject WScript.Shell; $wshell.SendKeys('{escaped}'); Write-Output 'OK'"
    ok, out, err = _run_ps(script)
    return {"ok": ok, "sent": keys, "error": err if not ok else ""}


TOOLS = [
    {
        "name": "get_clipboard",
        "description": "Lit le contenu texte actuel du presse-papiers Windows.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _get_clipboard,
    },
    {
        "name": "set_clipboard",
        "description": "Copie un texte dans le presse-papiers Windows.",
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Texte à placer dans le presse-papiers."},
            },
            "required": ["text"],
        },
        "execute": _set_clipboard,
    },
    {
        "name": "list_windows",
        "description": "Liste toutes les fenêtres d'applications actuellement ouvertes sur le bureau Windows.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _list_windows,
    },
    {
        "name": "focus_window",
        "description": "Met une fenêtre ouverte au premier plan à partir d'un mot de son titre ou du nom de l'application.",
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "title_or_process": {"type": "string", "description": "Ex: Chrome, Code, Notepad, LM Studio."},
            },
            "required": ["title_or_process"],
        },
        "execute": _focus_window,
    },
    {
        "name": "send_keys",
        "description": "Envoie du texte ou des raccourcis clavier à la fenêtre active (syntaxe WScript.Shell.SendKeys, ex: ^c, ^v, {ENTER}).",
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "keys": {"type": "string", "description": "Touches ou texte à envoyer."},
            },
            "required": ["keys"],
        },
        "execute": _send_keys,
    },
]
