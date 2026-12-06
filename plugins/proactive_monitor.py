"""
Plugin Jarvis — Moniteur proactif système (CPU/RAM/Disques/GPU AMD) + veille de sujets persistante.
Inspiré de Mark-LVI background_monitor.py + télémétrie matérielle locale Jarvis.
"""

from __future__ import annotations

import datetime
import json
import re
import shutil
import threading
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MONITORS_PATH = PROJECT_ROOT / "data" / "monitors.json"
_LOCK = threading.Lock()

ROUTING_KEYWORDS = [
    "surveille",
    "moniteur",
    "veille",
    "santé pc",
    "sante pc",
    "alerte système",
    "alerte systeme",
    "proactif",
    "diagnostic matériel",
    "diagnostic materiel",
]


def _slug(topic: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", topic.lower().strip())[:40].strip("_")


def _load_monitors() -> dict[str, Any]:
    with _LOCK:
        if MONITORS_PATH.is_file():
            try:
                data = json.loads(MONITORS_PATH.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {}


def _save_monitors(data: dict[str, Any]) -> None:
    with _LOCK:
        MONITORS_PATH.parent.mkdir(parents=True, exist_ok=True)
        MONITORS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _exec_proactive_health_check(args: dict[str, Any]) -> dict[str, Any]:
    ram_warn = float(args.get("ram_warn_percent", 88.0))
    disk_warn_gb = float(args.get("disk_warn_free_gb", 25.0))
    notify_on_alert = bool(args.get("notify_phone", False))

    alerts: list[str] = []
    telemetry: dict[str, Any] = {}
    try:
        from plugins.hardware_telemetry import collect_telemetry

        telemetry = collect_telemetry()
    except Exception as exc:
        telemetry = {"error": str(exc)}

    ram_pct = float(telemetry.get("ram_percent") or 0.0)
    if ram_pct >= ram_warn:
        alerts.append(f"RAM élevée : {ram_pct:.1f} % (seuil {ram_warn:.0f} %)")

    disks: dict[str, dict[str, float]] = {}
    for drive in ("C:\\", "E:\\"):
        try:
            u = shutil.disk_usage(drive)
            free_gb = round(u.free / 1e9, 1)
            total_gb = round(u.total / 1e9, 1)
            disks[drive] = {"free_gb": free_gb, "total_gb": total_gb}
            if free_gb < disk_warn_gb:
                alerts.append(f"Espace disque faible sur {drive} : {free_gb} Go libres (< {disk_warn_gb:.0f} Go)")
        except OSError:
            pass

    notified = False
    if alerts and notify_on_alert:
        try:
            from plugins import home_assistant

            res = home_assistant._exec_ha_notify(
                {"title": "Jarvis — Alerte Santé PC", "message": " | ".join(alerts)}
            )
            notified = bool(res.get("ok"))
        except Exception:
            notified = False

    return {
        "ok": True,
        "status": "alert" if alerts else "healthy",
        "alerts": alerts,
        "notified_phone": notified,
        "disks": disks,
        "cpu_percent": telemetry.get("cpu_percent"),
        "ram_percent": telemetry.get("ram_percent"),
        "gpu": telemetry.get("gpu"),
    }


def _exec_add_topic_monitor(args: dict[str, Any]) -> dict[str, Any]:
    topic = str(args.get("topic") or "").strip()
    if not topic:
        return {"ok": False, "error": "Le paramètre 'topic' est requis."}
    monitors = _load_monitors()
    sl = _slug(topic)
    if sl in monitors:
        return {"ok": True, "already_exists": True, "topic": monitors[sl]["topic"]}
    monitors[sl] = {
        "topic": topic,
        "added_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    _save_monitors(monitors)
    return {"ok": True, "added": topic, "total_monitors": len(monitors)}


def _exec_remove_topic_monitor(args: dict[str, Any]) -> dict[str, Any]:
    topic = str(args.get("topic") or "").strip().lower()
    if not topic:
        return {"ok": False, "error": "Le paramètre 'topic' est requis."}
    monitors = _load_monitors()
    sl = _slug(topic)
    if sl in monitors:
        removed = monitors.pop(sl)["topic"]
        _save_monitors(monitors)
        return {"ok": True, "removed": removed, "total_monitors": len(monitors)}
    for k, v in list(monitors.items()):
        if topic in str(v.get("topic", "")).lower():
            removed = monitors.pop(k)["topic"]
            _save_monitors(monitors)
            return {"ok": True, "removed": removed, "total_monitors": len(monitors)}
    return {"ok": False, "error": f"Sujet introuvable : {topic}"}


def _exec_list_topic_monitors(_args: dict[str, Any]) -> dict[str, Any]:
    monitors = _load_monitors()
    return {
        "ok": True,
        "count": len(monitors),
        "monitors": list(monitors.values()),
    }


TOOLS = [
    {
        "name": "proactive_health_check",
        "description": "Vérifie la santé proactive du PC (CPU, RAM, disques C:/E:, GPU AMD) et signale tout dépassement de seuil.",
        "parameters": {
            "type": "object",
            "properties": {
                "ram_warn_percent": {"type": "number", "description": "Seuil d'alerte RAM % (défaut: 88)."},
                "disk_warn_free_gb": {"type": "number", "description": "Seuil d'alerte espace disque libre Go (défaut: 25)."},
                "notify_phone": {"type": "boolean", "description": "Envoyer une notification téléphone en cas d'alerte (défaut: false)."},
            },
        },
        "execute": _exec_proactive_health_check,
    },
    {
        "name": "add_topic_monitor",
        "description": "Ajoute un sujet à la liste de veille proactive de Jarvis.",
        "parameters": {
            "type": "object",
            "properties": {"topic": {"type": "string", "description": "Sujet à surveiller."}},
            "required": ["topic"],
        },
        "requires_write": True,
        "execute": _exec_add_topic_monitor,
    },
    {
        "name": "remove_topic_monitor",
        "description": "Retire un sujet de la liste de veille proactive de Jarvis.",
        "parameters": {
            "type": "object",
            "properties": {"topic": {"type": "string", "description": "Sujet à retirer."}},
            "required": ["topic"],
        },
        "requires_write": True,
        "execute": _exec_remove_topic_monitor,
    },
    {
        "name": "list_topic_monitors",
        "description": "Liste tous les sujets actuellement suivis par la veille proactive de Jarvis.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _exec_list_topic_monitors,
    },
]
