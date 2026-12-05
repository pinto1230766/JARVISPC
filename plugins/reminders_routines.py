"""Plugin Jarvis : rappels, minuteurs persistants (notif téléphone) et routine Briefing du jour."""

import datetime
import json
import logging
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger("jarvis.reminders")
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "reminders.json"

ROUTING_KEYWORDS = [
    "rappel",
    "rappels",
    "rappelle",
    "minuteur",
    "timer",
    "chrono",
    "alarme pc",
    "briefing",
    "résumé du matin",
    "resume du matin",
    "routine",
]

_LOCK = threading.RLock()
_WATCHER_STARTED = False


def _load_reminders() -> list[dict[str, Any]]:
    with _LOCK:
        if not DATA_FILE.exists():
            return []
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []


def _save_reminders(items: list[dict[str, Any]]) -> None:
    with _LOCK:
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _notify_user(title: str, message: str) -> bool:
    try:
        from plugins import home_assistant as ha

        res = ha.ha_notify({"title": title, "message": message, "priority": "high"})
        return bool(res.get("ok"))
    except Exception as exc:
        LOGGER.warning("Notification rappel échouée : %s", exc)
        return False


def _check_due_reminders_once(now_ts: float | None = None) -> int:
    now = time.time() if now_ts is None else float(now_ts)
    fired = 0
    with _LOCK:
        items = _load_reminders()
        changed = False
        for item in items:
            if item.get("status") != "pending":
                continue
            due = float(item.get("due_ts", 0))
            if due <= now:
                sent = _notify_user("Jarvis — Rappel", str(item.get("message") or "Rappel arrivé à échéance."))
                item["status"] = "fired"
                item["fired_at"] = datetime.datetime.now().isoformat(timespec="seconds")
                item["notified"] = sent
                changed = True
                fired += 1
        if changed:
            _save_reminders(items)
    return fired


def _watcher_loop() -> None:
    while True:
        try:
            _check_due_reminders_once()
        except Exception:
            pass
        time.sleep(10)


def _ensure_watcher() -> None:
    global _WATCHER_STARTED
    with _LOCK:
        if _WATCHER_STARTED:
            return
        _WATCHER_STARTED = True
        t = threading.Thread(target=_watcher_loop, name="jarvis-reminders", daemon=True)
        t.start()


