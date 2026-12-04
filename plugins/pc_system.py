"""Plugin Jarvis : informations système, ouverture d'applications et commandes PowerShell."""

import ctypes
import datetime
import hashlib
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore[assignment]

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_CONFIRM_TTL_SECONDS = 90.0
_CONFIRM_LOCK = threading.Lock()
_PENDING_CONFIRMATIONS: dict[str, dict[str, Any]] = {}

SAFE_APP_ALIASES: dict[str, list[str]] = {
    "chrome": ["chrome.exe", "chrome"],
    "edge": ["msedge.exe", "msedge"],
    "firefox": ["firefox.exe", "firefox"],
    "notepad": ["notepad.exe"],
    "calc": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "vscode": [
        "code",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe"),
        r"C:\Program Files\Microsoft VS Code\Code.exe",
    ],
    "spotify": [
        "spotify",
        str(Path(os.environ.get("APPDATA", "")) / "Spotify" / "Spotify.exe"),
    ],
    "discord": [
        "discord",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Discord" / "Update.exe"),
    ],
    "steam": [
        "steam",
        r"C:\Program Files (x86)\Steam\steam.exe",
    ],
}

_SENSITIVE_EXEC_EXTS = {
    ".bat", ".ps1", ".cmd", ".vbs", ".exe", ".msi", ".scr", ".com", ".hta", ".wsf", ".js",
}

_DESTRUCTIVE_PS_PATTERNS = (
    re.compile(r"\bRemove-Item\b", re.IGNORECASE),
    re.compile(r"\bFormat-(?!Table\b|List\b|Wide\b|Custom\b|Hex\b)", re.IGNORECASE),
    re.compile(r"\bStop-Computer\b", re.IGNORECASE),
    re.compile(r"\bRestart-Computer\b", re.IGNORECASE),
    re.compile(r"\breg(?:\.exe)?\s+delete\b", re.IGNORECASE),
    re.compile(r"\b(?:Invoke-Expression|iex)\b", re.IGNORECASE),
    re.compile(r"\bSet-ExecutionPolicy\b", re.IGNORECASE),
    re.compile(r"DownloadString\s*\(", re.IGNORECASE),
    re.compile(r"(?:Invoke-WebRequest|iwr|curl|wget)[^\n|;]*\|\s*(?:iex|Invoke-Expression)\b", re.IGNORECASE),
    re.compile(r"\b(?:Clear-Disk|Remove-Partition|Initialize-Disk)\b", re.IGNORECASE),
    re.compile(r"\bshutdown(?:\.exe)?\b", re.IGNORECASE),
)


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


def _is_destructive_powershell(command: str) -> str | None:
    for pat in _DESTRUCTIVE_PS_PATTERNS:
        m = pat.search(command)
        if m:
            return m.group(0)
    return None


def _get_cpu_ram_info() -> tuple[dict[str, Any], dict[str, Any]]:
    cpu_name = platform.processor() or ""
    if winreg is not None and sys.platform == "win32":
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                val, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                if isinstance(val, str) and val.strip():
                    cpu_name = val.strip()
        except OSError:
            pass

    cpu_info: dict[str, Any] = {
        "name": cpu_name or "Unknown",
        "architecture": platform.machine(),
        "cores_logical": os.cpu_count() or 0,
    }
    ram_info: dict[str, Any] = {"used_gb": 0.0, "total_gb": 0.0, "free_gb": 0.0, "percent": 0}

    try:
        import psutil  # type: ignore

        cpu_info["cores_physical"] = psutil.cpu_count(logical=False) or cpu_info["cores_logical"]
        cpu_info["usage_percent"] = psutil.cpu_percent(interval=0.0)
        vm = psutil.virtual_memory()
        ram_info = {
            "used_gb": round(vm.used / (1024**3), 2),
            "total_gb": round(vm.total / (1024**3), 2),
            "free_gb": round(vm.available / (1024**3), 2),
            "percent": int(round(vm.percent)),
        }
        return cpu_info, ram_info
    except Exception:
        pass

    if sys.platform == "win32":
        class _MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        try:
            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                total_gb = round(stat.ullTotalPhys / (1024**3), 2)
                free_gb = round(stat.ullAvailPhys / (1024**3), 2)
                used_gb = round((stat.ullTotalPhys - stat.ullAvailPhys) / (1024**3), 2)
                ram_info = {
                    "used_gb": used_gb,
                    "total_gb": total_gb,
                    "free_gb": free_gb,
                    "percent": int(stat.dwMemoryLoad),
                }
        except Exception:
            pass

    return cpu_info, ram_info


def _pc_info(_args: dict[str, Any]) -> dict[str, Any]:
    drives = []
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if os.path.exists(root):
            try:
                usage = shutil.disk_usage(root)
                drives.append(
                    {
                        "drive": root,
                        "total_gb": round(usage.total / (1024**3), 2),
                        "free_gb": round(usage.free / (1024**3), 2),
                    }
                )
            except OSError:
                pass

    cpu_info, ram_info = _get_cpu_ram_info()
    return {
        "ok": True,
        "datetime": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "user": os.environ.get("USERNAME", ""),
        "cpu": cpu_info,
        "ram": ram_info,
        "drives": drives,
    }


