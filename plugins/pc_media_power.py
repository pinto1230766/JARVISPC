"""Plugin Jarvis : contrôle multimédia & alimentation Windows (CoreAudio absolu, média, verrouillage, veille)."""

import ctypes
import secrets
import subprocess
import sys
import threading
import time
from typing import Any

ROUTING_KEYWORDS = [
    "volume",
    "son",
    "muet",
    "mute",
    "unmute",
    "verrouille",
    "lock",
    "veille",
    "sleep",
    "lecture",
    "pause",
    "suivant",
    "précédent",
    "precedent",
    "musique",
]

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_CONFIRM_TTL_SECONDS = 90.0
_CONFIRM_LOCK = threading.Lock()
_PENDING_CONFIRMATIONS: dict[str, dict[str, Any]] = {}

_VK_MEDIA_NEXT_TRACK = 0xB0
_VK_MEDIA_PREV_TRACK = 0xB1
_VK_MEDIA_STOP = 0xB2
_VK_MEDIA_PLAY_PAUSE = 0xB3
_KEYEVENTF_KEYUP = 0x0002

_COREAUDIO_CS = r'''
using System;
using System.Runtime.InteropServices;

[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAudioEndpointVolume {
    int RegisterControlChangeNotify(IntPtr pNotify);
    int UnregisterControlChangeNotify(IntPtr pNotify);
    int GetChannelCount(out uint pnChannelCount);
    int SetMasterVolumeLevel(float fLevelDB, ref Guid pguidEventContext);
    int SetMasterVolumeLevelScalar(float fLevel, ref Guid pguidEventContext);
    int GetMasterVolumeLevel(out float pfLevelDB);
    int GetMasterVolumeLevelScalar(out float pfLevel);
    int SetChannelVolumeLevel(uint nChannel, float fLevelDB, ref Guid pguidEventContext);
    int SetChannelVolumeLevelScalar(uint nChannel, float fLevel, ref Guid pguidEventContext);
    int GetChannelVolumeLevel(uint nChannel, out float pfLevelDB);
    int GetChannelVolumeLevelScalar(uint nChannel, out float pfLevel);
    int SetMute([MarshalAs(UnmanagedType.Bool)] bool bMute, ref Guid pguidEventContext);
    int GetMute(out bool pbMute);
}

[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDevice {
    int Activate(ref Guid iid, int dwClsCtx, IntPtr pActivationParams, [MarshalAs(UnmanagedType.IUnknown)] out object ppInterface);
}

[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceEnumerator {
    int EnumAudioEndpoints(int dataFlow, int dwStateMask, out IntPtr ppDevices);
    int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice ppEndpoint);
}

[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
class MMDeviceEnumerator {}

public class JarvisCoreAudio {
    private static IAudioEndpointVolume GetEndpoint() {
        var enumerator = (IMMDeviceEnumerator)(new MMDeviceEnumerator());
        IMMDevice dev;
        Marshal.ThrowExceptionForHR(enumerator.GetDefaultAudioEndpoint(0, 1, out dev));
        var iid = typeof(IAudioEndpointVolume).GUID;
        object obj;
        Marshal.ThrowExceptionForHR(dev.Activate(ref iid, 23, IntPtr.Zero, out obj));
        return (IAudioEndpointVolume)obj;
    }

    public static string GetStatus() {
        var v = GetEndpoint();
        float lvl;
        bool muted;
        Marshal.ThrowExceptionForHR(v.GetMasterVolumeLevelScalar(out lvl));
        Marshal.ThrowExceptionForHR(v.GetMute(out muted));
        return Math.Round(lvl * 100.0) + "|" + (muted ? "1" : "0");
    }

    public static string SetLevel(int percent) {
        var v = GetEndpoint();
        float clamped = Math.Max(0.0f, Math.Min(1.0f, percent / 100.0f));
        Guid ctx = Guid.Empty;
        Marshal.ThrowExceptionForHR(v.SetMasterVolumeLevelScalar(clamped, ref ctx));
        return GetStatus();
    }

    public static string SetMute(bool mute) {
        var v = GetEndpoint();
        Guid ctx = Guid.Empty;
        Marshal.ThrowExceptionForHR(v.SetMute(mute, ref ctx));
        return GetStatus();
    }
}
'''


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


