#!/usr/bin/env python3
"""
Daemon vocal mains-libres 100 % local pour J.A.R.V.I.S (Windows).

Fonctionnalités :
- Détection du mot d'éveil « Hey Jarvis » (openWakeWord ONNX, 16 kHz mono continu)
- Raccourci clavier global Windows (Alt+J par défaut, Win32 RegisterHotKey sans droits admin)
- Capture vocale avec VAD adaptatif sur le bruit ambiant + transcription locale faster-whisper
- Conversation fluide avec fenêtre de suivi de 8 s sans répéter « Hey Jarvis » et interruption instantanée (< 100 ms)
- Lecture TTS locale (WAV natif Piper ou MP3 HenriNeural décodé via ffmpeg) via sounddevice
- Synchronisation temps réel avec le Mode Gaming et le moteur TTS de Jarvis (:4700)
- Icône System Tray dynamique (pystray) + pilule flottante discrète sans vol de focus (tkinter + WS_EX_NOACTIVATE)
"""

from __future__ import annotations

import argparse
import collections
import ctypes
import ctypes.wintypes as wintypes
import http.client
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import math
import os
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import wave
import webbrowser
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config.json"
LOG_PATH = PROJECT_ROOT / "jarvis_voice.log"
VENV_SCRIPTS = PROJECT_ROOT / "open-webui-venv" / "Scripts"
OPEN_WEBUI_URL = "http://127.0.0.1:8080"

SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280  # 80 ms à 16 kHz (taille native openWakeWord)
FRAME_DURATION = FRAME_SAMPLES / float(SAMPLE_RATE)

# États du daemon
STATE_IDLE = "IDLE"
STATE_LISTENING = "LISTENING"
STATE_THINKING = "THINKING"
STATE_SPEAKING = "SPEAKING"
STATE_FOLLOWUP = "FOLLOWUP"
STATE_GAMING = "GAMING"
STATE_MUTED = "MUTED"

STATE_STYLE: dict[str, dict[str, Any]] = {
    STATE_IDLE: {
        "color": "#00D4FF",
        "tray_tooltip": "J.A.R.V.I.S · Prêt (Hey Jarvis / Alt+J)",
        "pill_text": "",
        "show_pill": False,
    },
    STATE_LISTENING: {
        "color": "#22C55E",
        "tray_tooltip": "J.A.R.V.I.S · Écoute…",
        "pill_text": "J.A.R.V.I.S · Écoute…",
        "show_pill": True,
    },
    STATE_THINKING: {
        "color": "#F59E0B",
        "tray_tooltip": "J.A.R.V.I.S · Réflexion…",
        "pill_text": "J.A.R.V.I.S · Réflexion…",
        "show_pill": True,
    },
    STATE_SPEAKING: {
        "color": "#A855F7",
        "tray_tooltip": "J.A.R.V.I.S · Parle…",
        "pill_text": "J.A.R.V.I.S · Parle…",
        "show_pill": True,
    },
    STATE_FOLLOWUP: {
        "color": "#10B981",
        "tray_tooltip": "J.A.R.V.I.S · Suite…",
        "pill_text": "J.A.R.V.I.S · Suite…",
        "show_pill": True,
    },
    STATE_GAMING: {
        "color": "#F97316",
        "tray_tooltip": "J.A.R.V.I.S · Mode Gaming (Alt+J actif)",
        "pill_text": "",
        "show_pill": False,
    },
    STATE_MUTED: {
        "color": "#64748B",
        "tray_tooltip": "J.A.R.V.I.S · Micro muet",
        "pill_text": "",
        "show_pill": False,
    },
}

# Constantes Win32
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SW_SHOWNOACTIVATE = 4
CREATE_NO_WINDOW = 0x08000000
MUTEX_NAME = "Local\\JarvisVoiceDaemonMutex"
ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5
DEFAULT_WHISPER_INITIAL_PROMPT = (
    "Jarvis, Hey Jarvis, allume, éteins, salon, cuisine, chambre, bureau, "
    "volets, chauffage, climatisation, température, mode gaming, cerveau non censuré, "
    "domotique, Home Assistant."
)

CLOSING_PHRASES = {
    "merci",
    "merci jarvis",
    "c est bon",
    "rien",
    "au revoir",
    "stop",
    "annule",
    "annuler",
    "non merci",
    "rien merci",
    "ca va",
    "ca va merci",
    "c est tout",
    "c est tout merci",
}

WHISPER_HALLUCINATION_PHRASES = {
    "sous titres realises par la communaute d amara org",
    "sous titres realises para la communaute d amara org",
    "merci d avoir regarde cette video",
    "merci d avoir regarde",
    "abonne toi",
    "abonnez vous",
}


