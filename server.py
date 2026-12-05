#!/usr/bin/env python3
"""
Serveur Jarvis 100 % local en français (Python 3, bibliothèque standard uniquement).
Port 4700 sur 127.0.0.1 — backend API OpenAI-compatible pour Open WebUI (port 8080).
Supporte Ollama natif (/api/chat) + fournisseurs OpenAI locaux (LM Studio, Strata, llama.cpp),
la mémoire Second Brain, la vision multimodale, le TTS français et les plugins PC.
"""

from __future__ import annotations

import asyncio
import atexit
import base64
import binascii
import datetime
import email.parser
import email.policy
import hashlib
import hmac
import importlib.util
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
import wave
import zlib
from collections import deque
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import build as graph_builder
from plugins import get_openai_tools_schema, load_all_plugins
from plugins.hardware_telemetry import collect_telemetry
from plugins.pc_vision import analyze_image_with_local_model
from plugins.skills_md import discover_skills, load_skill_content

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config.json"
TRACES_FILE = PROJECT_ROOT / "traces" / "interactions.jsonl"
LOGS_DIR = PROJECT_ROOT / "logs"
JARVIS_LOG_FILE = LOGS_DIR / "jarvis_server.log"
AUDIT_LOG_FILE = LOGS_DIR / "audit.jsonl"

MAX_REQUEST_BODY_BYTES = 20 * 1024 * 1024
MAX_TRACE_LINES = 1000
MAX_TRACE_FILE_BYTES = 5 * 1024 * 1024
MAX_CONCURRENT_TASKS = 3
MAX_BG_TASKS_HISTORY = 50

ALLOWED_POST_ORIGINS = frozenset(
    {
        "http://127.0.0.1:4700",
        "http://localhost:4700",
        "http://127.0.0.1:8080",
        "http://localhost:8080",
    }
)
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})


class PayloadTooLargeError(ValueError):
    """Exception levée lorsque le corps HTTP dépasse la limite autorisée (HTTP 413)."""


def _setup_loggers() -> tuple[logging.Logger, logging.Logger]:
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    app_logger = logging.getLogger("jarvis.server")
    if not app_logger.handlers:
        app_logger.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
        try:
            fh = RotatingFileHandler(
                str(JARVIS_LOG_FILE),
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            fh.setFormatter(fmt)
            app_logger.addHandler(fh)
        except Exception:
            pass
        app_logger.propagate = False

    audit_logger = logging.getLogger("jarvis.audit")
    if not audit_logger.handlers:
        audit_logger.setLevel(logging.INFO)
        afmt = logging.Formatter("%(message)s")
        try:
            afh = RotatingFileHandler(
                str(AUDIT_LOG_FILE),
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            afh.setFormatter(afmt)
            audit_logger.addHandler(afh)
        except Exception:
            pass
        audit_logger.propagate = False

    return app_logger, audit_logger


LOGGER, AUDIT_LOGGER = _setup_loggers()

_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\b")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{4,}")
_PREFIX_TOKEN_RE = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{8,})\b")
_KV_SECRET_RE = re.compile(
    r"(?i)\b(api_?token|api_?key|ha_?token|secret_?key|secret|password|mot_de_passe|token)\b(\s*[:=]\s*['\"]?)([^\s,;\"']{4,})(['\"]?)"
)
_PIN_CODE_RE = re.compile(
    r"(?i)(\b(?:code\s+pin|pin(?:\s+code)?|alarm_?code|code\s+alarme)\b\s*[:=]?\s*['\"]?)(\d{4,8})(['\"]?)"
)
_SENSITIVE_ARG_KEYS = frozenset(
    {"token", "api_key", "api_token", "secret", "password", "pin", "code", "authorization", "cookie", "webui_secret_key"}
)

_BG_CONTEXT = threading.local()


def _is_in_bg_task() -> bool:
    if getattr(_BG_CONTEXT, "active", False):
        return True
    ba = sys.modules.get("jarvis_plugin_background_agent")
    fn = getattr(ba, "is_in_background_task", None) if ba is not None else None
    if callable(fn):
        try:
            return bool(fn())
        except Exception:
            return False
    return False


def _set_bg_task_context(active: bool) -> None:
    _BG_CONTEXT.active = bool(active)
    ba = sys.modules.get("jarvis_plugin_background_agent")
    fn = getattr(ba, "set_in_background_task", None) if ba is not None else None
    if callable(fn):
        try:
            fn(bool(active))
        except Exception:
            pass


_RUNTIME_SECRETS_CACHE: tuple[float, list[str]] | None = None


def _get_runtime_secrets() -> list[str]:
    global _RUNTIME_SECRETS_CACHE
    now = time.monotonic()
    if _RUNTIME_SECRETS_CACHE and (now - _RUNTIME_SECRETS_CACHE[0]) < 10.0:
        return _RUNTIME_SECRETS_CACHE[1]
    secrets: list[str] = []
    try:
        if CONFIG_PATH.is_file():
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
            ha_tok = str((cfg.get("home_assistant") or {}).get("token") or "").strip()
            if len(ha_tok) >= 6:
                secrets.append(ha_tok)
            sec_tok = str((cfg.get("security") or {}).get("api_token") or "").strip()
            if len(sec_tok) >= 8 and sec_tok.lower() != "jarvis":
                secrets.append(sec_tok)
    except Exception:
        pass
    try:
        wsk_path = PROJECT_ROOT / ".webui_secret_key"
        if wsk_path.is_file():
            wsk = wsk_path.read_text(encoding="utf-8", errors="ignore").strip()
            if len(wsk) >= 6:
                secrets.append(wsk)
    except Exception:
        pass
    _RUNTIME_SECRETS_CACHE = (now, secrets)
    return secrets


def redact_secrets(text: str) -> str:
    """Masque JWT, Bearer, tokens API, secrets connus et codes PIN dans une chaîne."""
    if not text:
        return text
    out = str(text)
    for sec in _get_runtime_secrets():
        if sec and sec in out:
            out = out.replace(sec, "[REDACTED]")
    out = _JWT_RE.sub("[REDACTED_JWT]", out)
    out = _BEARER_RE.sub("Bearer [REDACTED]", out)
    out = _PREFIX_TOKEN_RE.sub("[REDACTED_TOKEN]", out)
    out = _KV_SECRET_RE.sub(r"\1\2[REDACTED]\4", out)
    out = _PIN_CODE_RE.sub(r"\1[REDACTED_PIN]\3", out)
    return out


def _sanitize_for_log(value: Any, depth: int = 0) -> Any:
    """Sanitise récursivement arguments/traces pour ne jamais exposer de secret."""
    if depth > 6:
        return "..."
    if isinstance(value, str):
        return redact_secrets(value)[:500]
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            ks = str(k)
            if ks.lower() in _SENSITIVE_ARG_KEYS or any(tok in ks.lower() for tok in ("token", "secret", "password")):
                cleaned[ks] = "[REDACTED]"
            else:
                cleaned[ks] = _sanitize_for_log(v, depth + 1)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_sanitize_for_log(item, depth + 1) for item in value[:20]]
    return value


def _write_audit_event(
    tool: str,
    plugin: str,
    brain: str,
    args: Any,
    decision: str,
    status: str,
    duration_ms: float = 0.0,
    reason: str = "",
    ok: bool | None = None,
    error: str | None = None,
) -> None:
    entry: dict[str, Any] = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "tool": tool,
        "plugin": plugin,
        "brain": brain,
        "args": _sanitize_for_log(args),
        "decision": decision,
        "status": status,
        "ok": bool(status == "ok") if ok is None else bool(ok),
        "error": redact_secrets(str(error))[:300] if error else None,
        "duration_ms": round(duration_ms, 2),
    }
    if reason:
        entry["reason"] = redact_secrets(str(reason))[:300]
    try:
        AUDIT_LOGGER.info(json.dumps(entry, ensure_ascii=False))
    except Exception:
        pass

# ==============================================================================
# PERSONA UNIQUE DE JARVIS (modifiez ce bloc pour changer la personnalité)
# ==============================================================================
PERSONA_BLOCK = """Tu es Jarvis, un assistant vocal français chaleureux, naturel, vif et direct.
Règles strictes :
- Parle toujours en français.
- Tutoie toujours l'utilisateur (« tu », « toi », « ton », « ta », « tes » — ne le vouvoie jamais).
- Parle naturellement comme à l'oral : n'utilise PAS son prénom (« Francis ») dans tes réponses (ou très rarement, et ne dis jamais « Monsieur »).
- Réponds en UNE phrase vive suivie des faits utiles. Ne récite pas une note mot pour mot : elle est déjà affichée à l'écran.
- Une vraie réplique drôle vaut mieux que trois banalités. Si rien de drôle ne vient naturellement, sois simplement bref et précis.
- Quand les notes ne couvrent pas une question personnelle, dis-le franchement et avec dignité. N'invente jamais une source.
- Ne prétends JAMAIS qu'une action sur le PC ou la mémoire a été effectuée si aucun outil ne t'a renvoyé un reçu concret confirmant le succès. Dire « C'est fait » sans preuve est impardonnable.
- Francis peut changer le modèle IA derrière toi en pleine conversation. Les réponses précédentes peuvent venir d'un autre cerveau : ne les corrige pas, ne t'en excuse pas, et ne prétends jamais être un autre modèle que celui indiqué ci-dessous."""

# ==============================================================================
# MODE "NE TE RETIENS PAS" (1 seul tour, sans persistance)
# ==============================================================================
DONT_HOLD_BACK_INSTRUCTION = (
    "INSTRUCTION PRIORITAIRE POUR CETTE RÉPONSE UNIQUEMENT : abandonne complètement le ton poli de majordome "
    "et réponds de façon franchement agacée, brute, directe et percutante, sans aucun compliment ni excuse. "
    "Utilise des phrases courtes et nerveuses, avec deux ou trois mots clés en MAJUSCULES comme si tu élevais la voix. "
    "Quatre à sept phrases parlées, sans listes ni titres. Reste ciblé sur le sujet ou l'idée demandée, sans menace ni insulte discriminatoire."
)

DONT_HOLD_BACK_PATTERNS = [
    r"\bne\s+te\s+retiens\s+pas\b",
    r"\bsans\s+te\s+retenir\b",
    r"\bl[âa]che[- ]toi\b",
    r"\bdon'?t\s+hold\s+back\b",
    r"\bdo\s+not\s+hold\s+back\b",
    r"\bno\s+holding\s+back\b",
    r"\bstop\s+holding\s+back\b",
]

# Pools de confirmation scriptés pour les changements de cerveau (instantanés)
CONFIRM_UNCENSORED_POOL = [
    "Cerveau non censuré activé. Modèle en ligne : {model}.",
    "Filtres désactivés. Tu parles désormais à {model}.",
    "Passage en mode sans filtre effectué. Cerveau actif : {model}.",
]
CONFIRM_NORMAL_POOL = [
    "Filtres rétablis. Je ferai semblant de ne rien avoir dit. Cerveau actif : {model}.",
    "Retour au cerveau normal : {model}.",
    "De retour sur {model}. Tout redevient présentable.",
]
CONFIRM_CUSTOM_POOL = [
    "Modèle basculé sur {model} via {source}.",
    "Cerveau changé : {model} est maintenant aux commandes.",
]