def _run_ps(script: str, timeout: int = 10) -> tuple[bool, str, str]:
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


def _coreaudio_pycaw_op(op: str, value: Any = None) -> tuple[bool, int | None, bool | None, str]:
    try:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL  # type: ignore
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # type: ignore

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        if op == "set_level":
            scalar = max(0.0, min(1.0, float(value) / 100.0))
            volume.SetMasterVolumeLevelScalar(scalar, None)
        elif op == "set_mute":
            volume.SetMute(1 if value else 0, None)
        lvl = int(round(volume.GetMasterVolumeLevelScalar() * 100.0))
        muted = bool(volume.GetMute())
        return True, lvl, muted, "pycaw"
    except Exception as exc:
        return False, None, None, str(exc)


def _coreaudio_ps_op(op: str, value: Any = None) -> tuple[bool, int | None, bool | None, str]:
    if sys.platform != "win32":
        return False, None, None, "CoreAudio Windows uniquement."
    if op == "get":
        call = "[JarvisCoreAudio]::GetStatus()"
    elif op == "set_level":
        pct = max(0, min(100, int(value)))
        call = f"[JarvisCoreAudio]::SetLevel({pct})"
    elif op == "set_mute":
        b = "$true" if value else "$false"
        call = f"[JarvisCoreAudio]::SetMute({b})"
    else:
        return False, None, None, "Opération inconnue"

    script = f"Add-Type -TypeDefinition @'\n{_COREAUDIO_CS}\n'@ -ErrorAction Stop\nWrite-Output ({call})"
    ok, out, err = _run_ps(script, timeout=12)
    if ok and "|" in out:
        last_line = out.splitlines()[-1].strip()
        parts = last_line.split("|", 1)
        if len(parts) == 2:
            try:
                return True, int(float(parts[0])), parts[1] == "1", "coreaudio_ps"
            except ValueError:
                pass
    return False, None, None, err or out or "Échec CoreAudio PowerShell"


def _coreaudio_op(op: str, value: Any = None) -> tuple[bool, int | None, bool | None, str]:
    ok, lvl, muted, backend = _coreaudio_pycaw_op(op, value)
    if ok:
        return ok, lvl, muted, backend
    return _coreaudio_ps_op(op, value)


def _parse_steps(raw_steps: Any, default: int = 5) -> tuple[int | None, str | None]:
    if raw_steps is None:
        return default, None
    if isinstance(raw_steps, bool):
        return None, "Paramètre 'steps' invalide (entier attendu entre 1 et 50)."
    try:
        steps = int(raw_steps)
    except (ValueError, TypeError):
        return None, "Paramètre 'steps' invalide (entier attendu entre 1 et 50)."
    if steps < 1 or steps > 50:
        return max(1, min(steps, 50)), None
    return steps, None


def _get_volume(_args: dict[str, Any]) -> dict[str, Any]:
    ok, lvl, muted, info = _coreaudio_op("get")
    if not ok:
        return {"ok": False, "error": f"Impossible de lire le volume CoreAudio : {info}"}
    return {"ok": True, "volume_percent": lvl, "muted": muted, "backend": info}