def setup_logging(verbose: bool = False) -> logging.Logger:
    logger = logging.getLogger("jarvis_voice")
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    try:
        fh = RotatingFileHandler(str(LOG_PATH), maxBytes=1_500_000, backupCount=2, encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except Exception:
        pass
    if sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    return logger


def normalize_phrase(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    lowered = stripped.lower()
    cleaned = re.sub(r"[^a-z0-9]+", " ", lowered).strip()
    return cleaned


def is_closing_phrase(text: str) -> bool:
    norm = normalize_phrase(text)
    if not norm:
        return False
    if norm in CLOSING_PHRASES:
        return True
    return bool(
        re.fullmatch(
            r"(merci|c est bon|rien|au revoir|stop|annule|annuler|non merci|rien merci)(\s+jarvis)?",
            norm,
        )
    )


def is_cancel_phrase(text: str) -> bool:
    norm = normalize_phrase(text)
    return norm in {"stop", "annule", "annuler", "rien", "stop jarvis", "annule jarvis"}


def is_whisper_hallucination(text: str) -> bool:
    norm = normalize_phrase(text)
    if not norm:
        return True
    return norm in WHISPER_HALLUCINATION_PHRASES


def match_hotword_transcript(text: str, wake_words: list[str]) -> tuple[bool, str]:
    """
    Vérifie si une transcription post-VAD commence par ou correspond à un mot d'éveil configuré.
    Retourne (matched, remaining_command).
    """
    raw_text = (text or "").strip()
    norm = normalize_phrase(raw_text)
    if not norm:
        return False, ""

    candidates: list[str] = []
    for w in wake_words or []:
        nw = normalize_phrase(str(w).replace("_", " "))
        if nw and nw not in candidates:
            candidates.append(nw)
    # Préférer les mots d'éveil les plus longs en premier (ex: "hey jarvis" avant "jarvis")
    candidates.sort(key=lambda s: len(s.split()), reverse=True)

    word_spans = list(re.finditer(r"[^\s,;:.!?]+", raw_text))
    norm_tokens = [normalize_phrase(m.group(0)) for m in word_spans]

    for cand in candidates:
        cand_tokens = cand.split()
        k = len(cand_tokens)
        if k == 0 or len(norm_tokens) < k:
            continue
        if norm_tokens[:k] == cand_tokens:
            if len(norm_tokens) == k:
                return True, ""
            end_pos = word_spans[k - 1].end()
            rem = raw_text[end_pos:].lstrip(" ,;:.!?-\t\r\n")
            return True, rem

    return False, ""


class SingleInstanceMutex:
    """Mutex Windows nommé pour empêcher le lancement de plusieurs instances du daemon."""

    def __init__(self, name: str = MUTEX_NAME, logger: logging.Logger | None = None) -> None:
        self.name = name
        self.logger = logger
        self._handle: Any = None
        self._acquired = False

    def acquire(self) -> bool:
        if os.name != "nt":
            self._acquired = True
            return True
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
            kernel32.CreateMutexW.restype = wintypes.HANDLE
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL

            handle = kernel32.CreateMutexW(None, False, self.name)
            last_err = ctypes.get_last_error()
            if not handle:
                if last_err in (ERROR_ALREADY_EXISTS, ERROR_ACCESS_DENIED):
                    return False
                if self.logger:
                    self.logger.warning("CreateMutexW(%s) a retourné NULL (err=%s)", self.name, last_err)
                return False
            if last_err == ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(handle)
                self._handle = None
                self._acquired = False
                return False
            self._handle = handle
            self._acquired = True
            return True
        except Exception as exc:
            if self.logger:
                self.logger.warning("Erreur acquisition mutex %s: %s", self.name, exc)
            return False

    def release(self) -> None:
        if self._handle and os.name == "nt":
            try:
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
                kernel32.CloseHandle.restype = wintypes.BOOL
                kernel32.CloseHandle(self._handle)
            except Exception:
                pass
        self._handle = None
        self._acquired = False


def load_voice_config() -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "host": "127.0.0.1",
        "port": 4700,
        "enabled": True,
        "wake_word": "hey_jarvis",
        "wake_words": ["hey_jarvis"],
        "wake_threshold": 0.5,
        "hotkey": "Alt+J",
        "whisper_model": "small",
        "whisper_device": "cpu",
        "whisper_compute_type": "int8",
        "whisper_initial_prompt": DEFAULT_WHISPER_INITIAL_PROMPT,
        "language": "fr",
        "followup_seconds": 8,
        "beep_enabled": True,
        "overlay_enabled": True,
        "gaming_pause_wakeword": True,
        "log_transcripts": False,
        "input_device": None,
        "api_token": "jarvis",
    }
    if not CONFIG_PATH.exists():
        return defaults
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    except Exception:
        return defaults
    if not isinstance(raw, dict):
        return defaults
    host = str(raw.get("host") or "127.0.0.1").strip()
    if host in ("0.0.0.0", ""):
        host = "127.0.0.1"
    try:
        port = int(raw.get("port") or 4700)
    except Exception:
        port = 4700
    vd = raw.get("voice_daemon") if isinstance(raw.get("voice_daemon"), dict) else {}
    sec = raw.get("security") if isinstance(raw.get("security"), dict) else {}
    cfg = dict(defaults)
    cfg["host"] = host
    cfg["port"] = port
    for key in (
        "enabled",
        "wake_word",
        "wake_threshold",
        "hotkey",
        "whisper_model",
        "whisper_device",
        "whisper_compute_type",
        "whisper_initial_prompt",
        "language",
        "followup_seconds",
        "beep_enabled",
        "overlay_enabled",
        "gaming_pause_wakeword",
        "log_transcripts",
    ):
        if key in vd:
            cfg[key] = vd[key]

    raw_ww = vd.get("wake_words")
    if isinstance(raw_ww, list):
        parsed_ww = [str(w).strip() for w in raw_ww if str(w).strip()]
    elif isinstance(raw_ww, str):
        parsed_ww = [w.strip() for w in raw_ww.split(",") if w.strip()]
    else:
        parsed_ww = []
    if not parsed_ww:
        parsed_ww = [str(cfg.get("wake_word") or "hey_jarvis").strip() or "hey_jarvis"]
    cfg["wake_words"] = parsed_ww

    w_dev = str(cfg.get("whisper_device") or "cpu").strip().lower()
    if w_dev not in ("cpu", "cuda", "auto"):
        w_dev = "cpu"
    cfg["whisper_device"] = w_dev

    w_ct = str(cfg.get("whisper_compute_type") or "int8").strip().lower()
    if w_ct not in ("int8", "float16", "int8_float16", "float32", "default"):
        w_ct = "int8"
    cfg["whisper_compute_type"] = w_ct

    cfg["whisper_initial_prompt"] = str(
        cfg.get("whisper_initial_prompt") if cfg.get("whisper_initial_prompt") is not None else DEFAULT_WHISPER_INITIAL_PROMPT
    ).strip()

    cfg["wake_threshold"] = float(cfg.get("wake_threshold", 0.5))
    cfg["followup_seconds"] = max(1.0, float(cfg.get("followup_seconds", 8)))
    cfg["beep_enabled"] = bool(cfg.get("beep_enabled", True))
    cfg["overlay_enabled"] = bool(cfg.get("overlay_enabled", True))
    cfg["gaming_pause_wakeword"] = bool(cfg.get("gaming_pause_wakeword", True))
    cfg["log_transcripts"] = bool(cfg.get("log_transcripts", False))
    raw_in_dev = vd.get("input_device")
    if isinstance(raw_in_dev, int):
        cfg["input_device"] = raw_in_dev
    elif isinstance(raw_in_dev, str) and raw_in_dev.strip():
        cfg["input_device"] = raw_in_dev.strip()
    else:
        cfg["input_device"] = None

    api_token = str(sec.get("api_token") or "jarvis").strip()
    cfg["api_token"] = api_token or "jarvis"
    return cfg


def parse_hotkey(spec: str) -> tuple[int, int]:
    """Parse une combinaison telle que 'Alt+J' en (modifiers, vk_code)."""
    parts = [p.strip().upper() for p in (spec or "Alt+J").split("+") if p.strip()]
    mods = MOD_NOREPEAT
    vk = 0x4A  # VK_J
    special_vks = {
        "SPACE": 0x20,
        "TAB": 0x09,
        "ENTER": 0x0D,
        "ESC": 0x1B,
        "PAUSE": 0x13,
        "INS": 0x2D,
        "INSERT": 0x2D,
        "DEL": 0x2E,
        "DELETE": 0x2E,
        "HOME": 0x24,
        "END": 0x23,
    }
    for i in range(1, 25):
        special_vks[f"F{i}"] = 0x6F + i
    for p in parts:
        if p in ("ALT", "MENU"):
            mods |= MOD_ALT
        elif p in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif p == "SHIFT":
            mods |= MOD_SHIFT
        elif p in ("WIN", "SUPER", "META"):
            mods |= MOD_WIN
        elif p in special_vks:
            vk = special_vks[p]
        elif len(p) == 1 and ("A" <= p <= "Z" or "0" <= p <= "9"):
            vk = ord(p)
    if mods == MOD_NOREPEAT:
        mods = MOD_ALT | MOD_NOREPEAT
    return mods, vk


def find_ffmpeg() -> str | None:
    candidate = VENV_SCRIPTS / "ffmpeg.exe"
    if candidate.exists():
        return str(candidate)
    return shutil.which("ffmpeg")


def _configure_win32_api() -> tuple[Any, Any]:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.RegisterHotKey.restype = wintypes.BOOL
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.UnregisterHotKey.restype = wintypes.BOOL
    user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.GetMessageW.restype = ctypes.c_int
    user32.PostThreadMessageW.argtypes = [
        wintypes.DWORD,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.PostThreadMessageW.restype = wintypes.BOOL
    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    return user32, kernel32


def load_openwakeword_model(wake_word: str, logger: logging.Logger | None = None) -> tuple[Any | None, str]:
    """Charge openWakeWord avec ONNX en gérant les variantes de nom de modèle."""
    try:
        from openwakeword.model import Model as OWWModel  # type: ignore
    except Exception as exc:
        return None, f"import openwakeword échoué: {exc}"

    attempts: list[str] = []
    # Priorité aux modèles wake word ONNX personnalisés dans E:\JARVISPC\voices\ (ex: jarvis_fr.onnx entraîné sur Colab)
    voices_dir = Path(__file__).resolve().parent / "voices"
    custom_candidates = [
        Path(wake_word),
        voices_dir / "jarvis_fr.onnx",
        voices_dir / f"{wake_word}.onnx",
        voices_dir / "wakeword" / "jarvis_fr.onnx",
    ]
    for cpath in custom_candidates:
        try:
            if cpath.suffix.lower() == ".onnx" and cpath.is_file():
                s = str(cpath)
                if s not in attempts:
                    attempts.append(s)
        except OSError:
            pass
    if wake_word not in attempts:
        attempts.append(wake_word)
    try:
        import openwakeword  # type: ignore

        models_map = getattr(openwakeword, "MODELS", {}) or {}
        for k, meta in models_map.items():
            if k.lower().startswith(wake_word.lower()) and k not in attempts:
                attempts.append(k)
            if isinstance(meta, dict):
                mp = str(meta.get("model_path") or "")
                if mp and Path(mp).exists() and wake_word.lower() in Path(mp).name.lower():
                    if mp not in attempts:
                        attempts.append(mp)
        pkg_dir = Path(openwakeword.__file__).resolve().parent
        for onnx_file in pkg_dir.rglob("*.onnx"):
            if wake_word.lower() in onnx_file.name.lower():
                p_str = str(onnx_file)
                if p_str not in attempts:
                    attempts.append(p_str)
    except Exception:
        pass

    last_err = ""
    for candidate in attempts:
        try:
            model = OWWModel(wakeword_models=[candidate], inference_framework="onnx")
            return model, candidate
        except Exception as exc:
            last_err = str(exc)
            if logger:
                logger.debug("openWakeWord tentative %s échouée: %s", candidate, exc)
    return None, f"impossible de charger {wake_word}: {last_err}"


def decode_audio_to_float32(audio_bytes: bytes, content_type: str) -> tuple[Any, int]:
    """Décode WAV natif (stdlib wave + numpy) ou MP3 (via ffmpeg) en float32 + samplerate."""
    import numpy as np  # type: ignore

    ctype = (content_type or "").lower()
    wav_bytes = audio_bytes

    is_wav = ("wav" in ctype) or (len(audio_bytes) >= 12 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE")
    if not is_wav:
        ffmpeg_exe = find_ffmpeg()
        if not ffmpeg_exe:
            raise RuntimeError("ffmpeg introuvable pour décoder l'audio non-WAV")
        proc = subprocess.run(
            [
                ffmpeg_exe,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-f",
                "wav",
                "-acodec",
                "pcm_s16le",
                "pipe:1",
            ],
            input=audio_bytes,
            capture_output=True,
            timeout=25,
            creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if proc.returncode != 0 or not proc.stdout:
            err_msg = proc.stderr.decode("utf-8", errors="replace").strip()[:200]
            raise RuntimeError(f"ffmpeg décodage échoué (code {proc.returncode}): {err_msg}")
        wav_bytes = proc.stdout

    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        nchannels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        samplerate = wf.getframerate()
        nframes = wf.getnframes()
        raw_frames = wf.readframes(nframes)

    if sampwidth == 2:
        data = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        data = np.frombuffer(raw_frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sampwidth == 1:
        data = (np.frombuffer(raw_frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise RuntimeError(f"Largeur d'échantillon WAV non supportée: {sampwidth}")

    if nchannels > 1:
        data = data.reshape(-1, nchannels)
    return data, int(samplerate)


def build_chime_samples(kind: str = "listen", samplerate: int = 24000) -> Any:
    """Synthétise un discret carillon 2 tons (sinusoïde avec enveloppe douce)."""
    import numpy as np  # type: ignore

    if kind == "listen":
        notes = [(587.33, 0.068), (880.0, 0.095)]  # D5 -> A5
        gap_s = 0.018
        gain = 0.13
    elif kind == "cancel":
        notes = [(523.25, 0.065), (392.0, 0.085)]  # C5 -> G4
        gap_s = 0.015
        gain = 0.10
    else:
        notes = [(659.25, 0.06)]
        gap_s = 0.0
        gain = 0.09

    parts: list[Any] = []
    gap = np.zeros(int(samplerate * gap_s), dtype=np.float32)
    for idx, (freq, dur) in enumerate(notes):
        n = max(1, int(samplerate * dur))
        t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
        env = np.maximum(0.0, np.sin(math.pi * np.linspace(0.0, 1.0, n, dtype=np.float32))) ** 0.75
        tone = (np.sin(2.0 * math.pi * freq * t) * env * gain).astype(np.float32)
        parts.append(tone)
        if idx < len(notes) - 1 and len(gap) > 0:
            parts.append(gap)
    return np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)


def make_tray_icon_image(color_hex: str, size: int = 64) -> Any:
    """Dessine dynamiquement une icône circulaire nette aux couleurs de l'état."""
    from PIL import Image, ImageDraw  # type: ignore

    scale = 4
    dim = size * scale
    img = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Fond sombre élégant + anneau lumineux + coeur
    pad = int(dim * 0.06)
    draw.ellipse((pad, pad, dim - pad, dim - pad), fill="#0B1120")

    ring_pad = int(dim * 0.13)
    ring_w = max(4, int(dim * 0.11))
    draw.ellipse(
        (ring_pad, ring_pad, dim - ring_pad, dim - ring_pad),
        outline=color_hex,
        width=ring_w,
    )

    inner_pad = int(dim * 0.34)
    draw.ellipse(
        (inner_pad, inner_pad, dim - inner_pad, dim - inner_pad),
        fill=color_hex,
    )

    resampling = getattr(Image, "Resampling", Image)
    return img.resize((size, size), resampling.LANCZOS)


class GlobalHotkeyThread(threading.Thread):
    """Thread dédié Win32 RegisterHotKey + GetMessageW (sans droits administrateur)."""

    def __init__(self, hotkey_spec: str, on_trigger: Any, logger: logging.Logger) -> None:
        super().__init__(name="JarvisHotkeyThread", daemon=True)
        self.hotkey_spec = hotkey_spec
        self.mods, self.vk = parse_hotkey(hotkey_spec)
        self.on_trigger = on_trigger
        self.logger = logger
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self.registered = False
        self.error_msg = ""

    def run(self) -> None:
        if os.name != "nt":
            self.error_msg = "Win32 hotkey uniquement disponible sous Windows"
            self._ready.set()
            return
        user32, kernel32 = _configure_win32_api()
        self._thread_id = int(kernel32.GetCurrentThreadId())
        hotkey_id = 1
        ok = bool(user32.RegisterHotKey(None, hotkey_id, self.mods, self.vk))
        if not ok:
            err = ctypes.get_last_error()
            self.error_msg = f"RegisterHotKey({self.hotkey_spec}) échoué (Win32 error={err})"
            self.logger.warning(self.error_msg)
            self._ready.set()
            return

        self.registered = True
        self.logger.info("Raccourci global %s enregistré (mods=0x%X, vk=0x%X)", self.hotkey_spec, self.mods, self.vk)
        self._ready.set()

        msg = wintypes.MSG()
        try:
            while True:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                if msg.message == WM_HOTKEY and msg.wParam == hotkey_id:
                    try:
                        self.on_trigger()
                    except Exception as exc:
                        self.logger.exception("Erreur callback hotkey: %s", exc)
        finally:
            try:
                user32.UnregisterHotKey(None, hotkey_id)
                self.logger.info("Raccourci global %s désenregistré", self.hotkey_spec)
            except Exception:
                pass

    def wait_ready(self, timeout: float = 2.0) -> bool:
        self._ready.wait(timeout)
        return self.registered

    def stop(self) -> None:
        if os.name != "nt" or not self._thread_id:
            return
        try:
            user32, _ = _configure_win32_api()
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        except Exception:
            pass


class FloatingPillOverlay:
    """Pilule flottante discrète (tkinter sur le thread principal, sans jamais voler le focus)."""

    TRANSPARENT_BG = "#010203"
    PILL_BG = "#0B1120"
    TEXT_FG = "#F1F5F9"
    PILL_W = 246
    PILL_H = 44

    def __init__(self, enabled: bool, logger: logging.Logger) -> None:
        import tkinter as tk

        self.tk = tk
        self.enabled = enabled
        self.logger = logger
        self._ui_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._visible = False
        self._pulse_step = 0
        self._current_color = "#22C55E"
        self._current_text = ""
        self._hwnd: int | None = None
        self._destroyed = False

        self.root = tk.Tk()
        self.root.title("J.A.R.V.I.S Voice")
        self.root.overrideredirect(True)
        self.root.configure(bg=self.TRANSPARENT_BG)
        try:
            self.root.attributes("-topmost", True)
            self.root.attributes("-alpha", 0.93)
            self.root.attributes("-transparentcolor", self.TRANSPARENT_BG)
        except Exception:
            pass

        self.canvas = tk.Canvas(
            self.root,
            width=self.PILL_W,
            height=self.PILL_H,
            bg=self.TRANSPARENT_BG,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self._draw_pill("#22C55E", "J.A.R.V.I.S · Écoute…")
        self._position_bottom_center()
        self.root.update_idletasks()
        self._apply_noactivate_style()
        self.root.withdraw()

    def _position_bottom_center(self) -> None:
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(0, (sw - self.PILL_W) // 2)
        y = max(0, sh - self.PILL_H - 68)
        self.root.geometry(f"{self.PILL_W}x{self.PILL_H}+{x}+{y}")

    def _resolve_hwnd(self) -> int | None:
        if os.name != "nt":
            return None
        try:
            user32, _ = _configure_win32_api()
            wid = int(self.root.winfo_id())
            parent = int(user32.GetParent(wid))
            self._hwnd = parent if parent else wid
            return self._hwnd
        except Exception:
            return None

    def _apply_noactivate_style(self) -> None:
        if os.name != "nt":
            return
        hwnd = self._resolve_hwnd()
        if not hwnd:
            return
        try:
            user32 = ctypes.windll.user32
            get_wl = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_wl = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            get_wl.argtypes = [wintypes.HWND, ctypes.c_int]
            get_wl.restype = ctypes.c_ssize_t
            set_wl.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            set_wl.restype = ctypes.c_ssize_t

            ex_style = int(get_wl(hwnd, GWL_EXSTYLE))
            new_style = ex_style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
            set_wl(hwnd, GWL_EXSTYLE, new_style)
        except Exception as exc:
            self.logger.debug("Impossible d'appliquer WS_EX_NOACTIVATE: %s", exc)

    def _draw_rounded_rect(self, x1: int, y1: int, x2: int, y2: int, r: int, **kwargs: Any) -> int:
        pts = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        return self.canvas.create_polygon(pts, smooth=True, **kwargs)

    def _draw_pill(self, color: str, text: str, pulse_bright: bool = True) -> None:
        self.canvas.delete("all")
        w, h = self.PILL_W, self.PILL_H
        self._draw_rounded_rect(
            2,
            2,
            w - 2,
            h - 2,
            r=20,
            fill=self.PILL_BG,
            outline=color,
            width=1.5,
        )
        cx, cy = 24, h // 2
        outer_r = 8 if pulse_bright else 6
        self.canvas.create_oval(
            cx - outer_r,
            cy - outer_r,
            cx + outer_r,
            cy + outer_r,
            fill="",
            outline=color,
            width=1,
        )
        inner_r = 5 if pulse_bright else 4
        self.canvas.create_oval(
            cx - inner_r,
            cy - inner_r,
            cx + inner_r,
            cy + inner_r,
            fill=color,
            outline="",
        )
        self.canvas.create_text(
            42,
            h // 2,
            text=text,
            anchor="w",
            fill=self.TEXT_FG,
            font=("Segoe UI Semibold", 10),
        )

    def post_state(self, state: str) -> None:
        if not self._destroyed:
            self._ui_queue.put(("state", state))

    def post_quit(self) -> None:
        if not self._destroyed:
            self._ui_queue.put(("quit", None))

    def _apply_state_on_main(self, state: str) -> None:
        style = STATE_STYLE.get(state, STATE_STYLE[STATE_IDLE])
        should_show = self.enabled and bool(style.get("show_pill"))
        if not should_show:
            if self._visible:
                self._visible = False
                self.root.withdraw()
            return

        self._current_color = str(style["color"])
        self._current_text = str(style["pill_text"])
        self._draw_pill(self._current_color, self._current_text, pulse_bright=True)
        self._position_bottom_center()
        self._apply_noactivate_style()

        if not self._visible:
            self._visible = True
            self.root.deiconify()
            self._apply_noactivate_style()
            if os.name == "nt" and self._hwnd:
                try:
                    user32, _ = _configure_win32_api()
                    user32.ShowWindow(self._hwnd, SW_SHOWNOACTIVATE)
                    user32.SetWindowPos(
                        self._hwnd,
                        HWND_TOPMOST,
                        0,
                        0,
                        0,
                        0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
                    )
                except Exception:
                    pass

    def _poll_loop(self) -> None:
        if self._destroyed:
            return
        try:
            while True:
                action, payload = self._ui_queue.get_nowait()
                if action == "quit":
                    self._destroyed = True
                    try:
                        self.root.withdraw()
                        self.root.quit()
                        self.root.destroy()
                    except Exception:
                        pass
                    return
                if action == "state":
                    self._apply_state_on_main(str(payload))
        except queue.Empty:
            pass

        if self._visible:
            self._pulse_step = (self._pulse_step + 1) % 8
            if self._pulse_step in (0, 4):
                self._draw_pill(
                    self._current_color,
                    self._current_text,
                    pulse_bright=(self._pulse_step == 0),
                )

        self.root.after(90, self._poll_loop)

    def run_mainloop(self) -> None:
        self.root.after(90, self._poll_loop)
        self.root.mainloop()


class JarvisVoiceDaemon:
    """Orchestrateur complet du daemon vocal mains-libres Jarvis."""

    def __init__(self, cfg: dict[str, Any], logger: logging.Logger) -> None:
        self.cfg = cfg
        self.logger = logger
        self.base_url = f"http://{cfg['host']}:{cfg['port']}"
        self.api_token = str(cfg.get("api_token") or "jarvis")
        self.wake_word = str(cfg["wake_word"])
        self.wake_words: list[str] = list(cfg.get("wake_words") or [self.wake_word])
        if self.wake_word and self.wake_word not in self.wake_words:
            self.wake_words.insert(0, self.wake_word)
        self.tolerant_hotword_enabled: bool = any(
            normalize_phrase(w.replace("_", " ")) != "hey jarvis" for w in self.wake_words
        )
        self.wake_threshold = float(cfg["wake_threshold"])
        self.hotkey = str(cfg["hotkey"])
        self.whisper_model_name = str(cfg["whisper_model"])
        self.whisper_device = str(cfg.get("whisper_device") or "cpu")
        self.whisper_compute_type = str(cfg.get("whisper_compute_type") or "int8")
        self.whisper_initial_prompt = str(cfg.get("whisper_initial_prompt") or "").strip()
        self.language = str(cfg["language"])
        self.followup_seconds = float(cfg["followup_seconds"])
        self.beep_enabled = bool(cfg["beep_enabled"])
        self.overlay_enabled = bool(cfg["overlay_enabled"])
        self.gaming_pause_wakeword = bool(cfg["gaming_pause_wakeword"])
        self.log_transcripts = bool(cfg.get("log_transcripts", False))

        self._state_lock = threading.Lock()
        self._audio_out_lock = threading.Lock()
        self._http_conn_lock = threading.Lock()
        self._active_http_conn: http.client.HTTPConnection | None = None
        self._trigger_mode_lock = threading.Lock()
        self._pending_trigger_mode: str = "direct"

        self.state: str = STATE_IDLE
        self.muted: bool = False
        self.gaming_mode: bool = False
        self.tts_engine: str = "piper"
        self.piper_available: bool = True

        self._stop_event = threading.Event()
        self._trigger_event = threading.Event()
        self._interrupt_event = threading.Event()
        self._stop_speaking_event = threading.Event()
        self._capture_active = threading.Event()

        self._mic_error_event = threading.Event()
        self._mic_last_status: str = ""
        self._mic_last_frame_ts: float = time.monotonic()
        self._mic_consecutive_status_errors: int = 0
        self._mic_reconnect_count: int = 0
        self.last_vad_stats: dict[str, Any] = {}

        self._audio_q: queue.Queue[Any] = queue.Queue(maxsize=160)
        self._capture_q: queue.Queue[Any] = queue.Queue(maxsize=400)
        self._preroll: collections.deque[Any] = collections.deque(maxlen=4)

        self._noise_floor: float = 240.0
        self._last_wake_ts: float = 0.0
        self._speak_start_ts: float = 0.0

        self._oww_model: Any = None
        self._oww_lock = threading.Lock()
        self._whisper_model: Any = None
        self._whisper_ready = threading.Event()
        self._whisper_error: str = ""

        self._history: list[dict[str, str]] = []
        self._last_turn_ts: float = 0.0

        self._input_stream: Any = None
        self._hotkey_thread: GlobalHotkeyThread | None = None
        self._tray_icon: Any = None
        self._overlay: FloatingPillOverlay | None = None
        self._tray_icons_cache: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Gestion d'état & UI
    # ------------------------------------------------------------------
    def _rest_state(self) -> str:
        if self.muted:
            return STATE_MUTED
        if self.gaming_mode and self.gaming_pause_wakeword:
            return STATE_GAMING
        return STATE_IDLE

    def set_state(self, new_state: str) -> None:
        with self._state_lock:
            if new_state == self.state:
                return
            old_state = self.state
            self.state = new_state
        self.logger.info("État vocal: %s -> %s", old_state, new_state)
        if self._overlay is not None:
            self._overlay.post_state(new_state)
        self._update_tray_appearance(new_state)

    def _update_tray_appearance(self, state: str) -> None:
        if self._tray_icon is None:
            return
        style = STATE_STYLE.get(state, STATE_STYLE[STATE_IDLE])
        try:
            img = self._tray_icons_cache.get(state)
            if img is None:
                img = make_tray_icon_image(style["color"])
                self._tray_icons_cache[state] = img
            self._tray_icon.icon = img
            self._tray_icon.title = style["tray_tooltip"]
        except Exception as exc:
            self.logger.debug("Mise à jour icône tray échouée: %s", exc)

    def _refresh_tray_menu(self) -> None:
        if self._tray_icon is None:
            return
        try:
            self._tray_icon.update_menu()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Appels HTTP vers le backend Jarvis (:4700)
    # ------------------------------------------------------------------
    def _auth_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Authorization": f"Bearer {self.api_token}"}
        if extra:
            headers.update(extra)
        return headers

    def _abort_active_http_request(self) -> None:
        with self._http_conn_lock:
            conn = self._active_http_conn
        if conn is None:
            return
        try:
            sock = getattr(conn, "sock", None)
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass
                try:
                    sock.close()
                except Exception:
                    pass
            conn.close()
        except Exception:
            pass

    def _http_request(
        self,
        method: str,
        path: str,
        body_bytes: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 10.0,
        cancellable: bool = False,
    ) -> tuple[int, dict[str, str], bytes]:
        if cancellable and (self._interrupt_event.is_set() or self._stop_event.is_set()):
            return 0, {}, b""

        parsed = urllib.parse.urlsplit(self.base_url)
        host = parsed.hostname or "127.0.0.1"
        is_https = parsed.scheme.lower() == "https"
        port = parsed.port or (443 if is_https else 80)
        base_path = parsed.path.rstrip("/")
        req_path = f"{base_path}{path}" if path.startswith("/") else f"{base_path}/{path}"
        hdrs = self._auth_headers(headers)

        conn_cls = http.client.HTTPSConnection if is_https else http.client.HTTPConnection
        conn = conn_cls(host, port, timeout=timeout)
        if cancellable:
            with self._http_conn_lock:
                self._active_http_conn = conn
        try:
            conn.request(method, req_path, body=body_bytes, headers=hdrs)
            resp = conn.getresponse()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            data = resp.read()
            return int(resp.status), resp_headers, data
        except Exception as exc:
            if cancellable and (self._interrupt_event.is_set() or self._stop_event.is_set()):
                self.logger.debug("Requête HTTP %s %s annulée par interruption", method, path)
                return 0, {}, b""
            raise exc
        finally:
            if cancellable:
                with self._http_conn_lock:
                    if self._active_http_conn is conn:
                        self._active_http_conn = None
            try:
                conn.close()
            except Exception:
                pass

    def _http_get_json(self, path: str, timeout: float = 3.0) -> tuple[int, dict[str, Any]]:
        try:
            status, _hdrs, raw = self._http_request("GET", path, timeout=timeout, cancellable=False)
            text = raw.decode("utf-8", errors="replace")
            try:
                return status, json.loads(text) if text.strip() else {}
            except Exception:
                return status, {"error": text[:200]}
        except Exception as exc:
            return 0, {"error": str(exc)}

    def _http_post_json(
        self,
        path: str,
        payload: dict[str, Any],
        timeout: float = 120.0,
        cancellable: bool = False,
    ) -> tuple[int, dict[str, Any]]:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            status, _hdrs, data = self._http_request(
                "POST",
                path,
                body_bytes=raw,
                headers={"Content-Type": "application/json"},
                timeout=timeout,
                cancellable=cancellable,
            )
            if status == 0:
                return 0, {"cancelled": True}
            body = data.decode("utf-8", errors="replace")
            try:
                return status, json.loads(body) if body.strip() else {}
            except Exception:
                return status, {"error": body[:200]}
        except Exception as exc:
            return 0, {"error": str(exc)}

    def _http_post_bytes(
        self,
        path: str,
        payload: dict[str, Any],
        timeout: float = 45.0,
        cancellable: bool = False,
    ) -> tuple[int, str, bytes]:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            status, hdrs, data = self._http_request(
                "POST",
                path,
                body_bytes=raw,
                headers={"Content-Type": "application/json"},
                timeout=timeout,
                cancellable=cancellable,
            )
            return status, hdrs.get("content-type", ""), data
        except Exception as exc:
            self.logger.warning("Erreur HTTP POST %s: %s", path, exc)
            return 0, "", b""

    def sync_backend_state(self) -> None:
        """Synchronise l'état Gaming et le moteur TTS depuis le backend :4700."""
        changed = False
        code, data = self._http_get_json("/api/gaming", timeout=2.5)
        if code != 200 or "gaming_mode" not in data:
            code, data = self._http_get_json("/api/status", timeout=2.5)
        if code == 200 and "gaming_mode" in data:
            gm = bool(data.get("gaming_mode"))
            if gm != self.gaming_mode:
                self.gaming_mode = gm
                changed = True
                self.logger.info("Synchronisation Mode Gaming -> %s", gm)

        tcode, tdata = self._http_get_json("/api/tts/engine", timeout=2.5)
        if tcode == 200 and isinstance(tdata, dict):
            eng = str(tdata.get("engine") or "").strip().lower()
            if eng in ("piper", "edge") and eng != self.tts_engine:
                self.tts_engine = eng
                changed = True
                self.logger.info("Synchronisation moteur TTS -> %s", eng)
            if "piper_available" in tdata:
                self.piper_available = bool(tdata.get("piper_available"))

        with self._state_lock:
            cur = self.state
        if cur in (STATE_IDLE, STATE_GAMING):
            target = self._rest_state()
            if target != cur:
                self.set_state(target)
        if changed:
            self._refresh_tray_menu()

    def _poll_backend_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.sync_backend_state()
            except Exception as exc:
                self.logger.debug("Erreur sync backend: %s", exc)
            self._stop_event.wait(3.0)

    # ------------------------------------------------------------------
    # Chargement des modèles (Whisper en arrière-plan, openWakeWord au démarrage)
    # ------------------------------------------------------------------
    def _load_whisper_bg(self) -> None:
        try:
            t0 = time.monotonic()
            from faster_whisper import WhisperModel  # type: ignore

            device = self.whisper_device
            compute_type = self.whisper_compute_type
            self.logger.info(
                "Chargement faster-whisper '%s' (%s/%s)…",
                self.whisper_model_name,
                device,
                compute_type,
            )
            attempts: list[tuple[str, str, bool]] = [
                (device, compute_type, True),
                (device, compute_type, False),
            ]
            if device != "cpu" or compute_type != "int8":
                attempts.extend([("cpu", "int8", True), ("cpu", "int8", False)])

            last_exc: Exception | None = None
            for dev, ctype, local_only in attempts:
                try:
                    self._whisper_model = WhisperModel(
                        self.whisper_model_name,
                        device=dev,
                        compute_type=ctype,
                        local_files_only=local_only,
                    )
                    if dev != device or ctype != compute_type:
                        self.logger.warning(
                            "faster-whisper fallback appliqué vers %s/%s",
                            dev,
                            ctype,
                        )
                    break
                except Exception as exc:
                    last_exc = exc
            else:
                assert last_exc is not None
                raise last_exc

            self.logger.info("faster-whisper '%s' prêt en %.2fs", self.whisper_model_name, time.monotonic() - t0)
        except Exception as exc:
            self._whisper_error = str(exc)
            self.logger.error("Impossible de charger faster-whisper '%s': %s", self.whisper_model_name, exc)
        finally:
            self._whisper_ready.set()

    def _init_wakeword(self) -> None:
        oww_target = self.wake_word
        if normalize_phrase(oww_target.replace("_", " ")) != "hey jarvis":
            for cand in self.wake_words:
                if normalize_phrase(cand.replace("_", " ")) == "hey jarvis":
                    oww_target = cand
                    break
        model, info = load_openwakeword_model(oww_target, self.logger)
        if model is not None:
            self._oww_model = model
            self.logger.info("openWakeWord chargé (%s, seuil=%.2f)", info, self.wake_threshold)
        else:
            self._oww_model = None
            self.logger.warning(
                "openWakeWord indisponible (%s) — fonctionnement en mode raccourci global %s%s.",
                info,
                self.hotkey,
                " + hotword VAD" if self.tolerant_hotword_enabled else " uniquement",
            )

    def _reset_wakeword(self) -> None:
        if self._oww_model is None:
            return
        with self._oww_lock:
            try:
                self._oww_model.reset()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Primitives audio sortie thread-safe (sounddevice)
    # ------------------------------------------------------------------
    def _sd_stop(self) -> None:
        with self._audio_out_lock:
            try:
                import sounddevice as sd  # type: ignore

                sd.stop()
            except Exception:
                pass

    def _sd_play(self, samples: Any, samplerate: int) -> None:
        with self._audio_out_lock:
            import sounddevice as sd  # type: ignore

            sd.stop()
            sd.play(samples, samplerate=samplerate, blocking=False)

    def _sd_is_active(self) -> bool:
        with self._audio_out_lock:
            import sounddevice as sd  # type: ignore

            stream = sd.get_stream()
            return bool(stream.active)

    # ------------------------------------------------------------------
    # Déclencheurs (Hey Jarvis / Alt+J / Tray) & Interruption
    # ------------------------------------------------------------------
    def trigger_listen(self, source: str = "hotkey") -> None:
        """Déclenche immédiatement une écoute, en interrompant la parole ou la requête si nécessaire."""
        if self._stop_event.is_set():
            return
        if source in ("wakeword", "hotword_vad"):
            if self.muted or (self.gaming_mode and self.gaming_pause_wakeword):
                return
        elif source in ("hotkey", "tray"):
            if self.muted:
                self.logger.info("Déclenchement %s : micro réactivé temporairement", source)
                self.muted = False
                self._refresh_tray_menu()

        with self._state_lock:
            cur = self.state

        self.logger.info("Déclenchement vocal (%s) depuis état %s", source, cur)
        self._last_wake_ts = time.monotonic()
        self._reset_wakeword()

        with self._trigger_mode_lock:
            self._pending_trigger_mode = "hotword_vad" if source == "hotword_vad" else "direct"

        if cur == STATE_SPEAKING:
            self._interrupt_event.set()
            self._stop_speaking_event.set()
            self._sd_stop()
            self._abort_active_http_request()
        elif cur in (STATE_LISTENING, STATE_FOLLOWUP, STATE_THINKING):
            if source in ("hotkey", "tray"):
                self._interrupt_event.set()
                self._abort_active_http_request()

        self._trigger_event.set()

    def toggle_mute(self) -> None:
        self.muted = not self.muted
        self.logger.info("Micro muet -> %s", self.muted)
        if self.muted:
            self._interrupt_event.set()
            self._stop_speaking_event.set()
            self._sd_stop()
            self._abort_active_http_request()
            self.set_state(STATE_MUTED)
        else:
            self._reset_wakeword()
            self.set_state(self._rest_state())
        self._refresh_tray_menu()

    def set_tts_engine_async(self, engine: str) -> None:
        def _worker() -> None:
            code, data = self._http_post_json("/api/tts/engine", {"engine": engine}, timeout=5.0)
            if code == 200 and data.get("ok"):
                self.tts_engine = str(data.get("engine") or engine)
                self.logger.info("Moteur TTS changé vers %s", self.tts_engine)
            else:
                self.logger.warning("Échec changement TTS (%s): %s", code, data)
            self._refresh_tray_menu()

        threading.Thread(target=_worker, daemon=True).start()

    def toggle_gaming_async(self) -> None:
        target = not self.gaming_mode

        def _worker() -> None:
            code, data = self._http_post_json("/api/gaming", {"enabled": target}, timeout=8.0)
            if code == 200 and data.get("ok"):
                self.gaming_mode = bool(data.get("gaming_mode", target))
                self.logger.info("Mode Gaming basculé -> %s", self.gaming_mode)
                with self._state_lock:
                    cur = self.state
                if cur in (STATE_IDLE, STATE_GAMING):
                    self.set_state(self._rest_state())
            else:
                self.logger.warning("Échec bascule Mode Gaming (%s): %s", code, data)
            self._refresh_tray_menu()

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Flux micro continu 16 kHz + Détection Wake Word + Auto-reconnexion
    # ------------------------------------------------------------------
    def _handle_mic_status(self, status: Any) -> bool:
        """Analyse un drapeau CallbackFlags/status PortAudio et signale une erreur micro si nécessaire."""
        if not status:
            self._mic_consecutive_status_errors = 0
            return False

        status_str = str(status).strip() or repr(status)
        lower = status_str.lower()
        is_overflow_only = (
            bool(getattr(status, "input_overflow", False))
            and not bool(getattr(status, "input_underflow", False))
            and "underflow" not in lower
            and "error" not in lower
        )
        if is_overflow_only:
            self._mic_consecutive_status_errors += 1
            if self._mic_consecutive_status_errors < 12:
                return False
        self._mic_last_status = status_str
        self._mic_error_event.set()
        return True

    def _audio_callback(self, indata: Any, frames: int, time_info: Any, status: Any) -> None:
        self._mic_last_frame_ts = time.monotonic()
        if status:
            self._handle_mic_status(status)
        frame = indata[:, 0].copy()
        try:
            self._audio_q.put_nowait(frame)
        except queue.Full:
            try:
                self._audio_q.get_nowait()
            except queue.Empty:
                pass
            try:
                self._audio_q.put_nowait(frame)
            except queue.Full:
                pass

    def _close_mic_stream(self) -> None:
        if self._input_stream is not None:
            try:
                self._input_stream.stop()
            except Exception:
                pass
            try:
                self._input_stream.close()
            except Exception:
                pass
            self._input_stream = None

    def _resolve_input_device(self, sd: Any) -> tuple[int | None, str]:
        spec = self.cfg.get("input_device")
        if spec is None or spec == "":
            return None, "default"
        try:
            devs = sd.query_devices()
            if isinstance(spec, int):
                if 0 <= spec < len(devs) and devs[spec].get("max_input_channels", 0) > 0:
                    return spec, str(devs[spec].get("name") or spec)
                self.logger.warning("Micro index %s invalide, repli sur le micro par défaut.", spec)
                return None, "default"
            needle = str(spec).strip().lower()
            for idx, dev in enumerate(devs):
                if dev.get("max_input_channels", 0) > 0 and needle in str(dev.get("name", "")).lower():
                    return idx, str(dev.get("name") or idx)
            self.logger.warning("Micro '%s' introuvable, repli sur le micro par défaut.", spec)
        except Exception as exc:
            self.logger.warning("Erreur résolution micro '%s': %s (repli défaut)", spec, exc)
        return None, "default"

    def _start_mic_stream(self) -> bool:
        try:
            import sounddevice as sd  # type: ignore

            self._close_mic_stream()
            dev_idx, dev_name = self._resolve_input_device(sd)
            self._input_stream = sd.InputStream(
                device=dev_idx,
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="int16",
                blocksize=FRAME_SAMPLES,
                callback=self._audio_callback,
            )
            self._input_stream.start()
            self._mic_last_frame_ts = time.monotonic()
            self._mic_error_event.clear()
            self._mic_consecutive_status_errors = 0
            self.logger.info(
                "Flux microphone 16 kHz mono démarré (device=%s [%s], blocksize=%d)",
                dev_name,
                dev_idx,
                FRAME_SAMPLES,
            )
            return True
        except Exception as exc:
            self._input_stream = None
            self.logger.error("Impossible d'ouvrir le microphone : %s", exc)
            return False

    def _reconnect_mic_with_backoff(
        self,
        reason: str = "disconnect",
        initial_delay: float = 1.0,
        max_delay: float = 30.0,
        max_attempts: int | None = None,
    ) -> bool:
        """Tente de réouvrir le flux microphone avec backoff exponentiel."""
        self._close_mic_stream()
        delay = max(0.05, float(initial_delay))
        attempt = 0
        while not self._stop_event.is_set():
            attempt += 1
            self.logger.warning(
                "Tentative de reconnexion microphone #%d (raison=%s, attente=%.1fs)…",
                attempt,
                reason,
                delay,
            )
            if self._start_mic_stream():
                self._mic_reconnect_count += 1
                self._mic_last_status = ""
                self.logger.info("Microphone reconnecté avec succès (tentative #%d)", attempt)
                return True
            if max_attempts is not None and attempt >= max_attempts:
                return False
            if self._stop_event.wait(delay):
                return False
            delay = min(float(max_delay), delay * 2.0)
        return False

    def _predict_wakeword_score(self, frame: Any) -> float:
        if self._oww_model is None:
            return 0.0
        with self._oww_lock:
            try:
                preds = self._oww_model.predict(frame)
            except Exception as exc:
                self.logger.debug("Erreur prédiction openWakeWord: %s", exc)
                return 0.0
        if not isinstance(preds, dict) or not preds:
            return 0.0
        if self.wake_word in preds:
            return float(preds[self.wake_word])
        return float(max(preds.values()))

    def _audio_monitor_loop(self) -> None:
        import numpy as np  # type: ignore

        idle_onset_streak = 0
        while not self._stop_event.is_set():
            need_reconnect_reason = ""
            if self._mic_error_event.is_set():
                need_reconnect_reason = f"status={self._mic_last_status or 'error'}"
            elif self._input_stream is None:
                need_reconnect_reason = "stream_none"
            elif not getattr(self._input_stream, "active", True):
                need_reconnect_reason = "stream_inactive"
            elif (time.monotonic() - self._mic_last_frame_ts) > 4.0:
                need_reconnect_reason = "stream_stalled"

            if need_reconnect_reason:
                idle_onset_streak = 0
                self._reconnect_mic_with_backoff(reason=need_reconnect_reason)
                continue

            try:
                frame = self._audio_q.get(timeout=0.2)
            except queue.Empty:
                continue

            rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))

            if self._capture_active.is_set():
                idle_onset_streak = 0
                try:
                    self._capture_q.put_nowait((frame, rms))
                except queue.Full:
                    pass
                continue

            self._preroll.append(frame)

            with self._state_lock:
                cur = self.state

            # Mise à jour douce du plancher de bruit ambiant au repos
            if cur in (STATE_IDLE, STATE_GAMING) and rms < max(self._noise_floor * 2.2, 900.0):
                self._noise_floor = max(70.0, min(2500.0, self._noise_floor * 0.96 + rms * 0.04))

            if self.muted or cur == STATE_MUTED:
                idle_onset_streak = 0
                continue
            if self.gaming_mode and self.gaming_pause_wakeword:
                idle_onset_streak = 0
                continue

            now = time.monotonic()
            if cur == STATE_IDLE:
                triggered_oww = False
                if self._oww_model is not None:
                    score = self._predict_wakeword_score(frame)
                    if score >= self.wake_threshold and (now - self._last_wake_ts) >= 1.4:
                        self.logger.info("Mot d'éveil '%s' détecté (score=%.2f)", self.wake_word, score)
                        idle_onset_streak = 0
                        triggered_oww = True
                        self.trigger_listen(source="wakeword")

                if (
                    not triggered_oww
                    and self.tolerant_hotword_enabled
                    and self._whisper_ready.is_set()
                    and self._whisper_model is not None
                    and (now - self._last_wake_ts) >= 1.5
                ):
                    hotword_thresh = min(max(self._noise_floor * 2.8, 350.0), 3400.0)
                    if rms >= hotword_thresh:
                        idle_onset_streak += 1
                        if idle_onset_streak >= 3:
                            idle_onset_streak = 0
                            self.logger.debug("Activité vocale IDLE détectée (hotword post-VAD)")
                            self.trigger_listen(source="hotword_vad")
                    else:
                        idle_onset_streak = 0
            elif cur == STATE_SPEAKING:
                idle_onset_streak = 0
                if self._oww_model is None:
                    continue
                # Ignore les 400 premières ms (écho HP initial) et relève le seuil pendant la parole
                if (now - self._speak_start_ts) < 0.40:
                    continue
                score = self._predict_wakeword_score(frame)
                barge_thresh = min(0.92, max(self.wake_threshold + 0.25, 0.78))
                if score >= barge_thresh and (now - self._last_wake_ts) >= 1.2:
                    self.logger.info("Interruption vocale '%s' détectée (score=%.2f)", self.wake_word, score)
                    self.trigger_listen(source="wakeword")
            else:
                idle_onset_streak = 0

    # ------------------------------------------------------------------
    # Audio sortie : carillon & lecture TTS interruptible (< 100 ms)
    # ------------------------------------------------------------------
    def _play_chime(self, kind: str = "listen") -> None:
        if not self.beep_enabled:
            return
        try:
            samples = build_chime_samples(kind, samplerate=24000)
            self._sd_play(samples, samplerate=24000)
            dur = len(samples) / 24000.0
            end = time.monotonic() + dur + 0.04
            while time.monotonic() < end:
                if self._stop_event.is_set() or self._interrupt_event.is_set():
                    self._sd_stop()
                    return
                time.sleep(0.02)
        except Exception as exc:
            self.logger.debug("Carillon audio ignoré: %s", exc)

    def _speak_answer(self, answer: str) -> bool:
        """
        Synthétise et lit la réponse via /v1/audio/speech.
        Retourne True si la lecture s'est terminée naturellement, False si interrompue ou vide.
        """
        text = (answer or "").strip()
        if not text:
            return True

        code, ctype, audio_bytes = self._http_post_bytes(
            "/v1/audio/speech",
            {"model": "tts-1", "input": text, "response_format": "wav"},
            timeout=45.0,
            cancellable=True,
        )
        if self._interrupt_event.is_set() or self._stop_event.is_set():
            return False
        if code == 204 or not audio_bytes:
            return True
        if code != 200:
            self.logger.warning("TTS /v1/audio/speech HTTP %s (%d octets)", code, len(audio_bytes))
            return True

        try:
            samples, sr = decode_audio_to_float32(audio_bytes, ctype)
        except Exception as exc:
            self.logger.error("Décodage audio TTS échoué: %s", exc)
            return True

        if len(samples) == 0:
            return True

        self._stop_speaking_event.clear()
        self._speak_start_ts = time.monotonic()
        self._reset_wakeword()
        self.set_state(STATE_SPEAKING)

        duration = len(samples) / float(sr)
        interrupted = False
        try:
            self._sd_play(samples, samplerate=sr)
            t0 = time.monotonic()
            deadline = t0 + duration + 1.5
            while time.monotonic() < deadline:
                if self._stop_speaking_event.wait(0.03) or self._stop_event.is_set():
                    self._sd_stop()
                    interrupted = True
                    break
                try:
                    if not self._sd_is_active() and (time.monotonic() - t0) > 0.08:
                        break
                except Exception:
                    if (time.monotonic() - t0) >= duration:
                        break
        except Exception as exc:
            self.logger.error("Erreur lecture audio: %s", exc)
        finally:
            self._reset_wakeword()

        return not interrupted

    # ------------------------------------------------------------------
    # Capture VAD adaptative + Transcription Whisper
    # ------------------------------------------------------------------
    def _capture_utterance(
        self,
        wait_timeout: float,
        is_followup: bool = False,
        end_silence_seconds: float = 1.1,
        max_utterance_seconds: float = 20.0,
        include_preroll: bool | None = None,
    ) -> Any | None:
        """Capture une prise de parole avec VAD adaptatif sur l'énergie RMS."""
        import numpy as np  # type: ignore

        if self._input_stream is None:
            self.logger.warning("Capture impossible : aucun flux micro actif")
            return None

        # Vide la file précédente et active la capture
        while True:
            try:
                self._capture_q.get_nowait()
            except queue.Empty:
                break
        use_preroll = is_followup if include_preroll is None else bool(include_preroll)
        preroll_frames = list(self._preroll) if use_preroll else []
        self._capture_active.set()

        try:
            start_thresh = max(self._noise_floor * 2.4, 280.0)
            start_thresh = min(start_thresh, 3200.0)
            cont_thresh = max(self._noise_floor * 1.55, 170.0)
            cont_thresh = min(cont_thresh, start_thresh * 0.75)

            speech_started = False
            onset_streak = 0
            onset_buf: list[Any] = []
            recorded: list[Any] = []
            silent_frames = 0
            voiced_frames = 0
            frames_seen = 0
            max_rms = 0.0
            max_utterance_frames = max(5, int(max_utterance_seconds / FRAME_DURATION))
            end_silence_frames = max(2, int(math.ceil(end_silence_seconds / FRAME_DURATION)))
            t_start = time.monotonic()

            while not self._stop_event.is_set():
                if self._interrupt_event.is_set():
                    return None
                if self.muted:
                    return None

                if not speech_started and (time.monotonic() - t_start) >= wait_timeout:
                    self.last_vad_stats = {
                        "reason": "timeout",
                        "is_followup": is_followup,
                        "wait_timeout": wait_timeout,
                        "frames_seen": frames_seen,
                        "max_rms": round(max_rms, 2),
                        "noise_floor": round(self._noise_floor, 2),
                        "start_thresh": round(start_thresh, 2),
                    }
                    self.logger.info(
                        "Timeout VAD (followup=%s, wait=%.1fs, frames=%d, rms_max=%.1f, noise_floor=%.1f, thresh=%.1f)",
                        is_followup,
                        wait_timeout,
                        frames_seen,
                        max_rms,
                        self._noise_floor,
                        start_thresh,
                    )
                    return None

                try:
                    frame, rms = self._capture_q.get(timeout=0.15)
                except queue.Empty:
                    continue

                frames_seen += 1
                if rms > max_rms:
                    max_rms = float(rms)

                if not speech_started:
                    # Recalibre légèrement si le bruit ambiant est calme
                    if rms < start_thresh * 0.75:
                        self._noise_floor = max(70.0, min(2500.0, self._noise_floor * 0.95 + rms * 0.05))
                        start_thresh = min(max(self._noise_floor * 2.4, 280.0), 3200.0)
                        cont_thresh = min(max(self._noise_floor * 1.55, 170.0), start_thresh * 0.75)

                    if rms >= start_thresh:
                        onset_streak += 1
                        onset_buf.append(frame)
                        if onset_streak >= 2:
                            speech_started = True
                            voiced_frames = onset_streak
                            if is_followup:
                                self.set_state(STATE_LISTENING)
                            recorded.extend(preroll_frames[-2:])
                            recorded.extend(onset_buf)
                            onset_buf.clear()
                    else:
                        onset_streak = 0
                        onset_buf.clear()
                        preroll_frames.append(frame)
                        if len(preroll_frames) > 4:
                            preroll_frames.pop(0)
                else:
                    recorded.append(frame)
                    if rms >= cont_thresh:
                        voiced_frames += 1
                        silent_frames = 0
                    else:
                        silent_frames += 1

                    if silent_frames >= end_silence_frames:
                        break
                    if len(recorded) >= max_utterance_frames:
                        self.logger.info("Durée max d'énoncé atteinte (%.1f s)", max_utterance_seconds)
                        break

            if not recorded or voiced_frames < 3:
                self.last_vad_stats = {
                    "reason": "too_short",
                    "is_followup": is_followup,
                    "wait_timeout": wait_timeout,
                    "frames_seen": frames_seen,
                    "voiced_frames": voiced_frames,
                    "max_rms": round(max_rms, 2),
                    "noise_floor": round(self._noise_floor, 2),
                    "start_thresh": round(start_thresh, 2),
                }
                self.logger.info(
                    "VAD trop court (followup=%s, frames=%d, voiced=%d, rms_max=%.1f, noise_floor=%.1f)",
                    is_followup,
                    frames_seen,
                    voiced_frames,
                    max_rms,
                    self._noise_floor,
                )
                return None

            audio_i16 = np.concatenate(recorded)
            return audio_i16.astype(np.float32) / 32768.0
        finally:
            self._capture_active.clear()

    def _transcribe(self, audio_f32: Any) -> str:
        if not self._whisper_ready.is_set():
            self.logger.info("Attente fin de chargement faster-whisper…")
            self._whisper_ready.wait(timeout=45.0)
        if self._whisper_model is None:
            self.logger.error("faster-whisper non disponible: %s", self._whisper_error)
            return ""
        try:
            t0 = time.monotonic()
            transcribe_kwargs: dict[str, Any] = {
                "language": self.language,
                "vad_filter": True,
                "beam_size": 1,
            }
            if self.whisper_initial_prompt:
                transcribe_kwargs["initial_prompt"] = self.whisper_initial_prompt
            segments, _info = self._whisper_model.transcribe(audio_f32, **transcribe_kwargs)
            text = " ".join(seg.text.strip() for seg in segments if seg.text and seg.text.strip()).strip()
            elapsed = time.monotonic() - t0
            if self.log_transcripts:
                self.logger.info("STT (%.2fs): %s", elapsed, text)
            else:
                self.logger.info("STT (%.2fs): [confidentiel, %d caractères]", elapsed, len(text))
            return text
        except Exception as exc:
            self.logger.error("Erreur transcription faster-whisper: %s", exc)
            return ""

    # ------------------------------------------------------------------
    # Boucle conversationnelle (Écoute -> STT -> Jarvis -> TTS -> Suivi 8 s)
    # ------------------------------------------------------------------
    def _ask_jarvis(self, user_text: str) -> str:
        now = time.monotonic()
        if self._history and (now - self._last_turn_ts) > 600.0:
            self.logger.info("Historique vocal réinitialisé (> 10 min d'inactivité)")
            self._history.clear()

        messages = list(self._history) + [{"role": "user", "content": user_text}]
        code, data = self._http_post_json(
            "/v1/chat/completions",
            {"model": "jarvis", "stream": False, "messages": messages},
            timeout=120.0,
            cancellable=True,
        )
        if self._interrupt_event.is_set() or self._stop_event.is_set() or data.get("cancelled"):
            return ""
        if code != 200:
            self.logger.warning("Backend Jarvis HTTP %s: %s", code, str(data)[:200])
            return "Désolé Francis, le serveur Jarvis ne répond pas pour le moment."

        choices = data.get("choices") or []
        answer = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            answer = str(msg.get("content") or "").strip()

        if answer:
            self._history.append({"role": "user", "content": user_text})
            self._history.append({"role": "assistant", "content": answer})
            if len(self._history) > 20:  # 10 tours
                self._history = self._history[-20:]
            self._last_turn_ts = time.monotonic()

        return answer

    def _conversation_loop(self) -> None:
        while not self._stop_event.is_set():
            triggered = self._trigger_event.wait(timeout=0.3)
            if not triggered:
                continue
            self._trigger_event.clear()

            with self._trigger_mode_lock:
                trigger_mode = self._pending_trigger_mode
                self._pending_trigger_mode = "direct"

            # Enchaîne les tours tant qu'on a un suivi ou une interruption immédiate
            is_followup = False
            hotword_check = trigger_mode == "hotword_vad"
            while not self._stop_event.is_set():
                if self.muted:
                    self.set_state(STATE_MUTED)
                    break

                self._interrupt_event.clear()
                pre_transcribed_text: str | None = None

                if hotword_check:
                    hotword_check = False
                    audio = self._capture_utterance(
                        wait_timeout=1.5,
                        is_followup=False,
                        end_silence_seconds=0.65,
                        max_utterance_seconds=4.5,
                        include_preroll=True,
                    )
                    if self._stop_event.is_set():
                        break
                    if self._interrupt_event.is_set():
                        self._trigger_event.clear()
                        with self._trigger_mode_lock:
                            hotword_check = self._pending_trigger_mode == "hotword_vad"
                            self._pending_trigger_mode = "direct"
                        is_followup = False
                        continue
                    if audio is None:
                        self.set_state(self._rest_state())
                        break
                    probe_text = self._transcribe(audio)
                    if self._interrupt_event.is_set():
                        self._trigger_event.clear()
                        is_followup = False
                        continue
                    matched, remainder = match_hotword_transcript(probe_text, self.wake_words)
                    if not matched:
                        self.logger.debug("Hotword post-VAD non reconnu (%d chars), retour veille", len(probe_text))
                        self.set_state(self._rest_state())
                        break
                    self.logger.info("Mot d'éveil tolérant détecté via post-VAD")
                    if remainder:
                        pre_transcribed_text = remainder
                    else:
                        self.set_state(STATE_LISTENING)
                        self._play_chime("listen")
                        audio = self._capture_utterance(wait_timeout=6.0, is_followup=False)
                elif is_followup:
                    self.set_state(STATE_FOLLOWUP)
                    audio = self._capture_utterance(wait_timeout=self.followup_seconds, is_followup=True)
                else:
                    self.set_state(STATE_LISTENING)
                    self._play_chime("listen")
                    audio = self._capture_utterance(wait_timeout=6.0, is_followup=False)

                if self._stop_event.is_set():
                    break

                if self._interrupt_event.is_set():
                    # Re-déclenché par Alt+J / Tray pendant l'écoute -> recommence proprement
                    self._trigger_event.clear()
                    is_followup = False
                    hotword_check = False
                    continue

                if pre_transcribed_text is not None:
                    text = pre_transcribed_text
                else:
                    if audio is None:
                        self.set_state(self._rest_state())
                        break
                    self.set_state(STATE_THINKING)
                    text = self._transcribe(audio)

                if self._interrupt_event.is_set():
                    self._trigger_event.clear()
                    is_followup = False
                    hotword_check = False
                    continue

                if not text or is_whisper_hallucination(text):
                    self.logger.info("Énoncé ignoré (vide ou bruit)")
                    self.set_state(self._rest_state())
                    break

                if (is_followup and is_closing_phrase(text)) or (not is_followup and is_cancel_phrase(text)):
                    if self.log_transcripts:
                        self.logger.info("Fin de conversation vocale détectée: '%s'", text)
                    else:
                        self.logger.info("Fin de conversation vocale détectée (%d caractères)", len(text))
                    self.set_state(self._rest_state())
                    break

                self.set_state(STATE_THINKING)
                answer = self._ask_jarvis(text)
                if self._interrupt_event.is_set() or self._stop_event.is_set():
                    self._trigger_event.clear()
                    is_followup = False
                    hotword_check = False
                    continue

                self.sync_backend_state()

                if self._interrupt_event.is_set() or self._stop_event.is_set():
                    self._trigger_event.clear()
                    is_followup = False
                    hotword_check = False
                    continue

                finished_naturally = self._speak_answer(answer)

                if self._stop_event.is_set():
                    break

                if not finished_naturally and (self._interrupt_event.is_set() or self._trigger_event.is_set()):
                    # Interruption par Alt+J ou « Hey Jarvis » -> écoute immédiate du nouvel énoncé !
                    self._trigger_event.clear()
                    is_followup = False
                    hotword_check = False
                    continue

                if self.muted:
                    self.set_state(STATE_MUTED)
                    break

                # Lecture terminée naturellement -> fenêtre de suivi de 8 s sans « Hey Jarvis »
                is_followup = True

    # ------------------------------------------------------------------
    # System Tray (pystray dans un thread daemon)
    # ------------------------------------------------------------------
    def _start_tray(self) -> None:
        try:
            import pystray  # type: ignore
            from pystray import Menu, MenuItem  # type: ignore
        except Exception as exc:
            self.logger.warning("pystray indisponible (%s) — lancement sans icône System Tray.", exc)
            return

        init_style = STATE_STYLE[self._rest_state()]
        init_img = make_tray_icon_image(init_style["color"])
        self._tray_icons_cache[self._rest_state()] = init_img

        menu = Menu(
            MenuItem(
                f"Parler maintenant ({self.hotkey})",
                lambda icon, item: self.trigger_listen(source="tray"),
                default=True,
            ),
            MenuItem(
                "Micro muet",
                lambda icon, item: self.toggle_mute(),
                checked=lambda item: self.muted,
            ),
            Menu.SEPARATOR,
            MenuItem(
                "Voix : Piper FR (100% hors-ligne)",
                lambda icon, item: self.set_tts_engine_async("piper"),
                checked=lambda item: self.tts_engine == "piper",
                radio=True,
            ),
            MenuItem(
                "Voix : HenriNeural (Edge)",
                lambda icon, item: self.set_tts_engine_async("edge"),
                checked=lambda item: self.tts_engine == "edge",
                radio=True,
            ),
            Menu.SEPARATOR,
            MenuItem(
                "Mode Gaming",
                lambda icon, item: self.toggle_gaming_async(),
                checked=lambda item: self.gaming_mode,
            ),
            MenuItem(
                "Ouvrir Open WebUI",
                lambda icon, item: webbrowser.open(OPEN_WEBUI_URL),
            ),
            Menu.SEPARATOR,
            MenuItem(
                "Quitter",
                lambda icon, item: self.shutdown(),
            ),
        )

        self._tray_icon = pystray.Icon(
            "jarvis_voice",
            init_img,
            init_style["tray_tooltip"],
            menu=menu,
        )
        threading.Thread(target=self._tray_icon.run, name="JarvisTrayThread", daemon=True).start()
        self.logger.info("Icône System Tray démarrée")

    # ------------------------------------------------------------------
    # Démarrage & Arrêt propre
    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        if self._stop_event.is_set():
            return
        self.logger.info("Arrêt propre du daemon vocal J.A.R.V.I.S…")
        self._stop_event.set()
        self._interrupt_event.set()
        self._stop_speaking_event.set()
        self._trigger_event.set()

        self._abort_active_http_request()
        self._sd_stop()
        self._close_mic_stream()

        if self._hotkey_thread is not None:
            self._hotkey_thread.stop()

        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass

        if self._overlay is not None:
            self._overlay.post_quit()

    def run(self) -> int:
        self.logger.info(
            "Démarrage J.A.R.V.I.S Voice Daemon (backend=%s, wake=%s, hotkey=%s, whisper=%s)",
            self.base_url,
            self.wake_word,
            self.hotkey,
            self.whisper_model_name,
        )

        # Synchronisation initiale (rapide, non bloquante si backend pas encore prêt)
        try:
            self.sync_backend_state()
        except Exception:
            pass

        # Charge openWakeWord + démarre chargement Whisper en arrière-plan
        self._init_wakeword()
        threading.Thread(target=self._load_whisper_bg, name="JarvisWhisperLoader", daemon=True).start()

        # Démarre le flux micro continu
        self._start_mic_stream()

        # Enregistre le raccourci global Windows Alt+J
        self._hotkey_thread = GlobalHotkeyThread(
            self.hotkey,
            on_trigger=lambda: self.trigger_listen(source="hotkey"),
            logger=self.logger,
        )
        self._hotkey_thread.start()
        self._hotkey_thread.wait_ready(timeout=2.0)

        # Démarre les threads de fond (audio monitor, conversation, polling backend)
        threading.Thread(target=self._audio_monitor_loop, name="JarvisAudioMonitor", daemon=True).start()
        threading.Thread(target=self._conversation_loop, name="JarvisConversation", daemon=True).start()
        threading.Thread(target=self._poll_backend_loop, name="JarvisBackendPoll", daemon=True).start()

        # Démarre l'icône System Tray dans son thread daemon
        self._start_tray()

        # Gestion Ctrl+C
        def _sig_handler(signum: int, frame: Any) -> None:
            self.shutdown()

        try:
            signal.signal(signal.SIGINT, _sig_handler)
            signal.signal(signal.SIGTERM, _sig_handler)
        except Exception:
            pass

        # Overlay tkinter sur le thread principal (requis par Windows/Tk)
        try:
            self._overlay = FloatingPillOverlay(enabled=self.overlay_enabled, logger=self.logger)
            self._overlay.post_state(self._rest_state())
            self._overlay.run_mainloop()
        except Exception as exc:
            self.logger.warning("Overlay tkinter indisponible (%s) — attente sans overlay.", exc)
            while not self._stop_event.is_set():
                self._stop_event.wait(0.5)
        finally:
            self.shutdown()

        return 0


def run_self_test() -> int:
    """Diagnostics non-bloquants (--self-test) : retourne JSON et code 0 si tout est OK."""
    cfg = load_voice_config()
    result: dict[str, Any] = {
        "ok": False,
        "python": sys.executable,
        "config": {
            "exists": CONFIG_PATH.exists(),
            "backend_url": f"http://{cfg['host']}:{cfg['port']}",
            "wake_word": cfg["wake_word"],
            "wake_words": cfg["wake_words"],
            "wake_threshold": cfg["wake_threshold"],
            "hotkey": cfg["hotkey"],
            "whisper_model": cfg["whisper_model"],
            "whisper_device": cfg["whisper_device"],
            "whisper_compute_type": cfg["whisper_compute_type"],
            "has_whisper_initial_prompt": bool(cfg.get("whisper_initial_prompt")),
            "language": cfg["language"],
            "followup_seconds": cfg["followup_seconds"],
            "beep_enabled": cfg["beep_enabled"],
            "overlay_enabled": cfg["overlay_enabled"],
            "gaming_pause_wakeword": cfg["gaming_pause_wakeword"],
            "log_transcripts": cfg["log_transcripts"],
        },
        "imports": {},
        "audio": {},
        "wakeword": {},
        "hotkey": {},
        "ffmpeg": find_ffmpeg(),
        "backend": {},
    }

    # 1. Imports
    required_modules = [
        "numpy",
        "sounddevice",
        "PIL",
        "pystray",
        "tkinter",
        "faster_whisper",
        "openwakeword",
        "onnxruntime",
    ]
    imports_ok = True
    for mod in required_modules:
        try:
            __import__(mod)
            result["imports"][mod] = {"ok": True}
        except Exception as exc:
            result["imports"][mod] = {"ok": False, "error": str(exc)}
            imports_ok = False

    # 2. Périphériques audio
    audio_ok = False
    try:
        import sounddevice as sd  # type: ignore

        devices = sd.query_devices()
        inputs = [d for d in devices if d.get("max_input_channels", 0) > 0]
        outputs = [d for d in devices if d.get("max_output_channels", 0) > 0]
        def_in = None
        def_out = None
        try:
            def_in = sd.query_devices(kind="input").get("name")
        except Exception:
            pass
        try:
            def_out = sd.query_devices(kind="output").get("name")
        except Exception:
            pass
        audio_ok = len(inputs) > 0 and len(outputs) > 0
        result["audio"] = {
            "ok": audio_ok,
            "input_count": len(inputs),
            "output_count": len(outputs),
            "default_input": def_in,
            "default_output": def_out,
        }
    except Exception as exc:
        result["audio"] = {"ok": False, "error": str(exc)}

    # 3. openWakeWord hey_jarvis ONNX
    wakeword_ok = False
    try:
        import numpy as np  # type: ignore

        oww_target = str(cfg["wake_word"])
        if normalize_phrase(oww_target.replace("_", " ")) != "hey jarvis":
            for cand in cfg.get("wake_words", []):
                if normalize_phrase(str(cand).replace("_", " ")) == "hey jarvis":
                    oww_target = str(cand)
                    break

        model, info = load_openwakeword_model(oww_target)
        if model is not None:
            scores = model.predict(np.zeros(FRAME_SAMPLES, dtype=np.int16))
            wakeword_ok = isinstance(scores, dict) and len(scores) > 0
            result["wakeword"] = {
                "ok": wakeword_ok,
                "model": info,
                "keys": list(scores.keys()) if isinstance(scores, dict) else [],
            }
        else:
            result["wakeword"] = {"ok": False, "error": info}
    except Exception as exc:
        result["wakeword"] = {"ok": False, "error": str(exc)}

    # 4. Test RegisterHotKey + UnregisterHotKey (non-bloquant)
    hotkey_ok = False
    if os.name == "nt":
        try:
            user32, _ = _configure_win32_api()
            mods, vk = parse_hotkey(str(cfg["hotkey"]))
            test_id = 0x4A56
            reg = bool(user32.RegisterHotKey(None, test_id, mods, vk))
            if reg:
                user32.UnregisterHotKey(None, test_id)
                hotkey_ok = True
                result["hotkey"] = {"ok": True, "spec": cfg["hotkey"], "mods": hex(mods), "vk": hex(vk)}
            else:
                err = ctypes.get_last_error()
                # 1409 = déjà enregistré par une instance active du daemon
                hotkey_ok = err == 1409
                result["hotkey"] = {
                    "ok": hotkey_ok,
                    "spec": cfg["hotkey"],
                    "win32_error": err,
                    "note": "already_registered_by_running_instance" if err == 1409 else "register_failed",
                }
        except Exception as exc:
            result["hotkey"] = {"ok": False, "error": str(exc)}
    else:
        result["hotkey"] = {"ok": False, "error": "non-Windows OS"}

    # 5. Vérification optionnelle du backend Jarvis (:4700/api/status)
    base_url = f"http://{cfg['host']}:{cfg['port']}"
    try:
        req = urllib.request.Request(
            f"{base_url}/api/status",
            headers={"Authorization": f"Bearer {cfg['api_token']}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
            result["backend"] = {
                "reachable": resp.status == 200 and body.get("ok") is True,
                "brain": body.get("brain"),
                "model": body.get("model"),
                "gaming_mode": body.get("gaming_mode"),
            }
    except Exception as exc:
        result["backend"] = {"reachable": False, "detail": str(exc)}

    result["ok"] = bool(
        result["config"]["exists"]
        and imports_ok
        and audio_ok
        and wakeword_ok
        and hotkey_ok
    )
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except UnicodeEncodeError:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result["ok"] else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="J.A.R.V.I.S Hands-Free Voice Daemon (100 % local)")
    parser.add_argument("--self-test", action="store_true", help="Exécute les diagnostics non-bloquants et quitte")
    parser.add_argument("--verbose", action="store_true", help="Active les logs détaillés (DEBUG)")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(run_self_test())

    logger = setup_logging(verbose=args.verbose)
    cfg = load_voice_config()
    if not cfg.get("enabled", True):
        logger.info("voice_daemon.enabled=false dans config.json — arrêt.")
        sys.exit(0)

    mutex = SingleInstanceMutex(MUTEX_NAME, logger=logger)
    if not mutex.acquire():
        logger.info("Une instance de jarvis_voice est déjà active (mutex %s) — arrêt propre.", MUTEX_NAME)
        sys.exit(0)

    daemon = JarvisVoiceDaemon(cfg, logger)
    try:
        sys.exit(daemon.run())
    finally:
        mutex.release()


if __name__ == "__main__":
    main()