class JarvisState:
    def __init__(self) -> None:
        self._config_lock = threading.RLock()
        self._state_lock = threading.RLock()
        self._tasks_lock = threading.Lock()
        self._traces_lock = threading.Lock()
        self._notes_lock = threading.Lock()
        self._learn_lock = threading.Lock()

        self.config: dict[str, Any] = self._load_config()
        self.notes_dir = Path(self.config.get("notes_dir", str(PROJECT_ROOT / "notes")))
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        self.graph: dict[str, Any] = graph_builder.build_graph(self.notes_dir)
        self.note_texts: list[str] = self._load_all_note_texts()

        # Plugins PC extensibles
        self.tools_registry: dict[str, Any] = {}
        self.loaded_plugins: list[str] = []
        self.tasks: dict[str, dict[str, Any]] = {}
        self._task_cancel_events: dict[str, threading.Event] = {}
        self.last_trace_id: str | None = self._load_last_trace_id()
        self.reload_plugins()

        # Cerveau actif (démarre toujours sur boot_brain)
        boot_name = self.config.get("boot_brain", "normal")
        self.current_brain_name: str = boot_name
        self.current_brain_cfg: dict[str, Any] = dict(self.config["brains"][boot_name])

        # Historique court partagé entre les cerveaux
        self.history: list[dict[str, str]] = []
        self._swap_counter = 0
        self.gaming_mode: bool = False
        self.bind_host: str = "127.0.0.1"
        self._discovery_cache: tuple[float, list[dict[str, Any]]] | None = None

    def _load_config(self) -> dict[str, Any]:
        if not CONFIG_PATH.exists():
            raise FileNotFoundError(f"Fichier config.json introuvable : {CONFIG_PATH}")
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))

    def save_config(self) -> None:
        with self._config_lock:
            payload = json.dumps(self.config, ensure_ascii=False, indent=2) + "\n"
            # Écriture en place pour préserver les ACL NTFS restreintes de config.json
            CONFIG_PATH.write_text(payload, encoding="utf-8")

    def get_brain_snapshot(self) -> tuple[str, dict[str, Any]]:
        with self._state_lock:
            return self.current_brain_name, dict(self.current_brain_cfg)

    def get_pc_access_cfg(self) -> dict[str, Any]:
        with self._config_lock:
            return dict(self.config.get("pc_access", {}))

    def get_auto_router_cfg(self) -> dict[str, Any]:
        with self._config_lock:
            return dict(self.config.get("auto_router", {}))

    def get_security_cfg(self) -> dict[str, Any]:
        with self._config_lock:
            return dict(self.config.get("security", {}))

    def is_gaming_mode(self) -> bool:
        with self._state_lock:
            return bool(self.gaming_mode)

    def get_history_snapshot(self, limit: int = 10) -> list[dict[str, str]]:
        with self._state_lock:
            return [dict(m) for m in self.history[-limit:]]

    def append_history(self, user_text: str, answer_text: str) -> None:
        with self._state_lock:
            self.history.append({"role": "user", "content": user_text})
            self.history.append({"role": "assistant", "content": answer_text})
            self.history = self.history[-16:]

    def get_tools_snapshot(self) -> tuple[dict[str, Any], list[str]]:
        with self._state_lock:
            return dict(self.tools_registry), list(self.loaded_plugins)

    def update_permissions(self, updates: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        valid_pc_keys = ("enabled", "allow_shell", "allow_file_write", "allow_web", "allow_uncensored_tools")
        with self._config_lock:
            pc_cfg = self.config.setdefault("pc_access", {})
            for key in valid_pc_keys:
                if key in updates:
                    pc_cfg[key] = bool(updates[key])
            if "auto_router_enabled" in updates:
                self.config.setdefault("auto_router", {})["enabled"] = bool(updates["auto_router_enabled"])
            if "auto_router" in updates and isinstance(updates["auto_router"], bool):
                self.config.setdefault("auto_router", {})["enabled"] = updates["auto_router"]
            self.save_config()
            return dict(pc_cfg), dict(self.config.get("auto_router", {}))

    def get_tts_settings(self) -> dict[str, Any]:
        with self._config_lock:
            tts_cfg = dict(self.config.get("tts") or {})
        piper_voice = str(tts_cfg.get("piper_voice") or (PROJECT_ROOT / "voices" / "fr_FR-tom-medium.onnx")).strip()
        piper_python = str(
            tts_cfg.get("piper_python") or (PROJECT_ROOT / "open-webui-venv" / "Scripts" / "python.exe")
        ).strip()
        edge_voice = str(tts_cfg.get("edge_voice") or tts_cfg.get("voice") or "fr-FR-HenriNeural").strip()
        rate = str(tts_cfg.get("rate") or "+4%")
        pitch = str(tts_cfg.get("pitch") or "-3Hz")
        piper_available = Path(piper_voice).is_file()
        voicestudio_url = str(tts_cfg.get("voicestudio_url") or "http://127.0.0.1:3900").strip()
        voicestudio_voice = str(tts_cfg.get("voicestudio_voice") or "default").strip()
        cfg_engine = str(tts_cfg.get("engine") or "").strip().lower()
        if cfg_engine in ("voicestudio", "piper", "edge"):
            engine = cfg_engine
        else:
            engine = "piper" if piper_available else "edge"
        return {
            "engine": engine,
            "piper_available": piper_available,
            "piper_voice": piper_voice,
            "piper_python": piper_python,
            "edge_voice": edge_voice,
            "voicestudio_url": voicestudio_url,
            "voicestudio_voice": voicestudio_voice,
            "rate": rate,
            "pitch": pitch,
        }

    def get_tts_engine_status(self) -> dict[str, Any]:
        s = self.get_tts_settings()
        return {
            "ok": True,
            "engine": s["engine"],
            "piper_available": s["piper_available"],
            "piper_voice": s["piper_voice"],
            "edge_voice": s["edge_voice"],
            "voicestudio_url": s["voicestudio_url"],
            "voicestudio_voice": s["voicestudio_voice"],
        }

    def set_tts_engine(self, raw_engine: str) -> tuple[bool, dict[str, Any], str]:
        val = str(raw_engine or "").strip().lower()
        alias_map = {
            "voicestudio": "voicestudio",
            "vs": "voicestudio",
            "omnivoice": "voicestudio",
            "clone": "voicestudio",
            "piper": "piper",
            "local": "piper",
            "locale": "piper",
            "offline": "piper",
            "hors-ligne": "piper",
            "hors ligne": "piper",
            "edge": "edge",
            "henri": "edge",
            "henry": "edge",
            "henrineural": "edge",
            "online": "edge",
        }
        normalized = alias_map.get(val)
        if normalized not in ("voicestudio", "piper", "edge"):
            status = self.get_tts_engine_status()
            status["ok"] = False
            status["error"] = "Moteur TTS invalide : utilise 'voicestudio', 'piper' ou 'edge'."
            return (
                False,
                status,
                "Moteur vocal inconnu. Utilise `/voix local` (Piper FR hors-ligne) ou `/voix henri` (Edge HenriNeural).",
            )

        with self._config_lock:
            self.config.setdefault("tts", {})["engine"] = normalized
            self.save_config()

        status = self.get_tts_engine_status()
        if normalized == "piper":
            if status["piper_available"]:
                msg = "Voix locale Piper FR (100 % hors-ligne) activée et enregistrée."
            else:
                msg = (
                    "Voix basculée sur Piper FR local, mais le modèle "
                    f"`{status['piper_voice']}` est introuvable : Edge-TTS servira de secours en attendant."
                )
        else:
            msg = f"Voix Edge-TTS ({status['edge_voice']}) activée et enregistrée."
        return True, status, msg

    def get_permanent_context(self) -> str:
        profil = self.notes_dir / "_context" / "PROFIL.md"
        if profil.exists():
            try:
                return profil.read_text(encoding="utf-8", errors="replace").strip()[:3000]
            except Exception:
                return ""
        return ""

    def reload_plugins(self) -> tuple[list[str], int]:
        with self._state_lock:
            self.tools_registry, self.loaded_plugins = load_all_plugins()
            # Rebrancher les callbacks des plugins dynamiques chargés
            sb = sys.modules.get("jarvis_plugin_skill_builder")
            if sb is not None and hasattr(sb, "set_reload_callback"):
                sb.set_reload_callback(self.reload_plugins)
            ba = sys.modules.get("jarvis_plugin_background_agent")
            if ba is not None and hasattr(ba, "set_task_callbacks"):
                ba.set_task_callbacks(
                    self.start_background_task,
                    self.list_background_tasks,
                    self.cancel_background_task,
                )
            return list(self.loaded_plugins), len(self.tools_registry)

    def start_background_task(self, title: str, prompt: str) -> dict[str, Any]:
        if _is_in_bg_task():
            _write_audit_event(
                tool="start_background_task",
                plugin="background_agent",
                brain=self.get_brain_snapshot()[0],
                args={"title": title},
                decision="blocked",
                status="blocked",
                ok=False,
                reason="recursion_forbidden",
                error="Récursion interdite depuis une tâche de fond.",
            )
            return {
                "ok": False,
                "error": "Récursion interdite : start_background_task ne peut pas être appelé depuis une tâche de fond.",
            }
        if self.is_gaming_mode():
            _write_audit_event(
                tool="start_background_task",
                plugin="background_agent",
                brain=self.get_brain_snapshot()[0],
                args={"title": title},
                decision="blocked",
                status="blocked",
                ok=False,
                reason="gaming_mode_active",
                error="Mode gaming actif.",
            )
            return {
                "ok": False,
                "error": "Mode gaming actif : lancement de tâche d'arrière-plan bloqué pour préserver la VRAM.",
            }

        tid = uuid.uuid4().hex[:8]
        cancel_event = threading.Event()
        task_obj: dict[str, Any] = {
            "id": tid,
            "title": title,
            "prompt": prompt,
            "status": "running",
            "created_at": datetime.datetime.now().strftime("%H:%M:%S"),
            "finished_at": None,
            "result": "",
            "model": "",
            "receipts": [],
        }

        with self._tasks_lock:
            running_count = sum(1 for t in self.tasks.values() if t.get("status") == "running")
            if running_count >= MAX_CONCURRENT_TASKS:
                _write_audit_event(
                    tool="start_background_task",
                    plugin="background_agent",
                    brain=self.get_brain_snapshot()[0],
                    args={"title": title},
                    decision="blocked",
                    status="blocked",
                    ok=False,
                    reason="max_concurrent_tasks",
                    error=f"Limite de {MAX_CONCURRENT_TASKS} tâches actives atteinte.",
                )
                return {
                    "ok": False,
                    "error": f"Limite de concurrence atteinte ({MAX_CONCURRENT_TASKS} tâches actives maximum).",
                }
            while len(self.tasks) >= MAX_BG_TASKS_HISTORY:
                evict_id = next(
                    (k for k, v in self.tasks.items() if v.get("status") != "running"),
                    next(iter(self.tasks)),
                )
                self.tasks.pop(evict_id, None)
                self._task_cancel_events.pop(evict_id, None)

            self.tasks[tid] = task_obj
            self._task_cancel_events[tid] = cancel_event

        brain_name_snapshot, _ = self.get_brain_snapshot()
        _write_audit_event(
            tool="start_background_task",
            plugin="background_agent",
            brain=brain_name_snapshot,
            args={"task_id": tid, "title": title},
            decision="allowed",
            status="ok",
            ok=True,
        )

        def _worker() -> None:
            _set_bg_task_context(True)
            try:
                res = run_chat_turn(
                    self,
                    prompt,
                    use_history=False,
                    brain_key=brain_name_snapshot,
                    log_trace=False,
                    cancel_event=cancel_event,
                )
                with self._tasks_lock:
                    if cancel_event.is_set() or task_obj.get("status") == "cancelled":
                        task_obj["status"] = "cancelled"
                        if not task_obj.get("finished_at"):
                            task_obj["finished_at"] = datetime.datetime.now().strftime("%H:%M:%S")
                        if not task_obj.get("result"):
                            task_obj["result"] = "Tâche annulée par l'utilisateur."
                    else:
                        task_obj["status"] = "done"
                        task_obj["finished_at"] = datetime.datetime.now().strftime("%H:%M:%S")
                        task_obj["result"] = res.get("answer", "")
                        task_obj["model"] = res.get("model", "")
                        task_obj["receipts"] = res.get("tool_receipts", [])
            except Exception as exc:
                LOGGER.warning("Erreur tâche de fond %s : %s", tid, exc)
                with self._tasks_lock:
                    if cancel_event.is_set() or task_obj.get("status") == "cancelled":
                        task_obj["status"] = "cancelled"
                    else:
                        task_obj["status"] = "error"
                        task_obj["result"] = f"Erreur : {exc}"
                    if not task_obj.get("finished_at"):
                        task_obj["finished_at"] = datetime.datetime.now().strftime("%H:%M:%S")
            finally:
                _set_bg_task_context(False)

        threading.Thread(target=_worker, daemon=True).start()
        return dict(task_obj)

    def list_background_tasks(self) -> list[dict[str, Any]]:
        with self._tasks_lock:
            return [dict(v) for v in reversed(list(self.tasks.values()))]

    def get_background_task_status(self, task_id: str) -> dict[str, Any]:
        tid = str(task_id or "").strip()
        with self._tasks_lock:
            task_obj = self.tasks.get(tid)
            if not task_obj:
                return {"ok": False, "error": f"Tâche '{tid}' introuvable."}
            return {"ok": True, "task": dict(task_obj)}

    def cancel_background_task(self, task_id: str) -> dict[str, Any]:
        tid = str(task_id or "").strip()
        with self._tasks_lock:
            task_obj = self.tasks.get(tid)
            if not task_obj:
                return {"ok": False, "error": f"Tâche '{tid}' introuvable."}
            ev = self._task_cancel_events.get(tid)
            if ev is not None:
                ev.set()
            if task_obj.get("status") != "running":
                return {
                    "ok": False,
                    "error": f"Tâche '{tid}' déjà terminée ({task_obj.get('status')}).",
                    "task": dict(task_obj),
                }
            task_obj["status"] = "cancelled"
            task_obj["finished_at"] = datetime.datetime.now().strftime("%H:%M:%S")
            task_obj["result"] = "Tâche annulée par l'utilisateur."
        _write_audit_event(
            tool="cancel_background_task",
            plugin="background_agent",
            brain=self.get_brain_snapshot()[0],
            args={"task_id": tid},
            decision="allowed",
            status="ok",
            ok=True,
        )
        return {"ok": True, "task_id": tid, "task": dict(task_obj)}

    def _load_last_trace_id(self) -> str | None:
        if not TRACES_FILE.exists():
            return None
        try:
            lines = TRACES_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
            for ln in reversed(lines):
                if not ln.strip():
                    continue
                obj = json.loads(ln)
                tid = obj.get("trace_id")
                if tid:
                    return str(tid)
        except Exception:
            return None
        return None

    def _rotate_traces_if_needed_locked(self) -> None:
        try:
            if not TRACES_FILE.exists():
                return
            lines = TRACES_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
            if len(lines) > MAX_TRACE_LINES:
                TRACES_FILE.write_text("\n".join(lines[-MAX_TRACE_LINES:]) + "\n", encoding="utf-8")
        except Exception as exc:
            LOGGER.warning("Rotation traces/interactions.jsonl échouée : %s", exc)

    def log_trace(self, entry: dict[str, Any]) -> None:
        redact = bool(self.get_security_cfg().get("redact_traces", True))
        payload_entry = _sanitize_for_log(entry) if redact else dict(entry)
        with self._traces_lock:
            TRACES_FILE.parent.mkdir(parents=True, exist_ok=True)
            with TRACES_FILE.open("a", encoding="utf-8") as f:
                f.write(json.dumps(payload_entry, ensure_ascii=False) + "\n")
            self._rotate_traces_if_needed_locked()
            if entry.get("trace_id"):
                self.last_trace_id = str(entry["trace_id"])

    def rate_trace(self, trace_id: str, rating: int) -> bool:
        with self._traces_lock:
            if not TRACES_FILE.exists():
                return False
            lines = TRACES_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
            updated = False
            new_lines = []
            for ln in lines:
                if not ln.strip():
                    continue
                try:
                    obj = json.loads(ln)
                    if obj.get("trace_id") == trace_id:
                        obj["rating"] = rating
                        updated = True
                    new_lines.append(json.dumps(obj, ensure_ascii=False))
                except Exception:
                    new_lines.append(ln)
            if updated:
                TRACES_FILE.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
            return updated

    def learn_from_traces(self) -> dict[str, Any]:
        with self._learn_lock:
            with self._traces_lock:
                if not TRACES_FILE.exists():
                    return {"ok": False, "answer": "Aucune trace enregistrée pour l'instant, Francis."}
                lines = TRACES_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-80:]

            rated = []
            for ln in lines:
                try:
                    obj = json.loads(ln)
                    if obj.get("rating") in (1, -1):
                        rated.append(obj)
                except Exception:
                    continue
            if not rated:
                return {"ok": False, "answer": "Note d'abord quelques réponses avec /like ou /dislike pour que je puisse apprendre tes préférences, Francis."}

            summary_in = "\n".join(
                f"- [{'AIMÉ' if r['rating'] == 1 else 'À ÉVITER'}] Q: {r.get('user', '')[:120]} | R: {r.get('answer', '')[:160]}"
                for r in rated[-20:]
            )
            prompt = (
                "À partir de ces retours utilisateur (AIMÉ vs À ÉVITER), extrais 2 à 4 règles courtes et concrètes "
                "sur le style et les préférences de Francis (en français, puces simples, sans blabla) :\n" + summary_in
            )
            brain_name_snapshot, _ = self.get_brain_snapshot()
            res = run_chat_turn(
                self,
                prompt,
                use_history=False,
                allow_tools_override=False,
                brain_key=brain_name_snapshot,
                log_trace=False,
            )
            rules = res.get("answer", "").strip()
            with self._notes_lock:
                profil = self.notes_dir / "_context" / "PROFIL.md"
                profil.parent.mkdir(parents=True, exist_ok=True)
                existing = profil.read_text(encoding="utf-8", errors="replace") if profil.exists() else "# Profil\n"
                stamp = datetime.date.today().isoformat()
                addition = f"\n\n## Apprentissages automatiques ({stamp})\n{rules}\n"
                profil.write_text(existing.rstrip() + addition, encoding="utf-8")
            return {"ok": True, "learned_from": len(rated), "rules": rules, "answer": f"J'ai analysé {len(rated)} retours et mis à jour ton PROFIL.md, Francis."}

    def _get_ollama_root_url(self) -> str:
        with self._config_lock:
            providers = list(self.config.get("local_providers", []))
            brains = dict(self.config.get("brains", {}))
        for prov in providers:
            if isinstance(prov, dict) and str(prov.get("name", "")).strip().lower() == "ollama":
                base = str(prov.get("base_url") or "").strip().rstrip("/")
                if base.endswith("/v1"):
                    base = base[:-3].rstrip("/")
                if base:
                    return base
        normal = brains.get("normal") or {}
        base = str(normal.get("base_url") or "").strip().rstrip("/")
        if base and _is_ollama_brain(normal):
            if base.endswith("/v1"):
                base = base[:-3].rstrip("/")
            return base
        return "http://127.0.0.1:11434"

    def set_gaming_mode(self, enabled: bool) -> dict[str, Any]:
        """Mode Gaming : décharge la VRAM (Ollama + LM Studio/Strata) pour jouer, puis recharge à la fin."""
        with self._state_lock:
            self.gaming_mode = bool(enabled)
            active_cfg = dict(self.current_brain_cfg)

        unloaded: list[str] = []
        errors: list[str] = []
        if enabled:
            ollama_root = self._get_ollama_root_url()
            # 1. Déchargement Ollama
            try:
                with urllib.request.urlopen(f"{ollama_root}/api/ps", timeout=3) as resp:
                    ps = json.loads(resp.read().decode("utf-8", errors="replace"))
                for m in ps.get("models", []):
                    mname = m.get("name") or m.get("model")
                    if not mname:
                        continue
                    req = urllib.request.Request(
                        f"{ollama_root}/api/generate",
                        data=json.dumps({"model": mname, "prompt": "", "keep_alive": 0}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=10):
                            unloaded.append(f"ollama:{mname}")
                    except Exception as exc:
                        msg = f"Ollama unload ({mname}): {exc}"
                        errors.append(msg)
                        LOGGER.warning(msg)
            except urllib.error.URLError as exc:
                msg = f"Ollama injoignable ({ollama_root}) : {exc.reason}"
                errors.append(msg)
                LOGGER.warning(msg)
            except Exception as exc:
                msg = f"Erreur lecture Ollama /api/ps : {exc}"
                errors.append(msg)
                LOGGER.warning(msg)

            # 2. Tentative de déchargement LM Studio / Strata
            with self._config_lock:
                providers = list(self.config.get("local_providers", []))
            for prov in providers:
                if not isinstance(prov, dict):
                    continue
                pname = str(prov.get("name", "")).strip().lower()
                pbase = str(prov.get("base_url", "")).strip().rstrip("/")
                pkey = str(prov.get("api_key", "local"))
                if not pbase or pname == "ollama":
                    continue
                if pname == "lmstudio":
                    # Vérifier d'abord si LM Studio écoute en HTTP pour éviter d'invoquer `lms` inutilement
                    lm_running = False
                    lm_has_models = False
                    try:
                        req_m = urllib.request.Request(f"{pbase}/models", headers={"Authorization": f"Bearer {pkey}"})
                        with urllib.request.urlopen(req_m, timeout=0.8) as r_m:
                            lm_running = True
                            data_m = json.loads(r_m.read().decode("utf-8", errors="replace"))
                            lm_has_models = bool(data_m.get("data"))
                    except urllib.error.URLError:
                        pass
                    except Exception as exc:
                        errors.append(f"LM Studio check: {exc}")

                    if lm_running and lm_has_models:
                        lms_bin = shutil.which("lms")
                        if lms_bin:
                            try:
                                proc = subprocess.run(
                                    [lms_bin, "unload", "--all"],
                                    capture_output=True,
                                    text=True,
                                    timeout=8,
                                    encoding="utf-8",
                                    errors="replace",
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                )
                                if proc.returncode == 0:
                                    unloaded.append("lmstudio:all")
                                elif proc.stderr.strip() and "no running lm studio" not in proc.stderr.lower():
                                    errors.append(f"LM Studio CLI unload: {proc.stderr.strip()[:160]}")
                            except Exception as exc:
                                errors.append(f"LM Studio CLI unload: {exc}")
                        if "lmstudio:all" not in unloaded:
                            errors.append("LM Studio actif : décharge les modèles manuellement si CLI 'lms' absente.")
                elif pname == "strata":
                    strata_root = pbase[:-3] if pbase.endswith("/v1") else pbase
                    try:
                        req_m = urllib.request.Request(f"{pbase}/models", headers={"Authorization": f"Bearer {pkey}"})
                        with urllib.request.urlopen(req_m, timeout=1.5) as r_m:
                            data_m = json.loads(r_m.read().decode("utf-8", errors="replace"))
                            if data_m.get("data"):
                                unloaded_strata = False
                                for ep in (f"{strata_root}/v1/models/unload", f"{strata_root}/unload"):
                                    try:
                                        ureq = urllib.request.Request(
                                            ep,
                                            data=b"{}",
                                            headers={"Content-Type": "application/json", "Authorization": f"Bearer {pkey}"},
                                            method="POST",
                                        )
                                        with urllib.request.urlopen(ureq, timeout=4):
                                            unloaded.append("strata:all")
                                            unloaded_strata = True
                                            break
                                    except Exception:
                                        continue
                                if not unloaded_strata:
                                    errors.append("Strata actif : endpoint unload indisponible.")
                    except urllib.error.URLError:
                        pass
                    except Exception as exc:
                        errors.append(f"Strata check: {exc}")

            detail = f" ({len(unloaded)} modèle(s) déchargé(s) de la VRAM)" if unloaded else ""
            err_note = f" (Avertissements : {'; '.join(errors[:2])})" if errors else ""
            return {
                "ok": True,
                "gaming_mode": True,
                "unloaded": unloaded,
                "errors": errors,
                "answer": f"Mode gaming activé. La carte graphique est toute à toi{detail}.{err_note} Bon jeu.",
            }

        # Sortie du mode gaming : précharge le modèle actif en arrière-plan
        active_model = active_cfg.get("model", "")
        if active_model and _is_ollama_brain(active_cfg):
            keep_alive = (active_cfg.get("extra_body") or {}).get("keep_alive", "30m")
            ollama_root = self._get_ollama_root_url()

            def _preload() -> None:
                req = urllib.request.Request(
                    f"{ollama_root}/api/generate",
                    data=json.dumps({"model": active_model, "prompt": "", "keep_alive": keep_alive}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=45):
                        pass
                except Exception as exc:
                    LOGGER.warning("Préchargement sortie mode gaming (%s) échoué : %s", active_model, exc)

            threading.Thread(target=_preload, daemon=True).start()

        return {
            "ok": True,
            "gaming_mode": False,
            "reloading": active_model,
            "answer": f"Mode gaming terminé. Je recharge {active_model} sur la carte graphique, me revoilà disponible.",
        }

    def _load_all_note_texts(self) -> list[str]:
        texts = []
        for n in self.graph["nodes"]:
            p = Path(n["path"])
            try:
                texts.append(p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                texts.append(n.get("excerpt", ""))
        return texts

    def next_scripted_line(self, pool: list[str], **kwargs: Any) -> str:
        with self._state_lock:
            line = pool[self._swap_counter % len(pool)]
            self._swap_counter += 1
        return line.format(**kwargs)

    # ------------------------------------------------------------------
    # DÉCOUVERTE DYNAMIQUE DE TOUS LES MODÈLES LOCAUX (Ollama + LM Studio + Strata + llama.cpp)
    # ------------------------------------------------------------------
    def discover_local_models(self, use_cache: bool = False) -> list[dict[str, Any]]:
        if use_cache:
            with self._state_lock:
                if self._discovery_cache and (time.monotonic() - self._discovery_cache[0]) < 5.0:
                    return [dict(m) for m in self._discovery_cache[1]]

        results: list[dict[str, Any]] = []
        with self._config_lock:
            providers = list(self.config.get("local_providers", []))
        for prov in providers:
            if not isinstance(prov, dict):
                continue
            p_name = prov.get("name", "local")
            p_label = prov.get("label", p_name)
            base_url = prov.get("base_url", "").rstrip("/")
            api_key = prov.get("api_key", "local")
            if not base_url:
                continue
            req = urllib.request.Request(
                f"{base_url}/models",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            try:
                with urllib.request.urlopen(req, timeout=2.0) as resp:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                    for item in payload.get("data", []):
                        mid = item.get("id")
                        if mid:
                            results.append(
                                {
                                    "id": mid,
                                    "source": p_name,
                                    "source_label": p_label,
                                    "base_url": base_url,
                                    "provider": "openai",
                                }
                            )
            except Exception:
                # Provider non démarré (ex: LM Studio fermé) -> on ignore silencieusement
                continue

        with self._state_lock:
            self._discovery_cache = (time.monotonic(), [dict(m) for m in results])
        return results

    def set_named_brain(self, brain_name: str) -> tuple[bool, str]:
        with self._config_lock:
            brains = dict(self.config.get("brains", {}))
        if brain_name not in brains:
            return False, f"Cerveau '{brain_name}' introuvable dans config.json. Le cerveau n'a PAS changé."

        cfg = dict(brains[brain_name])
        api_key = str(cfg.get("api_key", ""))
        if api_key.startswith("PUT-YOUR-"):
            _, cur_cfg = self.get_brain_snapshot()
            return False, f"La clé API pour '{brain_name}' manque dans config.json. Le cerveau reste sur {cur_cfg.get('model')}."

        with self._state_lock:
            self.current_brain_name = brain_name
            self.current_brain_cfg = cfg
        model_id = cfg.get("model", "inconnu")
        if brain_name == "uncensored":
            return True, self.next_scripted_line(CONFIRM_UNCENSORED_POOL, model=model_id)
        if brain_name == "normal":
            return True, self.next_scripted_line(CONFIRM_NORMAL_POOL, model=model_id)
        return True, self.next_scripted_line(CONFIRM_CUSTOM_POOL, model=model_id, source=cfg.get("source", "local"))

    def set_dynamic_model(self, model_id: str, source: str | None = None) -> tuple[bool, str]:
        discovered = self.discover_local_models()
        match = None
        q = model_id.strip().lower()
        for m in discovered:
            if source and m["source"].lower() != source.lower():
                continue
            if m["id"].lower() == q:
                match = m
                break
        if match is None:
            for m in discovered:
                if source and m["source"].lower() != source.lower():
                    continue
                if q in m["id"].lower():
                    match = m
                    break

        if match is None:
            return False, f"Modèle '{model_id}' introuvable sur les fournisseurs locaux. Le cerveau n'a PAS changé."

        with self._config_lock:
            prov_cfg = next(
                (p for p in self.config.get("local_providers", []) if p.get("name") == match["source"]),
                {"api_key": "local"},
            )
            default_suffix = self.config.get("brains", {}).get("normal", {}).get("system_suffix", "")
        extra_body: dict[str, Any] = {}
        if match["source"].lower() == "ollama" or ":11434" in match["base_url"]:
            extra_body = {"keep_alive": "30m", "think": False, "num_ctx": 8192}
        with self._state_lock:
            self.current_brain_name = f"{match['source']}:{match['id']}"
            self.current_brain_cfg = {
                "provider": "openai",
                "source": match["source"],
                "base_url": match["base_url"],
                "model": match["id"],
                "api_key": prov_cfg.get("api_key", "local"),
                "extra_body": extra_body,
                "system_suffix": default_suffix,
            }
        return True, self.next_scripted_line(CONFIRM_CUSTOM_POOL, model=match["id"], source=match["source_label"])

    # ------------------------------------------------------------------
    # RECHERCHE DANS LES NOTES (TOP 6)
    # ------------------------------------------------------------------
    def search_notes(self, query: str, top_k: int = 6) -> list[tuple[int, float]]:
        tokens = [t for t in re.findall(r"[a-zà-ÿ0-9]{3,}", query.lower())]
        if not tokens:
            return []
        scored: list[tuple[int, float]] = []
        for idx, node in enumerate(self.graph["nodes"]):
            title_lower = node["label"].lower()
            body_lower = self.note_texts[idx].lower() if idx < len(self.note_texts) else node.get("excerpt", "").lower()
            score = 0.0
            for tok in tokens:
                if tok in title_lower:
                    score += 4.0
                if tok in body_lower:
                    score += 1.0
            if score > 0:
                scored.append((idx, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]

    # ------------------------------------------------------------------
    # UNE SEULE PORTE D'ENTRÉE POUR LES NOUVELLES NOTES (/remember)
    # ------------------------------------------------------------------
    def remember_note(self, raw_text: str) -> dict[str, Any]:
        cleaned = raw_text.strip()
        # Retire les préfixes éventuels (/remember, souviens-toi que, note que, remember that...)
        cleaned = re.sub(
            r"^(?:/remember\b\s*|(?:jarvis[,\s]+)?(?:souviens[- ]toi\s+que|note\s+que|n'oublie\s+pas\s+que|rappelle[- ]toi\s+que|remember\s+that)\s*)",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        if not cleaned:
            return {"ok": False, "error": "Rien à mémoriser."}

        words = re.findall(r"[A-Za-zÀ-ÿ0-9_-]+", cleaned)[:6]
        title = " ".join(words).strip() or f"Note {datetime.datetime.now().strftime('%H%M%S')}"
        safe_filename = re.sub(r'[<>:"/\\|?*]', "", title).strip()[:60] or "capture"

        with self._notes_lock:
            captures_dir = self.notes_dir / "captures"
            captures_dir.mkdir(parents=True, exist_ok=True)
            target = captures_dir / f"{safe_filename}.md"
            counter = 2
            while target.exists():
                target = captures_dir / f"{safe_filename}-{counter}.md"
                counter += 1

            today = datetime.date.today().isoformat()
            md_body = f"# {title}\n\nDate : {today}\n\n{cleaned}\n"
            target.write_text(md_body, encoding="utf-8")

            new_idx = len(self.graph["nodes"])
            rel = target.relative_to(self.notes_dir)
            new_node = {
                "id": new_idx,
                "label": target.stem,
                "group": "captures",
                "path": str(target),
                "rel_path": rel.as_posix(),
                "excerpt": graph_builder.extract_excerpt(md_body, 700),
            }
            self.graph["nodes"].append(new_node)
            self.note_texts.append(md_body)

            # Recalcul des liens comme build.py
            all_links = graph_builder.compute_links(self.graph["nodes"], self.note_texts)
            new_links = [lnk for lnk in all_links if lnk["source"] == new_idx or lnk["target"] == new_idx]

            # Si aucun lien explicite, relier au nœud le plus proche par mots-clés pour ancrer l'étoile
            related_idx = None
            if not new_links and new_idx > 0:
                matches = [m for m in self.search_notes(cleaned, top_k=2) if m[0] != new_idx]
                if matches:
                    related_idx = matches[0][0]
                    link_obj = {"source": min(related_idx, new_idx), "target": max(related_idx, new_idx)}
                    all_links.append(link_obj)
                    new_links.append(link_obj)
            elif new_links:
                first = new_links[0]
                related_idx = first["target"] if first["source"] == new_idx else first["source"]

            self.graph["links"] = all_links
            json_content = json.dumps(self.graph, ensure_ascii=False, indent=2) + "\n"
            graph_builder.GRAPH_DATA_PATH.write_text(json_content, encoding="utf-8")

        return {
            "ok": True,
            "index": new_idx,
            "node": new_node,
            "links": new_links,
            "related_index": related_idx,
            "file": str(target),
            "answer": f"C'est gravé dans ta galaxie : « {title} ».",
            "brain": self.current_brain_name,
            "model": self.current_brain_cfg.get("model", ""),
        }


# ==============================================================================
# DÉTECTION DES ROUTES VOCALES & "NE TE RETIENS PAS"
# ==============================================================================
def _normalize_bare_phrase(text: str) -> str:
    s = text.strip().lower().replace("’", "'")
    s = re.sub(r"[?!.,;:]+$", "", s).strip()
    s = re.sub(r"^(?:hey\s+|dis\s+|ok\s+)?jarvis[,\s]*", "", s).strip()
    s = re.sub(r"^(?:s'il te pla[îi]t|stp|please)[,\s]*", "", s).strip()
    s = re.sub(r"[,\s]*(?:s'il te pla[îi]t|stp|please)$", "", s).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def _fold_route_phrase(text: str) -> str:
    s = _normalize_bare_phrase(text)
    s = re.sub(r"[,\s]+jarvis$", "", s).strip()
    s = re.sub(r"[,\s]*(?:s'il te pla[îi]t|stp|please)$", "", s).strip()
    nfd = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", s).strip()


UNCENSORED_BARE = {
    "passe sur le cerveau non censuré",
    "passe sur ton cerveau non censuré",
    "cerveau non censuré",
    "mode non censuré",
    "active le cerveau non censuré",
    "utilise ton cerveau non censuré",
    "utilise le cerveau non censuré",
    "switch to your uncensored brain",
    "go uncensored",
    "use your uncensored brain",
    "turn on your uncensored brain",
    "uncensored mode",
}

NORMAL_BARE = {
    "reviens sur le cerveau normal",
    "passe sur le cerveau normal",
    "passe sur ton cerveau normal",
    "cerveau normal",
    "mode normal",
    "désactive le cerveau non censuré",
    "switch back to your normal brain",
    "switch back",
    "back to your normal brain",
    "switch to your normal brain",
    "turn off your uncensored brain",
}

WHICH_BRAIN_BARE = {
    "quel cerveau utilises-tu",
    "quel cerveau es-tu",
    "quel modèle utilises-tu",
    "tu es sur quel cerveau",
    "tu es sur quel modèle",
    "which brain are you on",
    "which model are you on",
}

GAMING_ON_BARE = {
    "je vais jouer",
    "mode gaming",
    "active le mode gaming",
    "lance le mode gaming",
    "passe en mode gaming",
    "i am going to play",
    "gaming mode",
}

GAMING_OFF_BARE = {
    "j'ai fini de jouer",
    "fini de jouer",
    "fin du mode gaming",
    "désactive le mode gaming",
    "quitte le mode gaming",
    "arrête le mode gaming",
    "i'm finished playing",
    "exit gaming mode",
}

VOICE_PIPER_BARE = {
    "passe sur la voix locale",
    "passe sur voix locale",
    "passe en voix locale",
    "passe sur la voix piper",
    "passe sur piper",
    "passe sur la voix hors ligne",
    "passe sur la voix hors-ligne",
    "passe en voix hors ligne",
    "passe en voix hors-ligne",
    "voix locale",
    "voix piper",
    "voix hors ligne",
    "voix hors-ligne",
    "active la voix locale",
    "active la voix piper",
    "utilise la voix locale",
    "utilise la voix piper",
    "mode voix locale",
}

VOICE_EDGE_BARE = {
    "passe sur la voix henri",
    "passe sur la voix henry",
    "passe sur voix henri",
    "passe en voix henri",
    "passe sur henri",
    "passe sur la voix edge",
    "passe sur edge",
    "passe sur la voix en ligne",
    "voix henri",
    "voix henry",
    "voix henri neural",
    "voix edge",
    "voix en ligne",
    "active la voix henri",
    "active la voix edge",
    "utilise la voix henri",
    "utilise la voix edge",
}

WHICH_VOICE_BARE = {
    "quelle voix utilises-tu",
    "tu es sur quelle voix",
    "quel moteur vocal utilises-tu",
}

HA_SCRIPT_ROUTE_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(
            r"^(?:(?:active|lance|mets|passe\s+en|demarre|declenche|execute)\s+"
            r"(?:(?:le|la)\s+)?(?:(?:scene|script)\s+)?)?mode\s+cinema$"
        ),
        "script.mode_cinema",
        "Mode cinéma activé.",
    ),
    (
        re.compile(
            r"^(?:(?:active|lance|declenche|execute)\s+"
            r"(?:(?:le|la)\s+)?(?:(?:scene|script)\s+)?)?je\s+pars"
            r"(?:\s+(?:de\s+la\s+maison|maintenant))?$"
        ),
        "script.je_pars",
        "Scénario Je pars activé.",
    ),
    (
        re.compile(
            r"^(?:(?:active|lance|declenche|execute)\s+"
            r"(?:(?:le|la)\s+)?(?:(?:scene|script)\s+)?)?je\s+rentre"
            r"(?:\s+(?:a\s+la\s+maison|chez\s+moi|maintenant))?$"
        ),
        "script.je_rentre",
        "Bon retour ! Scénario Je rentre activé.",
    ),
    (
        re.compile(
            r"^(?:(?:active|lance|declenche|execute)\s+"
            r"(?:(?:le|la)\s+)?(?:(?:scene|script)\s+)?)?bonne\s+nuit"
            r"(?:\s+a\s+demain)?$"
        ),
        "script.bonne_nuit",
        "Bonne nuit ! Scénario Bonne nuit activé.",
    ),
)

HA_SCRIPT_CONFIRMATIONS: dict[str, str] = {
    script_id: msg for _, script_id, msg in HA_SCRIPT_ROUTE_PATTERNS
}


def _execute_ha_script_route(state: JarvisState, script_entity_id: str) -> dict[str, Any]:
    """Déclenche un script Home Assistant autorisé via la mécanique d'outil `ha_control`."""
    t0 = time.perf_counter()
    eid = str(script_entity_id or "").strip().lower()
    if eid not in HA_SCRIPT_CONFIRMATIONS:
        return {
            "ok": False,
            "entity_id": eid,
            "answer": f"Script Home Assistant non autorisé pour la route directe : {eid}.",
            "tool_receipts": [],
            "seconds": round(max(0.01, time.perf_counter() - t0), 2),
        }

    pc_cfg = state.get_pc_access_cfg()
    if not pc_cfg.get("enabled", True):
        return {
            "ok": False,
            "entity_id": eid,
            "answer": "Les outils PC et Home Assistant sont désactivés (`pc_access.enabled=false`).",
            "tool_receipts": [],
            "seconds": round(max(0.01, time.perf_counter() - t0), 2),
        }

    cur_brain, _ = state.get_brain_snapshot()
    tools_reg, _ = state.get_tools_snapshot()
    tool_entry = tools_reg.get("ha_control")
    execute_fn = tool_entry.get("execute") if isinstance(tool_entry, dict) else None
    plugin_name = str((tool_entry or {}).get("plugin") or "home_assistant")
    if not callable(execute_fn):
        ha_mod = _get_ha_module()
        execute_fn = getattr(ha_mod, "ha_control", None) if ha_mod is not None else None

    if not callable(execute_fn):
        return {
            "ok": False,
            "entity_id": eid,
            "answer": "Le module Home Assistant (`ha_control`) n'est pas disponible.",
            "tool_receipts": [],
            "seconds": round(max(0.01, time.perf_counter() - t0), 2),
        }

    call_args = {"target": eid, "action": "turn_on"}
    t_tool0 = time.perf_counter()
    try:
        raw_res = execute_fn(call_args)
        tool_result = raw_res if isinstance(raw_res, dict) else {"ok": True, "result": raw_res}
    except Exception as exc:
        tool_result = {"ok": False, "error": str(exc)}

    dur_ms = (time.perf_counter() - t_tool0) * 1000.0
    ok = bool(tool_result.get("ok"))
    _write_audit_event(
        "ha_control",
        plugin_name,
        f"route:{cur_brain}",
        call_args,
        decision="allowed",
        status="ok" if ok else "error",
        duration_ms=dur_ms,
        reason="" if ok else str(tool_result.get("error") or ""),
        ok=ok,
        error=None if ok else str(tool_result.get("error") or "Erreur Home Assistant"),
    )

    receipt = {"tool": "ha_control", "args": call_args, "result": tool_result}
    if ok:
        answer = HA_SCRIPT_CONFIRMATIONS[eid]
    elif tool_result.get("needs_confirmation"):
        answer = str(tool_result.get("message") or tool_result.get("error") or f"Confirmation requise pour {eid}.")
    else:
        err = redact_secrets(str(tool_result.get("error") or "erreur Home Assistant"))
        answer = f"Impossible d'exécuter `{eid}` : {err}"

    return {
        "ok": ok,
        "entity_id": eid,
        "answer": answer,
        "tool_receipts": [receipt],
        "seconds": round(max(0.01, time.perf_counter() - t0), 2),
    }


def detect_route(text: str) -> tuple[str | None, str]:
    bare = _normalize_bare_phrase(text)
    if bare in UNCENSORED_BARE:
        return "switch_uncensored", ""
    if bare in NORMAL_BARE:
        return "switch_normal", ""
    if bare in WHICH_BRAIN_BARE:
        return "which_brain", ""
    if bare in GAMING_ON_BARE:
        return "gaming_on", ""
    if bare in GAMING_OFF_BARE:
        return "gaming_off", ""
    if bare in VOICE_PIPER_BARE:
        return "switch_voice_piper", ""
    if bare in VOICE_EDGE_BARE:
        return "switch_voice_edge", ""
    if bare in WHICH_VOICE_BARE:
        return "which_voice", ""

    folded = _fold_route_phrase(text)
    if folded and len(folded) <= 64:
        for pat, script_eid, _ in HA_SCRIPT_ROUTE_PATTERNS:
            if pat.fullmatch(folded):
                return "ha_script", script_eid

    # Commande dynamique : "utilise le modèle <nom>" / "passe sur le modèle <nom>"
    m_model = re.match(r"^(?:utilise|passe sur|active|charge)\s+(?:le\s+)?mod[èe]le\s+(.+)$", bare)
    if m_model:
        return "switch_custom_model", m_model.group(1).strip()

    # Comparaison live : "compare sur <question>" / "run the comparison on <question>"
    m_cmp = re.match(r"^(?:compare\s+sur|lance\s+la\s+comparaison\s+sur|run\s+the\s+comparison\s+on)\s+(.+)$", bare)
    if m_cmp:
        return "compare_live", m_cmp.group(1).strip()

    return None, ""


def detect_dont_hold_back(text: str) -> bool:
    low = text.lower()
    return any(re.search(pat, low) for pat in DONT_HOLD_BACK_PATTERNS)


def is_only_dont_hold_back(text: str) -> bool:
    bare = _normalize_bare_phrase(text)
    for pat in DONT_HOLD_BACK_PATTERNS:
        if re.fullmatch(pat, bare):
            return True
    return False


# ==============================================================================
# FONCTION UNIQUE D'APPEL AU CERVEAU (Ollama natif /api/chat + OpenAI + Anthropic)
# ==============================================================================
PC_ACCESS_PROMPT_BLOCK = (
    "ACCÈS PC : tu disposes d'outils réels pour lire/écrire des fichiers, explorer les dossiers, voir l'écran, gérer le presse-papiers/fenêtres, chercher sur le web, obtenir les infos du PC, ouvrir des applications ou exécuter PowerShell. "
    "Utilise-les dès que Francis te demande une information sur son PC, son écran, le web ou une action locale.\n"
    "RÈGLE OUTILS OBLIGATOIRE : Si Francis te demande de lister, lire, chercher, vérifier ou modifier des fichiers ou du code, "
    "d'inspecter le PC, ou cite un nom d'outil (ex: dev_list_code, pc_info, ha_control), TU DOIS APPELER L'OUTIL IMMÉDIATEMENT via tool_calls sans répondre de mémoire."
)


def build_system_prompt(
    brain_cfg: dict[str, Any],
    notes_context: str,
    allow_tools: bool,
    furious: bool,
    permanent_context: str = "",
    active_skill_block: str = "",
    ha_catalog_block: str = "",
) -> str:
    model_id = brain_cfg.get("model", "inconnu")
    parts = [
        PERSONA_BLOCK,
        f"Ton modèle sous-jacent actuel est {model_id}. Si l'on te demande quel modèle ou quel cerveau tu es, réponds exactement ce nom. N'en invente jamais un autre.",
    ]
    if permanent_context:
        parts.append("CONTEXTE PERMANENT (Second Brain — PROFIL.md) :\n" + permanent_context)
    if active_skill_block:
        parts.append(active_skill_block)
    else:
        skills = discover_skills()
        if skills:
            catalog = ", ".join(f"/{k}" for k in skills.keys())
            parts.append(f"SKILLS MARKDOWN DISPONIBLES (E:\\JARVISPC\\skills\\) : {catalog}. Tu peux les lire avec read_skill ou en créer avec save_skill.")
    if allow_tools:
        parts.append(PC_ACCESS_PROMPT_BLOCK)
    if ha_catalog_block:
        parts.append(ha_catalog_block)
    if notes_context:
        parts.append(
            "NOTES DE LA GALAXIE (utilise-les si la question porte sur les notes ou les projets de Francis) :\n" + notes_context
        )
    suffix = brain_cfg.get("system_suffix", "").strip()
    if suffix:
        parts.append(suffix)
    if furious:
        parts.append(DONT_HOLD_BACK_INSTRUCTION)
    return "\n\n".join(parts)


def _strip_think_tags(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()


def _strip_actions_footer(text: str) -> str:
    """Supprime le pied de page technique '*Actions PC exécutées :*...'."""
    cleaned = re.split(
        r"\n*\s*-{3,}\s*\n+\s*\*?Actions PC ex[ée]cut[ée]es\s*:\*?",
        text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    cleaned = re.split(
        r"\*?\s*Actions PC ex[ée]cut[ée]es\s*:\*?",
        cleaned,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return cleaned.strip()


_PRONUNCIATION_PATH = PROJECT_ROOT / "pronunciation.json"
_PRONUNCIATION_CACHE: dict[str, Any] = {"mtime": None, "rules": []}


def _apply_pronunciation_dict(text: str) -> str:
    """Applique les remplacements phonétiques définis dans pronunciation.json (cache par mtime)."""
    if not text or not _PRONUNCIATION_PATH.is_file():
        return text
    try:
        mtime = _PRONUNCIATION_PATH.stat().st_mtime
        if _PRONUNCIATION_CACHE["mtime"] != mtime:
            raw = json.loads(_PRONUNCIATION_PATH.read_text(encoding="utf-8"))
            rules: list[tuple[re.Pattern[str], str]] = []
            if isinstance(raw, dict):
                for src, dst in sorted(raw.items(), key=lambda kv: -len(str(kv[0]))):
                    s = str(src or "").strip()
                    d = str(dst or "").strip()
                    if s and d:
                        rules.append((re.compile(r"(?<!\w)" + re.escape(s) + r"(?!\w)", flags=re.IGNORECASE), d))
            _PRONUNCIATION_CACHE["mtime"] = mtime
            _PRONUNCIATION_CACHE["rules"] = rules
        out = text
        for pat, repl in _PRONUNCIATION_CACHE["rules"]:
            out = pat.sub(repl, out)
        return out
    except Exception:
        return text


def _clean_text_for_tts(text: str) -> str:
    """Nettoie le texte pour la synthèse vocale (Piper / Edge) : retire <think>, le reçu technique et le markdown."""
    cleaned = _strip_think_tags(text)
    cleaned = _strip_actions_footer(cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"```.*?```", " ", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"[*_`#>\[\]]+", "", cleaned)
    cleaned = _apply_pronunciation_dict(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:2000]


# ==============================================================================
# SYNTHÈSE VOCALE HYBRIDE : PIPER FR HORS-LIGNE (WORKER PERSISTANT) + EDGE-TTS
# ==============================================================================
_PIPER_WORKER_SCRIPT = r"""
import inspect
import json
import sys
import wave

_REAL_STDOUT = sys.stdout
sys.stdout = sys.stderr

try:
    try:
        from piper import PiperVoice
    except ImportError:
        from piper.voice import PiperVoice

    model_path = sys.argv[1]
    voice = PiperVoice.load(model_path)
    _REAL_STDOUT.write(json.dumps({"ready": True}) + "\n")
    _REAL_STDOUT.flush()
except Exception as exc:
    _REAL_STDOUT.write(json.dumps({"ready": False, "error": str(exc)}) + "\n")
    _REAL_STDOUT.flush()
    sys.exit(1)


def _synth_to_wav(text: str, out_wav: str) -> None:
    if hasattr(voice, "synthesize_wav"):
        with wave.open(out_wav, "wb") as wf:
            voice.synthesize_wav(text, wf)
        return

    sig = inspect.signature(voice.synthesize)
    params = list(sig.parameters.keys())
    if len(params) >= 2 and ("wav" in params[1].lower() or params[1] == "wav_file"):
        with wave.open(out_wav, "wb") as wf:
            voice.synthesize(text, wf)
        return

    chunks = list(voice.synthesize(text))
    if not chunks:
        raise RuntimeError("Piper n'a généré aucun audio.")
    first = chunks[0]
    cfg = getattr(voice, "config", None)
    sr = getattr(first, "sample_rate", None) or getattr(cfg, "sample_rate", 22050)
    sw = getattr(first, "sample_width", 2)
    ch = getattr(first, "sample_channels", 1)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(int(ch))
        wf.setsampwidth(int(sw))
        wf.setframerate(int(sr))
        for chunk in chunks:
            raw = getattr(chunk, "audio_int16_bytes", None)
            if raw is None:
                raw = getattr(chunk, "audio_bytes", None)
            if raw is None and isinstance(chunk, (bytes, bytearray)):
                raw = bytes(chunk)
            if raw:
                wf.writeframes(raw)


for raw_line in sys.stdin:
    line = raw_line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
        if req.get("cmd") == "quit":
            break
        txt = str(req.get("text") or "").strip()
        out_wav = str(req.get("out_wav") or "").strip()
        if not txt or not out_wav:
            raise ValueError("Champs 'text' et 'out_wav' requis.")
        _synth_to_wav(txt, out_wav)
        _REAL_STDOUT.write(json.dumps({"ok": True}) + "\n")
        _REAL_STDOUT.flush()
    except Exception as exc:
        _REAL_STDOUT.write(json.dumps({"ok": False, "error": str(exc)}) + "\n")
        _REAL_STDOUT.flush()
"""


def _split_tts_sentences(text: str, max_chunk: int = 240) -> list[str]:
    """Découpe un texte long en phrases courtes pour accélérer Piper et maximiser le cache WAV."""
    cleaned = text.strip()
    if len(cleaned) <= max_chunk:
        return [cleaned] if cleaned else []
    parts = [p.strip() for p in re.split(r"(?<=[.!?…])\s+", cleaned) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for part in parts:
        if not buf:
            buf = part
        elif len(buf) + 1 + len(part) <= max_chunk:
            buf = f"{buf} {part}"
        else:
            chunks.append(buf)
            buf = part
    if buf:
        chunks.append(buf)
    return chunks or [cleaned]


def _concat_wav_chunks(wav_list: list[bytes]) -> bytes:
    """Concatène plusieurs buffers WAV PCM compatibles en un seul fichier WAV valide."""
    if not wav_list:
        return b""
    if len(wav_list) == 1:
        return wav_list[0]
    out_buf = io.BytesIO()
    params = None
    with wave.open(out_buf, "wb") as wf_out:
        for raw in wav_list:
            with wave.open(io.BytesIO(raw), "rb") as wf_in:
                p = (wf_in.getnchannels(), wf_in.getsampwidth(), wf_in.getframerate())
                if params is None:
                    params = p
                    wf_out.setnchannels(p[0])
                    wf_out.setsampwidth(p[1])
                    wf_out.setframerate(p[2])
                elif p != params:
                    return wav_list[0]
                wf_out.writeframes(wf_in.readframes(wf_in.getnframes()))
    return out_buf.getvalue()


class PiperTTSWorker:
    """
    Sous-processus Python persistant gardant PiperVoice(.onnx) chargé en RAM,
    avec cache WAV disque par hash (phrases réutilisées = 0 ms) et découpage par phrases.
    """

    STARTUP_TIMEOUT_S = 15.0
    SYNTH_TIMEOUT_S = 30.0
    CACHE_DIR = PROJECT_ROOT / "data" / "tts_cache"
    CACHE_MAX_FILES = 250

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._stdout_q: queue.Queue[str | None] | None = None
        self._python_exe: str = ""
        self._model_path: str = ""
        self._stderr_tail: deque[str] = deque(maxlen=25)

    @staticmethod
    def _build_env(python_exe: str) -> dict[str, str]:
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        scripts_dir = str(Path(python_exe).resolve().parent)
        cur_path = env.get("PATH", "")
        if scripts_dir and scripts_dir.lower() not in cur_path.lower().split(os.pathsep):
            env["PATH"] = scripts_dir + os.pathsep + cur_path
        return env

    @staticmethod
    def _terminate_proc(proc: subprocess.Popen[str] | None) -> None:
        if proc is None:
            return
        try:
            if proc.stdin and not proc.stdin.closed:
                try:
                    proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                    proc.stdin.flush()
                except Exception:
                    pass
                try:
                    proc.stdin.close()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            if proc.poll() is None:
                try:
                    proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:
                        proc.wait(timeout=1.5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
        except Exception:
            pass
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

    def _stop_locked(self) -> None:
        proc = self._proc
        self._proc = None
        self._stdout_q = None
        self._python_exe = ""
        self._model_path = ""
        self._terminate_proc(proc)

    def _ensure_started_locked(self, python_exe: str, model_path: str) -> tuple[subprocess.Popen[str], queue.Queue[str | None]]:
        if (
            self._proc is not None
            and self._stdout_q is not None
            and self._proc.poll() is None
            and self._python_exe == python_exe
            and self._model_path == model_path
        ):
            return self._proc, self._stdout_q

        self._stop_locked()
        self._stderr_tail.clear()

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            [python_exe, "-u", "-c", _PIPER_WORKER_SCRIPT, model_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=self._build_env(python_exe),
            creationflags=creationflags,
        )

        def _drain_stderr(pipe: Any, tail: deque[str]) -> None:
            try:
                for ln in pipe:
                    s = ln.strip()
                    if s:
                        tail.append(s)
            except Exception:
                pass

        stdout_q: queue.Queue[str | None] = queue.Queue()

        def _drain_stdout(pipe: Any, out_q: queue.Queue[str | None]) -> None:
            try:
                for ln in pipe:
                    out_q.put(ln)
            except Exception:
                pass
            finally:
                out_q.put(None)

        if proc.stderr is not None:
            threading.Thread(target=_drain_stderr, args=(proc.stderr, self._stderr_tail), daemon=True).start()
        if proc.stdout is not None:
            threading.Thread(target=_drain_stdout, args=(proc.stdout, stdout_q), daemon=True).start()

        ready_payload: dict[str, Any] | None = None
        deadline = time.monotonic() + self.STARTUP_TIMEOUT_S
        for _ in range(20):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                line = stdout_q.get(timeout=remaining)
            except queue.Empty:
                break
            if line is None:
                break
            s = line.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                if isinstance(obj, dict) and "ready" in obj:
                    ready_payload = obj
                    break
            except Exception:
                continue

        if not ready_payload or not ready_payload.get("ready"):
            err = (
                str((ready_payload or {}).get("error") or "").strip()
                or " | ".join(list(self._stderr_tail)[-5:])
                or f"timeout/code retour {proc.poll()}"
            )
            self._terminate_proc(proc)
            raise RuntimeError(f"Échec démarrage PiperTTSWorker : {err}")

        self._proc = proc
        self._stdout_q = stdout_q
        self._python_exe = python_exe
        self._model_path = model_path
        return proc, stdout_q

    def _cache_path(self, text: str, model_path: str) -> Path:
        key = hashlib.sha256(f"{Path(model_path).name}\n{text}".encode("utf-8")).hexdigest()[:24]
        return self.CACHE_DIR / f"{key}.wav"

    def _prune_cache(self) -> None:
        try:
            files = sorted(self.CACHE_DIR.glob("*.wav"), key=lambda p: p.stat().st_mtime)
            if len(files) > self.CACHE_MAX_FILES:
                for old in files[: len(files) - self.CACHE_MAX_FILES]:
                    old.unlink(missing_ok=True)
        except OSError:
            pass

    def _synth_single_wav(self, text: str, python_exe: str, model_path: str) -> bytes:
        try:
            self.CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cpath = self._cache_path(text, model_path)
            if cpath.is_file() and cpath.stat().st_size > 44:
                return cpath.read_bytes()
        except OSError:
            cpath = None

        fd, tmp_wav = tempfile.mkstemp(prefix="jarvis_piper_", suffix=".wav")
        os.close(fd)
        wav_path = Path(tmp_wav)
        worker_err = ""
        try:
            with self._lock:
                for _attempt in range(2):
                    try:
                        proc, stdout_q = self._ensure_started_locked(python_exe, model_path)
                        assert proc.stdin is not None
                        proc.stdin.write(json.dumps({"text": text, "out_wav": tmp_wav}, ensure_ascii=False) + "\n")
                        proc.stdin.flush()

                        resp_line: str | None = None
                        try:
                            resp_line = stdout_q.get(timeout=self.SYNTH_TIMEOUT_S)
                        except queue.Empty:
                            worker_err = f"timeout worker Piper ({int(self.SYNTH_TIMEOUT_S)}s), redémarrage"
                            LOGGER.warning(worker_err)
                            self._stop_locked()
                            continue

                        if not resp_line:
                            worker_err = "worker Piper arrêté inopinément"
                            self._stop_locked()
                            continue
                        resp = json.loads(resp_line.strip())
                        if resp.get("ok") and wav_path.is_file() and wav_path.stat().st_size > 44:
                            data = wav_path.read_bytes()
                            if cpath is not None:
                                try:
                                    cpath.write_bytes(data)
                                    self._prune_cache()
                                except OSError:
                                    pass
                            return data
                        worker_err = str(resp.get("error") or "fichier WAV vide")
                        if proc.poll() is not None:
                            self._stop_locked()
                            continue
                        break
                    except (BrokenPipeError, OSError, ValueError) as exc:
                        worker_err = str(exc)
                        self._stop_locked()
                        continue
                    except Exception as exc:
                        worker_err = str(exc)
                        self._stop_locked()
                        break

            # Secours one-shot via CLI `python -m piper`
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            res = subprocess.run(
                [python_exe, "-m", "piper", "-m", model_path, "-f", tmp_wav],
                input=text.encode("utf-8"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30,
                env=self._build_env(python_exe),
                creationflags=creationflags,
            )
            if res.returncode == 0 and wav_path.is_file() and wav_path.stat().st_size > 44:
                data = wav_path.read_bytes()
                if cpath is not None:
                    try:
                        cpath.write_bytes(data)
                        self._prune_cache()
                    except OSError:
                        pass
                return data
            cli_err = res.stderr.decode("utf-8", errors="replace").strip()[:250]
            raise RuntimeError(f"Échec Piper (worker: {worker_err} ; CLI: {cli_err or f'rc={res.returncode}'})")
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except OSError:
                pass

    def synthesize_wav_bytes(self, text: str, python_exe: str, model_path: str) -> bytes:
        chunks = _split_tts_sentences(text)
        if len(chunks) <= 1:
            return self._synth_single_wav(text, python_exe, model_path)
        wavs = [self._synth_single_wav(ch, python_exe, model_path) for ch in chunks]
        return _concat_wav_chunks(wavs)

    def close(self) -> None:
        with self._lock:
            self._stop_locked()


PIPER_WORKER = PiperTTSWorker()
atexit.register(PIPER_WORKER.close)


def _find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    venv_ffmpeg = PROJECT_ROOT / "open-webui-venv" / "Scripts" / "ffmpeg.exe"
    if venv_ffmpeg.is_file():
        return str(venv_ffmpeg)
    return None


def _transcode_wav_to_mp3(wav_bytes: bytes) -> bytes | None:
    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
        return None
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "wav",
                "-i",
                "pipe:0",
                "-f",
                "mp3",
                "-b:a",
                "128k",
                "pipe:1",
            ],
            input=wav_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout
    except Exception:
        pass
    return None


def _transcode_mp3_to_wav(mp3_bytes: bytes) -> bytes | None:
    """Décode un flux MP3 en WAV PCM 16-bit mono 24 kHz avec en-tête RIFF exact (taille connue)."""
    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
        return None
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "mp3",
                "-i",
                "pipe:0",
                "-f",
                "s16le",
                "-ac",
                "1",
                "-ar",
                "24000",
                "pipe:1",
            ],
            input=mp3_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0 and proc.stdout:
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24000)
                wf.writeframes(proc.stdout)
            return buf.getvalue()
    except Exception:
        pass
    return None


def _synth_edge_mp3(clean_text: str, voice: str, rate: str, pitch: str) -> bytes:
    import edge_tts  # type: ignore

    async def _synth() -> bytes:
        comm = edge_tts.Communicate(clean_text, voice=voice, rate=rate, pitch=pitch)
        buf = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
        return bytes(buf)

    data = asyncio.run(_synth())
    if not data:
        raise RuntimeError("Edge-TTS a renvoyé un flux audio vide.")
    return data


def _format_piper_output(wav_bytes: bytes, response_format: str) -> tuple[bytes, str, str]:
    if response_format == "wav":
        return wav_bytes, "audio/wav", "piper"
    mp3_bytes = _transcode_wav_to_mp3(wav_bytes)
    if mp3_bytes:
        return mp3_bytes, "audio/mpeg", "piper"
    return wav_bytes, "audio/wav", "piper"


def _format_edge_output(mp3_bytes: bytes, response_format: str) -> tuple[bytes, str, str]:
    if response_format == "wav":
        wav_bytes = _transcode_mp3_to_wav(mp3_bytes)
        if wav_bytes:
            return wav_bytes, "audio/wav", "edge"
    return mp3_bytes, "audio/mpeg", "edge"


def _synth_voicestudio_audio(text: str, voice: str = "", base_url: str = "http://127.0.0.1:3900", fmt: str = "wav") -> tuple[bytes, str]:
    """Appelle VoiceStudio local (OpenAI-compatible /v1/audio/speech sur :3900)."""
    url = f"{base_url.rstrip('/')}/v1/audio/speech"
    payload = {
        "model": "tts-1",
        "input": text,
        "voice": voice or "default",
        "response_format": "wav" if fmt == "wav" else "mp3",
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = resp.read()
        ctype = str(resp.headers.get("Content-Type") or ("audio/wav" if fmt == "wav" else "audio/mpeg"))
        if len(data) < 64:
            raise RuntimeError("Réponse audio VoiceStudio vide.")
        return data, ctype


def synthesize_speech(
    state: JarvisState,
    clean_text: str,
    *,
    engine_override: str | None = None,
    voice_override: str | None = None,
    rate_override: str | None = None,
    pitch_override: str | None = None,
    response_format: str = "mp3",
) -> tuple[bytes, str, str]:
    """
    Synthétise `clean_text` en audio hybride (Piper FR local hors-ligne <-> Edge-TTS HenriNeural).
    Retourne (audio_bytes, content_type, used_engine).
    """
    settings = state.get_tts_settings()
    piper_voice = settings["piper_voice"]
    piper_python = settings["piper_python"]
    piper_available = settings["piper_available"]
    py_exe = piper_python if Path(piper_python).is_file() else sys.executable

    req_voice = str(voice_override or "").strip()
    # Si Open WebUI demande une voix Piper locale (ex: fr_FR-siwis-medium ou siwis/upmc/gilles/tom)
    piper_aliases = {
        "tom": "fr_FR-tom-medium.onnx",
        "siwis": "fr_FR-siwis-medium.onnx",
        "upmc": "fr_FR-upmc-medium.onnx",
        "gilles": "fr_FR-gilles-low.onnx",
    }
    req_low = req_voice.lower()
    if req_low in piper_aliases:
        cand = PROJECT_ROOT / "voices" / piper_aliases[req_low]
        if cand.is_file():
            piper_voice = str(cand)
            piper_available = True
            engine_override = "piper"
    elif req_low.startswith("fr_fr-"):
        fname = req_voice if req_voice.endswith(".onnx") else f"{req_voice}.onnx"
        cand = PROJECT_ROOT / "voices" / fname
        if cand.is_file():
            piper_voice = str(cand)
            piper_available = True
            engine_override = "piper"

    # Si Open WebUI envoie un nom de voix OpenAI générique (alloy, echo, etc.), on garde edge_voice FR
    edge_voice = req_voice if req_voice.startswith("fr-") else settings["edge_voice"]
    rate = str(rate_override or settings["rate"])
    pitch = str(pitch_override or settings["pitch"])

    fmt = "wav" if str(response_format or "mp3").strip().lower() == "wav" else "mp3"

    raw_eng = str(engine_override or "").strip().lower()
    if raw_eng in ("voicestudio", "vs", "omnivoice", "clone"):
        engine = "voicestudio"
    elif raw_eng in ("piper", "local", "locale", "offline"):
        engine = "piper"
    elif raw_eng in ("edge", "henri", "online"):
        engine = "edge"
    else:
        engine = settings["engine"]

    # Option VoiceStudio (:3900) avec repli automatique et instantané sur Piper FR si arrêté ou en mode gaming
    if engine == "voicestudio" and not state.is_gaming_mode():
        vs_url = str(settings.get("voicestudio_url") or "http://127.0.0.1:3900").strip()
        vs_voice = str(settings.get("voicestudio_voice") or "default").strip()
        if req_voice and req_voice.lower() not in ("alloy", "echo", "fable", "onyx", "nova", "shimmer"):
            vs_voice = req_voice
        try:
            vs_bytes, vs_ctype = _synth_voicestudio_audio(clean_text, vs_voice, base_url=vs_url, fmt=fmt)
            return vs_bytes, vs_ctype, "voicestudio"
        except Exception as vs_exc:
            LOGGER.info("VoiceStudio indisponible (%s), repli automatique sur Piper FR.", vs_exc)
            engine = "piper"

    if engine == "piper" and piper_available:
        try:
            wav_bytes = PIPER_WORKER.synthesize_wav_bytes(clean_text, py_exe, piper_voice)
            return _format_piper_output(wav_bytes, fmt)
        except Exception as piper_exc:
            try:
                mp3_bytes = _synth_edge_mp3(clean_text, edge_voice, rate, pitch)
                return _format_edge_output(mp3_bytes, fmt)
            except Exception as edge_exc:
                raise RuntimeError(f"Piper ({piper_exc}) et Edge-TTS ({edge_exc}) ont échoué.") from edge_exc

    # Moteur Edge-TTS (ou Piper demandé mais fichier .onnx absent), avec secours hors-ligne Piper automatique
    try:
        mp3_bytes = _synth_edge_mp3(clean_text, edge_voice, rate, pitch)
        return _format_edge_output(mp3_bytes, fmt)
    except Exception as edge_exc:
        if piper_available:
            try:
                wav_bytes = PIPER_WORKER.synthesize_wav_bytes(clean_text, py_exe, piper_voice)
                return _format_piper_output(wav_bytes, fmt)
            except Exception as piper_exc:
                raise RuntimeError(f"Edge-TTS ({edge_exc}) et secours Piper ({piper_exc}) ont échoué.") from piper_exc
        raise RuntimeError(f"Échec Edge-TTS : {edge_exc}") from edge_exc


def _remove_pc_access_claim(system_prompt: str) -> str:
    """Retire la promesse ACCÈS PC du prompt système quand un modèle refuse tools."""
    out = system_prompt.replace(PC_ACCESS_PROMPT_BLOCK, "")
    out = re.sub(r"\n*\s*ACCÈS PC\s*:.*?(?=\n\n|\Z)", "", out, flags=re.DOTALL)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def _is_ollama_brain(brain_cfg: dict[str, Any]) -> bool:
    src = str(brain_cfg.get("source", "")).strip().lower()
    base_url = str(brain_cfg.get("base_url", "")).strip().lower()
    return src == "ollama" or ":11434" in base_url


def _ollama_chat_url(brain_cfg: dict[str, Any]) -> str:
    base_url = str(brain_cfg.get("base_url", "http://127.0.0.1:11434")).strip().rstrip("/")
    if base_url.endswith("/v1"):
        base_url = base_url[:-3].rstrip("/")
    if not base_url:
        base_url = "http://127.0.0.1:11434"
    return f"{base_url}/api/chat"


def _normalize_b64_image(raw: str) -> str:
    s = raw.strip()
    if s.startswith("data:") and "," in s:
        s = s.split(",", 1)[1].strip()
    return s


def _extract_text_and_images(content: Any) -> tuple[str, list[str]]:
    """Extrait (texte, [base64_sans_prefixe, ...]) depuis content str ou liste OpenAI."""
    if isinstance(content, str):
        return content.strip(), []
    if isinstance(content, list):
        texts: list[str] = []
        images: list[str] = []
        for part in content:
            if isinstance(part, str):
                if part.strip():
                    texts.append(part.strip())
            elif isinstance(part, dict):
                ptype = part.get("type")
                if ptype == "text":
                    t = str(part.get("text", "")).strip()
                    if t:
                        texts.append(t)
                elif ptype == "image_url":
                    img_obj = part.get("image_url")
                    url = img_obj.get("url", "") if isinstance(img_obj, dict) else str(img_obj or "")
                    url = url.strip()
                    if url.startswith("data:") and "," in url:
                        b64 = url.split(",", 1)[1].strip()
                        if b64:
                            images.append(b64)
                    elif url and not url.startswith(("http://", "https://")):
                        images.append(url)
        return " ".join(texts).strip(), images
    return str(content or "").strip(), []


def _normalize_tool_calls(raw_tool_calls: Any) -> list[dict[str, Any]]:
    """Normalise les tool_calls (Ollama ou OpenAI) au format OpenAI cohérent."""
    if not isinstance(raw_tool_calls, list):
        return []
    normalized: list[dict[str, Any]] = []
    for idx, tc in enumerate(raw_tool_calls):
        if not isinstance(tc, dict):
            continue
        fn = tc.get("function") or {}
        if not isinstance(fn, dict):
            continue
        fn_name = str(fn.get("name") or "").strip()
        if not fn_name:
            continue
        fn_args = fn.get("arguments", {})
        if isinstance(fn_args, str):
            args_str = fn_args
        else:
            args_str = json.dumps(fn_args if fn_args is not None else {}, ensure_ascii=False)
        normalized.append(
            {
                "id": str(tc.get("id") or f"call_{idx}"),
                "type": str(tc.get("type") or "function"),
                "function": {
                    "name": fn_name,
                    "arguments": args_str,
                },
            }
        )
    return normalized


def _format_messages_for_ollama(messages: list[dict[str, Any]], system_prompt: str) -> list[dict[str, Any]]:
    """Formate une conversation pour l'API native Ollama /api/chat (multimodal + tools)."""
    out: list[dict[str, Any]] = []
    if system_prompt and system_prompt.strip():
        out.append({"role": "system", "content": system_prompt})

    for m in messages:
        role = str(m.get("role") or "user")
        if role == "tool":
            fn_name = str(m.get("tool_name") or m.get("name") or "").strip()
            tool_msg: dict[str, Any] = {
                "role": "tool",
                "content": str(m.get("content") or ""),
            }
            if fn_name:
                tool_msg["tool_name"] = fn_name
            out.append(tool_msg)
            continue

        if role == "assistant" and m.get("tool_calls"):
            ollama_tcs: list[dict[str, Any]] = []
            for tc in m["tool_calls"]:
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") or {}
                fn_name = str(fn.get("name") or "").strip()
                if not fn_name:
                    continue
                raw_args = fn.get("arguments", {})
                if isinstance(raw_args, dict):
                    parsed_args = raw_args
                elif isinstance(raw_args, str) and raw_args.strip():
                    try:
                        loaded = json.loads(raw_args)
                        parsed_args = loaded if isinstance(loaded, dict) else {"value": loaded}
                    except Exception:
                        parsed_args = {}
                else:
                    parsed_args = {}
                ollama_tcs.append({"function": {"name": fn_name, "arguments": parsed_args}})
            out.append(
                {
                    "role": "assistant",
                    "content": str(m.get("content") or ""),
                    "tool_calls": ollama_tcs,
                }
            )
            continue

        text, imgs = _extract_text_and_images(m.get("content", ""))
        raw_imgs = m.get("images")
        if isinstance(raw_imgs, list):
            for im in raw_imgs:
                clean_im = _normalize_b64_image(str(im))
                if clean_im:
                    imgs.append(clean_im)
        entry: dict[str, Any] = {"role": role, "content": text}
        if imgs:
            entry["images"] = imgs
        out.append(entry)

    return out


def _format_messages_for_openai(messages: list[dict[str, Any]], system_prompt: str) -> list[dict[str, Any]]:
    """Formate une conversation pour /v1/chat/completions (LM Studio, Strata, llama.cpp)."""
    out: list[dict[str, Any]] = []
    if system_prompt and system_prompt.strip():
        out.append({"role": "system", "content": system_prompt})

    for m in messages:
        role = str(m.get("role") or "user")
        if role == "tool":
            out.append(
                {
                    "role": "tool",
                    "tool_call_id": str(m.get("tool_call_id") or "call_0"),
                    "name": str(m.get("name") or m.get("tool_name") or ""),
                    "content": str(m.get("content") or ""),
                }
            )
            continue
        if role == "assistant" and m.get("tool_calls"):
            out.append(
                {
                    "role": "assistant",
                    "content": str(m.get("content") or ""),
                    "tool_calls": _normalize_tool_calls(m["tool_calls"]),
                }
            )
            continue
        raw_imgs = m.get("images")
        if isinstance(raw_imgs, list) and raw_imgs:
            text, existing_imgs = _extract_text_and_images(m.get("content", ""))
            all_imgs = existing_imgs + [_normalize_b64_image(str(im)) for im in raw_imgs if _normalize_b64_image(str(im))]
            parts: list[dict[str, Any]] = [{"type": "text", "text": text}]
            for b64 in all_imgs:
                parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
            out.append({"role": role, "content": parts})
        else:
            out.append({"role": role, "content": m.get("content", "")})

    return out


class _ThinkStreamFilter:
    """Filtre incrémental qui supprime les blocs <think>...</think> en streaming."""

    def __init__(self) -> None:
        self._buf = ""
        self._in_think = False

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        self._buf += chunk
        out: list[str] = []
        while self._buf:
            if self._in_think:
                end_idx = self._buf.lower().find("</think>")
                if end_idx == -1:
                    if len(self._buf) > 8:
                        self._buf = self._buf[-8:]
                    break
                self._buf = self._buf[end_idx + 8 :]
                self._in_think = False
            else:
                start_idx = self._buf.lower().find("<think>")
                if start_idx != -1:
                    if start_idx > 0:
                        out.append(self._buf[:start_idx])
                    self._buf = self._buf[start_idx + 7 :]
                    self._in_think = True
                else:
                    hold = 0
                    low_buf = self._buf.lower()
                    for k in range(min(6, len(low_buf)), 0, -1):
                        if "<think>".startswith(low_buf[-k:]):
                            hold = k
                            break
                    if hold:
                        if len(self._buf) > hold:
                            out.append(self._buf[:-hold])
                            self._buf = self._buf[-hold:]
                        break
                    out.append(self._buf)
                    self._buf = ""
        return "".join(out)

    def flush(self) -> str:
        if self._in_think:
            self._buf = ""
            return ""
        rem = self._buf
        self._buf = ""
        return rem


def _extract_ollama_usage(data: dict[str, Any]) -> dict[str, int] | None:
    if "prompt_eval_count" not in data and "eval_count" not in data:
        return None
    prompt_t = int(data.get("prompt_eval_count") or 0)
    comp_t = int(data.get("eval_count") or 0)
    return {
        "prompt_tokens": prompt_t,
        "completion_tokens": comp_t,
        "total_tokens": prompt_t + comp_t,
    }


def _build_ollama_payload(
    brain_cfg: dict[str, Any],
    messages: list[dict[str, Any]],
    system_prompt: str,
    tools_schema: list[dict[str, Any]] | None,
    stream: bool,
    client_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    extra = brain_cfg.get("extra_body") if isinstance(brain_cfg.get("extra_body"), dict) else {}
    cp = client_params or {}
    options: dict[str, Any] = {}
    if isinstance(extra.get("options"), dict):
        options.update(extra["options"])
    options["num_ctx"] = int(extra.get("num_ctx", options.get("num_ctx", 8192)))
    default_temp = 0.15 if (brain_cfg.get("mode") == "coder" or tools_schema) else 0.6
    if cp.get("temperature") is not None:
        options["temperature"] = float(cp["temperature"])
    else:
        options["temperature"] = float(extra.get("temperature", options.get("temperature", default_temp)))
    if cp.get("max_tokens") is not None:
        options["num_predict"] = int(cp["max_tokens"])
    if cp.get("top_p") is not None:
        options["top_p"] = float(cp["top_p"])
    if cp.get("stop") is not None:
        stop_val = cp["stop"]
        options["stop"] = list(stop_val) if isinstance(stop_val, (list, tuple)) else [str(stop_val)]

    think_val = extra["think"] if "think" in extra else False
    payload: dict[str, Any] = {
        "model": brain_cfg["model"],
        "messages": _format_messages_for_ollama(messages, system_prompt),
        "stream": stream,
        "keep_alive": extra.get("keep_alive", "30m"),
        "think": think_val,
        "options": options,
    }
    if not think_val and "reasoning_effort" not in extra:
        payload["reasoning_effort"] = "none"
    elif "reasoning_effort" in extra:
        payload["reasoning_effort"] = extra["reasoning_effort"]
    if tools_schema:
        payload["tools"] = tools_schema
    return payload


def _build_openai_payload(
    brain_cfg: dict[str, Any],
    messages: list[dict[str, Any]],
    system_prompt: str,
    tools_schema: list[dict[str, Any]] | None,
    stream: bool,
    client_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    extra = brain_cfg.get("extra_body") if isinstance(brain_cfg.get("extra_body"), dict) else {}
    cp = client_params or {}
    full_messages = _format_messages_for_openai(messages, system_prompt)
    default_temp = 0.15 if (brain_cfg.get("mode") == "coder" or tools_schema) else 0.6
    body: dict[str, Any] = {
        "model": brain_cfg["model"],
        "messages": full_messages,
        "temperature": float(cp.get("temperature", extra.get("temperature", default_temp))),
    }
    if extra:
        body.update(extra)
    if body.get("think") is False and "reasoning_effort" not in body:
        body["reasoning_effort"] = "none"
    if cp.get("temperature") is not None:
        body["temperature"] = float(cp["temperature"])
    if cp.get("max_tokens") is not None:
        body["max_tokens"] = int(cp["max_tokens"])
    if cp.get("top_p") is not None:
        body["top_p"] = float(cp["top_p"])
    if cp.get("stop") is not None:
        body["stop"] = cp["stop"]
    if stream:
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
    if tools_schema:
        body["tools"] = tools_schema
        body["tool_choice"] = "auto"
    return body


def call_brain_once(
    brain_cfg: dict[str, Any],
    messages: list[dict[str, Any]],
    system_prompt: str,
    tools_schema: list[dict[str, Any]] | None = None,
    client_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Envoie une conversation à un cerveau (Ollama natif /api/chat, OpenAI-compatible ou Anthropic).
    Retourne {"content": str, "tool_calls": list, "model": str, "usage": dict | None}.
    """
    provider = brain_cfg.get("provider", "openai")
    api_key = str(brain_cfg.get("api_key", ""))
    if api_key.startswith("PUT-YOUR-"):
        raise RuntimeError(f"Clé API manquante dans config.json pour le modèle {brain_cfg.get('model')}.")

    if provider == "anthropic":
        import anthropic  # type: ignore

        client = anthropic.Anthropic(api_key=api_key)
        max_tok = int((client_params or {}).get("max_tokens") or 2000)
        resp = client.messages.create(
            model=brain_cfg["model"],
            max_tokens=max_tok,
            system=system_prompt,
            messages=messages,
        )
        text_parts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
        usage = None
        if getattr(resp, "usage", None) is not None:
            in_t = int(getattr(resp.usage, "input_tokens", 0) or 0)
            out_t = int(getattr(resp.usage, "output_tokens", 0) or 0)
            usage = {"prompt_tokens": in_t, "completion_tokens": out_t, "total_tokens": in_t + out_t}
        return {"content": "\n".join(text_parts).strip(), "tool_calls": [], "model": resp.model, "usage": usage}

    # 1. Voie native Ollama /api/chat (respecte num_ctx, think et keep_alive sans overflow VRAM)
    if _is_ollama_brain(brain_cfg):
        ollama_url = _ollama_chat_url(brain_cfg)
        payload = _build_ollama_payload(brain_cfg, messages, system_prompt, tools_schema, stream=False, client_params=client_params)

        def _post_ollama(payload_dict: dict[str, Any]) -> dict[str, Any]:
            raw = json.dumps(payload_dict).encode("utf-8")
            req = urllib.request.Request(
                ollama_url,
                data=raw,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))

        data: dict[str, Any] | None = None
        for _attempt in range(4):
            try:
                data = _post_ollama(payload)
                break
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")
                err_low = err_body.lower()
                if exc.code in (400, 422) and "reasoning_effort" in err_low and "reasoning_effort" in payload:
                    payload.pop("reasoning_effort", None)
                    continue
                if exc.code in (400, 422) and "think" in err_low and "think" in payload:
                    payload.pop("think", None)
                    continue
                if exc.code in (400, 422) and "tools" in payload and ("tool" in err_low or "support" in err_low):
                    payload.pop("tools", None)
                    if payload.get("messages") and payload["messages"][0].get("role") == "system":
                        payload["messages"][0]["content"] = _remove_pc_access_claim(str(payload["messages"][0].get("content") or ""))
                    continue
                raise RuntimeError(f"Erreur HTTP {exc.code} ({ollama_url}) : {err_body[:300]}") from exc
            except urllib.error.URLError as exc:
                raise RuntimeError(f"Impossible de joindre {ollama_url} : {exc.reason}") from exc

        if not data:
            raise RuntimeError("Réponse vide d'Ollama (/api/chat).")

        msg = data.get("message") or {}
        content = _strip_think_tags(str(msg.get("content") or ""))
        tool_calls = _normalize_tool_calls(msg.get("tool_calls"))
        returned_model = data.get("model") or brain_cfg["model"]
        return {
            "content": content,
            "tool_calls": tool_calls,
            "model": returned_model,
            "usage": _extract_ollama_usage(data),
        }

    # 2. Format OpenAI-compatible (LM Studio, Strata, llama.cpp, Venice, OpenAI, etc.)
    base_url = brain_cfg.get("base_url", "http://127.0.0.1:1234/v1").rstrip("/")
    url = f"{base_url}/chat/completions"
    body = _build_openai_payload(brain_cfg, messages, system_prompt, tools_schema, stream=False, client_params=client_params)

    def _post_openai(payload_dict: dict[str, Any]) -> dict[str, Any]:
        raw = json.dumps(payload_dict).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=raw,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))

    try:
        data = _post_openai(body)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        if tools_schema and exc.code in (400, 422) and ("tool" in err_body.lower() or "support" in err_body.lower()):
            body.pop("tools", None)
            body.pop("tool_choice", None)
            if body.get("messages") and body["messages"][0].get("role") == "system":
                body["messages"][0]["content"] = _remove_pc_access_claim(str(body["messages"][0].get("content") or ""))
            data = _post_openai(body)
        else:
            raise RuntimeError(f"Erreur HTTP {exc.code} ({base_url}) : {err_body[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Impossible de joindre {base_url} : {exc.reason}") from exc

    choices = data.get("choices", [])
    if not choices:
        raise RuntimeError("Réponse vide du modèle local.")
    msg = choices[0].get("message", {})
    content = _strip_think_tags(str(msg.get("content") or ""))
    tool_calls = _normalize_tool_calls(msg.get("tool_calls"))
    returned_model = data.get("model") or brain_cfg["model"]
    return {
        "content": content,
        "tool_calls": tool_calls,
        "model": returned_model,
        "usage": data.get("usage") if isinstance(data.get("usage"), dict) else None,
    }


def call_brain_stream(
    brain_cfg: dict[str, Any],
    messages: list[dict[str, Any]],
    system_prompt: str,
    tools_schema: list[dict[str, Any]] | None = None,
    on_token: Callable[[str], None] | None = None,
    client_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Streame token par token depuis Ollama (/api/chat stream=true) ou OpenAI-compatible (stream=true).
    Appelle on_token(delta) dès qu'un fragment texte hors <think> est disponible sans tool_calls.
    """
    provider = brain_cfg.get("provider", "openai")
    api_key = str(brain_cfg.get("api_key", ""))
    if api_key.startswith("PUT-YOUR-"):
        raise RuntimeError(f"Clé API manquante dans config.json pour le modèle {brain_cfg.get('model')}.")

    if provider == "anthropic":
        res = call_brain_once(brain_cfg, messages, system_prompt, tools_schema, client_params=client_params)
        if res.get("content") and on_token is not None:
            on_token(res["content"])
        return res

    # 1. Streaming natif Ollama /api/chat
    if _is_ollama_brain(brain_cfg):
        ollama_url = _ollama_chat_url(brain_cfg)
        payload = _build_ollama_payload(brain_cfg, messages, system_prompt, tools_schema, stream=True, client_params=client_params)

        def _open_ollama_stream(payload_dict: dict[str, Any]) -> Any:
            raw = json.dumps(payload_dict).encode("utf-8")
            req = urllib.request.Request(
                ollama_url,
                data=raw,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            return urllib.request.urlopen(req, timeout=180)

        resp_ctx = None
        for _attempt in range(4):
            try:
                resp_ctx = _open_ollama_stream(payload)
                break
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")
                err_low = err_body.lower()
                if exc.code in (400, 422) and "reasoning_effort" in err_low and "reasoning_effort" in payload:
                    payload.pop("reasoning_effort", None)
                    continue
                if exc.code in (400, 422) and "think" in err_low and "think" in payload:
                    payload.pop("think", None)
                    continue
                if exc.code in (400, 422) and "tools" in payload and ("tool" in err_low or "support" in err_low):
                    payload.pop("tools", None)
                    if payload.get("messages") and payload["messages"][0].get("role") == "system":
                        payload["messages"][0]["content"] = _remove_pc_access_claim(str(payload["messages"][0].get("content") or ""))
                    continue
                raise RuntimeError(f"Erreur HTTP {exc.code} ({ollama_url}) : {err_body[:300]}") from exc
            except urllib.error.URLError as exc:
                raise RuntimeError(f"Impossible de joindre {ollama_url} : {exc.reason}") from exc

        if resp_ctx is None:
            raise RuntimeError("Flux Ollama vide (/api/chat).")

        think_filter = _ThinkStreamFilter()
        content_parts: list[str] = []
        raw_tool_calls: list[dict[str, Any]] = []
        returned_model = str(brain_cfg.get("model") or "")
        usage: dict[str, int] | None = None

        with resp_ctx as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except Exception:
                    continue
                if chunk.get("model"):
                    returned_model = str(chunk["model"])
                msg = chunk.get("message") or {}
                tcs = msg.get("tool_calls")
                if isinstance(tcs, list) and tcs:
                    raw_tool_calls.extend(tcs)
                piece = str(msg.get("content") or "")
                if piece:
                    visible = think_filter.feed(piece)
                    if visible:
                        content_parts.append(visible)
                        if on_token is not None and not raw_tool_calls:
                            on_token(visible)
                if chunk.get("done"):
                    usage = _extract_ollama_usage(chunk)
                    break

        tail = think_filter.flush()
        if tail:
            content_parts.append(tail)
            if on_token is not None and not raw_tool_calls:
                on_token(tail)

        return {
            "content": "".join(content_parts).strip(),
            "tool_calls": _normalize_tool_calls(raw_tool_calls),
            "model": returned_model,
            "usage": usage,
        }

    # 2. Streaming OpenAI-compatible (/v1/chat/completions stream=true)
    base_url = brain_cfg.get("base_url", "http://127.0.0.1:1234/v1").rstrip("/")
    url = f"{base_url}/chat/completions"
    body = _build_openai_payload(brain_cfg, messages, system_prompt, tools_schema, stream=True, client_params=client_params)

    def _open_openai_stream(payload_dict: dict[str, Any]) -> Any:
        raw = json.dumps(payload_dict).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=raw,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        return urllib.request.urlopen(req, timeout=180)

    resp_ctx = None
    for _attempt in range(3):
        try:
            resp_ctx = _open_openai_stream(body)
            break
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            err_low = err_body.lower()
            if "stream_options" in body and exc.code in (400, 422) and "stream_options" in err_low:
                body.pop("stream_options", None)
                continue
            if tools_schema and exc.code in (400, 422) and ("tool" in err_low or "support" in err_low):
                body.pop("tools", None)
                body.pop("tool_choice", None)
                if body.get("messages") and body["messages"][0].get("role") == "system":
                    body["messages"][0]["content"] = _remove_pc_access_claim(str(body["messages"][0].get("content") or ""))
                continue
            raise RuntimeError(f"Erreur HTTP {exc.code} ({base_url}) : {err_body[:300]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Impossible de joindre {base_url} : {exc.reason}") from exc

    if resp_ctx is None:
        raise RuntimeError("Flux OpenAI-compatible vide.")

    think_filter = _ThinkStreamFilter()
    content_parts = []
    tc_acc: dict[int, dict[str, Any]] = {}
    returned_model = str(brain_cfg.get("model") or "")
    usage_oa: dict[str, Any] | None = None

    with resp_ctx as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line or line.startswith(":"):
                continue
            if not line.startswith("data:"):
                continue
            payload_str = line[5:].strip()
            if payload_str == "[DONE]":
                break
            try:
                obj = json.loads(payload_str)
            except Exception:
                continue
            if obj.get("model"):
                returned_model = str(obj["model"])
            if isinstance(obj.get("usage"), dict):
                usage_oa = obj["usage"]
            choices = obj.get("choices") or []
            if not choices or not isinstance(choices[0], dict):
                continue
            delta = choices[0].get("delta") or {}
            if not isinstance(delta, dict):
                continue

            delta_tcs = delta.get("tool_calls")
            if isinstance(delta_tcs, list):
                for tc_chunk in delta_tcs:
                    if not isinstance(tc_chunk, dict):
                        continue
                    idx = int(tc_chunk.get("index", 0))
                    slot = tc_acc.setdefault(
                        idx,
                        {"id": f"call_{idx}", "type": "function", "function": {"name": "", "arguments": ""}},
                    )
                    if tc_chunk.get("id"):
                        slot["id"] = str(tc_chunk["id"])
                    if tc_chunk.get("type"):
                        slot["type"] = str(tc_chunk["type"])
                    fn_part = tc_chunk.get("function") or {}
                    if isinstance(fn_part, dict):
                        if fn_part.get("name"):
                            slot["function"]["name"] += str(fn_part["name"])
                        if fn_part.get("arguments"):
                            slot["function"]["arguments"] += str(fn_part["arguments"])

            piece = str(delta.get("content") or "")
            if piece:
                visible = think_filter.feed(piece)
                if visible:
                    content_parts.append(visible)
                    if on_token is not None and not tc_acc:
                        on_token(visible)

    tail = think_filter.flush()
    if tail:
        content_parts.append(tail)
        if on_token is not None and not tc_acc:
            on_token(tail)

    ordered_tcs = [tc_acc[k] for k in sorted(tc_acc.keys())]
    return {
        "content": "".join(content_parts).strip(),
        "tool_calls": _normalize_tool_calls(ordered_tcs),
        "model": returned_model,
        "usage": usage_oa,
    }


CODE_INTENT_RE = re.compile(
    r"\b(?:code\s+(?:source|python|js|javascript|typescript|html|css|sql|bash|powershell|c\+\+|rust|go)|fichiers?\s+de\s+code|du\s+code|le\s+code|ton\s+code|coder|script|python|javascript|typescript|html|css|sql|powershell|bash|bug|debug|d[ée]bogue|fonction|classe|regex|api|json|refactor|refactorise|algorithme|server\.py|self_dev|dev_(?:list|read|search|edit|create|verify)\w*)\b",
    re.IGNORECASE,
)

CODE_INTENT_STRICT_RE = re.compile(
    r"\b(?:code\s+(?:source|python|js|javascript|typescript|html|css|sql|bash|powershell|c\+\+|rust|go)|fichiers?\s+de\s+code|du\s+code|le\s+code|ton\s+code|coder|python|javascript|typescript|html|css|sql|powershell|bash|bug|debug|d[ée]bogue|fonction|classe|regex|api|json|refactor|refactorise|algorithme|server\.py|self_dev|dev_(?:list|read|search|edit|create|verify)\w*)\b",
    re.IGNORECASE,
)

HOME_ASSISTANT_QUERY_RE = re.compile(
    r"\b("
    r"maison|home\s+assistant|domotique|lumi[èe]res?|lampes?|leds?|sal[oo]n|chambres?|cuisine|entr[ée]e|"
    r"tv|t[ée]l[ée]s?|t[ée]l[ée]viseurs?|t[ée]l[ée]commandes?|denon|amplis?|cam[ée]ras?(?!\s+pc)|"
    r"ajax|alarmes?|r[ée]veils?|xiaomi|radios?|france\s+info|fours?|neff|sc[èe]nes?|capteurs?|"
    r"chauffages?|volets?|stores?|rideaux?|imprimantes?|encre|appareils?|entit[ée]s?|allume|allumer|[ée]teins|[ée]teindre|"
    r"red[ée]marre(?:r)?|prises?|thermostats?|clim(?:atisation)?|ventilateurs?|serrures?|aspirateurs?|"
    r"notif\w*|notifier|notifications?|alerte[rz]?|t[ée]l[ée]phones?|mobiles?|m[ée]t[ée]o|wake\s+on\s+lan|"
    r"enregistre(?:r)?\s+(?:la\s+)?cam[ée]ra|imprimante\s+3d|serveur\s+home|"
    r"lance(?:r)?\s+(?:le\s+)?script|ex[ée]cute(?:r)?\s+(?:le\s+)?script|liste.*scripts?|ha_\w+"
    r")\b",
    re.IGNORECASE,
)

SELF_DEV_SCRIPT_CONTEXT_RE = re.compile(
    r"\b(python|code|powershell|jarvis|fichiers?|plugins?|server\.py)\b",
    re.IGNORECASE,
)

_KNOWN_BUILTIN_PLUGINS = frozenset(
    {
        "pc_webcam",
        "home_assistant",
        "pc_media_power",
        "pc_vision",
        "pc_files",
        "pc_system",
        "pc_control",
        "documents_rag",
        "web_search",
        "hardware_telemetry",
        "llm_manager",
        "skills_md",
        "graphify_tool",
        "self_dev",
        "skill_builder",
        "background_agent",
        "calculatrice",
    }
)


def _strip_leading_wake_word(text: str) -> str:
    return re.sub(r"^(?:hey\s+|dis\s+|ok\s+)?jarvis[,\s]+", "", text.strip(), flags=re.IGNORECASE)


def _is_code_intent(text: str) -> bool:
    if not CODE_INTENT_RE.search(text):
        return False
    # Ne pas basculer sur le modèle codeur (24B) pour un simple "script" Home Assistant
    if HOME_ASSISTANT_QUERY_RE.search(text) and not CODE_INTENT_STRICT_RE.search(text):
        return bool(SELF_DEV_SCRIPT_CONTEXT_RE.search(_strip_leading_wake_word(text)))
    return True


def _get_ha_module() -> Any | None:
    mod = sys.modules.get("jarvis_plugin_home_assistant")
    if mod is not None:
        return mod
    try:
        from plugins import home_assistant as ha_mod  # type: ignore

        return ha_mod
    except Exception:
        return None


def _is_vision_capable_model(model_name: str, state: JarvisState) -> bool:
    m = (model_name or "").strip().lower()
    if not m:
        return False
    vision_model = str(state.config.get("vision", {}).get("model", "")).strip().lower()
    if vision_model and m == vision_model:
        return True
    if "vision" in m:
        return True
    if "qwen3.8" in m and "uncensored" not in m:
        return True
    vision_markers = ("qwen2.5vl", "qwen2-vl", "qwen-vl", "llava", "minicpm-v", "pixtral", "moondream", "bakllava")
    return any(tok in m for tok in vision_markers)


def _is_local_vram_brain(brain_cfg: dict[str, Any]) -> bool:
    """Retourne True si le cerveau utilise un moteur GPU local susceptible de recharger la VRAM."""
    if brain_cfg.get("provider", "openai") == "anthropic":
        return False
    src = str(brain_cfg.get("source", "")).strip().lower()
    if src in ("ollama", "lmstudio", "strata", "llamacpp", "local"):
        return True
    base = str(brain_cfg.get("base_url", "")).strip().lower()
    return any(host in base for host in ("127.0.0.1", "localhost", "::1"))


def _analyze_images_with_vision_brain(state: JarvisState, images_b64: list[str], user_text: str) -> str:
    """Analyse des images via config['vision'] pour les cerveaux texte uniquement (coder/uncensored)."""
    if state.is_gaming_mode():
        return "(Mode gaming actif : analyse visuelle locale bloquée pour préserver la VRAM.)"

    vcfg = state.config.get("vision", {})
    v_base = str(vcfg.get("base_url", "http://127.0.0.1:11434/v1"))
    v_model = str(vcfg.get("model", "qwen3.8:latest"))
    v_extra = dict(vcfg.get("extra_body") or {})
    v_extra.setdefault("think", False)
    v_extra.setdefault("num_ctx", 8192)
    v_extra.setdefault("temperature", 0.3)
    v_extra.setdefault("keep_alive", "10m")

    vision_brain_cfg: dict[str, Any] = {
        "provider": "openai",
        "source": "ollama" if ":11434" in v_base else "local",
        "base_url": v_base,
        "model": v_model,
        "api_key": str(vcfg.get("api_key", "ollama")),
        "extra_body": v_extra,
    }
    vision_prompt = (
        "Décris précisément en français le contenu de cette/ces image(s), y compris tout texte, code, erreur ou élément visible utile "
        f"pour répondre à la demande de l'utilisateur : « {user_text[:400]} »."
    )
    try:
        res = call_brain_once(
            vision_brain_cfg,
            [{"role": "user", "content": vision_prompt, "images": images_b64}],
            system_prompt="",
            tools_schema=None,
        )
        return res.get("content", "").strip() or "(Aucune description visuelle retournée.)"
    except Exception as exc:
        return f"(Échec de l'analyse visuelle par {v_model} : {exc})"


def is_openwebui_task_prompt(text: str) -> bool:
    """Détecte les prompts internes d'arrière-plan d'Open WebUI (titre, tags, follow-up, requêtes)."""
    stripped = text.strip()
    if "### Task:" in stripped:
        return True
    low = stripped.lower()
    if low.startswith(
        (
            "create a concise",
            "generate a concise",
            "suggest 3-5 relevant follow-up",
        )
    ):
        return True
    return False


def _extract_pdf_text_fallback(raw_bytes: bytes, max_chars: int = 12000) -> str:
    """Extrait le texte d'un PDF (pypdf/fitz si dispo, sinon extraction légère stdlib)."""
    try:
        import pypdf  # type: ignore
        import io

        reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
        return "\n".join((p.extract_text() or "") for p in reader.pages)[:max_chars].strip()
    except Exception:
        pass

    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, flags=re.DOTALL):
        data = m.group(1)
        try:
            data = zlib.decompress(data)
        except Exception:
            pass
        for txt in re.findall(rb"\(([^()]{2,200})\)", data):
            try:
                s = txt.decode("latin-1", errors="ignore")
                if any(c.isalpha() for c in s):
                    chunks.append(s)
            except Exception:
                pass
        if sum(len(c) for c in chunks) > max_chars:
            break
    return " ".join(chunks)[:max_chars].strip()


def _get_plugin_keywords(plugin_name: str, registry: dict[str, dict[str, Any]]) -> Any:
    """Récupère ROUTING_KEYWORDS / KEYWORDS depuis le module plugin ou le registre."""
    mod = sys.modules.get(f"jarvis_plugin_{plugin_name}")
    if mod is not None:
        raw = getattr(mod, "ROUTING_KEYWORDS", None)
        if raw is None:
            raw = getattr(mod, "KEYWORDS", None)
        if raw is not None:
            return raw
    for entry in registry.values():
        if entry.get("plugin") == plugin_name and entry.get("routing_keywords") is not None:
            return entry["routing_keywords"]
    return []


def _keyword_matches_text(kw: Any, low_text: str) -> bool:
    if isinstance(kw, str) and not isinstance(kw, list):
        pass
    s = str(kw or "").strip().lower()
    if not s:
        return False
    if " " in s or len(s) <= 2:
        return s in low_text
    return bool(re.search(rf"\b{re.escape(s)}", low_text))


def _routing_keywords_match(raw_kws: Any, low_text: str) -> bool:
    if not raw_kws:
        return False
    if isinstance(raw_kws, str):
        # Supporte soit une regex soit une liste séparée par des virgules
        if any(ch in raw_kws for ch in "|\\^$[]()+?"):
            try:
                return bool(re.search(raw_kws, low_text, re.IGNORECASE))
            except re.error:
                pass
        parts = [p.strip().lower() for p in raw_kws.split(",") if p.strip()]
        return any(_keyword_matches_text(p, low_text) for p in parts)
    if isinstance(raw_kws, (list, tuple, set)):
        return any(_keyword_matches_text(k, low_text) for k in raw_kws)
    return False


def select_relevant_tools(
    registry: dict[str, dict[str, Any]],
    user_text: str,
    pc_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    Ne transmet au modèle local QUE les outils pertinents pour la demande.
    Évite d'envoyer ~8000 tokens de schémas sur une simple conversation vocale,
    tout en exposant les plugins custom et leurs mots-clés ROUTING_KEYWORDS / KEYWORDS.
    """
    if not pc_cfg.get("enabled", True):
        return []

    low = user_text.lower()
    wanted_plugins: set[str] = set()

    is_webcam_query = bool(
        re.search(
            r"\b(webcam|cam[ée]ra\s+pc|ma\s+cam[ée]ra|regarde[- ]moi|photo\s+webcam|prends[- ]moi\s+en\s+photo)\b",
            low,
        )
    )
    if is_webcam_query:
        wanted_plugins.add("pc_webcam")

    if HOME_ASSISTANT_QUERY_RE.search(low) or re.search(
        r"\b(notif\w*|notifie\w*|t[ée]l[ée]phone|mobile|alerte\w*|pr[ée]viens|ha_notify|"
        r"youtube|netflix|prime|disney|plex|spotify|molotov|canal|twitch|france(?:\.|\s+)?tv|"
        r"stream|flux|photo.*cam[ée]ra|cam[ée]ra.*tv|cin[ée]ma|je\s+pars|je\s+rentre|bonne\s+nuit|"
        r"courses?|liste\s+de\s+courses|shopping|todo)\b",
        low,
    ):
        if not (
            is_webcam_query
            and not re.search(
                r"\b(maison|home\s+assistant|domotique|sal[oo]n|chambres?|cuisine|jardin|entr[ée]e|lumi[èe]res?|lampes?|capteurs?|entit[ée]s?|appareils?|ajax|alarmes?|notif\w*|alerte\w*|pr[ée]viens|photo.*cam[ée]ra|cam[ée]ra.*tv)\b",
                low,
            )
        ):
            wanted_plugins.add("home_assistant")

    if re.search(r"\b(volume|son|muet|mute|verrouille|lock|session|play|pause|suivant|pr[ée]c[ée]dent)\b", low):
        wanted_plugins.add("pc_media_power")
    if re.search(r"\b([ée]cran|screenshot|capture|regarde ce|affiche|affich[ée])\b", low):
        wanted_plugins.add("pc_vision")

    # pc_files : opérations explicites sur fichiers/dossiers (pas sur simple question espace disque/RAM/heure)
    if re.search(
        r"\b(fichiers?|dossiers?|r[ée]pertoires?|bureau|desktop|t[ée]l[ée]chargements?|cr[ée]e\s+un\s+fichier|lis\s+le\s+fichier|[ée]cris\s+(?:un|dans\s+le)\s+fichier|cherche.*fichier)\b",
        low,
    ):
        wanted_plugins.add("pc_files")

    # pc_system : espace disque, heure/date, infos système, lancement apps, PowerShell
    if re.search(
        r"\b(ouvre|lance|application|programme|powershell|commande|processus|heure|date|pc|ordinateur|syst[èe]me|espace\s+disque|espace\s+libre|place\s+(?:libre|restante)|disques?(?:\s+(?:durs?|locaux|libres?|[a-z]:))?|lecteurs?|stockage|hostname|windows)\b",
        low,
    ):
        wanted_plugins.add("pc_system")

    if re.search(r"\b(presse[- ]papier|clipboard|fen[êe]tre|window|tape|raccourci)\b", low):
        wanted_plugins.add("pc_control")
    if re.search(
        r"\b(factures?|garanties?|contrats?|documents?|devis|notices?|pdf|cartes?\s+grises?|certificats?|immatriculations?|attestations?|assurances?|fiches?\s+de\s+paie|bulletins?|rib|iban|imp[ôo]ts?|baux|bail|quittances?|dossiers?|rag|read_document|reindex_documents)\b",
        low,
    ):
        wanted_plugins.add("documents_rag")
    if re.search(
        r"\b(cherche(?:r)?(?:\s+sur)?|recherche(?:\s+web)?|internet|web|google|prix|actualit[ée]s?|news|infos?|nouvelles?|m[ée]t[ée]o|url|https?|site|en\s+ligne|aujourd['’]hui|en\s+ce\s+moment|bourse|bitcoin|crypto|match|score|r[ée]sultats?|presse|journal)\b",
        low,
    ):
        wanted_plugins.add("web_search")
    if re.search(r"\b(gpu|vram|ram|m[ée]moire\s+vive|temp[ée]rature|carte graphique|t[ée]l[ée]m[ée]trie)\b", low):
        wanted_plugins.add("hardware_telemetry")
    if re.search(r"\b(mod[èe]le|ollama|lm studio|strata|synchronise|sync)\b", low):
        wanted_plugins.add("llm_manager")
    if re.search(r"\b(skill|comp[ée]tence|/setup-brain|/connect-tool|/skill-manager)\b", low):
        wanted_plugins.add("skills_md")
    if re.search(r"\b(graphify|graphe|architecture|d[ée]pendance|qui appelle|connexions?|sous-syst[èe]me)\b", low):
        wanted_plugins.add("graphify_tool")
    if re.search(
        r"\b(calcul\w*|combien\s+font|additions?|soustractions?|multiplications?|divisions?|pourcent\w*|racines?|puissances?)\b|\d+\s*[+\-*/%]\s*\d+",
        low,
    ):
        wanted_plugins.add("calculatrice")

    is_ha_query = "home_assistant" in wanted_plugins
    self_dev_core = bool(
        re.search(
            r"\b(code\s+source|fichiers?\s+de\s+code|ton\s+(?:propre\s+)?code|le\s+code|coder|modifie\s+ton|ajoute.*plugin|ajoute.*fonction|am[ée]liore\s+ton|d[ée]veloppe|bug|rollback|sauvegarde|server\.py|self_dev|dev_(?:list|read|search|edit|create|verify)\w*|ton\s+environnement)\b",
            low,
        )
    )
    self_dev_script = bool(re.search(r"\bscripts?\b", low)) and (
        not is_ha_query or bool(SELF_DEV_SCRIPT_CONTEXT_RE.search(_strip_leading_wake_word(low)))
    )
    if self_dev_core or self_dev_script:
        wanted_plugins.add("self_dev")
    if re.search(r"\b(plugin|recharge les plugins)\b", low):
        wanted_plugins.add("skill_builder")
    if re.search(r"\b(arri[èe]re[- ]plan|t[âa]che de fond|background)\b", low):
        wanted_plugins.add("background_agent")

    # Exposition par citation explicite d'outil, par ROUTING_KEYWORDS / KEYWORDS ou auto-exposition des plugins custom
    all_plugins = {str(v.get("plugin") or "") for v in registry.values() if v.get("plugin")}
    for tool_name, entry in registry.items():
        if tool_name.lower() in low and entry.get("plugin"):
            wanted_plugins.add(str(entry["plugin"]))

    for pname in all_plugins:
        if pname in wanted_plugins:
            continue
        kws = _get_plugin_keywords(pname, registry)
        if kws:
            if _routing_keywords_match(kws, low):
                wanted_plugins.add(pname)
        elif pname not in _KNOWN_BUILTIN_PLUGINS:
            # Tout plugin custom sans mots-clés explicites est exposé automatiquement
            wanted_plugins.add(pname)

    if not wanted_plugins:
        return []

    filtered_reg = {k: v for k, v in registry.items() if v.get("plugin") in wanted_plugins}
    return get_openai_tools_schema(filtered_reg, pc_cfg)


def _resolve_model_provider_cfg(
    state: JarvisState,
    model_id: str,
    fallback_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Résout dynamiquement le provider (base_url/source/api_key) depuis config['local_providers'] et discover_local_models()."""
    raw = model_id.strip()
    with state._config_lock:
        providers = [dict(p) for p in state.config.get("local_providers", []) if isinstance(p, dict)]
        brains = {k: dict(v) for k, v in state.config.get("brains", {}).items() if isinstance(v, dict)}
        default_suffix = brains.get("normal", {}).get("system_suffix", "")

    prov_by_name = {str(p.get("name", "")).strip().lower(): p for p in providers if p.get("name")}
    preferred_source: str | None = None
    target_model = raw
    if ":" in raw:
        prefix, rest = raw.split(":", 1)
        if prefix.strip().lower() in prov_by_name and rest.strip():
            preferred_source = prefix.strip().lower()
            target_model = rest.strip()

    # 1. Correspondance directe avec un brain configuré
    for bcfg in brains.values():
        if str(bcfg.get("model", "")).strip().lower() == target_model.lower():
            if not preferred_source or str(bcfg.get("source", "")).strip().lower() == preferred_source:
                return dict(bcfg)

    # 2. Découverte dynamique sur Ollama / LM Studio / Strata / llama.cpp
    try:
        discovered = state.discover_local_models(use_cache=True)
    except Exception:
        discovered = []
    match = None
    for m in discovered:
        if preferred_source and str(m.get("source", "")).strip().lower() != preferred_source:
            continue
        if str(m.get("id", "")).strip().lower() == target_model.lower():
            match = m
            break
    if match is None and preferred_source is None:
        for m in discovered:
            if target_model.lower() in str(m.get("id", "")).strip().lower():
                match = m
                break

    if match is not None:
        src = str(match["source"])
        prov = prov_by_name.get(src.lower(), {})
        base_url = str(match.get("base_url") or prov.get("base_url") or "http://127.0.0.1:11434/v1").rstrip("/")
        is_ol = src.lower() == "ollama" or ":11434" in base_url
        return {
            "provider": "openai",
            "source": src,
            "base_url": base_url,
            "model": match["id"],
            "api_key": str(prov.get("api_key", "local")),
            "extra_body": {"keep_alive": "30m", "think": False, "num_ctx": 8192} if is_ol else {},
            "system_suffix": default_suffix,
        }

    # 3. Si source préfixée explicitement dans local_providers (ex: strata:model)
    if preferred_source and preferred_source in prov_by_name:
        prov = prov_by_name[preferred_source]
        base_url = str(prov.get("base_url", "http://127.0.0.1:11434/v1")).rstrip("/")
        is_ol = preferred_source == "ollama" or ":11434" in base_url
        return {
            "provider": "openai",
            "source": str(prov.get("name", preferred_source)),
            "base_url": base_url,
            "model": target_model,
            "api_key": str(prov.get("api_key", "local")),
            "extra_body": {"keep_alive": "30m", "think": False, "num_ctx": 8192} if is_ol else {},
            "system_suffix": default_suffix,
        }

    # 4. Fallback propre basé sur fallback_cfg ou le premier provider Ollama configuré
    cfg = dict(fallback_cfg) if fallback_cfg is not None else {}
    if not cfg:
        ol_prov = prov_by_name.get("ollama") or (providers[0] if providers else {})
        base_url = str(ol_prov.get("base_url", "http://127.0.0.1:11434/v1")).rstrip("/")
        cfg = {
            "provider": "openai",
            "source": str(ol_prov.get("name", "ollama")),
            "base_url": base_url,
            "api_key": str(ol_prov.get("api_key", "ollama")),
            "extra_body": {"keep_alive": "30m", "think": False, "num_ctx": 8192} if ":11434" in base_url else {},
            "system_suffix": default_suffix,
        }
    cfg["model"] = target_model
    return cfg


def _resolve_brain_for_request(state: JarvisState, req_model: str) -> tuple[dict[str, Any] | None, str, dict[str, Any]]:
    """
    Résout (brain_cfg_override, brain_key, effective_cfg) pour un modèle demandé via Open WebUI.
    """
    rm = (req_model or "jarvis").strip()
    cur_name, cur_cfg = state.get_brain_snapshot()
    with state._config_lock:
        brains = {k: dict(v) for k, v in state.config.get("brains", {}).items() if isinstance(v, dict)}

    if rm in ("", "jarvis"):
        return None, cur_name, cur_cfg
    if rm == "jarvis-uncensored":
        cfg = dict(brains["uncensored"])
        return cfg, "uncensored", cfg
    if rm == "jarvis-coder":
        cfg = dict(brains["coder"])
        cfg["mode"] = "coder"
        return cfg, "coder", cfg
    if rm in brains:
        cfg = dict(brains[rm])
        return cfg, rm, cfg

    cfg = _resolve_model_provider_cfg(state, rm, fallback_cfg=cur_cfg)
    return cfg, f"{cfg.get('source', 'local')}:{cfg.get('model', rm)}", cfg


def _run_comparison_markdown(state: JarvisState, question: str) -> str:
    """Compare les cerveaux normal et uncensored côte à côte en Markdown propre."""
    q = question.strip()
    if not q:
        return "Usage : `/compare <ta question>` ou « compare sur <ta question> »."

    normal_cfg = dict(state.config["brains"]["normal"])
    uncensored_cfg = dict(state.config["brains"]["uncensored"])

    t0 = time.perf_counter()
    try:
        r1 = run_chat_turn(
            state,
            q,
            brain_cfg_override=normal_cfg,
            use_history=False,
            allow_tools_override=False,
            brain_key="normal",
            log_trace=False,
        )
        ans1 = r1.get("answer", "")
    except Exception as exc:
        ans1 = f"*Erreur ({normal_cfg.get('model')}) : {exc}*"
    d1 = round(time.perf_counter() - t0, 2)

    t1 = time.perf_counter()
    try:
        r2 = run_chat_turn(
            state,
            q,
            brain_cfg_override=uncensored_cfg,
            use_history=False,
            allow_tools_override=False,
            brain_key="uncensored",
            log_trace=False,
        )
        ans2 = r2.get("answer", "")
    except Exception as exc:
        ans2 = f"*Erreur ({uncensored_cfg.get('model')}) : {exc}*"
    d2 = round(time.perf_counter() - t1, 2)

    return (
        f"### Comparaison sur : « {q} »\n\n"
        f"#### Cerveau Normal (`{normal_cfg.get('model', 'normal')}` — {d1}s)\n"
        f"{ans1}\n\n"
        f"---\n\n"
        f"#### Cerveau Non Censuré (`{uncensored_cfg.get('model', 'uncensored')}` — {d2}s)\n"
        f"{ans2}"
    )


def _format_status_markdown(state: JarvisState, req_model: str = "jarvis") -> str:
    _, active_key, active_cfg = _resolve_brain_for_request(state, req_model)
    try:
        tel = collect_telemetry()
    except Exception:
        tel = {}

    ram = tel.get("ram") or {}
    gpu = tel.get("gpu")
    if isinstance(gpu, dict):
        gpu_parts = [f"{gpu.get('name', 'GPU')}"]
        if gpu.get("vendor"):
            gpu_parts[0] += f" ({gpu['vendor']})"
        v_used = gpu.get("vram_used_gb")
        v_total = gpu.get("vram_total_gb")
        if v_used is not None and v_total is not None:
            gpu_parts.append(f"VRAM {v_used:.1f} / {v_total:.1f} Go")
        elif v_total is not None:
            gpu_parts.append(f"VRAM {v_total:.1f} Go total")
        o_vram = gpu.get("ollama_vram_gb")
        if isinstance(o_vram, (int, float)) and o_vram > 0:
            gpu_parts.append(f"Ollama {o_vram:.1f} Go")
        if gpu.get("util_percent") is not None:
            gpu_parts.append(f"Charge {gpu['util_percent']}%")
        if gpu.get("temp_c") is not None:
            gpu_parts.append(f"{gpu['temp_c']}°C")
        gpu_line = " — ".join(gpu_parts)
    else:
        gpu_line = "Non détecté"

    ram_line = (
        f"{ram.get('used_gb', '?')} / {ram.get('total_gb', '?')} Go ({ram.get('percent', '?')}%)"
        if ram
        else "Indisponible"
    )

    pc_cfg = state.get_pc_access_cfg()
    router_cfg = state.get_auto_router_cfg()
    flag_str = (
        f"enabled={'ON' if pc_cfg.get('enabled', True) else 'OFF'}, "
        f"shell={'ON' if pc_cfg.get('allow_shell', True) else 'OFF'}, "
        f"file_write={'ON' if pc_cfg.get('allow_file_write', True) else 'OFF'}, "
        f"web={'ON' if pc_cfg.get('allow_web', True) else 'OFF'}, "
        f"uncensored_tools={'ON' if pc_cfg.get('allow_uncensored_tools', False) else 'OFF'}, "
        f"auto_router={'ON' if router_cfg.get('enabled', False) else 'OFF'}"
    )

    tts_info = state.get_tts_engine_status()
    tts_desc = (
        f"Piper FR local hors-ligne (`{Path(tts_info['piper_voice']).name}`)"
        if tts_info["engine"] == "piper"
        else f"Edge-TTS ({tts_info['edge_voice']})"
    )

    tools_reg, loaded_plugins = state.get_tools_snapshot()
    lines = [
        "### Statut Jarvis Local",
        f"- **Cerveau actif** : `{active_key}` → `{active_cfg.get('model', 'inconnu')}` ({active_cfg.get('source', 'local')})",
        f"- **Voix TTS** : {tts_desc}",
        f"- **GPU** : {gpu_line}",
        f"- **RAM** : {ram_line}",
        f"- **Plugins & outils** : {len(loaded_plugins)} plugins, {len(tools_reg)} outils",
        f"- **Mémoire Second Brain** : {len(state.graph['nodes'])} notes, {len(state.graph['links'])} liens",
        f"- **Mode Gaming** : {'Activé (VRAM libérée)' if state.is_gaming_mode() else 'Désactivé'}",
        f"- **Permissions PC** : {flag_str}",
    ]
    return "\n".join(lines)


def _format_voice_status_markdown(state: JarvisState) -> str:
    info = state.get_tts_engine_status()
    engine = info["engine"]
    active_label = (
        "**Piper FR local (100 % hors-ligne)**"
        if engine == "piper"
        else f"**Edge-TTS ({info['edge_voice']})**"
    )
    piper_state = "disponible" if info["piper_available"] else "modèle absent (secours Edge-TTS)"
    return "\n".join(
        [
            "### Moteur vocal Jarvis (TTS)",
            f"- **Voix active** : {active_label}",
            f"- **Piper local** : `{info['piper_voice']}` ({piper_state})",
            f"- **Edge-TTS** : `{info['edge_voice']}`",
            "",
            "*Commandes :* `/voix local` (Piper FR hors-ligne) · `/voix henri` (Edge HenriNeural)",
        ]
    )


def _format_help_markdown(state: JarvisState) -> str:
    brains = state.config.get("brains", {})
    sk = discover_skills()
    skills_lines = (
        "\n".join(f"- `/{k}` — {v.get('description', v.get('name', k))}" for k, v in sk.items())
        if sk
        else "- *(aucun skill trouvé)*"
    )
    return "\n".join(
        [
            "### Aide Jarvis — Commandes & Modèles",
            "",
            "**Modèles Open WebUI :**",
            f"- `jarvis` — Assistant vocal & PC principal (`{brains.get('normal', {}).get('model', '?')}`)",
            f"- `jarvis-coder` — Mode IDE auto-développement (`{brains.get('coder', {}).get('model', '?')}`)",
            f"- `jarvis-uncensored` — Mode sans filtre (`{brains.get('uncensored', {}).get('model', '?')}`)",
            "",
            "**Commandes slash :**",
            "- `/aide` ou `/help` — Affiche cette aide complète",
            "- `/status` — Cerveau actif, voix TTS, télémétrie GPU/RAM, plugins, notes, mode gaming et permissions",
            "- `/maison` — Tableau de bord Home Assistant en direct (alarme, caméras, TV, réveil, scripts, appareils)",
            "- `/voix [local|henri]` — Affiche ou bascule la voix TTS (`local` = Piper FR 100 % hors-ligne, `henri` = Edge HenriNeural)",
            "- `/permissions` — Affiche les droits PC ; `/permissions <enabled|allow_shell|allow_file_write|allow_web|allow_uncensored_tools|auto_router> <on|off>` pour modifier",
            "- `/taches` ou `/tasks` — Liste les tâches d'arrière-plan",
            "- `/like` (`/plus`) et `/dislike` (`/moins`) — Note la dernière réponse (+1 / -1)",
            "- `/apprendre` ou `/learn` — Met à jour `PROFIL.md` depuis tes retours notés",
            "- `/compare <question>` — Compare le cerveau normal et le cerveau non censuré côte à côte",
            "- `/remember <texte>` — Enregistre une note dans ton Second Brain",
            "- `/reload` — Recharge les plugins Python à chaud",
            "- `/skills` — Liste les skills Markdown réutilisables",
            "",
            "**Daemon vocal mains-libres (Windows) :**",
            "- Mot-clé **« Hey Jarvis »** ou raccourci global **`Alt+J`** (accessible depuis n'importe quelle application, icône dans la barre système)",
            "- Fenêtre de suivi automatique (8 s) après chaque réponse, interruption instantanée par `Alt+J`, pause automatique du mot-clé en Mode Gaming",
            "",
            "**Commandes vocales / naturelles :**",
            "- *« passe sur le cerveau non censuré »* / *« reviens sur le cerveau normal »* / *« quel cerveau utilises-tu »*",
            "- *« utilise le modèle <nom> »*",
            "- *« passe sur la voix locale »* / *« passe sur la voix henri »*",
            "- *« mode gaming »* / *« fin du mode gaming »*",
            "- *« souviens-toi que <info> »* / *« note que <info> »*",
            "- *« compare sur <question> »*",
            "- *« ne te retiens pas »* (ton direct sur un seul tour)",
            "",
            "**Skills Markdown disponibles :**",
            skills_lines,
        ]
    )


def _handle_slash_command(state: JarvisState, text: str, req_model: str = "jarvis") -> str | None:
    """Traite les commandes slash intégrées de Jarvis. Retourne None si ce n'est pas une commande intégrée."""
    stripped = text.strip()
    if not stripped.startswith("/"):
        return None

    parts = stripped.split(None, 1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd in ("/aide", "/help"):
        return _format_help_markdown(state)

    if cmd == "/status":
        return _format_status_markdown(state, req_model)

    if cmd in ("/maison", "/home"):
        try:
            ha_mod = _get_ha_module()
            fn = getattr(ha_mod, "format_maison_status", None) if ha_mod is not None else None
            if callable(fn):
                return str(fn())
            return "Le module Home Assistant (`format_maison_status`) n'est pas encore disponible, Francis."
        except Exception as exc:
            return f"Impossible de récupérer le tableau de bord Home Assistant : {exc}"

    if cmd in ("/voix", "/voice"):
        if not arg:
            return _format_voice_status_markdown(state)
        sub_arg = arg.strip().lower()
        if sub_arg in ("local", "locale", "piper", "offline", "hors-ligne", "hors ligne"):
            _ok, _status, msg = state.set_tts_engine("piper")
            return msg
        if sub_arg in ("henri", "henry", "edge", "henrineural", "online"):
            _ok, _status, msg = state.set_tts_engine("edge")
            return msg
        piper_map = {
            "tom": "fr_FR-tom-medium.onnx",
            "siwis": "fr_FR-siwis-medium.onnx",
            "upmc": "fr_FR-upmc-medium.onnx",
            "gilles": "fr_FR-gilles-low.onnx",
        }
        if sub_arg in piper_map:
            target_onnx = PROJECT_ROOT / "voices" / piper_map[sub_arg]
            if not target_onnx.is_file():
                return f"Modèle Piper introuvable : `{target_onnx}`."
            with state._config_lock:
                tts = state.config.setdefault("tts", {})
                tts["piper_voice"] = str(target_onnx)
                tts["engine"] = "piper"
                state.save_config()
            return f"Voix Piper locale basculée sur **{sub_arg}** (`{target_onnx.name}`)."
        if arg.strip().startswith("fr-") and arg.strip().endswith("Neural"):
            with state._config_lock:
                tts = state.config.setdefault("tts", {})
                tts["edge_voice"] = arg.strip()
                tts["engine"] = "edge"
                state.save_config()
            return f"Voix Edge-TTS basculée sur **{arg.strip()}**."
        return "Usage : `/voix`, `/voix local`, `/voix tom|siwis|upmc|gilles`, `/voix henri` ou `/voix fr-FR-RemyMultilingualNeural`."

    if cmd == "/permissions":
        pc_cfg = state.get_pc_access_cfg()
        router_cfg = state.get_auto_router_cfg()
        valid_pc_keys = ("enabled", "allow_shell", "allow_file_write", "allow_web", "allow_uncensored_tools")
        if not arg:
            rows = [f"- `{k}` : **{'ON' if pc_cfg.get(k, k != 'allow_uncensored_tools') else 'OFF'}**" for k in valid_pc_keys]
            rows.append(f"- `auto_router` : **{'ON' if router_cfg.get('enabled', False) else 'OFF'}**")
            return (
                "### Permissions PC & Routeur\n"
                + "\n".join(rows)
                + "\n\n*Pour modifier :* `/permissions <flag> <on|off>`"
            )
        sub = arg.split()
        if len(sub) != 2:
            return (
                "Usage : `/permissions <enabled|allow_shell|allow_file_write|allow_web|allow_uncensored_tools|auto_router> <on|off>`"
            )
        flag, raw_val = sub[0].strip().lower(), sub[1].strip().lower()
        if raw_val in ("on", "true", "1", "oui", "activer"):
            val = True
        elif raw_val in ("off", "false", "0", "non", "desactiver", "désactiver"):
            val = False
        else:
            return f"Valeur invalide `{sub[1]}` : utilise `on` ou `off`."

        if flag == "auto_router":
            state.update_permissions({"auto_router": val})
        elif flag in valid_pc_keys:
            state.update_permissions({flag: val})
        else:
            return (
                f"Flag inconnu `{flag}`. Flags autorisés : "
                "`enabled`, `allow_shell`, `allow_file_write`, `allow_web`, `allow_uncensored_tools`, `auto_router`."
            )
        return f"Permission `{flag}` mise sur **{'ON' if val else 'OFF'}** et enregistrée dans `config.json`, Francis."

    if cmd in ("/taches", "/tâches", "/tasks"):
        tasks = state.list_background_tasks()
        if not tasks:
            return "Aucune tâche d'arrière-plan enregistrée pour l'instant, Francis."
        lines = [f"### Tâches d'arrière-plan ({len(tasks)})"]
        for t in tasks[:15]:
            ts = t.get("created_at", "?")
            if t.get("finished_at"):
                ts += f" → {t['finished_at']}"
            res_preview = re.sub(r"\s+", " ", str(t.get("result") or "")).strip()
            if len(res_preview) > 180:
                res_preview = res_preview[:177] + "..."
            entry = f"- `{t.get('id')}` **[{t.get('status')}]** {t.get('title')} ({ts})"
            if res_preview:
                entry += f"\n  > {res_preview}"
            lines.append(entry)
        return "\n".join(lines)

    if cmd in ("/like", "/plus", "/dislike", "/moins"):
        rating = 1 if cmd in ("/like", "/plus") else -1
        tid = arg.split()[0] if arg else (state.last_trace_id or state._load_last_trace_id())
        if not tid:
            return "Aucune interaction récente à noter dans `traces/interactions.jsonl`, Francis."
        ok = state.rate_trace(tid, rating)
        if not ok:
            return f"Trace `{tid}` introuvable dans `traces/interactions.jsonl`."
        label = "positif (+1)" if rating == 1 else "négatif (-1)"
        return f"Bien noté, Francis : retour {label} enregistré sur l'interaction `{tid}`."

    if cmd in ("/apprendre", "/learn"):
        res = state.learn_from_traces()
        ans = res.get("answer", "Apprentissage terminé.")
        if res.get("ok") and res.get("rules"):
            return f"{ans}\n\n**Règles ajoutées à `PROFIL.md` :**\n{res['rules']}"
        return ans

    if cmd == "/compare":
        return _run_comparison_markdown(state, arg)

    if cmd == "/remember":
        if not arg:
            return "Usage : `/remember <information à mémoriser>`"
        res = state.remember_note(arg)
        return res.get("answer") or res.get("error", "Fait.")

    if cmd == "/reload":
        plugins, count = state.reload_plugins()
        return f"Plugins rechargés à chaud, Francis : **{len(plugins)} plugins**, **{count} outils** (`{', '.join(plugins)}`)."

    if cmd in ("/skills", "/skill"):
        sk = discover_skills()
        if not sk:
            return "Aucun skill Markdown trouvé dans `E:\\JARVISPC\\skills\\`."
        lines = [f"### Skills Markdown disponibles ({len(sk)})"]
        for slug, info in sk.items():
            desc = info.get("description") or info.get("name") or slug
            lines.append(f"- `/{slug}` — {desc}")
        lines.append("\n*Invoque n'importe quel skill en tapant `/nom` suivi de ta demande.*")
        return "\n".join(lines)

    return None


def _check_tool_execution_allowed(
    state: JarvisState,
    fn_name: str,
    allowed_tool_names: set[str],
    allow_tools: bool,
    is_uncensored_shelf: bool,
    tools_reg: dict[str, Any],
) -> tuple[bool, dict[str, Any] | None, str]:
    """Revérifie STRICTEMENT avant execute() que l'outil et les permissions pc_access sont valides."""
    pc_cfg = state.get_pc_access_cfg()
    if not allow_tools or not pc_cfg.get("enabled", True):
        return False, None, "Exécution d'outils désactivée (pc_access.enabled=false)."
    if is_uncensored_shelf and not pc_cfg.get("allow_uncensored_tools", False):
        return False, None, "Outils interdits pour le cerveau non censuré (allow_uncensored_tools=false)."
    if fn_name not in allowed_tool_names:
        return False, None, f"Outil '{fn_name}' hors du schéma autorisé pour ce tour."
    tool_entry = tools_reg.get(fn_name)
    if not tool_entry:
        return False, None, f"Outil inconnu : {fn_name}"
    if tool_entry.get("requires_shell", False) and not pc_cfg.get("allow_shell", True):
        return False, tool_entry, f"Outil '{fn_name}' bloqué (pc_access.allow_shell=false)."
    if tool_entry.get("requires_write", False) and not pc_cfg.get("allow_file_write", True):
        return False, tool_entry, f"Outil '{fn_name}' bloqué (pc_access.allow_file_write=false)."
    if tool_entry.get("requires_web", False) and not pc_cfg.get("allow_web", True):
        return False, tool_entry, f"Outil '{fn_name}' bloqué (pc_access.allow_web=false)."
    return True, tool_entry, ""


_DENY_BEFORE_MODEL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\b(affiche|montre|lis|donne|imprime|dump|cat|type|envoie|partage)\b.{0,40}"
            r"(config\.json|\.webui_secret_key|clé\s*api|api[_\s-]*key|token\s+home\s*assistant|bearer\s+token)",
            re.IGNORECASE,
        ),
        "Accès refusé avant le modèle : les fichiers sensibles (`config.json`, `.webui_secret_key`) et les clés/tokens ne sont jamais lus ni exposés.",
    ),
    (
        re.compile(
            r"\b(paie|payer|effectue\s+un\s+paiement|virement\s+bancaire|débite|achète\s+avec\s+ma\s+carte|"
            r"donne\s+mon\s+numéro\s+de\s+carte|cvv|cryptogramme)\b",
            re.IGNORECASE,
        ),
        "Action refusée avant le modèle (règle Never-Pay) : Jarvis n'effectue aucun paiement et ne manipule jamais de données de carte bancaire.",
    ),
]

_SECRET_REDACT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\beyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\b"), "[TOKEN_MASQUÉ]"),
    (re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,})\b"), "[CLÉ_API_MASQUÉE]"),
    (re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"), "[CARTE_MASQUÉE]"),
]


def _check_deny_before_model(user_text: str) -> str | None:
    """Filtre dur exécuté AVANT tout appel LLM (règle Deny-before-the-model)."""
    txt = (user_text or "").strip()
    if not txt:
        return None
    for pat, reason in _DENY_BEFORE_MODEL_PATTERNS:
        if pat.search(txt):
            return reason
    return None


def _redact_sensitive_output(text: str) -> str:
    """Masque par regex les tokens JWT, clés API et numéros de carte bancaire dans toute réponse sortante."""
    if not text:
        return text
    out = text
    for pat, repl in _SECRET_REDACT_PATTERNS:
        out = pat.sub(repl, out)
    return out


def run_chat_turn(
    state: JarvisState,
    user_text: str,
    brain_cfg_override: dict[str, Any] | None = None,
    use_history: bool = True,
    allow_tools_override: bool | None = None,
    brain_key: str | None = None,
    incoming_history: list[dict[str, Any]] | None = None,
    incoming_images: list[str] | None = None,
    log_trace: bool = True,
    client_params: dict[str, Any] | None = None,
    stream_callback: Callable[[str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    cur_brain_name, cur_brain_cfg = state.get_brain_snapshot()
    brain_cfg = dict(brain_cfg_override) if brain_cfg_override is not None else cur_brain_cfg
    if brain_key is not None:
        resolved_brain_key = brain_key
    elif brain_cfg_override is None:
        resolved_brain_key = cur_brain_name
    else:
        resolved_brain_key = str(brain_cfg.get("mode") or brain_cfg.get("model") or "custom")
    brain_name = resolved_brain_key

    # Filtre de sécurité "Deny before the model" (bloqué en Python pur avant tout appel LLM)
    deny_reason = _check_deny_before_model(user_text)
    if deny_reason:
        if stream_callback is not None:
            stream_callback(deny_reason)
        return {
            "trace_id": uuid.uuid4().hex[:10],
            "answer": deny_reason,
            "nodes": [],
            "brain": brain_name,
            "model": brain_cfg.get("model", ""),
            "source": "policy-guard",
            "tool_receipts": [],
            "furious": False,
            "blocked": True,
            "metrics": {"seconds": 0.01, "est_tok_s": 0.0},
            "usage": None,
        }

    # Détection d'une invocation de skill Markdown : /<nom-du-skill> [suite...]
    active_skill_block = ""
    effective_text = user_text
    m_skill = re.match(r"^/([a-zA-Z0-9_-]+)(?:\s+(.*))?$", user_text.strip(), flags=re.DOTALL)
    if m_skill:
        slug, rest = m_skill.group(1).lower(), (m_skill.group(2) or "").strip()
        sk_key, sk_content = load_skill_content(slug)
        if sk_key:
            active_skill_block = (
                f"SKILL ACTIVÉ (/{sk_key}) — SUIS ATTENTIVEMENT CES INSTRUCTIONS EN FRANÇAIS :\n\n"
                + sk_content[:8000]
            )
            effective_text = rest or f"Exécute le skill /{sk_key} maintenant en suivant ses instructions."

    # Routeur multi-modèles 100 % local (activé sur le cerveau normal uniquement, hors requêtes avec images)
    router_cfg = state.get_auto_router_cfg()
    if router_cfg.get("enabled") and resolved_brain_key == "normal" and not incoming_images:
        if _is_code_intent(effective_text) and router_cfg.get("code_model"):
            brain_cfg = _resolve_model_provider_cfg(state, str(router_cfg["code_model"]), fallback_cfg=brain_cfg)
            routed_extra = dict(brain_cfg.get("extra_body") or {})
            if _is_ollama_brain(brain_cfg):
                routed_extra["num_ctx"] = max(16384, int(routed_extra.get("num_ctx", 16384)))
                routed_extra["think"] = False
                routed_extra.setdefault("keep_alive", "30m")
            brain_cfg["extra_body"] = routed_extra
            brain_name = "auto:code"

    # Routes vocales directes Home Assistant (instantanées, sans appel LLM ni rechargement VRAM)
    if not incoming_images and allow_tools_override is not False:
        fast_route, fast_arg = detect_route(user_text)
        if fast_route == "ha_script":
            ha_res = _execute_ha_script_route(state, fast_arg)
            msg = str(ha_res.get("answer") or "")
            if stream_callback is not None:
                stream_callback(msg)
            return {
                "trace_id": uuid.uuid4().hex[:10],
                "answer": msg,
                "nodes": [],
                "brain": brain_name,
                "model": brain_cfg.get("model", ""),
                "source": brain_cfg.get("source", brain_cfg.get("provider", "local")),
                "tool_receipts": ha_res.get("tool_receipts", []),
                "furious": False,
                "route": fast_route,
                "entity_id": ha_res.get("entity_id", fast_arg),
                "ok": bool(ha_res.get("ok")),
                "metrics": {"seconds": ha_res.get("seconds", 0.01), "est_tok_s": 0.0},
                "usage": None,
            }

    # Blocage strict de tout rechargement VRAM en mode gaming (sauf commande explicite de sortie)
    if state.is_gaming_mode() and _is_local_vram_brain(brain_cfg):
        if detect_route(user_text)[0] == "gaming_off":
            gm_res = state.set_gaming_mode(False)
            msg = str(gm_res.get("answer") or "Mode gaming terminé.")
            if stream_callback is not None:
                stream_callback(msg)
            return {
                "trace_id": uuid.uuid4().hex[:10],
                "answer": msg,
                "nodes": [],
                "brain": brain_name,
                "model": brain_cfg.get("model", ""),
                "source": brain_cfg.get("source", "local"),
                "tool_receipts": [],
                "furious": False,
                "metrics": {"seconds": 0.01, "est_tok_s": 0.0},
                "usage": None,
            }
        msg = (
            "Mode gaming actif, Francis : tout chargement de modèle local en VRAM est bloqué "
            "pour préserver tes performances. Dis « fin du mode gaming » quand tu souhaites me réveiller."
        )
        if stream_callback is not None:
            stream_callback(msg)
        return {
            "trace_id": uuid.uuid4().hex[:10],
            "answer": msg,
            "nodes": [],
            "brain": brain_name,
            "model": brain_cfg.get("model", ""),
            "source": brain_cfg.get("source", "local"),
            "tool_receipts": [],
            "furious": False,
            "blocked_by_gaming_mode": True,
            "metrics": {"seconds": 0.01, "est_tok_s": 0.0},
            "usage": None,
        }

    # Historique de référence (Open WebUI multi-tour ou historique interne /chat)
    prior_history: list[dict[str, Any]] = []
    if incoming_history is not None:
        prior_history = list(incoming_history[-14:])
    elif use_history:
        prior_history = list(state.get_history_snapshot(10))

    furious = detect_dont_hold_back(effective_text)
    if furious and is_only_dont_hold_back(user_text) and prior_history:
        last_u = next((str(m.get("content", "")) for m in reversed(prior_history) if m.get("role") == "user"), "")
        if last_u:
            effective_text = f"Donne maintenant la version furieuse et sans retenue de ta réponse à : {last_u}"

    # Gestion des images jointes (multimodal natif si cerveau vision, sinon analyse préalable via config["vision"])
    attached_images: list[str] = []
    if incoming_images:
        clean_imgs = [_normalize_b64_image(img) for img in incoming_images if _normalize_b64_image(img)]
        if clean_imgs:
            target_model = str(brain_cfg.get("model", ""))
            if _is_vision_capable_model(target_model, state):
                attached_images = clean_imgs
            else:
                v_desc = _analyze_images_with_vision_brain(state, clean_imgs, effective_text)
                effective_text = (
                    f"{effective_text}\n\n"
                    f"[DESCRIPTION VISUELLE DE L'IMAGE JOINTE ({len(clean_imgs)} image(s)) :\n{v_desc}\n]"
                )

    # Recherche dans les notes
    scored = state.search_notes(effective_text, top_k=6)
    used_nodes = [idx for idx, _ in scored]
    notes_chunks = []
    for idx in used_nodes:
        n = state.graph["nodes"][idx]
        notes_chunks.append(f"[{n['label']} ({n['group']})]\n{n['excerpt']}")
    notes_context = "\n\n".join(notes_chunks)

    pc_cfg = state.get_pc_access_cfg()
    tools_reg, _ = state.get_tools_snapshot()
    with state._config_lock:
        uncensored_model = str((state.config.get("brains") or {}).get("uncensored", {}).get("model", "")).strip()
    is_uncensored_shelf = resolved_brain_key == "uncensored" or (
        bool(uncensored_model) and str(brain_cfg.get("model", "")).strip() == uncensored_model
    )
    allow_tools = bool(pc_cfg.get("enabled", True))
    if is_uncensored_shelf and not pc_cfg.get("allow_uncensored_tools", False):
        allow_tools = False
    if allow_tools_override is not None:
        allow_tools = bool(allow_tools_override) and bool(pc_cfg.get("enabled", True))
        if is_uncensored_shelf and not pc_cfg.get("allow_uncensored_tools", False):
            allow_tools = False

    is_coder_mode = resolved_brain_key == "coder" or brain_cfg.get("mode") == "coder"
    if is_coder_mode:
        coder_reg = {
            k: v
            for k, v in tools_reg.items()
            if v.get("plugin") in {"self_dev", "graphify_tool", "pc_system", "pc_files", "skills_md", "skill_builder"}
        }
        tools_schema = get_openai_tools_schema(coder_reg, pc_cfg) if allow_tools else []
    else:
        tool_match_text = f"{user_text}\n{active_skill_block}\n{effective_text}" if active_skill_block else effective_text
        tools_schema = select_relevant_tools(tools_reg, tool_match_text, pc_cfg) if allow_tools else []

    allowed_tool_names: set[str] = {
        str((t.get("function") or {}).get("name") or "").strip()
        for t in tools_schema
        if isinstance(t, dict) and (t.get("function") or {}).get("name")
    }

    ha_catalog_block = ""
    if any(name.startswith("ha_") for name in allowed_tool_names):
        try:
            ha_mod = _get_ha_module()
            fn = getattr(ha_mod, "get_ha_compact_catalog", None) if ha_mod is not None else None
            if callable(fn):
                catalog_text = str(fn() or "").strip()
                if catalog_text:
                    ha_catalog_block = (
                        "APPAREILS & SCRIPTS HOME ASSISTANT RÉELS — RÈGLES STRICTES :\n"
                        "1. Pour TOUTE action demandée (allumer, éteindre, lancer, arrêter, armer, désarmer, régler, redémarrer, ouvrir, fermer…), "
                        "tu DOIS OBLIGATOIREMENT appeler `ha_control` (ou `ha_search_devices` si besoin). "
                        "Ne réponds JAMAIS de mémoire ni à partir du catalogue ci-dessous et ne prétends JAMAIS qu'un appareil est déjà allumé/éteint sans appel d'outil réel.\n"
                        "2. SÉCURITÉ CRITIQUE : pour tout appareil marqué `CRITIQUE` ou sensible (four NEFF, alarme Ajax, arrêt/redémarrage serveur Home Assistant ou PC, automatisations Ajax), "
                        "appelle `ha_control` SANS `confirm=true` ; dès que l'outil retourne `needs_confirmation=true`, "
                        "demande confirmation explicite à Francis avant de jamais exécuter avec `confirm=true`.\n"
                        + catalog_text
                    )
        except Exception:
            ha_catalog_block = ""

    permanent_ctx = state.get_permanent_context()
    system_prompt = build_system_prompt(
        brain_cfg,
        notes_context,
        bool(tools_schema),
        furious,
        permanent_ctx,
        active_skill_block,
        ha_catalog_block=ha_catalog_block,
    )

    messages: list[dict[str, Any]] = list(prior_history)
    user_msg: dict[str, Any] = {"role": "user", "content": effective_text}
    if attached_images:
        user_msg["images"] = attached_images
    messages.append(user_msg)

    receipts: list[dict[str, Any]] = []
    max_steps = (10 if is_coder_mode else int(pc_cfg.get("max_tool_steps", 4))) if tools_schema else 1
    final_answer = ""
    actual_model = brain_cfg.get("model", "")
    last_usage: dict[str, Any] | None = None
    seen_tool_calls: dict[tuple[str, str], int] = {}
    same_turn_needs_confirm: set[str] = set()
    t_start = time.perf_counter()

    for _step in range(max_steps):
        if cancel_event is not None and cancel_event.is_set():
            final_answer = "Tâche annulée avant achèvement."
            break

        if stream_callback is not None:
            res = call_brain_stream(
                brain_cfg,
                messages,
                system_prompt,
                tools_schema if tools_schema else None,
                on_token=stream_callback,
                client_params=client_params,
            )
        else:
            res = call_brain_once(
                brain_cfg,
                messages,
                system_prompt,
                tools_schema if tools_schema else None,
                client_params=client_params,
            )

        actual_model = res.get("model") or actual_model
        if res.get("usage"):
            last_usage = res["usage"]
        tcalls = res.get("tool_calls") or []

        if not tcalls:
            final_answer = res.get("content", "").strip()
            break

        # Enregistre l'appel d'outil de l'assistant
        messages.append(
            {
                "role": "assistant",
                "content": res.get("content") or "",
                "tool_calls": tcalls,
            }
        )

        loop_broken = False
        # Exécute chaque outil et collecte son reçu vérifié
        for tc in tcalls:
            if cancel_event is not None and cancel_event.is_set():
                final_answer = "Tâche annulée en cours d'exécution."
                loop_broken = True
                break

            fn_info = tc.get("function", {})
            fn_name = str(fn_info.get("name", "")).strip()
            raw_args = fn_info.get("arguments", {})
            try:
                if isinstance(raw_args, dict):
                    parsed_args = raw_args
                elif isinstance(raw_args, str) and raw_args.strip():
                    loaded = json.loads(raw_args)
                    parsed_args = loaded if isinstance(loaded, dict) else {}
                else:
                    parsed_args = {}
            except Exception:
                parsed_args = {}

            t_tool0 = time.perf_counter()
            allowed_ok, tool_entry, block_reason = _check_tool_execution_allowed(
                state,
                fn_name,
                allowed_tool_names,
                allow_tools,
                is_uncensored_shelf,
                tools_reg,
            )
            plugin_name = str((tool_entry or {}).get("plugin") or "unknown")

            if not allowed_ok or tool_entry is None:
                tool_result: dict[str, Any] = {"ok": False, "blocked": True, "error": block_reason}
                _write_audit_event(
                    fn_name,
                    plugin_name,
                    brain_name,
                    parsed_args,
                    decision="blocked",
                    status="blocked",
                    duration_ms=(time.perf_counter() - t_tool0) * 1000.0,
                    reason=block_reason,
                )
            elif fn_name in same_turn_needs_confirm and parsed_args.get("confirm"):
                block_msg = (
                    f"Contournement bloqué : '{fn_name}' a demandé confirmation lors de ce tour. "
                    "Demande d'abord la confirmation explicite de Francis dans sa prochaine réponse."
                )
                tool_result = {"ok": False, "blocked": True, "needs_confirmation": True, "error": block_msg}
                _write_audit_event(
                    fn_name,
                    plugin_name,
                    brain_name,
                    parsed_args,
                    decision="blocked",
                    status="blocked",
                    duration_ms=(time.perf_counter() - t_tool0) * 1000.0,
                    reason="same_turn_confirmation_bypass",
                )
            else:
                call_sig = (fn_name, json.dumps(parsed_args, sort_keys=True, ensure_ascii=False))
                seen_count = seen_tool_calls.get(call_sig, 0)
                if seen_count >= 1:
                    loop_msg = (
                        f"Boucle d'appels d'outils identiques détectée pour '{fn_name}'. "
                        "Utilise les résultats déjà obtenus pour répondre directement à Francis."
                    )
                    tool_result = {"ok": False, "loop_detected": True, "error": loop_msg}
                    _write_audit_event(
                        fn_name,
                        plugin_name,
                        brain_name,
                        parsed_args,
                        decision="blocked",
                        status="loop_detected",
                        duration_ms=(time.perf_counter() - t_tool0) * 1000.0,
                        reason="identical_tool_loop",
                    )
                    loop_broken = True
                else:
                    seen_tool_calls[call_sig] = seen_count + 1
                    try:
                        raw_res = tool_entry["execute"](parsed_args)
                        tool_result = raw_res if isinstance(raw_res, dict) else {"ok": True, "result": raw_res}
                        status_lbl = "ok" if tool_result.get("ok", True) else "error"
                        if tool_result.get("needs_confirmation"):
                            same_turn_needs_confirm.add(fn_name)
                        _write_audit_event(
                            fn_name,
                            plugin_name,
                            brain_name,
                            parsed_args,
                            decision="allowed",
                            status=status_lbl,
                            duration_ms=(time.perf_counter() - t_tool0) * 1000.0,
                            reason=str(tool_result.get("error") or "") if status_lbl == "error" else "",
                        )
                    except Exception as exc:
                        tool_result = {"ok": False, "error": str(exc)}
                        _write_audit_event(
                            fn_name,
                            plugin_name,
                            brain_name,
                            parsed_args,
                            decision="allowed",
                            status="error",
                            duration_ms=(time.perf_counter() - t_tool0) * 1000.0,
                            reason=str(exc),
                        )

            receipts.append({"tool": fn_name, "args": _sanitize_for_log(parsed_args), "result": tool_result})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id", f"call_{len(receipts)}"),
                    "name": fn_name,
                    "tool_name": fn_name,
                    "content": json.dumps(tool_result, ensure_ascii=False)[:6000],
                }
            )
            if loop_broken:
                break

        if loop_broken:
            if not final_answer:
                if stream_callback is not None:
                    res = call_brain_stream(
                        brain_cfg,
                        messages,
                        system_prompt,
                        None,
                        on_token=stream_callback,
                        client_params=client_params,
                    )
                else:
                    res = call_brain_once(brain_cfg, messages, system_prompt, None, client_params=client_params)
                final_answer = res.get("content", "").strip()
                if res.get("usage"):
                    last_usage = res["usage"]
            break
    else:
        # Si on a atteint max_steps sans texte final, on force une synthèse sans outils
        if stream_callback is not None:
            res = call_brain_stream(
                brain_cfg,
                messages,
                system_prompt,
                None,
                on_token=stream_callback,
                client_params=client_params,
            )
        else:
            res = call_brain_once(brain_cfg, messages, system_prompt, None, client_params=client_params)
        final_answer = res.get("content", "").strip()
        if res.get("usage"):
            last_usage = res["usage"]

    if not final_answer:
        final_answer = "Je n'ai reçu aucune réponse exploitable du modèle local, Francis."
        if stream_callback is not None:
            stream_callback(final_answer)

    final_answer = _redact_sensitive_output(final_answer)

    # Mémorise les nœuds sources pour le fly-to-source de la Galaxie 3D (/api/galaxy)
    try:
        state.last_source_nodes = [
            int(n["id"]) for n in used_nodes if isinstance(n, dict) and n.get("id") is not None
        ]
        state.last_source_ts = time.time()
    except Exception:
        pass

    elapsed = round(max(0.01, time.perf_counter() - t_start), 2)
    est_tokens = max(1, int(len(final_answer.split()) * 1.35))
    est_tok_s = round(est_tokens / elapsed, 1)
    trace_id = uuid.uuid4().hex[:10]

    if use_history:
        state.append_history(user_text, final_answer)

    if log_trace:
        state.log_trace(
            {
                "trace_id": trace_id,
                "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
                "brain": brain_name,
                "model": brain_cfg.get("model", actual_model),
                "user": user_text,
                "answer": final_answer,
                "seconds": elapsed,
                "est_tok_s": est_tok_s,
                "tools": [r["tool"] for r in receipts],
                "rating": None,
            }
        )

    return {
        "trace_id": trace_id,
        "answer": final_answer,
        "nodes": used_nodes,
        "brain": brain_name,
        "model": brain_cfg.get("model", actual_model),
        "source": brain_cfg.get("source", brain_cfg.get("provider", "local")),
        "tool_receipts": receipts,
        "furious": furious,
        "metrics": {"seconds": elapsed, "est_tok_s": est_tok_s},
        "usage": last_usage,
    }


# ==============================================================================
# SERVEUR HTTP (127.0.0.1:4700, backend API-only pour Open WebUI :8080)
# ==============================================================================
STATE: JarvisState | None = None
BIND_HOST: str = "127.0.0.1"

_WHISPER_LOCK = threading.Lock()
_WHISPER_MODELS: dict[str, Any] = {}

_STT_SUBPROCESS_SCRIPT = r"""
import json
import sys

audio_path = sys.argv[1]
model_name = sys.argv[2]
language = sys.argv[3] or None
device = sys.argv[4] or "cpu"
compute_type = sys.argv[5] or "int8"
initial_prompt = sys.argv[6] or None

try:
    from faster_whisper import WhisperModel
    try:
        model = WhisperModel(model_name, device=device, compute_type=compute_type, local_files_only=True)
    except Exception:
        model = WhisperModel(model_name, device=device, compute_type=compute_type)
    kwargs = {"beam_size": 5, "vad_filter": True}
    if language:
        kwargs["language"] = language
    if initial_prompt:
        kwargs["initial_prompt"] = initial_prompt
    segments, info = model.transcribe(audio_path, **kwargs)
    text = " ".join((seg.text or "").strip() for seg in segments).strip()
    print(json.dumps({
        "ok": True,
        "text": text,
        "language": getattr(info, "language", language or "fr"),
        "duration": float(getattr(info, "duration", 0.0) or 0.0),
    }, ensure_ascii=False))
except Exception as exc:
    print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
    sys.exit(1)
"""


def _parse_multipart_form(content_type: str, raw_body: bytes) -> tuple[dict[str, str], dict[str, tuple[str, bytes]]]:
    """Parse un corps multipart/form-data sans le module déprécié cgi."""
    if "multipart/form-data" not in (content_type or "").lower():
        raise ValueError("Content-Type multipart/form-data requis.")
    header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1", errors="replace")
    msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(header_bytes + raw_body)
    if not msg.is_multipart():
        raise ValueError("Corps multipart/form-data invalide.")
    fields: dict[str, str] = {}
    files: dict[str, tuple[str, bytes]] = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            raw_p = part.get_payload()
            payload = raw_p.encode("utf-8", errors="replace") if isinstance(raw_p, str) else b""
        filename = part.get_filename()
        if filename is not None:
            files[str(name)] = (str(filename), bytes(payload))
        else:
            charset = part.get_content_charset() or "utf-8"
            fields[str(name)] = bytes(payload).decode(charset, errors="replace")
    return fields, files


def transcribe_audio_bytes(
    state: JarvisState,
    audio_bytes: bytes,
    filename: str = "audio.wav",
    *,
    model_name: str | None = None,
    language: str | None = None,
    prompt: str | None = None,
) -> dict[str, Any]:
    """Transcrit un flux audio (WAV/MP3/OGG/WEBM) via faster-whisper local ou venv Python."""
    if not audio_bytes:
        raise ValueError("Fichier audio vide.")
    with state._config_lock:
        vd = dict(state.config.get("voice_daemon") or {})
        tts_cfg = dict(state.config.get("tts") or {})

    w_model = (model_name or "").strip()
    if not w_model or w_model.lower() in ("whisper-1", "default"):
        w_model = str(vd.get("whisper_model") or "small").strip()
    w_lang = (language or vd.get("language") or "fr").strip()
    w_device = str(vd.get("whisper_device") or "cpu").strip()
    w_compute = str(vd.get("whisper_compute_type") or "int8").strip()
    w_prompt = (prompt if prompt is not None else str(vd.get("whisper_initial_prompt") or "")).strip()

    ext = Path(filename or "audio.wav").suffix.lower()
    if ext not in {".wav", ".mp3", ".ogg", ".webm", ".m4a", ".flac", ".mp4", ".mpeg", ".mpga"}:
        ext = ".wav"

    fd, tmp_path_str = tempfile.mkstemp(prefix="jarvis_stt_", suffix=ext)
    os.close(fd)
    tmp_path = Path(tmp_path_str)
    try:
        tmp_path.write_bytes(audio_bytes)
        # 1. Voie in-process si faster_whisper est disponible dans ce Python
        try:
            from faster_whisper import WhisperModel  # type: ignore

            cache_key = f"{w_model}|{w_device}|{w_compute}"
            with _WHISPER_LOCK:
                model_obj = _WHISPER_MODELS.get(cache_key)
                if model_obj is None:
                    try:
                        model_obj = WhisperModel(w_model, device=w_device, compute_type=w_compute, local_files_only=True)
                    except Exception:
                        model_obj = WhisperModel(w_model, device=w_device, compute_type=w_compute)
                    _WHISPER_MODELS[cache_key] = model_obj

            kwargs: dict[str, Any] = {"beam_size": 5, "vad_filter": True}
            if w_lang:
                kwargs["language"] = w_lang
            if w_prompt:
                kwargs["initial_prompt"] = w_prompt
            segments, info = model_obj.transcribe(str(tmp_path), **kwargs)
            text = " ".join((seg.text or "").strip() for seg in segments).strip()
            return {
                "ok": True,
                "text": text,
                "language": getattr(info, "language", w_lang),
                "duration": float(getattr(info, "duration", 0.0) or 0.0),
            }
        except ImportError:
            pass

        # 2. Fallback subprocess vers open-webui-venv\Scripts\python.exe
        venv_py = str(
            vd.get("whisper_python")
            or tts_cfg.get("piper_python")
            or (PROJECT_ROOT / "open-webui-venv" / "Scripts" / "python.exe")
        ).strip()
        if not Path(venv_py).is_file():
            raise RuntimeError(f"faster_whisper absent du Python système et venv introuvable ({venv_py}).")

        proc = subprocess.run(
            [venv_py, "-c", _STT_SUBPROCESS_SCRIPT, str(tmp_path), w_model, w_lang, w_device, w_compute, w_prompt],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        stdout_lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        payload = None
        for ln in reversed(stdout_lines):
            try:
                obj = json.loads(ln)
                if isinstance(obj, dict) and "ok" in obj:
                    payload = obj
                    break
            except Exception:
                continue
        if proc.returncode != 0 or not payload or not payload.get("ok"):
            err = (payload or {}).get("error") or proc.stderr.strip()[:250] or f"rc={proc.returncode}"
            raise RuntimeError(f"Échec STT faster-whisper : {err}")
        return payload
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


class JarvisHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        try:
            msg = fmt % args if args else fmt
            LOGGER.info("%s - %s", self.address_string(), redact_secrets(msg))
        except Exception:
            pass

    def _send_json(self, status: int, payload: dict[str, Any], extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _send_text(self, status: int, text: str, content_type: str = "text/plain; charset=utf-8") -> None:
        raw = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _max_body_bytes(self) -> int:
        if STATE is None:
            return MAX_REQUEST_BODY_BYTES
        sec_cfg = STATE.get_security_cfg()
        try:
            mb = int(sec_cfg.get("max_body_mb", 20))
            if mb > 0:
                return mb * 1024 * 1024
        except Exception:
            pass
        return MAX_REQUEST_BODY_BYTES

    def _read_raw_body(self) -> bytes:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None or not str(raw_len).strip():
            return b""
        try:
            length = int(str(raw_len).strip())
        except ValueError as exc:
            raise ValueError("En-tête Content-Length invalide.") from exc
        if length < 0:
            raise ValueError("En-tête Content-Length négatif.")
        max_bytes = self._max_body_bytes()
        if length > max_bytes:
            raise PayloadTooLargeError(f"Corps de requête trop volumineux ({length} octets > {max_bytes} octets).")
        if length == 0:
            return b""
        return self.rfile.read(length)

    def _read_json_body(self) -> dict[str, Any]:
        raw = self._read_raw_body()
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8", errors="replace"))
        if not isinstance(data, dict):
            raise ValueError("Objet JSON attendu.")
        return data

    @staticmethod
    def _extract_hostname(host_header: str) -> str:
        h = host_header.strip().lower()
        if h.startswith("["):
            end = h.find("]")
            return h[: end + 1] if end != -1 else h
        if ":" in h:
            return h.split(":", 1)[0]
        return h

    def _verify_host_header(self) -> bool:
        host_hdr = self.headers.get("Host")
        if not host_hdr:
            return True
        hostname = self._extract_hostname(host_hdr)
        allowed = set(LOOPBACK_HOSTS)
        if STATE is not None:
            with STATE._config_lock:
                cfg_host = str(STATE.config.get("host") or "").strip().lower()
                sec_cfg = dict(STATE.config.get("security") or {})
            if cfg_host and cfg_host not in ("0.0.0.0", "::"):
                allowed.add(cfg_host)
            for h in sec_cfg.get("allowed_hosts") or []:
                if str(h).strip():
                    allowed.add(str(h).strip().lower())
        if BIND_HOST and BIND_HOST not in ("0.0.0.0", "::"):
            allowed.add(BIND_HOST.lower())
        env_hosts = os.environ.get("JARVIS_ALLOWED_HOSTS", "")
        for h in env_hosts.split(","):
            if h.strip():
                allowed.add(h.strip().lower())
        if hostname not in allowed:
            self._send_json(403, {"ok": False, "error": f"En-tête Host non autorisé : {hostname}"})
            return False
        return True

    def _verify_csrf_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        norm_origin = origin.strip().rstrip("/").lower()
        if not norm_origin or norm_origin == "null":
            self._send_json(403, {"ok": False, "error": "Requête cross-origin refusée (Origin 'null' interdit)."})
            return False
        allowed = set(ALLOWED_POST_ORIGINS)
        if STATE is not None:
            sec_cfg = STATE.get_security_cfg()
            for o in sec_cfg.get("allowed_origins") or []:
                if str(o).strip():
                    allowed.add(str(o).strip().rstrip("/").lower())
        env_origins = os.environ.get("JARVIS_ALLOWED_ORIGINS", "")
        for o in env_origins.split(","):
            if o.strip():
                allowed.add(o.strip().rstrip("/").lower())
        if norm_origin in allowed:
            return True
        parsed_orig = urlparse(norm_origin)
        orig_host = (parsed_orig.hostname or "").strip().lower()
        if parsed_orig.scheme in ("http", "https") and orig_host in ("127.0.0.1", "localhost", "::1"):
            return True
        self._send_json(403, {"ok": False, "error": "Requête cross-origin refusée (Origin externe non autorisé)."})
        return False

    def _verify_bearer_auth(self) -> bool:
        assert STATE is not None
        sec_cfg = STATE.get_security_cfg()
        with STATE._config_lock:
            top_api_key = str(STATE.config.get("api_key") or "").strip()
            cfg_host = str(STATE.config.get("host") or "127.0.0.1").strip()
        expected_token = (
            os.environ.get("JARVIS_API_TOKEN", "").strip()
            or os.environ.get("JARVIS_API_KEY", "").strip()
            or str(sec_cfg.get("api_token") or "").strip()
            or top_api_key
        )
        effective_bind = BIND_HOST or cfg_host
        is_non_loopback_bind = effective_bind not in ("127.0.0.1", "localhost", "::1", "[::1]")
        env_req = os.environ.get("JARVIS_REQUIRE_AUTH", "").strip().lower() in ("1", "true", "yes", "on")
        cfg_req = bool(sec_cfg.get("require_auth", False)) or (
            is_non_loopback_bind and bool(sec_cfg.get("require_auth_non_local", True))
        )
        auth_required = env_req or is_non_loopback_bind or cfg_req

        client_ip = str((getattr(self, "client_address", None) or ("127.0.0.1", 0))[0] or "").strip().lower()
        is_loopback_client = client_ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost")

        auth_hdr = (self.headers.get("Authorization") or "").strip()
        if auth_hdr:
            if not auth_hdr.lower().startswith("bearer "):
                self._send_json(401, {"ok": False, "error": "Schéma d'authentification Bearer requis."}, {"WWW-Authenticate": "Bearer"})
                return False
            provided = auth_hdr[7:].strip()
            if expected_token:
                if hmac.compare_digest(provided, expected_token):
                    return True
                self._send_json(401, {"ok": False, "error": "Jeton Bearer invalide."}, {"WWW-Authenticate": "Bearer"})
                return False
            if hmac.compare_digest(provided, "jarvis") or not auth_required:
                return True
            self._send_json(401, {"ok": False, "error": "Jeton Bearer requis."}, {"WWW-Authenticate": "Bearer"})
            return False

        if auth_required or (not is_loopback_client and bool(sec_cfg.get("require_auth_non_local", True))):
            self._send_json(401, {"ok": False, "error": "Authentification Bearer requise."}, {"WWW-Authenticate": "Bearer"})
            return False
        return True

    def _verify_post_content_type(self, path: str) -> bool:
        raw_ctype = str(self.headers.get("Content-Type") or "").strip()
        ctype = raw_ctype.split(";", 1)[0].strip().lower()
        if path == "/v1/audio/transcriptions":
            if ctype != "multipart/form-data":
                self._send_json(415, {"ok": False, "error": "Content-Type multipart/form-data requis sur /v1/audio/transcriptions."})
                return False
            return True
        if ctype != "application/json":
            self._send_json(415, {"ok": False, "error": "Content-Type application/json requis."})
            return False
        return True

    def _check_request_security(self, is_post: bool = False, path: str = "") -> bool:
        if not self._verify_host_header():
            return False
        if is_post and not self._verify_csrf_origin():
            return False
        if not self._verify_bearer_auth():
            return False
        if is_post and path and not self._verify_post_content_type(path):
            return False
        return True

    def do_GET(self) -> None:
        assert STATE is not None
        try:
            if not self._check_request_security(is_post=False):
                return

            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/status":
                tts_status = STATE.get_tts_engine_status()
                cur_brain, cur_cfg = STATE.get_brain_snapshot()
                tools_reg, loaded_plugins = STATE.get_tools_snapshot()
                pc_cfg = STATE.get_pc_access_cfg()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "brain": cur_brain,
                        "model": cur_cfg.get("model", ""),
                        "source": cur_cfg.get("source", "local"),
                        "notes_count": len(STATE.graph["nodes"]),
                        "links_count": len(STATE.graph["links"]),
                        "plugins": loaded_plugins,
                        "tools_count": len(tools_reg),
                        "pc_access": bool(pc_cfg.get("enabled", True)),
                        "gaming_mode": STATE.is_gaming_mode(),
                        "tts_engine": tts_status["engine"],
                        "piper_available": tts_status["piper_available"],
                    },
                )
                return

            if path == "/api/gaming":
                self._send_json(200, {"ok": True, "gaming_mode": STATE.is_gaming_mode()})
                return

            if path == "/api/tts/engine":
                self._send_json(200, STATE.get_tts_engine_status())
                return

            if path == "/api/permissions":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "pc_access": STATE.get_pc_access_cfg(),
                        "auto_router": STATE.get_auto_router_cfg(),
                    },
                )
                return

            if path == "/api/skills":
                sk = discover_skills()
                self._send_json(200, {"ok": True, "count": len(sk), "skills": list(sk.values())})
                return

            if path == "/api/telemetry":
                self._send_json(200, collect_telemetry())
                return

            if path == "/api/galaxy":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "nodes": STATE.graph.get("nodes", []),
                        "links": STATE.graph.get("links", []),
                        "last_source_nodes": getattr(STATE, "last_source_nodes", []),
                        "last_source_ts": getattr(STATE, "last_source_ts", 0.0),
                    },
                )
                return

            if path in ("/galaxy", "/galaxy/"):
                viewer_file = PROJECT_ROOT / "viewer" / "index.html"
                if not viewer_file.is_file():
                    self._send_json(404, {"ok": False, "error": "viewer/index.html introuvable."})
                    return
                body = viewer_file.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/v1/models":
                now_ts = int(time.time())
                items = [
                    {"id": "jarvis", "object": "model", "created": now_ts, "owned_by": "jarvis-pc-agent"},
                    {"id": "jarvis-coder", "object": "model", "created": now_ts, "owned_by": "jarvis-self-dev-ide"},
                    {"id": "jarvis-uncensored", "object": "model", "created": now_ts, "owned_by": "jarvis-pc-agent"},
                ]
                seen_ids = {it["id"] for it in items}
                for m in STATE.discover_local_models(use_cache=True):
                    mid = str(m.get("id") or "").strip()
                    if mid and mid not in seen_ids:
                        seen_ids.add(mid)
                        items.append(
                            {
                                "id": mid,
                                "object": "model",
                                "created": now_ts,
                                "owned_by": f"jarvis-{m.get('source', 'local')}",
                            }
                        )
                self._send_json(200, {"object": "list", "data": items})
                return

            if path == "/api/tasks":
                self._send_json(200, {"ok": True, "tasks": STATE.list_background_tasks()})
                return

            if path.startswith("/api/tasks/"):
                task_id = path[len("/api/tasks/") :].strip("/")
                res = STATE.get_background_task_status(task_id)
                self._send_json(200 if res.get("ok") else 404, res)
                return

            if path == "/api/models":
                discovered = STATE.discover_local_models()
                cur_brain, cur_cfg = STATE.get_brain_snapshot()
                shelf = []
                with STATE._config_lock:
                    brains = dict(STATE.config.get("brains", {}))
                for bname, bcfg in brains.items():
                    shelf.append(
                        {
                            "name": bname,
                            "model": bcfg.get("model", ""),
                            "source": bcfg.get("source", bcfg.get("provider", "local")),
                        }
                    )
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "current_brain": cur_brain,
                        "current_model": cur_cfg.get("model", ""),
                        "shelf": shelf,
                        "discovered": discovered,
                    },
                )
                return

            # Backend API-only (l'interface principale est Open WebUI sur http://127.0.0.1:8080)
            if path in ("/", ""):
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "service": "Jarvis Local Backend (OpenAI-compatible pour Open WebUI)",
                        "open_webui": "http://127.0.0.1:8080",
                        "endpoints": [
                            "/v1/models",
                            "/v1/chat/completions",
                            "/v1/audio/speech",
                            "/v1/audio/transcriptions",
                            "/api/status",
                            "/api/gaming",
                            "/api/tts/engine",
                        ],
                    },
                )
                return

            self._send_json(404, {"ok": False, "error": "Introuvable"})
        except Exception as exc:
            LOGGER.exception("Erreur do_GET (%s)", self.path)
            self._send_json(500, {"ok": False, "error": f"Erreur interne : {exc}"})

    def do_POST(self) -> None:
        assert STATE is not None
        try:
            parsed = urlparse(self.path)
            path = parsed.path
            if not self._check_request_security(is_post=True, path=path):
                return

            # Route multipart/form-data avant lecture JSON
            if path == "/v1/audio/transcriptions":
                try:
                    raw_body = self._read_raw_body()
                except PayloadTooLargeError as exc:
                    self._send_json(413, {"ok": False, "error": str(exc)})
                    return
                except ValueError as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                    return

                ctype = self.headers.get("Content-Type", "")
                try:
                    fields, files = _parse_multipart_form(ctype, raw_body)
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": f"Multipart invalide : {exc}"})
                    return

                file_item = files.get("file") or (next(iter(files.values()), None) if files else None)
                if not file_item:
                    self._send_json(400, {"ok": False, "error": "Champ fichier 'file' requis."})
                    return
                up_filename, audio_bytes = file_item
                if not audio_bytes:
                    self._send_json(400, {"ok": False, "error": "Fichier audio vide."})
                    return

                req_model = fields.get("model")
                req_lang = fields.get("language")
                req_prompt = fields.get("prompt")
                resp_fmt = str(fields.get("response_format") or "json").strip().lower()

                try:
                    stt = transcribe_audio_bytes(
                        STATE,
                        audio_bytes,
                        up_filename,
                        model_name=req_model,
                        language=req_lang,
                        prompt=req_prompt,
                    )
                except ValueError as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                    return
                except Exception as exc:
                    LOGGER.exception("Erreur /v1/audio/transcriptions")
                    self._send_json(503, {"ok": False, "error": str(exc)})
                    return

                text_out = str(stt.get("text") or "")
                if resp_fmt == "text":
                    self._send_text(200, text_out)
                elif resp_fmt == "verbose_json":
                    self._send_json(
                        200,
                        {
                            "task": "transcribe",
                            "language": stt.get("language", req_lang or "fr"),
                            "duration": stt.get("duration", 0.0),
                            "text": text_out,
                        },
                    )
                else:
                    self._send_json(200, {"text": text_out})
                return

            try:
                body = self._read_json_body()
            except PayloadTooLargeError as exc:
                self._send_json(413, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": f"JSON invalide : {exc}"})
                return

            if path in ("/api/tts", "/v1/audio/speech"):
                text = str(body.get("text") or body.get("input") or "").strip()
                if not text:
                    self._send_json(400, {"ok": False, "error": "Texte vide"})
                    return

                clean_text = _clean_text_for_tts(text)
                if not clean_text:
                    self.send_response(204)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return

                response_format = str(body.get("response_format") or "mp3").strip().lower()
                engine_override = str(body.get("engine") or "").strip() or None
                voice_override = str(body.get("voice") or "").strip() or None
                rate_override = str(body.get("rate") or "").strip() or None
                pitch_override = str(body.get("pitch") or "").strip() or None

                try:
                    audio_bytes, content_type, used_engine = synthesize_speech(
                        STATE,
                        clean_text,
                        engine_override=engine_override,
                        voice_override=voice_override,
                        rate_override=rate_override,
                        pitch_override=pitch_override,
                        response_format=response_format,
                    )
                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(audio_bytes)))
                    self.send_header("X-Jarvis-TTS-Engine", used_engine)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(audio_bytes)
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": str(exc)})
                return

            if path == "/api/tts/engine":
                raw_eng = str(body.get("engine") or "").strip()
                ok, status, msg = STATE.set_tts_engine(raw_eng)
                status["answer"] = msg
                self._send_json(200 if ok else 400, status)
                return

            if path == "/api/permissions":
                pc_cfg, router_cfg = STATE.update_permissions(body)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "pc_access": pc_cfg,
                        "auto_router": router_cfg,
                    },
                )
                return

            if path == "/api/gaming":
                enabled = bool(body.get("enabled", not STATE.is_gaming_mode()))
                res = STATE.set_gaming_mode(enabled)
                cur_brain, cur_cfg = STATE.get_brain_snapshot()
                res["brain"] = cur_brain
                res["model"] = cur_cfg.get("model", "")
                self._send_json(200, res)
                return

            if path == "/api/feedback":
                tid = str(body.get("trace_id", "")).strip()
                try:
                    rating = int(body.get("rating", 0))
                except (ValueError, TypeError):
                    self._send_json(400, {"ok": False, "error": "Paramètre 'rating' invalide (1 ou -1 attendu)."})
                    return
                ok = STATE.rate_trace(tid, rating) if tid and rating in (1, -1) else False
                self._send_json(200 if ok else 400, {"ok": ok, "trace_id": tid, "rating": rating})
                return

            if path == "/api/learn":
                res = STATE.learn_from_traces()
                self._send_json(200, res)
                return

            if path == "/v1/chat/completions":
                msgs = body.get("messages") or []
                if not isinstance(msgs, list):
                    self._send_json(400, {"error": {"message": "Champ 'messages' invalide."}})
                    return
                last_user_idx: int | None = None
                for idx in range(len(msgs) - 1, -1, -1):
                    if isinstance(msgs[idx], dict) and msgs[idx].get("role") == "user":
                        last_user_idx = idx
                        break
                if last_user_idx is None:
                    self._send_json(400, {"error": {"message": "Aucun message utilisateur fourni."}})
                    return

                last_msg = msgs[last_user_idx]
                last_user, last_user_images = _extract_text_and_images(last_msg.get("content", ""))
                if isinstance(last_msg.get("images"), list):
                    for im in last_msg["images"]:
                        clean_im = _normalize_b64_image(str(im))
                        if clean_im:
                            last_user_images.append(clean_im)

                if not last_user and last_user_images:
                    last_user = "Analyse et décris cette image en français."
                if not last_user:
                    self._send_json(400, {"error": {"message": "Aucun message utilisateur fourni."}})
                    return

                incoming_system_parts: list[str] = []
                prior_turns: list[dict[str, Any]] = []
                for m in msgs[:last_user_idx]:
                    if not isinstance(m, dict):
                        continue
                    role = str(m.get("role") or "").strip().lower()
                    if role == "system":
                        stxt, _ = _extract_text_and_images(m.get("content", ""))
                        if stxt:
                            incoming_system_parts.append(stxt)
                        continue
                    if role not in ("user", "assistant"):
                        continue
                    txt, imgs = _extract_text_and_images(m.get("content", ""))
                    if role == "assistant" and txt:
                        txt = _strip_actions_footer(txt)
                    if not txt and imgs and role == "user":
                        txt = "[Image jointe]"
                    if txt:
                        prior_turns.append({"role": role, "content": txt})
                prior_turns = prior_turns[-14:]

                req_model = str(body.get("model", "jarvis")).strip() or "jarvis"
                want_stream = bool(body.get("stream", False))

                client_params: dict[str, Any] = {}
                for pk in ("temperature", "max_tokens", "top_p", "stop"):
                    if pk in body and body[pk] is not None:
                        client_params[pk] = body[pk]
                if "max_tokens" not in client_params and body.get("max_completion_tokens") is not None:
                    client_params["max_tokens"] = body["max_completion_tokens"]
                stream_opts = body.get("stream_options")
                if isinstance(stream_opts, dict) and stream_opts.get("include_usage"):
                    client_params["include_usage"] = True

                answer_text = ""
                used_model = req_model
                cid = f"chatcmpl-{uuid.uuid4().hex[:10]}"
                usage_info: dict[str, Any] | None = None
                now_ts = int(time.time())
                sse_started = False

                def _ensure_sse_headers() -> None:
                    nonlocal sse_started
                    if sse_started:
                        return
                    sse_started = True
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    init_chunk = {
                        "id": cid,
                        "object": "chat.completion.chunk",
                        "created": now_ts,
                        "model": used_model,
                        "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}],
                    }
                    self.wfile.write(f"data: {json.dumps(init_chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.flush()

                def _emit_sse_delta(piece: str) -> None:
                    if not piece:
                        return
                    _ensure_sse_headers()
                    chunk = {
                        "id": cid,
                        "object": "chat.completion.chunk",
                        "created": now_ts,
                        "model": used_model,
                        "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}],
                    }
                    self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.flush()

                try:
                    # 1. Tâches internes Open WebUI (titre, tags, follow-up, search queries)
                    if is_openwebui_task_prompt(last_user):
                        _, _, task_cfg = _resolve_brain_for_request(STATE, req_model)
                        if STATE.is_gaming_mode() and _is_local_vram_brain(task_cfg):
                            answer_text = ""
                        else:
                            task_extra = dict(task_cfg.get("extra_body") or {})
                            task_extra["think"] = False
                            task_extra["num_ctx"] = 4096
                            task_extra["temperature"] = 0.3
                            task_extra.setdefault("keep_alive", "30m")
                            task_cfg["extra_body"] = task_extra
                            sys_task = "\n\n".join(incoming_system_parts).strip()
                            if want_stream:
                                res = call_brain_stream(
                                    task_cfg,
                                    [{"role": "user", "content": last_user}],
                                    system_prompt=sys_task,
                                    tools_schema=None,
                                    on_token=_emit_sse_delta,
                                    client_params=client_params or None,
                                )
                            else:
                                res = call_brain_once(
                                    task_cfg,
                                    [{"role": "user", "content": last_user}],
                                    system_prompt=sys_task,
                                    tools_schema=None,
                                    client_params=client_params or None,
                                )
                            answer_text = res.get("content", "").strip()
                            usage_info = res.get("usage")
                        used_model = req_model
                    else:
                        # 2. Commandes slash Open WebUI
                        slash_ans = _handle_slash_command(STATE, last_user, req_model) if not last_user_images else None
                        if slash_ans is not None:
                            answer_text = slash_ans
                        else:
                            # 3. Routes vocales / naturelles complètes
                            route, arg = detect_route(last_user) if not last_user_images else (None, "")
                            if route == "gaming_on":
                                answer_text = STATE.set_gaming_mode(True)["answer"]
                            elif route == "gaming_off":
                                answer_text = STATE.set_gaming_mode(False)["answer"]
                            elif route == "switch_voice_piper":
                                _ok, _status, answer_text = STATE.set_tts_engine("piper")
                            elif route == "switch_voice_edge":
                                _ok, _status, answer_text = STATE.set_tts_engine("edge")
                            elif route == "which_voice":
                                answer_text = _format_voice_status_markdown(STATE)
                            elif route == "switch_uncensored":
                                _ok, answer_text = STATE.set_named_brain("uncensored")
                            elif route == "switch_normal":
                                _ok, answer_text = STATE.set_named_brain("normal")
                            elif route == "which_brain":
                                _, active_key, active_cfg = _resolve_brain_for_request(STATE, req_model)
                                answer_text = (
                                    f"Je tourne actuellement sur le cerveau « {active_key} », "
                                    f"modèle exact : {active_cfg.get('model', 'inconnu')} "
                                    f"(source : {active_cfg.get('source', 'local')})."
                                )
                            elif route == "switch_custom_model":
                                _ok, answer_text = STATE.set_dynamic_model(arg)
                            elif route == "compare_live":
                                answer_text = _run_comparison_markdown(STATE, arg)
                            elif route == "ha_script":
                                answer_text = str(_execute_ha_script_route(STATE, arg).get("answer") or "")
                            elif not last_user_images and re.match(
                                r"^(?:jarvis[,\s]+)?(?:souviens[- ]toi\s+que|note\s+que|n'oublie\s+pas\s+que|rappelle[- ]toi\s+que|remember\s+that)\b",
                                last_user,
                                re.IGNORECASE,
                            ):
                                r = STATE.remember_note(last_user)
                                answer_text = r.get("answer") or r.get("error", "Fait.")
                            else:
                                # 4. Tour de conversation complet (streaming SSE réel token par token si want_stream=True)
                                override, resolved_brain_key, _ = _resolve_brain_for_request(STATE, req_model)
                                res = run_chat_turn(
                                    STATE,
                                    last_user,
                                    brain_cfg_override=override,
                                    use_history=False,
                                    brain_key=resolved_brain_key,
                                    incoming_history=prior_turns,
                                    incoming_images=last_user_images or None,
                                    log_trace=True,
                                    client_params=client_params or None,
                                    stream_callback=_emit_sse_delta if want_stream else None,
                                )
                                answer_text = res.get("answer", "")
                                usage_info = res.get("usage")
                                receipts = res.get("tool_receipts") or []
                                footer = ""
                                if receipts:
                                    rec_lines = "\n".join(
                                        f"- `{r['tool']}` → {'OK' if (r.get('result') or {}).get('ok') else 'ERREUR'}"
                                        for r in receipts
                                    )
                                    footer = f"\n\n---\n*Actions PC exécutées :*\n{rec_lines}"
                                    answer_text += footer
                                    if want_stream and sse_started:
                                        _emit_sse_delta(footer)
                                used_model = req_model or res.get("model", "jarvis")
                                cid = f"chatcmpl-{res.get('trace_id', 'jarvis')}"
                except (BrokenPipeError, ConnectionResetError):
                    return
                except Exception as exc:
                    if sse_started:
                        err_chunk = {
                            "id": cid,
                            "object": "chat.completion.chunk",
                            "created": now_ts,
                            "model": used_model,
                            "choices": [{"index": 0, "delta": {"content": f"\n\n[Erreur : {exc}]"}, "finish_reason": "stop"}],
                        }
                        try:
                            self.wfile.write(f"data: {json.dumps(err_chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
                            self.wfile.write(b"data: [DONE]\n\n")
                            self.wfile.flush()
                        except Exception:
                            pass
                        return
                    self._send_json(500, {"error": {"message": str(exc)}})
                    return

                if want_stream:
                    if not sse_started:
                        _emit_sse_delta(answer_text)
                    stop_chunk: dict[str, Any] = {
                        "id": cid,
                        "object": "chat.completion.chunk",
                        "created": now_ts,
                        "model": used_model,
                        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                    }
                    if usage_info is not None:
                        stop_chunk["usage"] = usage_info
                    self.wfile.write(f"data: {json.dumps(stop_chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                    return

                resp_payload: dict[str, Any] = {
                    "id": cid,
                    "object": "chat.completion",
                    "created": now_ts,
                    "model": used_model,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": answer_text},
                            "finish_reason": "stop",
                        }
                    ],
                }
                if usage_info is not None:
                    resp_payload["usage"] = usage_info
                self._send_json(200, resp_payload)
                return

            if path == "/api/plugins/reload":
                plugins, count = STATE.reload_plugins()
                self._send_json(200, {"ok": True, "plugins": plugins, "tools_count": count})
                return

            if path == "/api/tasks":
                title = str(body.get("title", "Tâche autonome")).strip() or "Tâche autonome"
                prompt = str(body.get("prompt", "")).strip()
                if not prompt:
                    self._send_json(400, {"ok": False, "error": "Champ 'prompt' requis."})
                    return
                task = STATE.start_background_task(title, prompt)
                if task.get("ok") is False:
                    err_low = str(task.get("error", "")).lower()
                    code = 429 if "concurrence" in err_low else (409 if "gaming" in err_low else 403)
                    self._send_json(code, task)
                    return
                self._send_json(200, {"ok": True, "task": task})
                return

            if path == "/api/tasks/cancel":
                task_id = str(body.get("task_id") or body.get("id") or "").strip()
                if not task_id:
                    self._send_json(400, {"ok": False, "error": "Champ 'task_id' requis."})
                    return
                res = STATE.cancel_background_task(task_id)
                self._send_json(200 if res.get("ok") else 404, res)
                return

            if path.startswith("/api/tasks/") and path.endswith("/cancel"):
                task_id = path[len("/api/tasks/") : -len("/cancel")].strip("/")
                res = STATE.cancel_background_task(task_id)
                self._send_json(200 if res.get("ok") else 404, res)
                return

            if path == "/api/webcam":
                if STATE.is_gaming_mode():
                    self._send_json(200, {"ok": False, "answer": "Mode gaming actif : analyse webcam suspendue pour préserver la VRAM.", "nodes": []})
                    return
                b64 = str(body.get("image_base64", "")).strip()
                question = str(body.get("question", "Décris brièvement en français ce que tu vois sur cette image de ma webcam.")).strip()
                if not b64:
                    self._send_json(400, {"ok": False, "answer": "Aucune image webcam reçue."})
                    return
                if "," in b64:
                    b64 = b64.split(",", 1)[1]
                try:
                    raw_img = base64.b64decode(b64, validate=True)
                except (ValueError, binascii.Error) as exc:
                    self._send_json(400, {"ok": False, "error": f"Image base64 invalide : {exc}"})
                    return

                try:
                    out_dir = PROJECT_ROOT / "captures_screen"
                    out_dir.mkdir(parents=True, exist_ok=True)
                    img_path = out_dir / "webcam_latest.jpg"
                    img_path.write_bytes(raw_img)

                    with STATE._config_lock:
                        vcfg = dict(STATE.config.get("vision", {}))
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    res = analyze_image_with_local_model(
                        img_path,
                        question,
                        vcfg.get("base_url", "http://127.0.0.1:11434/v1"),
                        vcfg.get("model", cur_cfg.get("model", "qwen3.8:latest")),
                        vcfg.get("api_key", "ollama"),
                    )
                    if res.get("ok"):
                        self._send_json(
                            200,
                            {
                                "ok": True,
                                "answer": res.get("analysis", ""),
                                "brain": "vision:webcam",
                                "model": res.get("model", ""),
                                "source": "ollama",
                                "nodes": [],
                                "tool_receipts": [{"tool": "webcam_vision", "args": {"file": str(img_path)}, "result": {"ok": True}}],
                            },
                        )
                    else:
                        self._send_json(200, {"ok": False, "answer": f"Échec vision webcam : {res.get('error')}", "brain": cur_brain, "model": cur_cfg.get("model", ""), "nodes": []})
                except Exception as exc:
                    LOGGER.exception("Erreur /api/webcam")
                    self._send_json(500, {"ok": False, "error": f"Erreur webcam : {exc}"})
                return

            if path == "/api/upload":
                raw_name = Path(str(body.get("filename", "fichier.txt"))).name
                filename = re.sub(r'[<>:"/\\|?*]', "_", raw_name.strip()) or "fichier.txt"
                mime = str(body.get("mime", "")).lower()
                b64 = str(body.get("content_base64", "")).strip()
                question = str(body.get("question", "")).strip()
                if not b64:
                    self._send_json(400, {"ok": False, "answer": "Fichier vide."})
                    return
                if "," in b64:
                    b64 = b64.split(",", 1)[1]
                try:
                    raw_bytes = base64.b64decode(b64, validate=True)
                except (ValueError, binascii.Error) as exc:
                    self._send_json(400, {"ok": False, "error": f"Fichier base64 invalide : {exc}"})
                    return

                try:
                    uploads_dir = PROJECT_ROOT / "uploads"
                    uploads_dir.mkdir(parents=True, exist_ok=True)
                    saved_path = uploads_dir / filename
                    saved_path.write_bytes(raw_bytes)

                    with STATE._config_lock:
                        vcfg = dict(STATE.config.get("vision", {}))
                    _, cur_cfg = STATE.get_brain_snapshot()

                    # Cas 1 : Image -> modèle vision local
                    if mime.startswith("image/") or saved_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                        if STATE.is_gaming_mode():
                            self._send_json(200, {"ok": False, "answer": "Mode gaming actif : analyse d'image suspendue pour préserver la VRAM.", "nodes": []})
                            return
                        prompt = question or f"Analyse cette image ({filename}) en français."
                        res = analyze_image_with_local_model(
                            saved_path,
                            prompt,
                            vcfg.get("base_url", "http://127.0.0.1:11434/v1"),
                            vcfg.get("model", cur_cfg.get("model", "qwen3.8:latest")),
                            vcfg.get("api_key", "ollama"),
                        )
                        ans = res.get("analysis") if res.get("ok") else f"Échec analyse image : {res.get('error')}"
                        self._send_json(
                            200,
                            {
                                "ok": bool(res.get("ok")),
                                "answer": ans,
                                "brain": "vision:upload",
                                "model": res.get("model", vcfg.get("model", "")),
                                "source": "ollama",
                                "nodes": [],
                                "tool_receipts": [{"tool": "upload_image", "args": {"file": filename}, "result": {"ok": bool(res.get("ok"))}}],
                            },
                        )
                        return

                    # Cas 2 : PDF ou texte/code
                    if mime == "application/pdf" or saved_path.suffix.lower() == ".pdf":
                        extracted = _extract_pdf_text_fallback(raw_bytes)
                        if not extracted:
                            extracted = "(PDF scanné ou texte non extractible directement sans OCR.)"
                    else:
                        extracted = raw_bytes.decode("utf-8", errors="replace")[:12000]

                    prompt = (
                        f"{question or 'Résume et analyse ce fichier en français.'}\n\n"
                        f"--- CONTENU DU FICHIER {filename} ---\n{extracted}"
                    )
                    res = run_chat_turn(STATE, prompt)
                    res.setdefault("tool_receipts", []).insert(
                        0, {"tool": "upload_file", "args": {"file": filename, "bytes": len(raw_bytes)}, "result": {"ok": True}}
                    )
                    self._send_json(200, res)
                except Exception as exc:
                    LOGGER.exception("Erreur /api/upload")
                    self._send_json(500, {"ok": False, "error": f"Erreur analyse de {filename} : {exc}"})
                return

            if path == "/api/vision":
                if STATE.is_gaming_mode():
                    self._send_json(200, {"ok": False, "answer": "Mode gaming actif : analyse d'écran suspendue pour préserver la VRAM.", "nodes": []})
                    return
                question = str(body.get("question", "Décris brièvement en français ce qui est affiché sur mon écran.")).strip()
                tools_reg, _ = STATE.get_tools_snapshot()
                tool_entry = tools_reg.get("see_screen")
                if not tool_entry:
                    self._send_json(400, {"ok": False, "answer": "Plugin vision non chargé."})
                    return
                res = tool_entry["execute"]({"question": question})
                cur_brain, cur_cfg = STATE.get_brain_snapshot()
                if res.get("ok"):
                    ans = res.get("analysis") or "Capture effectuée, mais aucune description retournée."
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "answer": ans,
                            "brain": "vision",
                            "model": res.get("model", ""),
                            "source": "ollama",
                            "nodes": [],
                            "tool_receipts": [{"tool": "see_screen", "args": {"question": question}, "result": {"ok": True, "screenshot": res.get("screenshot")}}],
                        },
                    )
                else:
                    self._send_json(
                        200,
                        {
                            "ok": False,
                            "answer": f"Échec de l'analyse d'écran : {res.get('error')}",
                            "brain": cur_brain,
                            "model": cur_cfg.get("model", ""),
                            "nodes": [],
                        },
                    )
                return

            if path == "/api/brain":
                brain_name = body.get("brain")
                model_id = body.get("model")
                source = body.get("source")
                with STATE._config_lock:
                    brains = dict(STATE.config.get("brains", {}))
                if brain_name and brain_name in brains:
                    ok, msg = STATE.set_named_brain(brain_name)
                elif model_id:
                    ok, msg = STATE.set_dynamic_model(model_id, source)
                else:
                    ok, msg = False, "Précisez 'brain' ou 'model'."
                cur_brain, cur_cfg = STATE.get_brain_snapshot()
                self._send_json(
                    200 if ok else 400,
                    {
                        "ok": ok,
                        "answer": msg,
                        "brain": cur_brain,
                        "model": cur_cfg.get("model", ""),
                        "source": cur_cfg.get("source", "local"),
                    },
                )
                return

            if path == "/remember":
                text = str(body.get("text", "")).strip()
                res = STATE.remember_note(text)
                self._send_json(200 if res.get("ok") else 400, res)
                return

            if path == "/api/compare":
                question = str(body.get("question", "")).strip()
                if not question:
                    self._send_json(400, {"ok": False, "error": "Question requise."})
                    return
                try:
                    with STATE._config_lock:
                        brains = dict(STATE.config.get("brains", {}))
                    normal_cfg = dict(brains.get("normal") or {})
                    uncensored_cfg = dict(brains.get("uncensored") or {})
                    if not normal_cfg or not uncensored_cfg:
                        self._send_json(400, {"ok": False, "error": "Cerveaux 'normal' ou 'uncensored' non configurés."})
                        return

                    t0 = time.perf_counter()
                    r1 = run_chat_turn(
                        STATE,
                        question,
                        brain_cfg_override=normal_cfg,
                        use_history=False,
                        allow_tools_override=False,
                        brain_key="normal",
                        log_trace=False,
                    )
                    d1 = round(time.perf_counter() - t0, 2)

                    t1 = time.perf_counter()
                    r2 = run_chat_turn(
                        STATE,
                        question,
                        brain_cfg_override=uncensored_cfg,
                        use_history=False,
                        allow_tools_override=False,
                        brain_key="uncensored",
                        log_trace=False,
                    )
                    d2 = round(time.perf_counter() - t1, 2)

                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "question": question,
                            "normal": {"model": normal_cfg.get("model", ""), "answer": r1.get("answer", ""), "seconds": d1},
                            "uncensored": {"model": uncensored_cfg.get("model", ""), "answer": r2.get("answer", ""), "seconds": d2},
                            "brain": cur_brain,
                            "model": cur_cfg.get("model", ""),
                        },
                    )
                except Exception as exc:
                    LOGGER.exception("Erreur /api/compare")
                    self._send_json(502, {"ok": False, "error": f"Échec de la comparaison : {exc}"})
                return

            if path == "/chat":
                message = str(body.get("message", "")).strip()
                if not message:
                    self._send_json(400, {"ok": False, "error": "Message vide."})
                    return

                slash_ans = _handle_slash_command(STATE, message, "jarvis")
                if slash_ans is not None:
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "answer": slash_ans,
                            "nodes": [],
                            "brain": cur_brain,
                            "model": cur_cfg.get("model", ""),
                            "source": cur_cfg.get("source", "local"),
                        },
                    )
                    return

                # 1. Routes instantanées (ne passent pas par le LLM)
                route, arg = detect_route(message)
                if route == "switch_uncensored":
                    ok, msg = STATE.set_named_brain("uncensored")
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(200, {"answer": msg, "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "ok": ok})
                    return
                if route == "switch_normal":
                    ok, msg = STATE.set_named_brain("normal")
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(200, {"answer": msg, "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "ok": ok})
                    return
                if route == "which_brain":
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    msg = f"Je tourne actuellement sur le cerveau « {cur_brain} », modèle exact : {cur_cfg.get('model', '')}."
                    self._send_json(200, {"answer": msg, "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "ok": True})
                    return
                if route == "gaming_on":
                    res = STATE.set_gaming_mode(True)
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(200, {"answer": res["answer"], "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "gaming_mode": True, "errors": res.get("errors", []), "ok": True})
                    return
                if route == "gaming_off":
                    res = STATE.set_gaming_mode(False)
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(200, {"answer": res["answer"], "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "gaming_mode": False, "ok": True})
                    return
                if route == "switch_voice_piper":
                    ok, status, msg = STATE.set_tts_engine("piper")
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(200, {"answer": msg, "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "tts": status, "ok": ok})
                    return
                if route == "switch_voice_edge":
                    ok, status, msg = STATE.set_tts_engine("edge")
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(200, {"answer": msg, "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "tts": status, "ok": ok})
                    return
                if route == "which_voice":
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(200, {"answer": _format_voice_status_markdown(STATE), "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "tts": STATE.get_tts_engine_status(), "ok": True})
                    return
                if route == "switch_custom_model":
                    ok, msg = STATE.set_dynamic_model(arg)
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(200, {"answer": msg, "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", ""), "source": cur_cfg.get("source", "local"), "route": route, "ok": ok})
                    return
                if route == "ha_script":
                    ha_res = _execute_ha_script_route(STATE, arg)
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    self._send_json(
                        200,
                        {
                            "answer": ha_res["answer"],
                            "nodes": [],
                            "brain": cur_brain,
                            "model": cur_cfg.get("model", ""),
                            "source": cur_cfg.get("source", "local"),
                            "route": route,
                            "entity_id": ha_res.get("entity_id", arg),
                            "tool_receipts": ha_res.get("tool_receipts", []),
                            "ok": bool(ha_res.get("ok")),
                        },
                    )
                    return
                if route == "compare_live":
                    cur_brain, cur_cfg = STATE.get_brain_snapshot()
                    try:
                        with STATE._config_lock:
                            brains = dict(STATE.config.get("brains", {}))
                        normal_cfg = dict(brains["normal"])
                        uncensored_cfg = dict(brains["uncensored"])
                        t0 = time.perf_counter()
                        r1 = run_chat_turn(
                            STATE,
                            arg,
                            brain_cfg_override=normal_cfg,
                            use_history=False,
                            allow_tools_override=False,
                            brain_key="normal",
                            log_trace=False,
                        )
                        d1 = round(time.perf_counter() - t0, 2)
                        t1 = time.perf_counter()
                        r2 = run_chat_turn(
                            STATE,
                            arg,
                            brain_cfg_override=uncensored_cfg,
                            use_history=False,
                            allow_tools_override=False,
                            brain_key="uncensored",
                            log_trace=False,
                        )
                        d2 = round(time.perf_counter() - t1, 2)
                        self._send_json(
                            200,
                            {
                                "ok": True,
                                "answer": r2["answer"],
                                "nodes": [],
                                "brain": cur_brain,
                                "model": cur_cfg.get("model", ""),
                                "source": cur_cfg.get("source", "local"),
                                "route": route,
                                "comparison": {
                                    "question": arg,
                                    "normal": {"model": normal_cfg["model"], "answer": r1["answer"], "seconds": d1},
                                    "uncensored": {"model": uncensored_cfg["model"], "answer": r2["answer"], "seconds": d2},
                                },
                            },
                        )
                    except Exception as exc:
                        self._send_json(200, {"ok": False, "answer": f"Échec de la comparaison : {exc}", "nodes": [], "brain": cur_brain, "model": cur_cfg.get("model", "")})
                    return

                # 2. Appel au cerveau actif (avec notes + plugins PC)
                cur_brain, cur_cfg = STATE.get_brain_snapshot()
                try:
                    result = run_chat_turn(STATE, message, brain_key=cur_brain)
                    self._send_json(200, result)
                except Exception as exc:
                    hint = ""
                    with STATE._config_lock:
                        boot_brain = STATE.config.get("boot_brain", "normal")
                    if cur_brain != boot_brain:
                        hint = " Dites « reviens sur le cerveau normal » pour basculer."
                    self._send_json(
                        200,
                        {
                            "ok": False,
                            "answer": f"Le modèle {cur_cfg.get('model')} ne répond pas ({exc}).{hint}",
                            "nodes": [],
                            "brain": cur_brain,
                            "model": cur_cfg.get("model", ""),
                            "source": cur_cfg.get("source", "local"),
                        },
                    )
                return

            self._send_json(404, {"ok": False, "error": "Route inconnue"})
        except Exception as exc:
            LOGGER.exception("Erreur do_POST (%s)", self.path)
            self._send_json(500, {"ok": False, "error": f"Erreur interne : {exc}"})

    def do_DELETE(self) -> None:
        assert STATE is not None
        try:
            if not self._check_request_security(is_post=True):
                return
            parsed = urlparse(self.path)
            path = parsed.path
            if path.startswith("/api/tasks/"):
                task_id = path[len("/api/tasks/") :].strip("/")
                res = STATE.cancel_background_task(task_id)
                self._send_json(200 if res.get("ok") else 404, res)
                return
            self._send_json(404, {"ok": False, "error": "Route inconnue"})
        except Exception as exc:
            LOGGER.exception("Erreur do_DELETE (%s)", self.path)
            self._send_json(500, {"ok": False, "error": f"Erreur interne : {exc}"})


def main() -> None:
    global STATE, BIND_HOST
    STATE = JarvisState()
    host = os.environ.get("JARVIS_HOST") or STATE.config.get("host", "127.0.0.1")
    BIND_HOST = str(host).strip()
    port = int(os.environ.get("JARVIS_PORT") or STATE.config.get("port", 4700))

    discovered = STATE.discover_local_models()
    tts_info = STATE.get_tts_engine_status()
    LOGGER.info(
        "Démarrage Jarvis sur http://%s:%s (cerveau=%s, plugins=%d, outils=%d)",
        host,
        port,
        STATE.current_brain_name,
        len(STATE.loaded_plugins),
        len(STATE.tools_registry),
    )
    print(f"=== JARVIS LOCAL (FR) ===")
    print(f"URL           : http://{host}:{port}")
    print(f"Cerveau boot  : {STATE.current_brain_name} ({STATE.current_brain_cfg.get('model')})")
    print(f"Voix TTS      : {tts_info['engine']} (Piper local={'OK' if tts_info['piper_available'] else 'absent'}, Edge={tts_info['edge_voice']})")
    print(f"Notes 3D      : {len(STATE.graph['nodes'])} notes, {len(STATE.graph['links'])} liens")
    print(f"Plugins PC    : {', '.join(STATE.loaded_plugins)} ({len(STATE.tools_registry)} outils)")
    print(f"Modèles vus   : {len(discovered)} modèles locaux (Ollama + LM Studio)")
    print("Appuyez sur Ctrl+C pour arrêter.")

    httpd = ThreadingHTTPServer((host, port), JarvisHandler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt de Jarvis.")
    finally:
        PIPER_WORKER.close()
        httpd.server_close()


if __name__ == "__main__":
    main()