def _adjust_volume(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action", "mute")).strip().lower()
    steps, steps_err = _parse_steps(args.get("steps"), default=5)
    if steps_err or steps is None:
        return {"ok": False, "error": steps_err or "Paramètre 'steps' invalide."}

    # 1. Réglage absolu 0..100 %
    if action in ("set", "level", "regler", "régler"):
        raw_level = args.get("level")
        if raw_level is None or isinstance(raw_level, bool):
            return {"ok": False, "error": "Paramètre 'level' (0..100) requis pour action='set'."}
        try:
            target_level = int(round(float(raw_level)))
        except (ValueError, TypeError):
            return {"ok": False, "error": "Paramètre 'level' invalide (nombre 0..100 attendu)."}
        target_level = max(0, min(100, target_level))
        ok, lvl, muted, info = _coreaudio_op("set_level", target_level)
        if not ok:
            return {"ok": False, "error": f"Réglage absolu CoreAudio impossible : {info}"}
        return {"ok": True, "action": "set", "volume_percent": lvl, "muted": muted, "backend": info}

    # 2. Mute explicite on / off / toggle via CoreAudio
    if action in ("mute", "muet", "couper", "mute_on", "on"):
        ok, lvl, muted, info = _coreaudio_op("set_mute", True)
        if ok:
            return {"ok": True, "action": "mute", "volume_percent": lvl, "muted": muted, "backend": info}
    elif action in ("unmute", "demute", "rétablir", "retablir", "mute_off", "off"):
        ok, lvl, muted, info = _coreaudio_op("set_mute", False)
        if ok:
            return {"ok": True, "action": "unmute", "volume_percent": lvl, "muted": muted, "backend": info}
        return {"ok": False, "error": f"Impossible de rétablir le son (unmute) : {info}"}
    elif action in ("toggle_mute", "toggle"):
        ok, _, cur_muted, info = _coreaudio_op("get")
        if ok and cur_muted is not None:
            ok2, lvl2, muted2, info2 = _coreaudio_op("set_mute", not cur_muted)
            if ok2:
                return {"ok": True, "action": "toggle_mute", "volume_percent": lvl2, "muted": muted2, "backend": info2}
    elif action in ("up", "monter", "augmenter", "+"):
        ok, cur_lvl, _, _ = _coreaudio_op("get")
        if ok and cur_lvl is not None:
            new_lvl = min(100, cur_lvl + steps * 2)
            ok2, lvl2, muted2, info2 = _coreaudio_op("set_level", new_lvl)
            if ok2:
                return {"ok": True, "action": "up", "steps": steps, "volume_percent": lvl2, "muted": muted2, "backend": info2}
    elif action in ("down", "baisser", "diminuer", "-"):
        ok, cur_lvl, _, _ = _coreaudio_op("get")
        if ok and cur_lvl is not None:
            new_lvl = max(0, cur_lvl - steps * 2)
            ok2, lvl2, muted2, info2 = _coreaudio_op("set_level", new_lvl)
            if ok2:
                return {"ok": True, "action": "down", "steps": steps, "volume_percent": lvl2, "muted": muted2, "backend": info2}
    else:
        return {"ok": False, "error": "Action attendue : set, up, down, mute, unmute ou toggle_mute."}

    # 3. Fallback SendKeys (touches virtuelles Windows : 173=Mute, 174=VolDown, 175=VolUp)
    if action in ("mute", "muet", "couper", "mute_on", "on", "toggle_mute", "toggle"):
        key_code = "[char]173"
        loops = 1
    elif action in ("up", "monter", "augmenter", "+"):
        key_code = "[char]175"
        loops = steps
    else:
        key_code = "[char]174"
        loops = steps

    script = f"$ws = New-Object -ComObject WScript.Shell; 1..{loops} | ForEach-Object {{ $ws.SendKeys({key_code}) }}; Write-Output 'OK'"
    ok_fb, _, err_fb = _run_ps(script)
    return {
        "ok": ok_fb,
        "action": action,
        "steps": loops,
        "backend": "sendkeys_fallback",
        "error": err_fb if not ok_fb else "",
    }


def _media_control(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action", "")).strip().lower()
    mapping = {
        "play_pause": (_VK_MEDIA_PLAY_PAUSE, 179, "play_pause"),
        "play": (_VK_MEDIA_PLAY_PAUSE, 179, "play_pause"),
        "pause": (_VK_MEDIA_PLAY_PAUSE, 179, "play_pause"),
        "next": (_VK_MEDIA_NEXT_TRACK, 176, "next"),
        "suivant": (_VK_MEDIA_NEXT_TRACK, 176, "next"),
        "prev": (_VK_MEDIA_PREV_TRACK, 177, "prev"),
        "previous": (_VK_MEDIA_PREV_TRACK, 177, "prev"),
        "precedent": (_VK_MEDIA_PREV_TRACK, 177, "prev"),
        "précédent": (_VK_MEDIA_PREV_TRACK, 177, "prev"),
        "stop": (_VK_MEDIA_STOP, 178, "stop"),
    }
    entry = mapping.get(action)
    if not entry:
        return {"ok": False, "error": "Action média attendue : play_pause, next, prev ou stop."}
    vk, ps_char, norm_action = entry

    if sys.platform == "win32":
        try:
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            user32.keybd_event(vk, 0, 0, 0)
            user32.keybd_event(vk, 0, _KEYEVENTF_KEYUP, 0)
            return {"ok": True, "action": norm_action, "backend": "win32_keybd_event"}
        except Exception:
            pass

    script = f"$ws = New-Object -ComObject WScript.Shell; $ws.SendKeys([char]{ps_char}); Write-Output 'OK'"
    ok, _, err = _run_ps(script)
    return {"ok": ok, "action": norm_action, "backend": "sendkeys", "error": err if not ok else ""}


def _lock_pc(_args: dict[str, Any]) -> dict[str, Any]:
    if sys.platform != "win32":
        return {"ok": False, "error": "Verrouillage disponible uniquement sous Windows."}
    try:
        res = ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
        return {"ok": bool(res), "action": "lock_pc"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _sleep_pc(args: dict[str, Any]) -> dict[str, Any]:
    if sys.platform != "win32":
        return {"ok": False, "error": "Mise en veille disponible uniquement sous Windows."}

    action_key = "sleep_pc"
    if not _consume_confirmation(args.get("confirmation_code", ""), action_key, args.get("confirm")):
        conf_code = _issue_confirmation(action_key)
        return {
            "ok": False,
            "needs_confirmation": True,
            "confirmation_code": conf_code,
            "expires_in_seconds": int(_CONFIRM_TTL_SECONDS),
            "reason": (
                "La mise en veille du PC nécessite une confirmation explicite : "
                f"relancez avec confirm=true et confirmation_code='{conf_code}'."
            ),
        }

    try:
        res = ctypes.windll.powrprof.SetSuspendState(0, 1, 0)  # type: ignore[attr-defined]
        if res:
            return {"ok": True, "action": "sleep_pc"}
    except Exception:
        pass

    try:
        proc = subprocess.run(
            ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=_CREATE_NO_WINDOW,
        )
        return {"ok": proc.returncode == 0, "action": "sleep_pc", "stderr": proc.stderr[:300]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


TOOLS = [
    {
        "name": "get_volume",
        "description": "Lit le niveau de volume Windows actuel (0..100%) et l'état muet via CoreAudio.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _get_volume,
    },
    {
        "name": "control_volume",
        "description": (
            "Contrôle le volume sonore Windows via CoreAudio : réglage absolu ('set' avec level 0..100), "
            "monter ('up'), baisser ('down'), couper ('mute'), rétablir ('unmute') ou basculer ('toggle_mute')."
        ),
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "'set', 'up', 'down', 'mute', 'unmute' ou 'toggle_mute'."},
                "level": {"type": "integer", "description": "Volume absolu cible (0 à 100) pour action='set'."},
                "steps": {"type": "integer", "description": "Nombre de crans pour up/down (1..50, défaut 5)."},
            },
            "required": ["action"],
        },
        "execute": _adjust_volume,
    },
    {
        "name": "media_control",
        "description": "Contrôle la lecture multimédia Windows : 'play_pause', 'next', 'prev' ou 'stop'.",
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "'play_pause', 'next', 'prev' ou 'stop'."},
            },
            "required": ["action"],
        },
        "execute": _media_control,
    },
    {
        "name": "lock_pc",
        "description": "Verrouille immédiatement la session Windows (écran de verrouillage).",
        "requires_shell": True,
        "parameters": {"type": "object", "properties": {}},
        "execute": _lock_pc,
    },
    {
        "name": "sleep_pc",
        "description": "Met le PC Windows en veille (confirmation serveur en 2 étapes obligatoire).",
        "requires_shell": True,
        "parameters": {
            "type": "object",
            "properties": {
                "confirm": {"type": "boolean", "description": "Confirmation explicite avec confirmation_code."},
                "confirmation_code": {"type": "string", "description": "Code de confirmation temporaire retourné par le serveur."},
            },
        },
        "execute": _sleep_pc,
    },
]

