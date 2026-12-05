"""Plugin Jarvis : préparation/envoi sécurisé de messages WhatsApp Web et brouillons e-mail (confirmation 2 étapes)."""

import re
import secrets
import threading
import time
import urllib.parse
import webbrowser
from typing import Any

ROUTING_KEYWORDS = [
    "whatsapp",
    "envoie un message",
    "envoyer un message",
    "envoie un mail",
    "envoyer un mail",
    "envoie un e-mail",
    "envoyer un e-mail",
    "brouillon mail",
    "courriel",
]

_CONFIRM_LOCK = threading.Lock()
_PENDING_CONFIRMS: dict[str, tuple[str, float]] = {}
_CONFIRM_TTL = 90.0


def _issue_confirm(action_key: str) -> str:
    now = time.monotonic()
    with _CONFIRM_LOCK:
        for k in [k for k, (_, exp) in _PENDING_CONFIRMS.items() if exp <= now]:
            _PENDING_CONFIRMS.pop(k, None)
        code = secrets.token_hex(3).upper()
        _PENDING_CONFIRMS[action_key] = (code, now + _CONFIRM_TTL)
        return code


def _verify_confirm(action_key: str, code: str) -> bool:
    now = time.monotonic()
    with _CONFIRM_LOCK:
        entry = _PENDING_CONFIRMS.get(action_key)
        if not entry:
            return False
        expected, exp = entry
        if exp <= now:
            _PENDING_CONFIRMS.pop(action_key, None)
            return False
        if expected == str(code or "").strip().upper():
            _PENDING_CONFIRMS.pop(action_key, None)
            return True
        return False


def _clean_phone(raw: str) -> str:
    digits = re.sub(r"[^\d+]", "", str(raw or "").strip())
    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("+"):
        digits = digits[1:]
    elif digits.startswith("0") and len(digits) == 10:
        digits = "33" + digits[1:]
    return re.sub(r"\D", "", digits)


def _send_whatsapp_message(args: dict[str, Any]) -> dict[str, Any]:
    raw_phone = str(args.get("phone") or "").strip()
    message = str(args.get("message") or "").strip()
    confirm = bool(args.get("confirm", False))
    confirmation_code = str(args.get("confirmation_code") or "").strip()

    if not raw_phone or not message:
        return {"ok": False, "error": "Les paramètres 'phone' et 'message' sont requis."}

    phone = _clean_phone(raw_phone)
    if len(phone) < 8 or len(phone) > 15:
        return {"ok": False, "error": f"Numéro de téléphone invalide : {raw_phone!r}."}

    action_key = f"wa:{phone}:{message[:80]}"
    if not confirm or not _verify_confirm(action_key, confirmation_code):
        code = _issue_confirm(action_key)
        return {
            "ok": False,
            "needs_confirmation": True,
            "confirmation_code": code,
            "phone": phone,
            "message_preview": message[:160],
            "error": (
                f"Confirmation requise avant d'ouvrir WhatsApp vers +{phone}. "
                f"Demande confirmation puis rappelle avec confirm=true et confirmation_code='{code}'."
            ),
        }

    url = f"https://wa.me/{phone}?text={urllib.parse.quote(message)}"
    opened = bool(webbrowser.open(url, new=2))
    return {"ok": opened, "phone": f"+{phone}", "url": url, "status": "WhatsApp Web ouvert avec le message prêt à envoyer."}


def _send_email_draft(args: dict[str, Any]) -> dict[str, Any]:
    to_addr = str(args.get("to") or "").strip()
    subject = str(args.get("subject") or "").strip()
    body = str(args.get("body") or "").strip()
    confirm = bool(args.get("confirm", False))
    confirmation_code = str(args.get("confirmation_code") or "").strip()

    if not to_addr or "@" not in to_addr:
        return {"ok": False, "error": "Adresse e-mail destinataire ('to') invalide."}

    action_key = f"mail:{to_addr.lower()}:{subject[:60]}"
    if not confirm or not _verify_confirm(action_key, confirmation_code):
        code = _issue_confirm(action_key)
        return {
            "ok": False,
            "needs_confirmation": True,
            "confirmation_code": code,
            "to": to_addr,
            "subject": subject,
            "error": (
                f"Confirmation requise avant d'ouvrir le brouillon e-mail vers {to_addr}. "
                f"Demande confirmation puis rappelle avec confirm=true et confirmation_code='{code}'."
            ),
        }

    mailto = f"mailto:{urllib.parse.quote(to_addr)}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
    opened = bool(webbrowser.open(mailto))
    return {"ok": opened, "to": to_addr, "subject": subject, "status": "Brouillon e-mail ouvert dans le client mail par défaut."}


TOOLS = [
    {
        "name": "send_whatsapp_message",
        "description": "Prépare et ouvre un message WhatsApp Web prêt à envoyer vers un numéro (confirmation 2 étapes obligatoire).",
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "phone": {"type": "string", "description": "Numéro de téléphone (ex: '0612345678' ou '+33612345678')."},
                "message": {"type": "string", "description": "Contenu du message WhatsApp."},
                "confirm": {"type": "boolean", "description": "Mettre à true uniquement après confirmation explicite."},
                "confirmation_code": {"type": "string", "description": "Code retourné par le 1er appel bloqué."},
            },
            "required": ["phone", "message"],
        },
        "execute": _send_whatsapp_message,
    },
    {
        "name": "send_email_draft",
        "description": "Ouvre un brouillon d'e-mail pré-rempli (destinataire, objet, corps) dans le client mail Windows (confirmation 2 étapes obligatoire).",
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Adresse e-mail du destinataire."},
                "subject": {"type": "string", "description": "Objet de l'e-mail."},
                "body": {"type": "string", "description": "Corps du message."},
                "confirm": {"type": "boolean", "description": "Mettre à true uniquement après confirmation explicite."},
                "confirmation_code": {"type": "string", "description": "Code retourné par le 1er appel bloqué."},
            },
            "required": ["to", "subject", "body"],
        },
        "execute": _send_email_draft,
    },
]