def _parse_due_timestamp(delay_minutes: Any = None, at_time: Any = None) -> tuple[bool, float, str]:
    now = datetime.datetime.now()
    if delay_minutes is not None and str(delay_minutes).strip() != "":
        try:
            mins = float(delay_minutes)
            if mins <= 0 or mins > 60 * 24 * 365:
                return False, 0.0, "Le délai doit être compris entre 0,1 minute et 1 an."
            target = now + datetime.timedelta(minutes=mins)
            return True, target.timestamp(), target.strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            return False, 0.0, f"Délai invalide : {delay_minutes!r}."

    raw_at = str(at_time or "").strip()
    if raw_at:
        m_hm = re.match(r"^(\d{1,2})\s*[:hH]\s*(\d{2})$", raw_at)
        if m_hm:
            hh, mm = int(m_hm.group(1)), int(m_hm.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                return False, 0.0, f"Heure invalide : {raw_at!r}."
            target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if target <= now:
                target += datetime.timedelta(days=1)
            return True, target.timestamp(), target.strftime("%Y-%m-%d %H:%M:%S")
        try:
            target = datetime.datetime.fromisoformat(raw_at)
            if target <= now:
                return False, 0.0, "La date/heure indiquée est déjà passée."
            return True, target.timestamp(), target.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return False, 0.0, f"Format d'heure non reconnu : {raw_at!r} (ex: '18:30', '18h30' ou '2026-12-05T18:30')."

    return False, 0.0, "Indique 'delay_minutes' (ex: 15) ou 'at_time' (ex: '18:30')."


def _set_reminder(args: dict[str, Any]) -> dict[str, Any]:
    _ensure_watcher()
    msg = str(args.get("message") or "").strip()
    if not msg:
        return {"ok": False, "error": "Le paramètre 'message' est requis."}

    ok_due, due_ts, due_str = _parse_due_timestamp(args.get("delay_minutes"), args.get("at_time"))
    if not ok_due:
        return {"ok": False, "error": due_str}

    rid = uuid.uuid4().hex[:8]
    entry = {
        "id": rid,
        "message": msg,
        "due_ts": due_ts,
        "due_at": due_str,
        "status": "pending",
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    with _LOCK:
        items = _load_reminders()
        items.append(entry)
        _save_reminders(items[-100:])

    return {
        "ok": True,
        "reminder": entry,
        "info": f"Rappel programmé pour {due_str} (notification sur ton S26 Ultra).",
    }


def _list_reminders(args: dict[str, Any]) -> dict[str, Any]:
    _ensure_watcher()
    include_fired = bool(args.get("include_fired", False))
    items = _load_reminders()
    filtered = items if include_fired else [i for i in items if i.get("status") == "pending"]
    filtered.sort(key=lambda x: float(x.get("due_ts", 0)))
    return {"ok": True, "count": len(filtered), "reminders": filtered}


def _cancel_reminder(args: dict[str, Any]) -> dict[str, Any]:
    rid = str(args.get("reminder_id") or "").strip().lower()
    if not rid:
        return {"ok": False, "error": "Paramètre 'reminder_id' requis."}
    with _LOCK:
        items = _load_reminders()
        for item in items:
            if str(item.get("id", "")).lower() == rid and item.get("status") == "pending":
                item["status"] = "cancelled"
                _save_reminders(items)
                return {"ok": True, "cancelled_id": rid, "message": item.get("message")}
    return {"ok": False, "error": f"Rappel actif '{rid}' introuvable."}


def _run_briefing(args: dict[str, Any]) -> dict[str, Any]:
    city = str(args.get("city") or "Paris").strip()
    out: dict[str, Any] = {
        "ok": True,
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "city": city,
    }
    try:
        from plugins import weather_direct as wd

        out["weather"] = wd._get_weather({"city": city, "days": 1})
    except Exception as exc:
        out["weather"] = {"ok": False, "error": str(exc)}

    try:
        from plugins import web_search as ws

        out["news"] = ws._get_news({"topic": "general", "limit": 4})
    except Exception as exc:
        out["news"] = {"ok": False, "error": str(exc)}

    pending = [i for i in _load_reminders() if i.get("status") == "pending"]
    out["pending_reminders"] = pending[:10]
    return out


_ensure_watcher()

TOOLS = [
    {
        "name": "set_reminder",
        "description": (
            "Programme un rappel ou minuteur persistant qui envoie une notification sur le téléphone S26 Ultra à l'échéance "
            "(ex: dans 15 minutes ou à 18h30)."
        ),
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "Texte du rappel."},
                "delay_minutes": {"type": "number", "description": "Délai en minutes (ex: 15, 30, 0.5)."},
                "at_time": {"type": "string", "description": "Heure précise ('18:30', '18h30' ou ISO '2026-12-05T18:30')."},
            },
            "required": ["message"],
        },
        "execute": _set_reminder,
    },
    {
        "name": "list_reminders",
        "description": "Liste les rappels et minuteurs actifs (ou aussi les anciens avec include_fired=true).",
        "parameters": {
            "type": "object",
            "properties": {
                "include_fired": {"type": "boolean", "description": "Inclure les rappels déjà déclenchés/annulés."},
            },
            "required": [],
        },
        "execute": _list_reminders,
    },
    {
        "name": "cancel_reminder",
        "description": "Annule un rappel ou minuteur actif par son identifiant.",
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "reminder_id": {"type": "string", "description": "Identifiant court du rappel (ex: 'a1b2c3d4')."},
            },
            "required": ["reminder_id"],
        },
        "execute": _cancel_reminder,
    },
    {
        "name": "run_briefing",
        "description": "Exécute la routine Briefing du jour (météo directe + 4 principales actualités RSS Franceinfo + rappels actifs).",
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "Ville pour la météo du briefing (défaut 'Paris')."},
            },
            "required": [],
        },
        "execute": _run_briefing,
    },
]