def _resolve_safe_alias(target: str) -> str | None:
    low = target.strip().lower()
    if low.endswith(".exe") and "/" not in low and "\\" not in low:
        low = low[:-4]
    candidates = SAFE_APP_ALIASES.get(low)
    if not candidates:
        return None
    for cand in candidates:
        if "\\" in cand or "/" in cand:
            if Path(cand).exists():
                return cand
        else:
            found = shutil.which(cand)
            if found:
                return found
    return candidates[0]


def _requires_open_confirmation(target: str) -> bool:
    low = target.strip().lower()
    if low.startswith(("http://", "https://")):
        return False
    if _resolve_safe_alias(target) is not None:
        return False
    p = Path(target.strip().strip('"'))
    if p.suffix.lower() in _SENSITIVE_EXEC_EXTS:
        return True
    if re.search(r"\.(?:bat|ps1|cmd|vbs|exe|msi|scr|com|hta|wsf)\b", low):
        return True
    return False


def _open_app_or_path(args: dict[str, Any]) -> dict[str, Any]:
    target = str(args.get("target", "")).strip()
    if not target:
        return {"ok": False, "error": "Paramètre 'target' requis."}
    if "\x00" in target:
        return {"ok": False, "error": "Paramètre 'target' invalide."}

    alias_resolved = _resolve_safe_alias(target)
    if alias_resolved is not None:
        launch_target = alias_resolved
    else:
        if _requires_open_confirmation(target):
            action_key = "open:" + hashlib.sha256(target.lower().encode("utf-8")).hexdigest()[:16]
            if not _consume_confirmation(args.get("confirmation_code", ""), action_key, args.get("confirm")):
                conf_code = _issue_confirmation(action_key)
                return {
                    "ok": False,
                    "needs_confirmation": True,
                    "confirmation_code": conf_code,
                    "expires_in_seconds": int(_CONFIRM_TTL_SECONDS),
                    "target": target,
                    "reason": (
                        f"L'ouverture d'un script ou exécutable arbitraire ('{target}') nécessite une confirmation : "
                        f"relancez avec confirm=true et confirmation_code='{conf_code}'."
                    ),
                }
        launch_target = target

    try:
        os.startfile(launch_target)  # type: ignore[attr-defined]
        return {"ok": True, "opened": launch_target, "alias": alias_resolved is not None}
    except Exception as exc:
        return {"ok": False, "error": f"Impossible d'ouvrir '{target}' : {exc}"}


def _run_powershell(args: dict[str, Any]) -> dict[str, Any]:
    command = str(args.get("command", "")).strip()
    try:
        timeout = max(1, min(int(args.get("timeout_seconds", 25)), 120))
    except (ValueError, TypeError):
        timeout = 25
    if not command:
        return {"ok": False, "error": "Paramètre 'command' requis."}

    matched_danger = _is_destructive_powershell(command)
    if matched_danger:
        action_key = "ps:" + hashlib.sha256(command.encode("utf-8")).hexdigest()[:20]
        if not _consume_confirmation(args.get("confirmation_code", ""), action_key, args.get("confirm")):
            conf_code = _issue_confirmation(action_key)
            return {
                "ok": False,
                "needs_confirmation": True,
                "confirmation_code": conf_code,
                "expires_in_seconds": int(_CONFIRM_TTL_SECONDS),
                "matched_pattern": matched_danger,
                "reason": (
                    f"Commande PowerShell sensible/destructrice détectée ({matched_danger}). "
                    f"Confirmation requise : relancez avec confirm=true et confirmation_code='{conf_code}'."
                ),
            }

    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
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
            "stderr": proc.stderr[:2000],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Commande expirée après {timeout}s."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


TOOLS = [
    {
        "name": "pc_info",
        "description": "Retourne la date/heure actuelle, le nom du PC, l'OS, le CPU, la RAM et l'espace disque libre sur tous les lecteurs.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _pc_info,
    },
    {
        "name": "open_app_or_path",
        "description": (
            "Ouvre une application (alias sûrs : chrome, edge, firefox, notepad, calc, explorer, vscode, spotify, discord, steam), "
            "un fichier, un dossier ou une URL. Exige une confirmation en 2 étapes pour les scripts/exécutables arbitraires."
        ),
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Alias sûr, chemin, ou URL à ouvrir."},
                "confirm": {"type": "boolean", "description": "Confirmation explicite avec confirmation_code pour scripts/exécutables."},
                "confirmation_code": {"type": "string", "description": "Code de confirmation temporaire retourné par le serveur."},
            },
            "required": ["target"],
        },
        "execute": _open_app_or_path,
    },
    {
        "name": "run_powershell",
        "description": "Exécute une commande PowerShell sur le PC Windows (confirmation en 2 étapes requise pour les commandes destructrices).",
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Commande PowerShell à exécuter."},
                "timeout_seconds": {"type": "integer", "description": "Délai max en secondes (défaut 25, max 120)."},
                "confirm": {"type": "boolean", "description": "Confirmation explicite avec confirmation_code si commande destructrice."},
                "confirmation_code": {"type": "string", "description": "Code de confirmation temporaire retourné par le serveur."},
            },
            "required": ["command"],
        },
        "execute": _run_powershell,
    },
]

