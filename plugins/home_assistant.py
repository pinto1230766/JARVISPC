"""
Plugin Jarvis : connecteur domotique Home Assistant (scripts, TV, caméras, alarme, prises, PC, capteurs).
Configurez 'home_assistant.url' et 'home_assistant.token' dans E:\\JARVISPC\\config.json.
"""

from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import difflib
import json
import logging
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter, deque
from pathlib import Path
from typing import Any

from plugins.pc_vision import analyze_image_with_local_model

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.json"
DPAPI_TOKEN_PATH = PROJECT_ROOT / ".ha_token.dpapi"

logger = logging.getLogger(__name__)

# ==============================================================================
# MOTS-CLÉS DE ROUTAGE (server.py select_relevant_tools)
# ==============================================================================
ROUTING_KEYWORDS: tuple[str, ...] = (
    "home assistant",
    "domotique",
    "maison",
    "notif",
    "notification",
    "notifier",
    "notifie",
    "telephone",
    "téléphone",
    "mobile",
    "previens",
    "préviens",
    "lumiere",
    "lumière",
    "lampe",
    "eclairage",
    "éclairage",
    "ampoule",
    "led",
    "clim",
    "climatisation",
    "chauffage",
    "thermostat",
    "radiateur",
    "volet",
    "store",
    "rideau",
    "portail",
    "garage",
    "ventilateur",
    "camera",
    "caméra",
    "tv",
    "tele",
    "télé",
    "televiseur",
    "téléviseur",
    "telecommande",
    "télécommande",
    "ampli",
    "denon",
    "alarme",
    "ajax",
    "sirene",
    "sirène",
    "serrure",
    "imprimante",
    "encre",
    "toner",
    "four",
    "neff",
    "prise",
    "reveil",
    "réveil",
    "xiaomi",
    "radio",
    "france info",
    "capteur",
    "entite",
    "entité",
    "wake on lan",
    "meteo",
    "météo",
)

# ==============================================================================
# CACHE EN MÉMOIRE (TTL 5 MINUTES) & CONFIRMATION / RATE-LIMIT
# ==============================================================================
_CACHE_TTL_SECONDS = 300.0
_CACHE_LOCK = threading.Lock()
_CACHE_TS: float = 0.0
_CACHE_STATES: list[dict[str, Any]] = []
_SERVICES_CACHE_TS: float = 0.0
_SERVICES_CACHE_DATA: list[dict[str, Any]] = []

_CONFIRM_TTL_SECONDS = 90.0
_CONFIRM_LOCK = threading.Lock()
_PENDING_CONFIRMATIONS: dict[str, dict[str, Any]] = {}

_NOTIFY_RATE_LIMIT = 10
_NOTIFY_RATE_WINDOW = 60.0
_NOTIFY_RATE_LOCK = threading.Lock()
_NOTIFY_TIMESTAMPS: deque[float] = deque()

_HA_PART_RE = re.compile(r"^[a-z0-9_]+$")
_HA_ENTITY_ID_RE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")

_SENSITIVE_KEYS: frozenset[str] = frozenset(
    {"code", "pin", "alarm_code", "token", "access_token", "authorization", "password", "secret"}
)

# ==============================================================================
# DOMAINES, ALIAS FRANÇAIS ET TRADUCTIONS
# ==============================================================================
CATALOG_DOMAINS: tuple[str, ...] = (
    "script",
    "media_player",
    "remote",
    "camera",
    "alarm_control_panel",
    "switch",
    "light",
    "climate",
    "cover",
    "fan",
    "button",
    "input_button",
    "automation",
)

CATALOG_ALWAYS_VISIBLE_DOMAINS: frozenset[str] = frozenset(
    {"media_player", "camera", "script", "alarm_control_panel"}
)

CATALOG_SECTION_LABELS: dict[str, str] = {
    "script": "Scripts",
    "media_player": "TV & Audio",
    "remote": "Télécommandes",
    "camera": "Caméras",
    "alarm_control_panel": "Alarme",
    "switch": "Appareils & PC",
    "light": "Lumières",
    "climate": "Chauffage/Clim",
    "cover": "Volets",
    "fan": "Ventilateurs",
    "button": "Boutons",
    "input_button": "Boutons",
    "automation": "Automatisations",
}

PRIORITY_LIST_DOMAINS: tuple[str, ...] = (
    "script",
    "media_player",
    "camera",
    "switch",
    "remote",
    "button",
    "input_button",
    "alarm_control_panel",
    "light",
    "climate",
    "cover",
    "fan",
    "automation",
    "weather",
    "todo",
)

CONTROLLABLE_DOMAINS: frozenset[str] = frozenset(
    {
        "script",
        "media_player",
        "remote",
        "switch",
        "button",
        "input_button",
        "light",
        "climate",
        "cover",
        "fan",
        "input_boolean",
        "automation",
        "alarm_control_panel",
        "select",
        "number",
    }
)

DOMAIN_SEARCH_BOOST: dict[str, float] = {
    "script": 18.0,
    "media_player": 18.0,
    "switch": 17.0,
    "camera": 16.0,
    "light": 16.0,
    "climate": 16.0,
    "cover": 16.0,
    "fan": 16.0,
    "input_boolean": 16.0,
    "remote": 15.0,
    "alarm_control_panel": 15.0,
    "button": 12.0,
    "input_button": 12.0,
    "automation": 10.0,
    "select": 7.0,
    "number": 7.0,
    "weather": 6.0,
    "todo": 6.0,
    "sensor": 0.0,
    "binary_sensor": 0.0,
}

_STOPWORDS: frozenset[str] = frozenset(
    {
        "le",
        "la",
        "les",
        "l",
        "du",
        "de",
        "des",
        "d",
        "un",
        "une",
        "au",
        "aux",
        "a",
        "en",
        "sur",
        "dans",
        "pour",
        "mon",
        "ma",
        "mes",
        "the",
        "of",
        "on",
        "in",
        "to",
    }
)

# Groupes de synonymes bidirectionnels (sans pollution croisée de pièces)
_SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"tele", "tv", "televiseur", "television"}),
    frozenset({"reveil", "xiaomi"}),
    frozenset({"radio", "france info", "franceinfo"}),
    frozenset({"four", "neff"}),
    frozenset({"alarme", "alarm"}),
    frozenset({"camera", "cam", "cameras"}),
    frozenset({"imprimante", "printer", "impri3d", "officejet", "hp"}),
    frozenset({"encre", "ink", "toner"}),
    frozenset({"lumiere", "lumieres", "lampe", "lampes", "eclairage", "ampoule", "ampoules", "light"}),
    frozenset({"clim", "climatisation", "chauffage", "thermostat", "radiateur", "climate"}),
    frozenset({"volet", "volets", "store", "stores", "rideau", "rideaux", "cover"}),
    frozenset({"ventilateur", "ventilo", "fan"}),
    frozenset({"ampli", "amplificateur", "denon", "avr", "receiver"}),
    frozenset({"telecommande", "remote"}),
    frozenset({"prise", "socket", "outlet", "aubess"}),
    frozenset({"pc", "ordi", "ordinateur"}),
    frozenset({"wol", "wake on lan"}),
    frozenset({"meteo", "weather", "forecast"}),
    frozenset({"batterie", "battery"}),
    frozenset({"temperature", "temp"}),
    frozenset({"humidite", "humidity", "moisture"}),
    frozenset({"serveur", "server", "zimaos"}),
    frozenset({"eteindre", "eteins", "shutdown", "arreter", "arrete"}),
    frozenset({"redemarrer", "redemarre", "restart", "reboot"}),
    frozenset({"veille", "sleep"}),
    frozenset({"verrouiller", "verrouille", "lock"}),
    frozenset({"allumer", "allume", "demarrer", "lancer", "lance", "activer", "active"}),
)

_PHRASE_ALIASES: dict[str, frozenset[str]] = {
    "france info": frozenset({"france info", "franceinfo", "radio"}),
    "wake on lan": frozenset({"wake on lan", "wol"}),
    "imprimante 3d": frozenset({"imprimante 3d", "impri3d"}),
    "mise en veille": frozenset({"veille", "sleep"}),
    "home cinema": frozenset({"denon", "ampli", "avr"}),
}

_WEATHER_FR: dict[str, str] = {
    "clear-night": "Nuit claire",
    "cloudy": "Nuageux",
    "exceptional": "Exceptionnel",
    "fog": "Brouillard",
    "hail": "Grêle",
    "lightning": "Orage",
    "lightning-rainy": "Orage pluvieux",
    "partlycloudy": "Partiellement nuageux",
    "pouring": "Pluie forte",
    "rainy": "Pluvieux",
    "snowy": "Neige",
    "snowy-rainy": "Pluie et neige",
    "sunny": "Ensoleillé",
    "windy": "Venteux",
    "windy-variant": "Venteux et nuageux",
}

_POWER_SUBFEATURE_QUALIFIERS: frozenset[str] = frozenset(
    {
        "securite",
        "enfant",
        "programme",
        "pause",
        "reprendre",
        "arreter",
        "temperature",
        "porte",
        "progression",
        "eclairage",
        "reveil",
        "connectivite",
        "controle",
        "demarrage",
    }
)

_MAX_CATALOG_CHARS = 2200


# ==============================================================================
# UTILITAIRES CONFIG, SECRETS, VALIDATION URL, HTTP & TEXTE
# ==============================================================================
def _load_config_dict() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _read_windows_credential(target_names: tuple[str, ...]) -> str:
    """Lit un jeton éventuel depuis Windows Credential Manager (CredReadW)."""
    if sys.platform != "win32":
        return ""

    class _CREDENTIALW(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    try:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        advapi32.CredReadW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.POINTER(_CREDENTIALW)),
        ]
        advapi32.CredReadW.restype = wintypes.BOOL
        advapi32.CredFree.argtypes = [ctypes.c_void_p]
        advapi32.CredFree.restype = None
    except Exception:
        return ""

    for target in target_names:
        pcred = ctypes.POINTER(_CREDENTIALW)()
        try:
            if advapi32.CredReadW(target, 1, 0, ctypes.byref(pcred)) and pcred:
                size = int(pcred.contents.CredentialBlobSize)
                if size > 0 and pcred.contents.CredentialBlob:
                    raw = bytes(pcred.contents.CredentialBlob[:size])
                    if len(raw) >= 2 and len(raw) % 2 == 0 and raw[1::2].count(0) >= max(1, len(raw) // 4):
                        val = raw.decode("utf-16-le", errors="ignore").rstrip("\x00").strip()
                    else:
                        val = raw.decode("utf-8", errors="ignore").rstrip("\x00").strip()
                    if val:
                        return val
        except Exception:
            continue
        finally:
            if pcred:
                try:
                    advapi32.CredFree(pcred)
                except Exception:
                    pass
    return ""


def _dpapi_unprotect_text(encoded_or_bytes: str | bytes) -> str:
    """Déchiffre un secret protégé par Windows DPAPI (base64 ou octets bruts)."""
    if sys.platform != "win32" or not encoded_or_bytes:
        return ""
    try:
        if isinstance(encoded_or_bytes, str):
            raw_in = base64.b64decode(encoded_or_bytes.strip().encode("ascii"))
        else:
            raw_in = bytes(encoded_or_bytes)
        if not raw_in:
            return ""
    except Exception:
        return ""

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
        ]

    try:
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(_DATA_BLOB),
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(_DATA_BLOB),
        ]
        crypt32.CryptUnprotectData.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p

        buf = (ctypes.c_ubyte * len(raw_in)).from_buffer_copy(raw_in)
        in_blob = _DATA_BLOB(len(raw_in), buf)
        out_blob = _DATA_BLOB()
        if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
            return ""
        try:
            plain = bytes(out_blob.pbData[: out_blob.cbData])
            return plain.decode("utf-8", errors="ignore").strip()
        finally:
            if out_blob.pbData:
                kernel32.LocalFree(out_blob.pbData)
    except Exception:
        return ""


def _ha_config() -> tuple[str, str]:
    """
    Charge (url, token) Home Assistant sans jamais exposer le token en clair dans les logs.
    Ordre de priorité du jeton :
    1. Variable d'environnement JARVIS_HA_TOKEN
    2. Windows Credential Manager / DPAPI
    3. Fallback config.json (home_assistant.token)
    """
    cfg = _load_config_dict()
    ha = cfg.get("home_assistant", {})
    if not isinstance(ha, dict):
        ha = {}

    url = os.environ.get("JARVIS_HA_URL", "").strip().rstrip("/")
    if not url:
        url = str(ha.get("url", "")).strip().rstrip("/")

    if url.lower().startswith("http://"):
        logger.warning(
            "Connexion Home Assistant non chiffrée (HTTP) détectée (%s) : le jeton Bearer transite en clair. Privilégiez HTTPS.",
            url,
        )

    # 1. Variable d'environnement prioritaire
    token = os.environ.get("JARVIS_HA_TOKEN", "").strip()

    # 2. Windows Credential Manager / DPAPI
    if not token:
        token = _read_windows_credential(
            ("JarvisHomeAssistant", "JARVIS_HA_TOKEN", "Jarvis/home_assistant", "jarvis_home_assistant")
        )
    if not token:
        dpapi_val = str(ha.get("token_dpapi", "")).strip()
        raw_cfg_token = str(ha.get("token", "")).strip()
        if dpapi_val:
            token = _dpapi_unprotect_text(dpapi_val)
        elif raw_cfg_token.lower().startswith("dpapi:"):
            token = _dpapi_unprotect_text(raw_cfg_token[6:])
        elif DPAPI_TOKEN_PATH.exists():
            try:
                token = _dpapi_unprotect_text(DPAPI_TOKEN_PATH.read_text(encoding="utf-8-sig").strip())
            except Exception:
                token = ""

    # 3. Fallback config.json
    if not token:
        raw_cfg_token = str(ha.get("token", "")).strip()
        if not raw_cfg_token.lower().startswith("dpapi:"):
            token = raw_cfg_token

    return url, token


def _is_valid_ha_part(value: str) -> bool:
    return bool(value and "\n" not in value and "\r" not in value and _HA_PART_RE.fullmatch(value))


def _is_valid_entity_id(entity_id: str) -> bool:
    return bool(entity_id and "\n" not in entity_id and "\r" not in entity_id and _HA_ENTITY_ID_RE.fullmatch(entity_id))


def _is_safe_ha_endpoint(endpoint: str) -> bool:
    if not endpoint.startswith("/api/"):
        return False
    if any(bad in endpoint for bad in ("..", "\\", "\r", "\n", "?", "#", "@", "//")):
        return False
    return True


def _redact_secrets(value: Any, extra_secrets: tuple[str, ...] = ()) -> Any:
    """Masque récursivement codes PIN alarme, jetons et champs sensibles."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            k_low = str(k).strip().lower()
            if k_low in _SENSITIVE_KEYS:
                cleaned[k] = "***"
            else:
                cleaned[k] = _redact_secrets(v, extra_secrets=extra_secrets)
        return cleaned
    if isinstance(value, list):
        return [_redact_secrets(item, extra_secrets=extra_secrets) for item in value]
    if isinstance(value, tuple):
        return [_redact_secrets(item, extra_secrets=extra_secrets) for item in value]
    if isinstance(value, str):
        text = re.sub(r"(Bearer\s+)[^\s\"']+", r"\1***", value, flags=re.IGNORECASE)
        for sec in extra_secrets:
            if sec and len(sec) >= 2:
                text = text.replace(sec, "***")
        return text
    return value


def _extract_payload_secrets(payload: dict[str, Any] | None) -> tuple[str, ...]:
    if not isinstance(payload, dict):
        return ()
    found: list[str] = []
    for key in ("code", "pin", "alarm_code", "token", "password", "secret"):
        val = payload.get(key)
        if val is not None:
            s = str(val).strip()
            if s:
                found.append(s)
    return tuple(found)


def _ha_request(method: str, endpoint: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if not _is_safe_ha_endpoint(endpoint):
        return {"ok": False, "error": "Endpoint Home Assistant invalide ou non autorisé."}

    url, token = _ha_config()
    if not url or not token or token.startswith("PUT-YOUR-"):
        return {
            "ok": False,
            "error": (
                "Home Assistant n'est pas encore configuré. "
                "Définissez JARVIS_HA_TOKEN ou renseignez 'home_assistant.url' et 'home_assistant.token' dans E:\\JARVISPC\\config.json."
            ),
        }
    full_url = f"{url}{endpoint}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        full_url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method=method,
    )
    secrets_to_mask = (token,) + _extract_payload_secrets(payload)
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return {"ok": True, "data": json.loads(raw) if raw else {}}
    except urllib.error.HTTPError as exc:
        body = _redact_secrets(exc.read().decode("utf-8", errors="replace")[:250], extra_secrets=secrets_to_mask)
        return {"ok": False, "error": f"HTTP {exc.code} : {body}"}
    except Exception as exc:
        err_msg = _redact_secrets(str(exc), extra_secrets=secrets_to_mask)
        return {"ok": False, "error": f"Impossible de joindre Home Assistant ({url}) : {err_msg}"}


def _fold_text(text: Any) -> str:
    """Normalisation NFD (sans accents) + minuscules + espaces nettoyés."""
    if text is None:
        return ""
    decomposed = unicodedata.normalize("NFD", str(text))
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def _tokenize(text: Any, drop_stopwords: bool = True) -> list[str]:
    folded = _fold_text(text)
    raw = re.findall(r"[a-z0-9]+", folded)
    if drop_stopwords:
        filtered = [tok for tok in raw if tok not in _STOPWORDS and (len(tok) >= 2 or tok.isdigit())]
        return filtered or raw
    return raw


def _expand_token_aliases(token: str) -> set[str]:
    expanded = {token}
    for group in _SYNONYM_GROUPS:
        if token in group:
            expanded.update(group)
    return expanded


def _entity_domain(entity_id: str) -> str:
    return entity_id.split(".", 1)[0].lower() if "." in entity_id else ""


def _entity_object_id(entity_id: str) -> str:
    return entity_id.split(".", 1)[1].lower() if "." in entity_id else entity_id.lower()


def _friendly_name(st: dict[str, Any]) -> str:
    attrs = st.get("attributes") or {}
    name = attrs.get("friendly_name")
    return re.sub(r"\s+", " ", str(name)).strip() if name else str(st.get("entity_id", ""))


def _is_confirmed(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in {"true", "1", "yes", "oui"}
    return False


# ==============================================================================
# 1. CACHE EN MÉMOIRE (5 MINUTES) : /api/states & /api/services
# ==============================================================================
def _clear_local_cache() -> None:
    global _CACHE_TS, _CACHE_STATES, _SERVICES_CACHE_TS, _SERVICES_CACHE_DATA
    with _CACHE_LOCK:
        _CACHE_TS = 0.0
        _CACHE_STATES = []
        _SERVICES_CACHE_TS = 0.0
        _SERVICES_CACHE_DATA = []


def invalidate_ha_cache() -> None:
    """Invalide le cache /api/states et /api/services (y compris si le module est chargé sous 2 noms)."""
    _clear_local_cache()
    for mod_name in ("jarvis_plugin_home_assistant", "plugins.home_assistant"):
        mod = sys.modules.get(mod_name)
        if mod is not None and mod is not sys.modules.get(__name__):
            clear_fn = getattr(mod, "_clear_local_cache", None)
            if callable(clear_fn):
                try:
                    clear_fn()
                except Exception:
                    pass


def get_ha_entities_cached(force_refresh: bool = False) -> tuple[bool, list[dict[str, Any]], str]:
    """
    Récupère /api/states avec cache en mémoire TTL 300s.
    Retourne (ok, states, error).
    """
    global _CACHE_TS, _CACHE_STATES
    now = time.monotonic()
    if not force_refresh:
        with _CACHE_LOCK:
            if _CACHE_STATES and (now - _CACHE_TS) < _CACHE_TTL_SECONDS:
                return True, list(_CACHE_STATES), ""

    res = _ha_request("GET", "/api/states")
    if not res.get("ok"):
        return False, [], str(res.get("error", "Erreur inconnue Home Assistant"))

    data = res.get("data")
    if not isinstance(data, list):
        return False, [], "Réponse Home Assistant invalide (/api/states n'a pas renvoyé une liste)."

    states = [s for s in data if isinstance(s, dict) and s.get("entity_id")]
    with _CACHE_LOCK:
        _CACHE_TS = time.monotonic()
        _CACHE_STATES = states
    return True, list(states), ""


def get_ha_services_cached(force_refresh: bool = False) -> tuple[bool, list[dict[str, Any]], str]:
    """
    Récupère /api/services avec cache en mémoire TTL 300s.
    Retourne (ok, services_by_domain, error).
    """
    global _SERVICES_CACHE_TS, _SERVICES_CACHE_DATA
    now = time.monotonic()
    if not force_refresh:
        with _CACHE_LOCK:
            if _SERVICES_CACHE_DATA and (now - _SERVICES_CACHE_TS) < _CACHE_TTL_SECONDS:
                return True, list(_SERVICES_CACHE_DATA), ""

    res = _ha_request("GET", "/api/services")
    if not res.get("ok"):
        return False, [], str(res.get("error", "Erreur inconnue Home Assistant"))

    data = res.get("data")
    if not isinstance(data, list):
        return False, [], "Réponse Home Assistant invalide (/api/services n'a pas renvoyé une liste)."

    services = [item for item in data if isinstance(item, dict) and item.get("domain")]
    with _CACHE_LOCK:
        _SERVICES_CACHE_TS = time.monotonic()
        _SERVICES_CACHE_DATA = services
    return True, list(services), ""


def _configured_notify_allowlist() -> list[str] | None:
    """Retourne l'allowlist normalisée home_assistant.notify_targets si configurée, sinon None."""
    cfg = _load_config_dict()
    ha = cfg.get("home_assistant", {})
    if not isinstance(ha, dict):
        return None
    raw_list = ha.get("notify_targets")
    if not isinstance(raw_list, list) or not raw_list:
        return None
    normalized: list[str] = []
    for item in raw_list:
        s = str(item or "").strip().lower()
        if not s:
            continue
        if not s.startswith("notify."):
            s = f"notify.{s}"
        svc = s[7:]
        if _is_valid_ha_part(svc) and s not in normalized:
            normalized.append(s)
    return normalized or None


def _configured_default_notify_target() -> str | None:
    """Retourne la cible par défaut normalisée home_assistant.default_notify_target si configurée."""
    cfg = _load_config_dict()
    ha = cfg.get("home_assistant", {})
    if not isinstance(ha, dict):
        return None
    raw = str(ha.get("default_notify_target") or "").strip().lower()
    if not raw:
        return None
    if not raw.startswith("notify."):
        raw = f"notify.{raw}"
    svc = raw[7:]
    return raw if _is_valid_ha_part(svc) else None


def get_ha_notify_targets(force_refresh: bool = False) -> list[str]:
    """
    Découvre les cibles notify.* via GET /api/services (mobile_app_* en priorité),
    filtrées par home_assistant.notify_targets si configuré.
    """
    allowlist = _configured_notify_allowlist()
    ok, services_data, _ = get_ha_services_cached(force_refresh=force_refresh)
    discovered: list[str] = []
    if ok:
        for entry in services_data:
            if str(entry.get("domain", "")).strip().lower() != "notify":
                continue
            svcs = entry.get("services")
            if isinstance(svcs, dict):
                for svc_name in svcs.keys():
                    svc = str(svc_name).strip().lower()
                    if _is_valid_ha_part(svc):
                        discovered.append(f"notify.{svc}")

    if allowlist is not None:
        if discovered:
            discovered_set = set(discovered)
            targets = [t for t in allowlist if t in discovered_set]
        else:
            targets = list(allowlist)
    else:
        targets = sorted(set(discovered))

    def _notify_sort_key(t: str) -> tuple[int, str]:
        if t.startswith("notify.mobile_app_"):
            return (0, t)
        if t == "notify.persistent_notification":
            return (2, t)
        return (1, t)

    return sorted(set(targets), key=_notify_sort_key)


# ==============================================================================
# 4. GARDE-FOU DE SÉCURITÉ CRITIQUE & CONFIRMATION SERVEUR (TTL 90s)
# ==============================================================================
_CRITICAL_COVER_KEYWORDS: tuple[str, ...] = ("portail", "garage", "gate", "barriere", "barrier")


def is_critical_entity(
    entity_id: str,
    domain: str = "",
    service: str = "",
    service_data: dict[str, Any] | None = None,
    state_attrs: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """
    Détermine si une entité ou un appel de service HA est critique et exige une confirmation explicite.
    Retourne (is_critical, reason).
    """
    eid = (entity_id or "").strip().lower()
    dom = (domain or "").strip().lower()
    svc = (service or "").strip().lower()
    if not dom and "." in eid:
        dom = _entity_domain(eid)
    obj = _entity_object_id(eid) if eid else ""

    # Ciblage global ou large (area_id, device_id, floor_id, label_id, entity_id == "all")
    if eid == "all":
        return True, "ciblage global (entity_id='all')"
    if isinstance(service_data, dict):
        sd_eid = service_data.get("entity_id")
        if isinstance(sd_eid, str) and sd_eid.strip().lower() == "all":
            return True, "ciblage global (entity_id='all')"
        if isinstance(sd_eid, (list, tuple, set)) and any(str(x).strip().lower() == "all" for x in sd_eid):
            return True, "ciblage global (entity_id='all')"
        broad_scopes = [
            key
            for key in ("area_id", "device_id", "floor_id", "label_id")
            if service_data.get(key) not in (None, "", [], {})
        ]
        if broad_scopes:
            return True, f"ciblage large ({', '.join(broad_scopes)})"

    # Arrêt / redémarrage global Home Assistant
    if dom == "homeassistant" and svc in {"stop", "restart"}:
        return True, "arrêt/redémarrage du serveur Home Assistant"

    # Administration système / commandes shell / commandes REST / purge historique
    if dom == "hassio":
        return True, "administration système Home Assistant (hassio)"
    if dom == "shell_command":
        return True, "exécution de commande shell système (shell_command)"
    if dom == "rest_command":
        return True, "exécution de commande REST (rest_command)"
    if (dom == "recorder" and svc in {"purge", "purge_entities"}) or eid == "recorder.purge":
        return True, "purge de la base historique Home Assistant (recorder.purge)"

    # Alarme Ajax, serrures et sirènes
    if dom == "alarm_control_panel" or eid.startswith("alarm_control_panel."):
        return True, "alarme Ajax"
    if dom == "lock" or eid.startswith("lock."):
        return True, "serrure connectée (lock)"
    if dom == "siren" or eid.startswith("siren."):
        return True, "sirène d'alarme (siren)"

    # Cover portail / garage
    if dom == "cover" or eid.startswith("cover."):
        dc = str((state_attrs or {}).get("device_class", "")).strip().lower()
        fname_folded = _fold_text((state_attrs or {}).get("friendly_name", ""))
        obj_folded = _fold_text(obj.replace("_", " "))
        if dc in {"garage", "gate"} or any(
            kw in obj_folded or kw in fname_folded for kw in _CRITICAL_COVER_KEYWORDS
        ):
            return True, "portail / porte de garage"

    # Four NEFF (switch, button, select, number)
    if dom in {"switch", "button", "select", "number"} and (
        obj.startswith("four_") or "four_neff" in obj
    ):
        return True, "four NEFF"

    # Scripts d'extinction / redémarrage du serveur HA (entity_id ou appel direct script/<name>)
    if eid in {"script.eteindre_serveur", "script.redemarrer_serveur"} or (
        dom == "script"
        and (
            obj in {"eteindre_serveur", "redemarrer_serveur"}
            or svc in {"eteindre_serveur", "redemarrer_serveur"}
        )
    ):
        return True, "extinction/redémarrage du serveur Home Assistant"

    # Extinction / redémarrage / veille / verrouillage PC
    if dom == "switch" and any(kw in obj for kw in ("shutdown", "restart", "sleep", "lock")):
        return True, "extinction/redémarrage/veille/verrouillage PC"

    # Modification des automatisations d'alarme Ajax
    if dom == "automation" and obj.startswith("ajax_"):
        return True, "modification d'une automatisation d'alarme Ajax"

    return False, ""


def _canonical_action_key(kind: str, domain: str, service: str, payload: dict[str, Any] | None = None) -> str:
    sanitized = _redact_secrets(payload or {})
    if isinstance(sanitized, dict):
        sanitized = {k: v for k, v in sanitized.items() if str(k).lower() not in _SENSITIVE_KEYS}
    raw = json.dumps(
        {"k": kind, "d": domain.lower(), "s": service.lower(), "p": sanitized},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return raw


def _purge_expired_confirmations_locked(now: float) -> None:
    expired = [k for k, v in _PENDING_CONFIRMATIONS.items() if float(v.get("expires_at", 0.0)) <= now]
    for k in expired:
        _PENDING_CONFIRMATIONS.pop(k, None)
    if len(_PENDING_CONFIRMATIONS) > 100:
        oldest = sorted(_PENDING_CONFIRMATIONS.items(), key=lambda item: float(item[1].get("expires_at", 0.0)))
        for k, _ in oldest[: len(_PENDING_CONFIRMATIONS) - 100]:
            _PENDING_CONFIRMATIONS.pop(k, None)


def _issue_confirmation_code(action_key: str) -> str:
    now = time.monotonic()
    with _CONFIRM_LOCK:
        _purge_expired_confirmations_locked(now)
        code = secrets.token_hex(3).upper()
        while code in _PENDING_CONFIRMATIONS:
            code = secrets.token_hex(3).upper()
        _PENDING_CONFIRMATIONS[code] = {
            "action_key": action_key,
            "expires_at": now + _CONFIRM_TTL_SECONDS,
        }
        return code


def _verify_confirmation_code(action_key: str, code: str, consume: bool = True) -> bool:
    norm_code = (code or "").strip().upper()
    if not norm_code:
        return False
    now = time.monotonic()
    with _CONFIRM_LOCK:
        _purge_expired_confirmations_locked(now)
        entry = _PENDING_CONFIRMATIONS.get(norm_code)
        if not entry:
            return False
        if float(entry.get("expires_at", 0.0)) <= now:
            _PENDING_CONFIRMATIONS.pop(norm_code, None)
            return False
        if entry.get("action_key") != action_key:
            return False
        if consume:
            _PENDING_CONFIRMATIONS.pop(norm_code, None)
        return True


def _blocked_critical_response(
    entity_id: str,
    reason: str,
    action_key: str = "",
    detail_msg: str = "",
) -> dict[str, Any]:
    key = action_key or _canonical_action_key("generic", "", "", {"entity_id": entity_id})
    code = _issue_confirmation_code(key)
    prefix = f"{detail_msg} " if detail_msg else ""
    return {
        "ok": False,
        "needs_confirmation": True,
        "confirmation_code": code,
        "expires_in_seconds": int(_CONFIRM_TTL_SECONDS),
        "entity_id": entity_id,
        "reason": reason,
        "error": (
            f"Action critique ({reason}) bloquée par sécurité. {prefix}"
            f"Demandez confirmation explicite à Monsieur puis relancez avec confirm=true et confirmation_code='{code}' (valide 90s)."
        ),
    }


# ==============================================================================
# 2. CATALOGUE COMPACT POUR LE PROMPT SYSTÈME
# ==============================================================================
def _catalog_sort_key(st: dict[str, Any]) -> tuple[int, str]:
    state = str(st.get("state", "")).lower()
    eid = str(st.get("entity_id", "")).lower()
    # Priorise les entités actives/connues avant 'unknown' et 'unavailable'
    if state in {"on", "off", "idle", "playing", "paused", "standby", "home", "armed_away", "armed_home", "disarmed"}:
        rank = 0
    elif state == "unknown":
        rank = 1
    else:
        rank = 2
    return (rank, eid)


def get_ha_compact_catalog() -> str:
    """
    Construit un catalogue compact (<= ~2200 caractères) des appareils contrôlables HA
    pour injection dans le prompt système de server.py.
    Retourne "" silencieusement si HA est inaccessible ou non configuré.
    """
    try:
        ok, states, _ = get_ha_entities_cached(force_refresh=False)
        if not ok or not states:
            return ""

        grouped: dict[str, list[dict[str, Any]]] = {dom: [] for dom in CATALOG_DOMAINS}
        for st in states:
            eid = str(st.get("entity_id", ""))
            dom = _entity_domain(eid)
            if dom not in grouped:
                continue
            state_low = str(st.get("state", "")).strip().lower()
            if state_low == "unavailable" and dom not in CATALOG_ALWAYS_VISIBLE_DOMAINS:
                continue
            if dom == "switch" and state_low == "unknown":
                continue
            if dom == "button" and "set_system_date_and_time" in eid.lower():
                continue
            grouped[dom].append(st)

        # Prépare le bloc compact [Notifications] s'il y a des cibles découvertes
        notify_lines: list[str] = []
        notify_chars = 0
        try:
            notify_targets = get_ha_notify_targets(force_refresh=False)
            if notify_targets:
                shown = notify_targets[:4]
                suffix = f" (+{len(notify_targets) - 4})" if len(notify_targets) > 4 else ""
                notify_lines = ["[Notifications]", f"- {', '.join(shown)}{suffix}"]
                notify_chars = sum(len(ln) + 1 for ln in notify_lines)
        except Exception:
            notify_lines = []
            notify_chars = 0

        # Fusionne button et input_button dans une même section logique
        lines: list[str] = []
        used_chars = 0
        seen_headers: set[str] = set()
        truncated = False

        truncation_note = "… (utilisez ha_search_devices pour le reste)"
        max_body_chars = _MAX_CATALOG_CHARS - len(truncation_note) - 1 - notify_chars

        for dom in CATALOG_DOMAINS:
            entries = sorted(grouped[dom], key=_catalog_sort_key)
            if not entries:
                continue
            header_label = CATALOG_SECTION_LABELS.get(dom, dom)
            header_line = f"[{header_label}]"
            pending_header = header_line if header_label not in seen_headers else None

            for st in entries:
                eid = str(st.get("entity_id", ""))
                fname = _friendly_name(st)
                state = str(st.get("state", ""))
                is_crit, _ = is_critical_entity(eid, dom, state_attrs=st.get("attributes"))
                state_badge = f"{state} | CRITIQUE" if is_crit else state
                item_line = f"- {eid} ({fname}) [{state_badge}]"
                add_lines = [pending_header, item_line] if pending_header else [item_line]
                add_len = sum(len(ln) + 1 for ln in add_lines)
                if used_chars + add_len > max_body_chars:
                    truncated = True
                    break
                if pending_header:
                    lines.append(pending_header)
                    seen_headers.add(header_label)
                    pending_header = None
                lines.append(item_line)
                used_chars += add_len
            if truncated:
                break

        if notify_lines:
            lines.extend(notify_lines)
        if truncated:
            lines.append(truncation_note)
        return "\n".join(lines)
    except Exception:
        return ""


# ==============================================================================
# 3. TABLEAU DE BORD /maison
# ==============================================================================
def _format_weather_line(st: dict[str, Any]) -> str:
    attrs = st.get("attributes") or {}
    fname = _friendly_name(st)
    cond_raw = str(st.get("state", "")).strip()
    cond_fr = _WEATHER_FR.get(cond_raw.lower(), cond_raw)
    details: list[str] = []
    temp = attrs.get("temperature")
    if temp is not None:
        unit = attrs.get("temperature_unit", "°C")
        details.append(f"{temp} {unit}")
    hum = attrs.get("humidity")
    if hum is not None:
        details.append(f"humidité {hum}%")
    wind = attrs.get("wind_speed")
    if wind is not None:
        w_unit = attrs.get("wind_speed_unit", "km/h")
        details.append(f"vent {wind} {w_unit}")
    extra = f" ({', '.join(details)})" if details else ""
    return f"- **{fname}** : {cond_fr}{extra}"


_PRINTER_MARKERS: tuple[str, ...] = (
    "imprimante",
    "printer",
    "impri3d",
    "officejet",
    "bambu",
    "octoprint",
    "klipper",
    "prusa",
    "creality",
    "anycubic",
    "ender",
    "toner",
    "cartouche",
    "cartridge",
    "ink",
    "encre",
    "nozzle",
    "hotend",
    "heatbed",
    "buse",
)


def _is_printer_entity(st: dict[str, Any]) -> bool:
    eid = str(st.get("entity_id", ""))
    folded = _fold_text(f"{eid} {_friendly_name(st)}")
    tokens = set(_tokenize(folded, drop_stopwords=False))
    if tokens & {"hp", "epson", "canon", "brother", "xerox", "ink", "encre", "toner"}:
        return True
    return any(marker in folded for marker in _PRINTER_MARKERS)


def _build_printer_lines(states: list[dict[str, Any]]) -> list[str]:
    """Regroupe les capteurs/entités imprimantes 2D et 3D par Encre/Toner, État et Températures."""
    ink_items: list[str] = []
    state_items: list[str] = []
    temp_items: list[str] = []
    unavail_count = 0

    for st in sorted(states, key=lambda s: str(s.get("entity_id", ""))):
        eid = str(st.get("entity_id", ""))
        dom = _entity_domain(eid)
        if dom not in {"sensor", "binary_sensor"}:
            continue
        if not _is_printer_entity(st):
            continue
        state_val = str(st.get("state", "")).strip()
        if state_val.lower() in {"unavailable", "unknown", ""}:
            unavail_count += 1
            continue
        attrs = st.get("attributes") or {}
        dc = str(attrs.get("device_class", "")).lower()
        unit = str(attrs.get("unit_of_measurement", "")).strip()
        fname = _friendly_name(st)
        folded = _fold_text(f"{eid} {fname}")
        val_str = f"{state_val} {unit}".strip()

        if any(kw in folded for kw in ("ink", "encre", "toner", "cartouche", "cartridge")):
            ink_items.append(f"{fname} : `{val_str}`")
        elif dc == "temperature" or any(kw in folded for kw in ("temp", "nozzle", "hotend", "bed", "buse", "plateau")):
            temp_items.append(f"{fname} : `{val_str}`")
        else:
            state_items.append(f"{fname} : `{val_str}`")

    lines: list[str] = []
    if state_items:
        lines.append("- **État** : " + " | ".join(state_items[:8]))
    if ink_items:
        lines.append("- **Encre / Toner** : " + " | ".join(ink_items[:8]))
    if temp_items:
        lines.append("- **Températures** : " + " | ".join(temp_items[:8]))
    if unavail_count and not lines:
        lines.append(f"- *({unavail_count} capteur(s) imprimante hors-ligne)*")
    elif unavail_count:
        lines.append(f"- *({unavail_count} capteur(s) imprimante indisponible(s))*")
    return lines


def _select_key_sensors(
    states: list[dict[str, Any]],
    limit: int = 10,
    exclude_printers: bool = False,
) -> list[dict[str, Any]]:
    candidates: list[tuple[int, str, dict[str, Any]]] = []
    for st in states:
        eid = str(st.get("entity_id", ""))
        dom = _entity_domain(eid)
        if dom not in {"sensor", "binary_sensor"}:
            continue
        if exclude_printers and _is_printer_entity(st):
            continue
        state_val = str(st.get("state", "")).strip()
        if state_val.lower() in {"unavailable", "unknown", ""}:
            continue
        attrs = st.get("attributes") or {}
        dc = str(attrs.get("device_class", "")).lower()
        folded = _fold_text(f"{eid} {_friendly_name(st)}")

        priority: int | None = None
        if "ink" in folded or "encre" in folded or "toner" in folded:
            priority = 1
        elif dc == "temperature" or "temperature" in folded:
            priority = 2
        elif dc in {"humidity", "moisture"} or "humidit" in folded:
            priority = 3
        elif dc == "battery" or ("batter" in folded and dc != "enum" and "battery_state" not in eid.lower()):
            priority = 4

        if priority is not None:
            candidates.append((priority, eid, st))

    candidates.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in candidates[:limit]]


def format_maison_status() -> str:
    """
    Formate un résumé Markdown français complet et lisible de la maison
    pour la commande slash /maison (rafraîchissement forcé).
    """
    ok, states, err = get_ha_entities_cached(force_refresh=True)
    if not ok:
        return f"Home Assistant indisponible : {err}"

    alarm_cams: list[str] = []
    alarm_unavail = 0
    media_lines: list[str] = []
    script_lines: list[str] = []
    device_lines: list[str] = []
    device_unavail = 0
    weather_lines: list[str] = []

    for st in sorted(states, key=_catalog_sort_key):
        eid = str(st.get("entity_id", ""))
        dom = _entity_domain(eid)
        fname = _friendly_name(st)
        state = str(st.get("state", ""))
        state_low = state.lower()
        attrs = st.get("attributes") or {}

        # 1. Alarme & Caméras
        if dom in {"alarm_control_panel", "camera"}:
            alarm_cams.append(f"- **{fname}** (`{eid}`) : `{state}`")
        elif dom == "automation" and _entity_object_id(eid).startswith("ajax_"):
            if state_low == "unavailable":
                alarm_unavail += 1
            else:
                alarm_cams.append(f"- **{fname}** (`{eid}`) : `{state}`")

        # 2. TV, Audio & Réveil
        elif dom in {"media_player", "remote"}:
            extra_parts: list[str] = []
            if attrs.get("media_title"):
                extra_parts.append(str(attrs["media_title"]))
            if attrs.get("source"):
                extra_parts.append(f"source : {attrs['source']}")
            vol = attrs.get("volume_level")
            if isinstance(vol, (int, float)):
                extra_parts.append(f"vol {int(round(vol * 100))}%")
            extra = f" — {', '.join(extra_parts)}" if extra_parts else ""
            media_lines.append(f"- **{fname}** (`{eid}`) : `{state}`{extra}")

        # 3. Scripts rapides
        elif dom == "script":
            script_lines.append(f"- **{fname}** (`{eid}`)")

        # 4. Appareils, Prises, Lumières, Clim, Volets, Ventilateurs & PC
        elif dom in {"switch", "button", "input_button", "light", "climate", "cover", "fan"}:
            if state_low == "unavailable":
                device_unavail += 1
                continue
            # Évite d'encombrer avec les boutons techniques date/heure des caméras
            if dom == "button" and "set_system_date_and_time" in eid.lower():
                continue
            device_lines.append(f"- **{fname}** (`{eid}`) : `{state}`")

        # 5. Météo
        elif dom == "weather":
            weather_lines.append(_format_weather_line(st))

    if alarm_unavail:
        alarm_cams.append(f"- *({alarm_unavail} automatisation(s) Ajax indisponible(s))*")
    if device_unavail:
        device_lines.append(f"- *({device_unavail} appareil(s) hors-ligne / indisponible(s))*")

    # Imprimantes 2D / 3D (regroupement encre/toner/état/températures)
    printer_lines = _build_printer_lines(states)

    # Cibles de notifications découvertes via /api/services
    notify_targets = get_ha_notify_targets(force_refresh=True)
    notify_lines = [f"- `{t}`" for t in notify_targets]

    # Capteurs clés (jusqu'à 10, hors capteurs déjà regroupés dans Imprimantes)
    sensor_lines: list[str] = []
    for st in _select_key_sensors(states, limit=10, exclude_printers=True):
        eid = str(st.get("entity_id", ""))
        fname = _friendly_name(st)
        state = str(st.get("state", ""))
        unit = str((st.get("attributes") or {}).get("unit_of_measurement", "")).strip()
        val_str = f"{state} {unit}".strip()
        sensor_lines.append(f"- **{fname}** : `{val_str}`")

    sections: list[str] = [f"### Maison — État Home Assistant ({len(states)} entités)"]

    sections.append("**Alarme & Caméras**\n" + ("\n".join(alarm_cams) if alarm_cams else "- Aucun équipement détecté."))
    sections.append("**TV, Audio & Réveil**\n" + ("\n".join(media_lines) if media_lines else "- Aucun lecteur média détecté."))
    sections.append("**Scripts rapides**\n" + ("\n".join(script_lines) if script_lines else "- Aucun script détecté."))
    sections.append("**Appareils, Prises & PC**\n" + ("\n".join(device_lines) if device_lines else "- Aucun appareil actif détecté."))
    if printer_lines:
        sections.append("**Imprimantes 2D / 3D**\n" + "\n".join(printer_lines))
    sections.append(
        "**Notifications téléphone**\n"
        + ("\n".join(notify_lines) if notify_lines else "- Aucune cible `notify.*` découverte.")
    )

    meteo_block = weather_lines + sensor_lines
    sections.append(
        "**Météo & Capteurs clés**\n"
        + ("\n".join(meteo_block) if meteo_block else "- Aucun capteur météo/clé disponible.")
    )

    return "\n\n".join(sections)


# ==============================================================================
# 5. LISTE DES APPAREILS (PRIORITÉ AUX APPAREILS CONTRÔLABLES)
# ==============================================================================
def ha_list_devices(args: dict[str, Any]) -> dict[str, Any]:
    domain_filter = str(args.get("domain", "")).strip().lower()
    force_refresh = bool(args.get("force_refresh", False))
    ok, states, err = get_ha_entities_cached(force_refresh=force_refresh)
    if not ok:
        return {"ok": False, "error": err}

    domain_counts = dict(sorted(Counter(_entity_domain(str(s.get("entity_id", ""))) for s in states).items()))

    if domain_filter:
        matched = [s for s in states if _entity_domain(str(s.get("entity_id", ""))) == domain_filter]
        matched.sort(key=_catalog_sort_key)
        devices = [
            {
                "entity_id": str(s.get("entity_id", "")),
                "name": _friendly_name(s),
                "domain": domain_filter,
                "state": str(s.get("state", "")),
            }
            for s in matched[:120]
        ]
        return {
            "ok": True,
            "domain": domain_filter,
            "count": len(matched),
            "returned": len(devices),
            "total_entities": len(states),
            "domain_counts": domain_counts,
            "devices": devices,
        }

    # Sans filtre : priorité absolue aux domaines contrôlables + weather/todo, puis le reste
    priority_index = {dom: idx for idx, dom in enumerate(PRIORITY_LIST_DOMAINS)}

    def _list_sort_key(st: dict[str, Any]) -> tuple[int, int, str]:
        eid = str(st.get("entity_id", ""))
        dom = _entity_domain(eid)
        dom_rank = priority_index.get(dom, len(PRIORITY_LIST_DOMAINS) + (0 if dom in {"select", "number"} else 1))
        state_rank, eid_low = _catalog_sort_key(st)
        return (dom_rank, state_rank, eid_low)

    ordered = sorted(states, key=_list_sort_key)
    limit = 100
    devices = [
        {
            "entity_id": str(s.get("entity_id", "")),
            "name": _friendly_name(s),
            "domain": _entity_domain(str(s.get("entity_id", ""))),
            "state": str(s.get("state", "")),
        }
        for s in ordered[:limit]
    ]
    return {
        "ok": True,
        "count": len(states),
        "returned": len(devices),
        "domain_counts": domain_counts,
        "devices": devices,
    }


_ha_list_devices = ha_list_devices


# ==============================================================================
# 6. RECHERCHE FLOUE ACCENT-INSENSIBLE + ALIAS FRANÇAIS
# ==============================================================================
def _build_query_concepts(query: str) -> list[tuple[str, set[str]]]:
    q_folded = _fold_text(query)
    raw_tokens = _tokenize(query, drop_stopwords=True)
    concepts: list[tuple[str, set[str]]] = []
    consumed_words: set[str] = set()

    for phrase, aliases in _PHRASE_ALIASES.items():
        if phrase in q_folded:
            expanded = set(aliases)
            for p_tok in _tokenize(phrase, drop_stopwords=True):
                expanded.update(_expand_token_aliases(p_tok))
                consumed_words.add(p_tok)
            concepts.append((phrase, expanded))

    seen: set[str] = set()
    for tok in raw_tokens:
        if tok in consumed_words or tok in seen:
            continue
        seen.add(tok)
        concepts.append((tok, _expand_token_aliases(tok)))

    return concepts


def _score_entity(
    st: dict[str, Any],
    query: str,
    concepts: list[tuple[str, set[str]]],
    q_folded: str,
    action_hint: str = "",
) -> tuple[float, bool]:
    """
    Calcule le score de pertinence d'une entité HA par rapport à une requête.
    Retourne (score, is_exact_match).
    """
    eid = str(st.get("entity_id", ""))
    dom = _entity_domain(eid)
    obj = _entity_object_id(eid)
    fname = _friendly_name(st)
    state_low = str(st.get("state", "")).strip().lower()
    attrs = st.get("attributes") or {}
    dc = str(attrs.get("device_class", "")).lower()

    eid_folded = _fold_text(eid)
    obj_folded = _fold_text(obj.replace("_", " "))
    fname_folded = _fold_text(fname)
    haystack = f"{fname_folded} {obj_folded} {dom} {dc}"
    entity_tokens = set(_tokenize(f"{fname} {obj} {dom} {dc}", drop_stopwords=True))
    if dom == "alarm_control_panel":
        entity_tokens.update({"alarme", "alarm", "ajax"})
    fname_tokens = set(_tokenize(fname, drop_stopwords=True))

    score = 0.0
    is_exact = False

    if q_folded == eid_folded:
        return 300.0, True
    if q_folded == fname_folded or q_folded == obj_folded:
        score += 140.0
        is_exact = True
    elif len(q_folded) >= 3 and (q_folded in fname_folded or q_folded in obj_folded):
        score += 40.0

    if not concepts:
        return (score, is_exact)

    total_match = 0.0
    matched_concepts = 0
    direct_hits = 0

    for base_term, aliases in concepts:
        best = 0.0
        # 1. Correspondance directe
        if " " in base_term:
            if base_term in haystack:
                best = 1.0
                direct_hits += 1
        elif base_term in entity_tokens:
            best = 1.0
            direct_hits += 1
        elif len(base_term) >= 3 and any(
            et.startswith(base_term) or (len(et) >= 3 and base_term.startswith(et))
            for et in entity_tokens
        ):
            best = 0.85

        # 2. Alias / synonymes français
        if best < 0.80:
            for syn in aliases:
                if syn == base_term:
                    continue
                if " " in syn:
                    if syn in haystack:
                        best = max(best, 0.82)
                        break
                elif syn in entity_tokens:
                    best = max(best, 0.80)
                    break
                elif len(syn) >= 4 and any(et.startswith(syn) for et in entity_tokens):
                    best = max(best, 0.72)

        # 3. Tolérance fautes de frappe légères (difflib)
        if best == 0.0 and len(base_term) >= 4 and " " not in base_term:
            best_ratio = 0.0
            for et in entity_tokens:
                if len(et) < 4:
                    continue
                ratio = difflib.SequenceMatcher(None, base_term, et).ratio()
                if ratio > best_ratio:
                    best_ratio = ratio
            if best_ratio >= 0.80:
                best = 0.65 * best_ratio

        if best > 0.0:
            matched_concepts += 1
            total_match += best

    if matched_concepts == 0 and score == 0.0:
        return 0.0, False

    coverage = total_match / len(concepts)
    score += coverage * 80.0

    # Bonus si TOUS les concepts de la requête sont satisfaits
    if matched_concepts == len(concepts):
        score += 20.0

    # Bonus de précision (moins de mots parasites dans l'entité)
    denom = max(len(fname_tokens), len(entity_tokens) - 1, 1)
    precision = min(matched_concepts / denom, 1.0)
    score += precision * 18.0

    # Bonus légère préférence correspondances directes vs alias
    score += direct_hits * 2.5

    # Boost domaines contrôlables par rapport aux capteurs bruts
    score += DOMAIN_SEARCH_BOOST.get(dom, -4.0)

    # Bonus d'intention explicite de domaine (ex: 'alarme' -> alarm_control_panel, 'caméra' -> camera)
    q_tok_set = set(_tokenize(query, drop_stopwords=True))
    if dom == "alarm_control_panel" and (q_tok_set & {"alarme", "alarm", "ajax"}):
        score += 24.0
    if dom == "camera" and (q_tok_set & {"camera", "cam", "cameras"}) and not (q_tok_set & {"reveil", "enregistrer", "afficher"}):
        score += 10.0

    # Boost alimentation principale pour un appareil (ex: "four neff" -> switch.four_alimentation)
    if dom == "switch" and ("alimentation" in entity_tokens or "power" in entity_tokens):
        if not (q_tok_set & _POWER_SUBFEATURE_QUALIFIERS):
            score += 9.0

    # Bonus léger pour media_player avec device_class == tv quand la requête parle de TV
    if dom == "media_player" and dc == "tv" and (q_tok_set & {"tv", "tele", "televiseur", "television"}):
        score += 4.0

    # Ajustement contextuel selon l'action demandée (pour ha_control)
    act = _fold_text(action_hint).replace(" ", "_")
    if act:
        if act in {"run", "lancer", "lance", "executer", "execute", "start"} and dom == "script":
            score += 8.0
        elif act in {"press", "appuyer"} and dom in {"button", "input_button"}:
            score += 8.0
        elif act in {"on", "turn_on", "off", "turn_off", "toggle", "allume", "allumer", "eteins", "eteindre"}:
            if dom in {"switch", "light", "media_player", "remote", "climate", "fan", "input_boolean", "automation"}:
                score += 6.0
            elif dom in {"button", "select", "number"}:
                score -= 6.0
            # Évite qu'un script "allumer_*" gagne sur une commande "off"
            if act in {"off", "turn_off", "eteins", "eteindre"} and dom == "script" and obj.startswith("allumer_"):
                score -= 25.0
        elif act in _LAUNCH_APP_ACTIONS:
            if dom == "remote":
                score += 20.0
        elif act in {"play", "pause", "stop", "volume_up", "volume_down", "volume_mute", "volume_set", "media_play", "media_pause", "media_stop", "select_source", "play_media", "media_next_track", "media_previous_track", "next", "previous"}:
            if dom == "media_player":
                score += 12.0
        elif act in {"set_temperature", "set_hvac_mode", "set_fan_mode", "set_preset_mode"}:
            if dom == "climate":
                score += 12.0
        elif act in {"open", "open_cover", "close", "close_cover", "stop_cover", "set_cover_position"}:
            if dom == "cover":
                score += 10.0
        elif act in {"set_percentage"}:
            if dom == "fan":
                score += 10.0
        elif act in {"rgb_color", "color_temp_kelvin", "brightness"}:
            if dom == "light":
                score += 10.0

    # Pénalité disponibilité (plus douce sur les domaines majeurs qui peuvent être hors tension)
    if state_low == "unavailable":
        score -= 3.0 if dom in CATALOG_ALWAYS_VISIBLE_DOMAINS else 10.0
    elif state_low == "unknown" and dom == "switch":
        score -= 4.0

    return round(score, 2), is_exact


def _rank_entities(
    states: list[dict[str, Any]],
    query: str,
    domain_filter: str = "",
    only_controllable: bool = False,
    action_hint: str = "",
) -> list[dict[str, Any]]:
    q_folded = _fold_text(query)
    concepts = _build_query_concepts(query)
    dom_filter = (domain_filter or "").strip().lower()
    ranked: list[dict[str, Any]] = []

    for st in states:
        eid = str(st.get("entity_id", ""))
        dom = _entity_domain(eid)
        if dom_filter and dom != dom_filter:
            continue
        if only_controllable and dom not in CONTROLLABLE_DOMAINS:
            continue
        score, is_exact = _score_entity(st, query, concepts, q_folded, action_hint=action_hint)
        if score <= 0.0:
            continue
        critical, crit_reason = is_critical_entity(eid, dom, state_attrs=st.get("attributes"))
        ranked.append(
            {
                "entity_id": eid,
                "name": _friendly_name(st),
                "domain": dom,
                "state": str(st.get("state", "")),
                "score": score,
                "exact": is_exact,
                "critical": critical,
                "critical_reason": crit_reason,
                "_raw": st,
            }
        )

    ranked.sort(key=lambda item: (-item["score"], item["entity_id"]))
    return ranked


def ha_search_devices(args: dict[str, Any]) -> dict[str, Any]:
    """
    Recherche floue sans accent et insensible à la casse dans toutes les entités HA
    (avec synonymes français). Retourne les 15 meilleurs résultats.
    """
    query = str(args.get("query", "")).strip()
    domain_filter = str(args.get("domain", "")).strip().lower()
    if not query:
        return {"ok": False, "error": "Paramètre 'query' requis (ex: 'france info', 'télé salon', 'four neff')."}

    ok, states, err = get_ha_entities_cached(force_refresh=bool(args.get("force_refresh", False)))
    if not ok:
        return {"ok": False, "error": err}

    ranked = _rank_entities(states, query, domain_filter=domain_filter, only_controllable=False)
    top = [
        {
            "entity_id": item["entity_id"],
            "name": item["name"],
            "domain": item["domain"],
            "state": item["state"],
            "score": item["score"],
            "critical": item["critical"],
        }
        for item in ranked[:15]
    ]
    return {
        "ok": True,
        "query": query,
        "domain": domain_filter or None,
        "count": len(ranked),
        "matches": top,
    }


_ha_search_devices = ha_search_devices


# ==============================================================================
# 7. CONTRÔLE INTELLIGENT HA (ha_control)
# ==============================================================================
_DEFAULT_TV_MEDIA_PLAYER = "media_player.televiseur_du_salon_2"
_DEFAULT_TV_REMOTE = "remote.salon_televiseur_du_salon"

_TV_APP_ACTIVITIES: dict[str, tuple[str, str]] = {
    "youtube": ("YouTube", "com.google.android.youtube.tv"),
    "yt": ("YouTube", "com.google.android.youtube.tv"),
    "netflix": ("Netflix", "com.netflix.ninja"),
    "prime video": ("Prime Video", "com.amazon.amazonvideo.livingroom"),
    "primevideo": ("Prime Video", "com.amazon.amazonvideo.livingroom"),
    "prime": ("Prime Video", "com.amazon.amazonvideo.livingroom"),
    "amazon prime": ("Prime Video", "com.amazon.amazonvideo.livingroom"),
    "amazon prime video": ("Prime Video", "com.amazon.amazonvideo.livingroom"),
    "disney+": ("Disney+", "com.disney.disneyplus"),
    "disney +": ("Disney+", "com.disney.disneyplus"),
    "disney plus": ("Disney+", "com.disney.disneyplus"),
    "disneyplus": ("Disney+", "com.disney.disneyplus"),
    "disney": ("Disney+", "com.disney.disneyplus"),
    "plex": ("Plex", "com.plexapp.android"),
    "spotify": ("Spotify", "com.spotify.tv.android"),
    "molotov": ("Molotov", "tv.molotov.app"),
    "molotov tv": ("Molotov", "tv.molotov.app"),
    "canal+": ("Canal+", "com.canal.android.canal"),
    "canal +": ("Canal+", "com.canal.android.canal"),
    "canal plus": ("Canal+", "com.canal.android.canal"),
    "canalplus": ("Canal+", "com.canal.android.canal"),
    "canal": ("Canal+", "com.canal.android.canal"),
    "mycanal": ("Canal+", "com.canal.android.canal"),
    "twitch": ("Twitch", "tv.twitch.android.app"),
    "france.tv": ("France.tv", "fr.francetv.pluzz"),
    "france tv": ("France.tv", "fr.francetv.pluzz"),
    "francetv": ("France.tv", "fr.francetv.pluzz"),
    "pluzz": ("France.tv", "fr.francetv.pluzz"),
}

_LAUNCH_APP_ACTIONS: frozenset[str] = frozenset(
    {"launch_app", "lancer_app", "ouvrir_app", "open_app", "app", "launch"}
)
_STREAM_TO_TV_ACTIONS: frozenset[str] = frozenset(
    {"stream_to_tv", "stream_tv", "camera_tv", "play_stream", "afficher_sur_tv", "diffuser_tv"}
)


def _resolve_tv_app(value: Any) -> tuple[bool, str, str, str]:
    """Résout un nom d'application TV (YouTube, Netflix, etc.) vers (ok, label, activity_id, error)."""
    if value is None or str(value).strip() == "":
        return (
            False,
            "",
            "",
            "Paramètre 'value' requis pour launch_app (YouTube, Netflix, Prime Video, Disney+, Plex, Spotify, Molotov, Canal+, Twitch, France.tv).",
        )
    raw = str(value).strip()
    folded = _fold_text(raw)
    folded_norm = re.sub(r"[-_]+", " ", folded).strip()
    for key in (folded, folded_norm):
        if key in _TV_APP_ACTIVITIES:
            label, activity_id = _TV_APP_ACTIVITIES[key]
            return True, label, activity_id, ""
    if raw.lower().startswith(("http://", "https://")) or (
        "." in raw and " " not in raw and re.fullmatch(r"[A-Za-z0-9_.]+", raw)
    ):
        return True, raw, raw, ""
    return (
        False,
        "",
        "",
        f"Application TV '{raw}' non reconnue. Applications supportées : YouTube, Netflix, Prime Video, Disney+, Plex, Spotify, Molotov, Canal+, Twitch, France.tv.",
    )


def _find_companion_tv_remote(states: list[dict[str, Any]] | None) -> str | None:
    """Trouve l'entité remote.* Android TV associée au téléviseur du salon."""
    if not states:
        return None
    remotes = [s for s in states if _entity_domain(str(s.get("entity_id", ""))) == "remote"]
    if not remotes:
        return None
    for st in remotes:
        if str(st.get("entity_id", "")).lower() == _DEFAULT_TV_REMOTE:
            return _DEFAULT_TV_REMOTE
    for st in remotes:
        eid = str(st.get("entity_id", "")).lower()
        attrs = st.get("attributes") or {}
        folded = _fold_text(f"{eid} {_friendly_name(st)}")
        if int(attrs.get("supported_features") or 0) & 4 and ("tv" in folded or "televiseur" in folded or "salon" in folded):
            return eid
    return None


def _resolve_camera_entity(
    query_or_eid: str,
    states: list[dict[str, Any]],
) -> tuple[str | None, dict[str, Any] | None, str]:
    """Résout une caméra par entity_id exact ou alias ('entrée'/'entree', 'salon', etc.)."""
    raw = (query_or_eid or "").strip()
    if not raw:
        return None, None, "Paramètre caméra requis (ex: 'entrée', 'salon' ou camera.*)."

    low = raw.lower()
    states_by_id = {str(s.get("entity_id", "")).lower(): s for s in states}
    if low.startswith("camera."):
        if not _is_valid_entity_id(low):
            return None, None, f"Identifiant caméra invalide : {raw!r} (format attendu : camera.nom_camera)."
        if low in states_by_id:
            return low, states_by_id[low], ""
        if states:
            return None, None, f"Caméra '{raw}' introuvable dans Home Assistant."
        return low, None, ""

    cameras = [s for s in states if _entity_domain(str(s.get("entity_id", ""))) == "camera"]
    if not cameras:
        return None, None, f"Aucune caméra Home Assistant disponible pour '{raw}'."

    folded = _fold_text(raw)
    tokens = set(_tokenize(raw, drop_stopwords=True))
    for alias in ("entree", "salon"):
        if alias in tokens or alias in folded:
            matched = [
                st
                for st in cameras
                if alias in _fold_text(f"{st.get('entity_id', '')} {_friendly_name(st)}")
            ]
            if len(matched) == 1:
                eid = str(matched[0].get("entity_id", "")).lower()
                return eid, matched[0], ""

    ranked = _rank_entities(states, raw, domain_filter="camera", only_controllable=False)
    if ranked and ranked[0]["score"] >= 30.0:
        top = ranked[0]
        if not top["exact"] and len(ranked) > 1:
            close = [c for c in ranked[:5] if (top["score"] - c["score"]) <= 4.0]
            if len(close) > 1:
                names = ", ".join(c["entity_id"] for c in close)
                return None, None, f"Plusieurs caméras correspondent à '{raw}' : {names}."
        return top["entity_id"].lower(), top["_raw"], ""

    return None, None, f"Aucune caméra correspondant à '{raw}'."


def _parse_rgb_color(value: Any) -> list[int] | None:
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            return [max(0, min(255, int(round(float(c))))) for c in value]
        except (TypeError, ValueError):
            return None
    if isinstance(value, str):
        s = value.strip()
        if s.startswith("#") and len(s) == 7:
            try:
                return [int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16)]
            except ValueError:
                return None
        parts = [p.strip() for p in s.split(",")]
        if len(parts) == 3:
            try:
                return [max(0, min(255, int(round(float(c))))) for c in parts]
            except (TypeError, ValueError):
                return None
    return None


def _apply_light_options(data: dict[str, Any], opts: dict[str, Any]) -> tuple[bool, str]:
    if "brightness_pct" in opts and opts["brightness_pct"] is not None:
        try:
            data["brightness_pct"] = max(0, min(100, int(round(float(opts["brightness_pct"])))))
        except (TypeError, ValueError):
            return False, f"Luminosité invalide : {opts['brightness_pct']!r}."
    if "brightness" in opts and opts["brightness"] is not None:
        try:
            data["brightness"] = max(0, min(255, int(round(float(opts["brightness"])))))
        except (TypeError, ValueError):
            return False, f"Luminosité invalide : {opts['brightness']!r}."
    if "rgb_color" in opts and opts["rgb_color"] is not None:
        rgb = _parse_rgb_color(opts["rgb_color"])
        if rgb is None:
            return False, f"Couleur RGB invalide : {opts['rgb_color']!r} (attendu [R, G, B] ou '#RRGGBB')."
        data["rgb_color"] = rgb
    if "color_temp_kelvin" in opts and opts["color_temp_kelvin"] is not None:
        try:
            data["color_temp_kelvin"] = max(1000, min(12000, int(round(float(opts["color_temp_kelvin"])))))
        except (TypeError, ValueError):
            return False, f"Température de couleur (Kelvin) invalide : {opts['color_temp_kelvin']!r}."
    if "transition" in opts and opts["transition"] is not None:
        try:
            data["transition"] = max(0.0, float(opts["transition"]))
        except (TypeError, ValueError):
            return False, f"Transition invalide : {opts['transition']!r}."
    return True, ""


def _infer_auto_action(domain: str, target: str, value: Any) -> str:
    t_tokens = set(_tokenize(target, drop_stopwords=True))
    if domain == "script":
        if t_tokens & {"stop", "arreter", "arrete"} and not (t_tokens & {"lancer", "afficher", "allumer", "enregistrer"}):
            # Attention : script.arreter_reveil doit être LANCÉ (turn_on), pas arrêté !
            return "turn_on"
        return "turn_on"
    if domain in {"button", "input_button"}:
        return "press"
    if domain == "fan":
        if t_tokens & {"eteindre", "eteins", "desactiver", "desactive", "couper", "coupe", "off"}:
            return "turn_off"
        if value is not None:
            try:
                float(value)
                return "set_percentage"
            except (TypeError, ValueError):
                pass
        return "turn_on"
    if domain in {"switch", "light", "input_boolean", "automation"}:
        if t_tokens & {"eteindre", "eteins", "desactiver", "desactive", "couper", "coupe", "off"}:
            return "turn_off"
        return "turn_on"
    if domain == "media_player":
        if t_tokens & {"eteindre", "eteins", "off"}:
            return "turn_off"
        if t_tokens & {"pause"}:
            return "media_pause"
        if t_tokens & {"stop", "arreter", "arrete"}:
            return "media_stop"
        if t_tokens & {"muet", "mute"}:
            return "volume_mute"
        if t_tokens & {"suivant", "suivante", "next"}:
            return "media_next_track"
        if t_tokens & {"precedent", "precedente", "previous"}:
            return "media_previous_track"
        return "turn_on"
    if domain == "remote":
        if value is not None and str(value).strip():
            return "send_command"
        if t_tokens & {"eteindre", "eteins", "off"}:
            return "turn_off"
        return "turn_on"
    if domain == "cover":
        if t_tokens & {"fermer", "ferme", "baisser", "baisse", "descendre", "close"}:
            return "close_cover"
        if t_tokens & {"stop", "arreter", "arrete"}:
            return "stop_cover"
        if value is not None:
            try:
                float(value)
                return "set_cover_position"
            except (TypeError, ValueError):
                pass
        return "open_cover"
    if domain == "climate":
        if value is not None:
            return "set_temperature"
        if t_tokens & {"eteindre", "eteins", "off", "arreter"}:
            return "turn_off"
        return "turn_on"
    if domain == "alarm_control_panel":
        if t_tokens & {"desarmer", "desactiver", "disarm", "off"}:
            return "alarm_disarm"
        if t_tokens & {"maison", "nuit", "home"}:
            return "alarm_arm_home"
        return "alarm_arm_away"
    if domain == "select":
        return "select_option"
    if domain == "number":
        return "set_value"
    return "turn_on"


def _map_domain_action(
    entity_id: str,
    domain: str,
    action: str,
    target: str,
    value: Any,
    extra_params: dict[str, Any] | None = None,
    state_attrs: dict[str, Any] | None = None,
    all_states: list[dict[str, Any]] | None = None,
) -> tuple[bool, str, str, dict[str, Any], str]:
    """
    Mappe (domain, action, value) vers (ok, service_domain, service_name, service_data, error).
    """
    act = _fold_text(action or "auto").replace(" ", "_")
    if act in {"", "auto"}:
        act = _infer_auto_action(domain, target, value)

    data: dict[str, Any] = {"entity_id": entity_id}
    extras = dict(extra_params) if isinstance(extra_params, dict) else {}

    if domain == "script":
        if act in {"run", "on", "turn_on", "start", "lancer", "lance", "activer", "active", "executer", "execute", "demarrer", "play"}:
            return True, "script", "turn_on", data, ""
        if act in {"off", "turn_off", "stop", "arreter", "arrete", "eteindre", "eteins"}:
            return True, "script", "turn_off", data, ""
        return False, "", "", {}, f"Action '{action}' non supportée pour script (utilisez run/on ou off/stop)."

    if domain in {"button", "input_button"}:
        if act in {"press", "push", "click", "on", "run", "lancer", "lance", "activer", "appuyer", "appuie", "declencher", "executer"}:
            return True, domain, "press", data, ""
        return False, "", "", {}, f"Action '{action}' non supportée pour {domain} (utilisez press)."

    if domain == "light":
        if act in {
            "on",
            "turn_on",
            "allume",
            "allumer",
            "activer",
            "active",
            "demarrer",
            "start",
            "open",
            "ouvrir",
            "rgb_color",
            "set_rgb",
            "set_color",
            "couleur",
            "color",
            "color_temp_kelvin",
            "color_temp",
            "kelvin",
            "temperature_couleur",
            "brightness",
            "set_brightness",
            "luminosite",
        }:
            if act in {"rgb_color", "set_rgb", "set_color", "couleur", "color"}:
                if value is None:
                    return False, "", "", {}, "Paramètre 'value' requis pour rgb_color (ex: [255, 0, 0] ou '#FF0000')."
                opts = dict(extras)
                if isinstance(value, dict):
                    opts.update(value)
                else:
                    opts["rgb_color"] = value
                ok_opt, err_opt = _apply_light_options(data, opts)
                if not ok_opt:
                    return False, "", "", {}, err_opt
            elif act in {"color_temp_kelvin", "color_temp", "kelvin", "temperature_couleur"}:
                if value is None:
                    return False, "", "", {}, "Paramètre 'value' requis pour color_temp_kelvin (ex: 3000)."
                opts = dict(extras)
                if isinstance(value, dict):
                    opts.update(value)
                else:
                    opts["color_temp_kelvin"] = value
                ok_opt, err_opt = _apply_light_options(data, opts)
                if not ok_opt:
                    return False, "", "", {}, err_opt
            else:
                opts = dict(extras)
                if isinstance(value, dict):
                    opts.update(value)
                    for k, v in value.items():
                        if k not in {"brightness_pct", "brightness", "rgb_color", "color_temp_kelvin", "transition"}:
                            data[k] = v
                elif value is not None:
                    opts["brightness_pct"] = value
                ok_opt, err_opt = _apply_light_options(data, opts)
                if not ok_opt:
                    return False, "", "", {}, err_opt
            return True, "light", "turn_on", data, ""
        if act in {"off", "turn_off", "eteins", "eteindre", "desactiver", "desactive", "arreter", "arrete", "stop", "couper", "coupe", "close", "fermer"}:
            if "transition" in extras and extras["transition"] is not None:
                ok_opt, err_opt = _apply_light_options(data, {"transition": extras["transition"]})
                if not ok_opt:
                    return False, "", "", {}, err_opt
            return True, "light", "turn_off", data, ""
        if act in {"toggle", "basculer", "bascule", "inverser"}:
            return True, "light", "toggle", data, ""
        return False, "", "", {}, f"Action '{action}' non supportée pour light (on, off, toggle, rgb_color, color_temp_kelvin, brightness)."

    if domain == "fan":
        if act in {"on", "turn_on", "allume", "allumer", "activer", "active", "demarrer", "start"}:
            if value is not None:
                try:
                    data["percentage"] = max(0, min(100, int(round(float(value)))))
                except (TypeError, ValueError):
                    pass
            return True, "fan", "turn_on", data, ""
        if act in {"off", "turn_off", "eteins", "eteindre", "desactiver", "desactive", "arreter", "arrete", "stop", "couper", "coupe"}:
            return True, "fan", "turn_off", data, ""
        if act in {"toggle", "basculer", "bascule", "inverser"}:
            return True, "fan", "toggle", data, ""
        if act in {"set_percentage", "percentage", "vitesse", "speed"}:
            if value is None:
                return False, "", "", {}, "Paramètre 'value' (0..100) requis pour set_percentage."
            try:
                pct = int(round(float(value)))
            except (TypeError, ValueError):
                return False, "", "", {}, f"Pourcentage invalide : {value!r} (attendu 0..100)."
            data["percentage"] = max(0, min(100, pct))
            return True, "fan", "set_percentage", data, ""
        return False, "", "", {}, f"Action '{action}' non supportée pour fan (on, off, toggle, set_percentage)."

    if domain in {"switch", "input_boolean", "automation"}:
        if act in {"on", "turn_on", "allume", "allumer", "activer", "active", "demarrer", "start", "open", "ouvrir"}:
            return True, domain, "turn_on", data, ""
        if act in {"off", "turn_off", "eteins", "eteindre", "desactiver", "desactive", "arreter", "arrete", "stop", "couper", "coupe", "close", "fermer"}:
            return True, domain, "turn_off", data, ""
        if act in {"toggle", "basculer", "bascule", "inverser"}:
            return True, domain, "toggle", data, ""
        return False, "", "", {}, f"Action '{action}' non supportée pour {domain} (utilisez on, off ou toggle)."

    if domain == "media_player":
        if act in {"on", "turn_on", "allume", "allumer", "activer", "active"}:
            return True, "media_player", "turn_on", data, ""
        if act in {"off", "turn_off", "eteins", "eteindre", "desactiver", "desactive"}:
            return True, "media_player", "turn_off", data, ""
        if act in {"toggle", "basculer", "bascule"}:
            return True, "media_player", "toggle", data, ""
        if act in {"play", "media_play", "lire", "lecture", "reprendre"}:
            return True, "media_player", "media_play", data, ""
        if act in {"pause", "media_pause", "mettre_en_pause"}:
            return True, "media_player", "media_pause", data, ""
        if act in {"stop", "media_stop", "arreter", "arrete"}:
            return True, "media_player", "media_stop", data, ""
        if act in {"play_pause", "media_play_pause"}:
            return True, "media_player", "media_play_pause", data, ""
        if act in {"next", "next_track", "media_next_track", "suivant", "piste_suivante"}:
            return True, "media_player", "media_next_track", data, ""
        if act in {"previous", "prev", "previous_track", "media_previous_track", "precedent", "piste_precedente"}:
            return True, "media_player", "media_previous_track", data, ""
        if act in {"select_source", "source", "changer_source", "entree"}:
            if value is None or str(value).strip() == "":
                return False, "", "", {}, "Paramètre 'value' requis pour select_source (ex: 'HDMI 1', 'Spotify')."
            data["source"] = str(value).strip()
            return True, "media_player", "select_source", data, ""
        if act in {"play_media", "media_play_media", "jouer_media", "diffuser"}:
            if isinstance(value, dict):
                mc_id = str(value.get("media_content_id", "")).strip()
                mc_type = str(value.get("media_content_type", "music")).strip() or "music"
                if not mc_id:
                    return False, "", "", {}, "Paramètre 'media_content_id' requis dans 'value' pour play_media."
                data["media_content_id"] = mc_id
                data["media_content_type"] = mc_type
                return True, "media_player", "play_media", data, ""
            if value is None or str(value).strip() == "":
                return False, "", "", {}, "Paramètre 'value' requis pour play_media (URL/ID ou {'media_content_id', 'media_content_type'})."
            raw_val = str(value).strip()
            if "|" in raw_val:
                mc_type, mc_id = [p.strip() for p in raw_val.split("|", 1)]
                data["media_content_type"] = mc_type or "music"
                data["media_content_id"] = mc_id
            else:
                data["media_content_id"] = raw_val
                data["media_content_type"] = "url" if raw_val.lower().startswith(("http://", "https://")) else "music"
            return True, "media_player", "play_media", data, ""
        if act in {"volume_up", "monter_volume", "plus_fort"}:
            return True, "media_player", "volume_up", data, ""
        if act in {"volume_down", "baisser_volume", "moins_fort"}:
            return True, "media_player", "volume_down", data, ""
        if act in {"volume_mute", "mute", "muet", "unmute", "demuter"}:
            muted = False if act in {"unmute", "demuter"} else True
            if value is not None:
                muted = _is_confirmed(value)
            data["is_volume_muted"] = muted
            return True, "media_player", "volume_mute", data, ""
        if act in {"volume_set", "set_volume", "volume"}:
            if value is None:
                return False, "", "", {}, "Paramètre 'value' requis pour volume_set (0..1 ou 0..100)."
            try:
                vol = float(value)
            except (TypeError, ValueError):
                return False, "", "", {}, f"Volume invalide : {value!r} (attendu nombre 0..1 ou 0..100)."
            if vol > 1.0:
                vol = vol / 100.0
            vol = max(0.0, min(1.0, vol))
            data["volume_level"] = round(vol, 3)
            return True, "media_player", "volume_set", data, ""
        if act in _LAUNCH_APP_ACTIONS:
            ok_app, app_label, activity_id, app_err = _resolve_tv_app(value)
            if not ok_app:
                return False, "", "", {}, app_err
            src_list = (state_attrs or {}).get("source_list")
            if isinstance(src_list, list) and src_list:
                app_folded = _fold_text(app_label)
                val_folded = _fold_text(value)
                for src in src_list:
                    src_folded = _fold_text(src)
                    if src_folded in {app_folded, val_folded} or app_folded in src_folded:
                        data["source"] = str(src)
                        return True, "media_player", "select_source", data, ""
            companion_remote = _find_companion_tv_remote(all_states)
            if companion_remote:
                return True, "remote", "turn_on", {"entity_id": companion_remote, "activity": activity_id}, ""
            data["media_content_id"] = activity_id
            data["media_content_type"] = "app"
            return True, "media_player", "play_media", data, ""
        return (
            False,
            "",
            "",
            {},
            "Action '{action}' non supportée pour media_player "
            "(turn_on, turn_off, media_play, media_pause, media_stop, media_next_track, media_previous_track, select_source, play_media, launch_app, volume_up, volume_down, volume_mute, volume_set).".format(action=action),
        )

    if domain == "remote":
        if act in {"on", "turn_on", "allume", "allumer", "activer"}:
            if value is not None and str(value).strip():
                ok_app, _, activity_id, _ = _resolve_tv_app(value)
                data["activity"] = activity_id if ok_app else str(value).strip()
            return True, "remote", "turn_on", data, ""
        if act in _LAUNCH_APP_ACTIONS:
            ok_app, _, activity_id, app_err = _resolve_tv_app(value)
            if not ok_app:
                return False, "", "", {}, app_err
            data["activity"] = activity_id
            return True, "remote", "turn_on", data, ""
        if act in {"off", "turn_off", "eteins", "eteindre", "desactiver"}:
            return True, "remote", "turn_off", data, ""
        if act in {"toggle", "basculer"}:
            return True, "remote", "toggle", data, ""
        if act in {"send_command", "command", "commande", "touche", "key"}:
            if value is None or str(value).strip() == "":
                return False, "", "", {}, "Paramètre 'value' requis pour remote/send_command (ex: 'HOME', 'VOLUME_UP')."
            data["command"] = value
            return True, "remote", "send_command", data, ""
        return False, "", "", {}, f"Action '{action}' non supportée pour remote (turn_on, turn_off, launch_app, send_command)."

    if domain == "cover":
        if act in {"open", "open_cover", "ouvrir", "ouvre", "monter", "monte", "on"}:
            return True, "cover", "open_cover", data, ""
        if act in {"close", "close_cover", "fermer", "ferme", "baisser", "baisse", "descendre", "off"}:
            return True, "cover", "close_cover", data, ""
        if act in {"stop", "stop_cover", "arreter", "arrete"}:
            return True, "cover", "stop_cover", data, ""
        if act in {"toggle", "basculer"}:
            return True, "cover", "toggle", data, ""
        if act in {"set_cover_position", "set_position", "position", "ouverture"}:
            if value is None:
                return False, "", "", {}, "Paramètre 'value' (position 0..100) requis pour set_cover_position."
            try:
                pos = int(round(float(value)))
            except (TypeError, ValueError):
                return False, "", "", {}, f"Position de volet invalide : {value!r} (attendu 0..100)."
            data["position"] = max(0, min(100, pos))
            return True, "cover", "set_cover_position", data, ""
        return False, "", "", {}, f"Action '{action}' non supportée pour cover (open_cover, close_cover, stop_cover, set_cover_position)."

    if domain == "climate":
        if act in {"on", "turn_on", "allume", "allumer", "activer"}:
            return True, "climate", "turn_on", data, ""
        if act in {"off", "turn_off", "eteins", "eteindre", "desactiver", "arreter"}:
            return True, "climate", "turn_off", data, ""
        if act in {"set_temperature", "temperature", "temp", "regler", "chauffer"}:
            if value is None:
                return False, "", "", {}, "Paramètre 'value' (température en °C) requis pour set_temperature."
            try:
                data["temperature"] = float(value)
            except (TypeError, ValueError):
                return False, "", "", {}, f"Température invalide : {value!r}."
            return True, "climate", "set_temperature", data, ""
        if act in {"set_hvac_mode", "hvac_mode", "mode", "mode_hvac"}:
            if value is None or str(value).strip() == "":
                return False, "", "", {}, "Paramètre 'value' requis pour set_hvac_mode (ex: heat, cool, auto, dry, fan_only, off)."
            mode_raw = _fold_text(value)
            mode_fr_map = {
                "chauffage": "heat",
                "chauffer": "heat",
                "froid": "cool",
                "clim": "cool",
                "climatisation": "cool",
                "ventilation": "fan_only",
                "deshumidification": "dry",
                "deshumidifier": "dry",
                "arret": "off",
            }
            data["hvac_mode"] = mode_fr_map.get(mode_raw, str(value).strip().lower())
            return True, "climate", "set_hvac_mode", data, ""
        if act in {"set_fan_mode", "fan_mode", "ventilation"}:
            if value is None or str(value).strip() == "":
                return False, "", "", {}, "Paramètre 'value' requis pour set_fan_mode (ex: auto, low, medium, high)."
            data["fan_mode"] = str(value).strip()
            return True, "climate", "set_fan_mode", data, ""
        if act in {"set_preset_mode", "preset_mode", "preset", "programme"}:
            if value is None or str(value).strip() == "":
                return False, "", "", {}, "Paramètre 'value' requis pour set_preset_mode (ex: eco, comfort, away, boost)."
            data["preset_mode"] = str(value).strip()
            return True, "climate", "set_preset_mode", data, ""
        return (
            False,
            "",
            "",
            {},
            f"Action '{action}' non supportée pour climate (turn_on, turn_off, set_temperature, set_hvac_mode, set_fan_mode, set_preset_mode).",
        )

    if domain == "alarm_control_panel":
        if value is not None and str(value).strip():
            data["code"] = str(value).strip()
        if act in {"arm_home", "alarm_arm_home", "maison", "nuit", "armer_maison"}:
            return True, "alarm_control_panel", "alarm_arm_home", data, ""
        if act in {"arm_away", "alarm_arm_away", "armer", "armer_absence", "absence", "on", "activer"}:
            return True, "alarm_control_panel", "alarm_arm_away", data, ""
        if act in {"disarm", "alarm_disarm", "desarmer", "desactiver", "off"}:
            return True, "alarm_control_panel", "alarm_disarm", data, ""
        return False, "", "", {}, f"Action '{action}' non supportée pour alarm_control_panel (alarm_arm_home, alarm_arm_away, alarm_disarm)."

    if domain == "select":
        if value is None or str(value).strip() == "":
            return False, "", "", {}, "Paramètre 'value' (option) requis pour select."
        data["option"] = str(value)
        return True, "select", "select_option", data, ""

    if domain == "number":
        if value is None:
            return False, "", "", {}, "Paramètre 'value' numérique requis pour number."
        try:
            data["value"] = float(value)
        except (TypeError, ValueError):
            return False, "", "", {}, f"Valeur numérique invalide : {value!r}."
        return True, "number", "set_value", data, ""

    return False, "", "", {}, f"Le domaine '{domain}' ({entity_id}) n'est pas directement pilotable via ha_control."


def _build_control_action_key(
    eid: str,
    dom: str,
    action: str,
    target: str,
    value: Any,
    extra_params: dict[str, Any] | None = None,
    state_attrs: dict[str, Any] | None = None,
    all_states: list[dict[str, Any]] | None = None,
) -> tuple[str, bool, str, str, dict[str, Any], str]:
    """Pré-calcule le mapping + la clé canonique pour lier le confirmation_code à l'action exacte."""
    mapped_ok, svc_dom, svc_name, svc_data, map_err = _map_domain_action(
        eid,
        dom,
        action,
        target,
        value,
        extra_params=extra_params,
        state_attrs=state_attrs,
        all_states=all_states,
    )
    if mapped_ok:
        key = _canonical_action_key("ha_control", svc_dom, svc_name, svc_data)
    else:
        key = _canonical_action_key("ha_control", dom, action, {"entity_id": eid})
    return key, mapped_ok, svc_dom, svc_name, svc_data, map_err


def _ha_control_stream_to_tv(
    target: str,
    value: Any,
    confirmed: bool,
    confirmation_code: str,
) -> dict[str, Any]:
    """Diffuse le flux d'une caméra Home Assistant vers un téléviseur via camera.play_stream."""
    ok, states, err = get_ha_entities_cached(force_refresh=False)
    if not ok:
        return {"ok": False, "error": err}

    target_low = target.lower()
    tv_entity_id = _DEFAULT_TV_MEDIA_PLAYER
    cam_query = target

    if value is not None and str(value).strip():
        val_str = str(value).strip()
        val_low = val_str.lower()
        if val_low.startswith("media_player."):
            if not _is_valid_entity_id(val_low):
                return {"ok": False, "error": f"Identifiant media_player invalide : {val_str!r}."}
            tv_entity_id = val_low
        elif target_low.startswith("media_player."):
            if not _is_valid_entity_id(target_low):
                return {"ok": False, "error": f"Identifiant media_player invalide : {target!r}."}
            tv_entity_id = target_low
            cam_query = val_str
        elif "tv" in _fold_text(target) and "camera" not in _fold_text(target):
            cam_query = val_str
        else:
            cam_query = target

    cam_eid, cam_state, cam_err = _resolve_camera_entity(cam_query, states)
    if cam_eid is None and cam_query.strip().lower().startswith("camera."):
        ok2, states2, _ = get_ha_entities_cached(force_refresh=True)
        if ok2:
            cam_eid, cam_state, cam_err = _resolve_camera_entity(cam_query, states2)
    if cam_eid is None:
        return {"ok": False, "error": cam_err}

    if not _is_valid_entity_id(tv_entity_id) or not tv_entity_id.startswith("media_player."):
        return {"ok": False, "error": f"Identifiant media_player invalide : {tv_entity_id!r}."}

    svc_data = {"entity_id": cam_eid, "media_player": tv_entity_id}
    action_key = _canonical_action_key("ha_control", "camera", "play_stream", svc_data)
    crit_cam, reason_cam = is_critical_entity(
        cam_eid, "camera", "play_stream", service_data=svc_data, state_attrs=(cam_state or {}).get("attributes")
    )
    crit_tv, reason_tv = is_critical_entity(tv_entity_id, "media_player", "play_stream", service_data=svc_data)
    if crit_cam or crit_tv:
        if not confirmed or not _verify_confirmation_code(action_key, confirmation_code, consume=True):
            detail = "Code confirmation_code manquant, invalide ou expiré." if confirmed else ""
            return _blocked_critical_response(
                cam_eid if crit_cam else tv_entity_id,
                reason_cam or reason_tv,
                action_key=action_key,
                detail_msg=detail,
            )

    prev_state = str((cam_state or {}).get("state", ""))
    cam_name = _friendly_name(cam_state) if cam_state else cam_eid
    call_res = _ha_request("POST", "/api/services/camera/play_stream", svc_data)
    if not call_res.get("ok"):
        return {
            "ok": False,
            "entity_id": cam_eid,
            "name": cam_name,
            "media_player": tv_entity_id,
            "called": "camera/play_stream",
            "error": _redact_secrets(
                call_res.get("error", "Échec de l'appel camera/play_stream Home Assistant."),
                extra_secrets=_extract_payload_secrets(svc_data),
            ),
        }

    invalidate_ha_cache()
    new_state = prev_state
    verify_res = _ha_request("GET", f"/api/states/{cam_eid}")
    if verify_res.get("ok") and isinstance(verify_res.get("data"), dict):
        new_state = str(verify_res["data"].get("state", prev_state))

    return {
        "ok": True,
        "entity_id": cam_eid,
        "name": cam_name,
        "media_player": tv_entity_id,
        "called": "camera/play_stream",
        "previous_state": prev_state,
        "new_state": new_state,
    }


def ha_control(args: dict[str, Any]) -> dict[str, Any]:
    """
    Contrôle intelligent Home Assistant : accepte un entity_id exact ou une description française,
    résout l'entité, vérifie le garde-fou critique (2 étapes avec confirmation_code TTL 90s),
    exécute le service adapté et relit l'état.
    """
    target = str(args.get("target", "")).strip()
    action = str(args.get("action", "auto")).strip() or "auto"
    value = args.get("value")
    if value is None and args.get("app") is not None:
        value = args.get("app")
    confirmed = _is_confirmed(args.get("confirm", False))
    confirmation_code = str(args.get("confirmation_code", "")).strip()
    extra_params = {
        k: args[k]
        for k in ("rgb_color", "color_temp_kelvin", "transition")
        if k in args and args[k] is not None
    }

    if not target:
        return {
            "ok": False,
            "error": "Paramètre 'target' requis (entity_id exact ou description française, ex: 'lancer france info sur reveil').",
        }

    act_norm = _fold_text(action).replace(" ", "_")
    if act_norm in _STREAM_TO_TV_ACTIONS:
        return _ha_control_stream_to_tv(target, value, confirmed, confirmation_code)

    # Si l'appelant passe directement un entity_id critique, bloquer immédiatement même avant appel réseau
    target_low = target.lower()
    if "." in target_low and " " not in target_low:
        crit_early, reason_early = is_critical_entity(target_low)
        if crit_early:
            early_key, _, _, _, _, _ = _build_control_action_key(
                target_low, _entity_domain(target_low), action, target, value, extra_params=extra_params
            )
            if not confirmed or not _verify_confirmation_code(early_key, confirmation_code, consume=False):
                detail = (
                    "Code confirmation_code manquant, invalide ou expiré."
                    if confirmed
                    else ""
                )
                return _blocked_critical_response(target_low, reason_early, action_key=early_key, detail_msg=detail)

    ok, states, err = get_ha_entities_cached(force_refresh=False)
    if not ok:
        return {"ok": False, "error": err}

    states_by_id = {str(s.get("entity_id", "")).lower(): s for s in states}
    resolved_state: dict[str, Any] | None = None

    if target_low in states_by_id:
        resolved_state = states_by_id[target_low]
    elif "." in target_low and " " not in target_low and _entity_domain(target_low) in CONTROLLABLE_DOMAINS:
        # Peut-être une entité nouvellement créée : rafraîchissement forcé
        ok2, states2, _ = get_ha_entities_cached(force_refresh=True)
        if ok2:
            states_by_id = {str(s.get("entity_id", "")).lower(): s for s in states2}
            resolved_state = states_by_id.get(target_low)
        if resolved_state is None:
            suggestions = _rank_entities(states, target.replace(".", " ").replace("_", " "), only_controllable=True)[:5]
            return {
                "ok": False,
                "error": f"Entité '{target}' introuvable dans Home Assistant.",
                "candidates": [
                    {"entity_id": c["entity_id"], "name": c["name"], "state": c["state"]}
                    for c in suggestions
                ],
            }
    else:
        ranked = _rank_entities(states, target, only_controllable=True, action_hint=action)
        if not ranked or ranked[0]["score"] < 30.0:
            all_ranked = _rank_entities(states, target, only_controllable=False)[:5]
            return {
                "ok": False,
                "error": f"Aucun appareil contrôlable correspondant à '{target}'.",
                "suggestions": [
                    {"entity_id": c["entity_id"], "name": c["name"], "domain": c["domain"], "state": c["state"]}
                    for c in all_ranked
                ],
            }

        top = ranked[0]
        # Vérification d'ambiguïté entre plusieurs appareils contrôlables de scores très proches
        if not top["exact"] and len(ranked) > 1:
            close_candidates = [c for c in ranked[:5] if (top["score"] - c["score"]) <= 4.0]
            if len(close_candidates) > 1:
                # Sécurité prioritaire : si tous les candidats ex æquo sont critiques, bloquer avec confirmation
                if all(c["critical"] for c in close_candidates):
                    amb_key, _, _, _, _, _ = _build_control_action_key(
                        top["entity_id"], top["domain"], action, target, value, extra_params=extra_params
                    )
                    if not confirmed or not _verify_confirmation_code(amb_key, confirmation_code, consume=False):
                        return _blocked_critical_response(
                            top["entity_id"],
                            top["critical_reason"],
                            action_key=amb_key,
                        )
                return {
                    "ok": False,
                    "ambiguous": True,
                    "error": f"Plusieurs appareils correspondent à '{target}'. Précisez l'entity_id exact.",
                    "candidates": [
                        {
                            "entity_id": c["entity_id"],
                            "name": c["name"],
                            "domain": c["domain"],
                            "state": c["state"],
                            "score": c["score"],
                        }
                        for c in close_candidates
                    ],
                }
        resolved_state = top["_raw"]

    eid = str(resolved_state.get("entity_id", "")).strip()
    eid_low = eid.lower()
    dom = _entity_domain(eid_low)
    fname = _friendly_name(resolved_state)
    prev_state = str(resolved_state.get("state", ""))
    state_attrs = resolved_state.get("attributes") if isinstance(resolved_state.get("attributes"), dict) else None

    if not _is_valid_entity_id(eid_low):
        return {"ok": False, "error": f"Identifiant entity_id invalide : {eid!r}."}

    action_key, mapped_ok, svc_dom, svc_name, svc_data, map_err = _build_control_action_key(
        eid_low,
        dom,
        action,
        target,
        value,
        extra_params=extra_params,
        state_attrs=state_attrs,
        all_states=states,
    )

    # Vérification du garde-fou de sécurité critique AVANT tout appel Home Assistant
    critical, reason = is_critical_entity(eid_low, dom, state_attrs=state_attrs)
    if critical:
        if not confirmed or not _verify_confirmation_code(action_key, confirmation_code, consume=False):
            detail = "Code confirmation_code manquant, invalide ou expiré." if confirmed else ""
            return _blocked_critical_response(eid_low, reason, action_key=action_key, detail_msg=detail)

    if not mapped_ok:
        return {"ok": False, "entity_id": eid_low, "name": fname, "error": map_err}

    if not (_is_valid_ha_part(svc_dom) and _is_valid_ha_part(svc_name)):
        return {"ok": False, "error": f"Service Home Assistant invalide : {svc_dom}/{svc_name}."}

    # Double contrôle sur (svc_dom, svc_name) après mapping + consommation atomique du confirmation_code
    svc_target_eid = str(svc_data.get("entity_id") or eid_low).lower()
    critical2, reason2 = is_critical_entity(
        svc_target_eid, svc_dom, svc_name, service_data=svc_data, state_attrs=state_attrs
    )
    if critical or critical2:
        if not confirmed or not _verify_confirmation_code(action_key, confirmation_code, consume=True):
            detail = "Code confirmation_code manquant, invalide ou expiré." if confirmed else ""
            return _blocked_critical_response(
                svc_target_eid,
                reason2 or reason,
                action_key=action_key,
                detail_msg=detail,
            )

    call_res = _ha_request("POST", f"/api/services/{svc_dom}/{svc_name}", svc_data)
    if not call_res.get("ok"):
        return {
            "ok": False,
            "entity_id": eid_low,
            "name": fname,
            "called": f"{svc_dom}/{svc_name}",
            "error": _redact_secrets(
                call_res.get("error", "Échec de l'appel de service Home Assistant."),
                extra_secrets=_extract_payload_secrets(svc_data),
            ),
        }

    invalidate_ha_cache()

    # Relecture de l'état pour preuve concrète
    verify_eid = svc_target_eid if _is_valid_entity_id(svc_target_eid) else eid_low
    new_state = prev_state
    verify_res = _ha_request("GET", f"/api/states/{verify_eid}")
    if verify_res.get("ok") and isinstance(verify_res.get("data"), dict):
        new_state = str(verify_res["data"].get("state", prev_state))

    result: dict[str, Any] = {
        "ok": True,
        "entity_id": eid_low,
        "name": fname,
        "called": f"{svc_dom}/{svc_name}",
        "previous_state": prev_state,
        "new_state": new_state,
    }
    if verify_eid != eid_low:
        result["target_entity_id"] = verify_eid
    if "activity" in svc_data:
        result["activity"] = svc_data["activity"]
    return result


_ha_control = ha_control


# ==============================================================================
# 8. ÉTAT DIRECT, APPEL SERVICE BRUT, NOTIFICATIONS & SNAPSHOT CAMÉRA
# ==============================================================================
def ha_get_state(args: dict[str, Any]) -> dict[str, Any]:
    eid = str(args.get("entity_id", "")).strip().lower()
    if not eid:
        return {"ok": False, "error": "Paramètre 'entity_id' requis (ex: switch.four_alimentation, sensor.four_temperature_actuelle_de_la_cavite_du_four)."}
    if not _is_valid_entity_id(eid):
        return {
            "ok": False,
            "error": "Identifiant entity_id invalide (format attendu : domaine.nom en minuscules/chiffres/underscores).",
        }
    res = _ha_request("GET", f"/api/states/{eid}")
    if not res.get("ok") and "HTTP 404" in str(res.get("error", "")):
        res["hint"] = "Utilisez ha_search_devices pour trouver l'entity_id exact."
    return _redact_secrets(res)


_ha_get_state = ha_get_state


def _extract_entity_ids(service_data: dict[str, Any], top_level_eid: Any = None) -> list[str]:
    found: list[str] = []
    for raw in (service_data.get("entity_id"), top_level_eid):
        if isinstance(raw, str):
            for part in raw.split(","):
                p = part.strip()
                if p:
                    found.append(p)
        elif isinstance(raw, (list, tuple, set)):
            for item in raw:
                if item is not None:
                    p = str(item).strip()
                    if p:
                        found.append(p)
    return found


def _cached_attrs_for_entity(eid: str) -> dict[str, Any] | None:
    eid_low = eid.lower()
    with _CACHE_LOCK:
        for st in _CACHE_STATES:
            if str(st.get("entity_id", "")).lower() == eid_low:
                attrs = st.get("attributes")
                return attrs if isinstance(attrs, dict) else None
    return None


def ha_call_service(args: dict[str, Any]) -> dict[str, Any]:
    domain = str(args.get("domain", "")).strip().lower()
    service = str(args.get("service", "")).strip().lower()
    raw_service_data = args.get("service_data")
    service_data: dict[str, Any] = dict(raw_service_data) if isinstance(raw_service_data, dict) else {}
    confirmed = _is_confirmed(args.get("confirm", False))
    confirmation_code = str(args.get("confirmation_code", "")).strip()

    if not domain or not service:
        return {
            "ok": False,
            "error": "Paramètres 'domain' (ex: switch, script, media_player) et 'service' (ex: turn_on, turn_off) requis.",
        }

    if not (_is_valid_ha_part(domain) and _is_valid_ha_part(service)):
        return {
            "ok": False,
            "error": "Paramètres 'domain' et 'service' invalides (caractères autorisés : a-z, 0-9, _).",
        }

    # Injection du entity_id top-level dans service_data si fourni
    top_eid = args.get("entity_id")
    if top_eid is not None and (
        "entity_id" not in service_data or service_data.get("entity_id") in (None, "", [])
    ):
        if isinstance(top_eid, str):
            cleaned_eid = top_eid.strip().lower()
            if cleaned_eid:
                service_data["entity_id"] = cleaned_eid
        elif isinstance(top_eid, (list, tuple, set)):
            cleaned_list = [str(item).strip().lower() for item in top_eid if item is not None and str(item).strip()]
            if cleaned_list:
                service_data["entity_id"] = cleaned_list

    # Validation stricte des entity_id ciblés
    entity_ids = _extract_entity_ids(service_data)
    for eid in entity_ids:
        eid_low = eid.lower()
        if eid_low != "all" and not _is_valid_entity_id(eid_low):
            return {
                "ok": False,
                "error": f"Identifiant entity_id invalide : {eid!r} (format attendu : domaine.nom).",
            }

    # Garde-fou critique sur (domain, service, service_data) global + chaque entity_id ciblé
    blocked_target = ""
    blocked_reason = ""
    crit_global, reason_global = is_critical_entity("", domain, service, service_data=service_data)
    if crit_global:
        blocked_target = f"{domain}.{service}"
        blocked_reason = reason_global
    else:
        for eid in entity_ids:
            eid_low = eid.lower()
            attrs = _cached_attrs_for_entity(eid_low)
            crit, reason = is_critical_entity(
                eid_low, domain, service, service_data=service_data, state_attrs=attrs
            )
            if crit:
                blocked_target = eid_low
                blocked_reason = reason
                break

    if blocked_reason:
        action_key = _canonical_action_key("ha_call_service", domain, service, service_data)
        if not confirmed or not _verify_confirmation_code(action_key, confirmation_code, consume=True):
            detail = "Code confirmation_code manquant, invalide ou expiré." if confirmed else ""
            return _blocked_critical_response(
                blocked_target,
                blocked_reason,
                action_key=action_key,
                detail_msg=detail,
            )

    res = _ha_request("POST", f"/api/services/{domain}/{service}", service_data)
    if res.get("ok"):
        invalidate_ha_cache()
        res["called"] = f"{domain}/{service}"
    return _redact_secrets(res, extra_secrets=_extract_payload_secrets(service_data))


_ha_call_service = ha_call_service


def _resolve_notify_image(
    camera_val: Any,
    image_val: Any,
) -> tuple[bool, str | None, str | None, str]:
    """Résout 'camera' / 'image' pour ha_notify vers /api/camera_proxy/<entity_id> ou chemin/URL sûr."""
    resolved_cam: str | None = None
    resolved_img: str | None = None

    if camera_val is not None and str(camera_val).strip():
        cam_raw = str(camera_val).strip()
        ok_st, states, st_err = get_ha_entities_cached(force_refresh=False)
        if not ok_st:
            if cam_raw.lower().startswith("camera.") and _is_valid_entity_id(cam_raw.lower()):
                resolved_cam = cam_raw.lower()
            else:
                return False, None, None, st_err or f"Impossible de résoudre la caméra '{cam_raw}'."
        else:
            cam_eid, _, cam_err = _resolve_camera_entity(cam_raw, states)
            if not cam_eid:
                return False, None, None, cam_err
            resolved_cam = cam_eid
        resolved_img = f"/api/camera_proxy/{resolved_cam}"

    if image_val is not None and str(image_val).strip():
        img_raw = str(image_val).strip()
        if any(bad in img_raw for bad in ("\r", "\n", "..", "\\")):
            return False, None, None, f"Chemin ou URL d'image invalide : {img_raw!r}."
        if img_raw.lower().startswith("camera."):
            cam_low = img_raw.lower()
            if not _is_valid_entity_id(cam_low):
                return False, None, None, f"Identifiant caméra invalide : {img_raw!r}."
            resolved_cam = cam_low
            resolved_img = f"/api/camera_proxy/{cam_low}"
        elif img_raw.startswith("/api/camera_proxy/"):
            if not _is_safe_ha_endpoint(img_raw):
                return False, None, None, f"Endpoint camera_proxy invalide : {img_raw!r}."
            cam_part = img_raw[len("/api/camera_proxy/") :].lower()
            if not _is_valid_entity_id(cam_part) or not cam_part.startswith("camera."):
                return False, None, None, f"Identifiant caméra invalide dans image : {img_raw!r}."
            resolved_cam = cam_part
            resolved_img = f"/api/camera_proxy/{cam_part}"
        elif img_raw.startswith("/"):
            if any(bad in img_raw for bad in ("@", "//")):
                return False, None, None, f"Chemin d'image invalide : {img_raw!r}."
            resolved_img = img_raw
        elif img_raw.lower().startswith(("http://", "https://")):
            resolved_img = img_raw
        else:
            return (
                False,
                None,
                None,
                f"Paramètre 'image' invalide : {img_raw!r} (attendu '/api/camera_proxy/camera.*', '/local/...', 'http(s)://...' ou camera.*).",
            )

    return True, resolved_cam, resolved_img, ""


def ha_notify(
    args: dict[str, Any] | str | None = None,
    title: str | None = None,
    target: str | None = None,
    priority: str | None = None,
    camera: str | None = None,
    image: str | None = None,
    *,
    message: str | None = None,
) -> dict[str, Any]:
    """
    Envoie une notification push vers un téléphone ou service notify.* Home Assistant,
    avec support optionnel d'un instantané live caméra (/api/camera_proxy/<entity_id>) via 'camera' ou 'image'.
    Découvre les cibles via GET /api/services (cache 300s), respecte l'allowlist
    home_assistant.notify_targets et applique un rate-limit de 10 notifications/minute.
    """
    if isinstance(args, dict):
        msg = str(args.get("message", "")).strip()
        title_val = args.get("title")
        target_val = args.get("target")
        priority_val = args.get("priority")
        camera_val = args.get("camera")
        image_val = args.get("image")
    else:
        raw_msg = args if args is not None else message
        msg = str(raw_msg or "").strip()
        title_val = title
        target_val = target
        priority_val = priority
        camera_val = camera
        image_val = image

    if not msg:
        return {"ok": False, "error": "Paramètre 'message' requis pour envoyer une notification."}

    ok_img, resolved_cam, resolved_img, img_err = _resolve_notify_image(camera_val, image_val)
    if not ok_img:
        return {"ok": False, "error": img_err}

    allowlist = _configured_notify_allowlist()
    ok_svc, _, svc_err = get_ha_services_cached(force_refresh=False)
    available_targets = get_ha_notify_targets(force_refresh=False)

    if not available_targets and not ok_svc and allowlist is None:
        return {"ok": False, "error": svc_err or "Impossible de découvrir les services notify.* Home Assistant."}
    if not available_targets:
        return {
            "ok": False,
            "error": "Aucune cible de notification (notify.mobile_app_* / notify.*) disponible ou autorisée.",
        }

    chosen_target = ""
    if target_val is not None and str(target_val).strip():
        req_target = str(target_val).strip().lower()
        req_norm = req_target if req_target.startswith("notify.") else f"notify.{req_target}"
        req_svc = req_norm[7:]

        if req_norm in available_targets:
            chosen_target = req_norm
        else:
            # Recherche floue sur le nom du téléphone / service (ex: "iphone" -> "notify.mobile_app_iphone")
            req_folded = _fold_text(req_target)
            partial_matches = [t for t in available_targets if req_folded in _fold_text(t)]
            if len(partial_matches) == 1:
                chosen_target = partial_matches[0]
            elif len(partial_matches) > 1:
                mobile_matches = [t for t in partial_matches if t.startswith("notify.mobile_app_")]
                chosen_target = mobile_matches[0] if len(mobile_matches) == 1 else ""
                if not chosen_target:
                    return {
                        "ok": False,
                        "error": f"Plusieurs cibles de notification correspondent à '{target_val}'.",
                        "available_targets": partial_matches,
                    }
            else:
                if allowlist is not None and req_norm not in allowlist:
                    return {
                        "ok": False,
                        "error": f"Cible '{target_val}' non autorisée par home_assistant.notify_targets.",
                        "available_targets": available_targets,
                    }
                if not _is_valid_ha_part(req_svc):
                    return {"ok": False, "error": f"Cible de notification invalide : {target_val!r}."}
                return {
                    "ok": False,
                    "error": f"Cible de notification '{target_val}' introuvable.",
                    "available_targets": available_targets,
                }
    else:
        default_target = _configured_default_notify_target()
        if default_target and default_target in available_targets:
            chosen_target = default_target
        else:
            chosen_target = available_targets[0]

    svc_name = chosen_target[7:] if chosen_target.startswith("notify.") else chosen_target
    if not _is_valid_ha_part(svc_name):
        return {"ok": False, "error": f"Service notify invalide : {chosen_target!r}."}
    if allowlist is not None and f"notify.{svc_name}" not in allowlist:
        return {
            "ok": False,
            "error": f"Cible 'notify.{svc_name}' non autorisée par home_assistant.notify_targets.",
            "available_targets": available_targets,
        }

    # Rate-limit 10/min
    now = time.monotonic()
    with _NOTIFY_RATE_LOCK:
        while _NOTIFY_TIMESTAMPS and (now - _NOTIFY_TIMESTAMPS[0]) >= _NOTIFY_RATE_WINDOW:
            _NOTIFY_TIMESTAMPS.popleft()
        if len(_NOTIFY_TIMESTAMPS) >= _NOTIFY_RATE_LIMIT:
            return {
                "ok": False,
                "rate_limited": True,
                "error": f"Limite atteinte : maximum {_NOTIFY_RATE_LIMIT} notifications par minute.",
            }
        _NOTIFY_TIMESTAMPS.append(now)

    payload: dict[str, Any] = {"message": msg}
    clean_title = str(title_val).strip() if title_val is not None and str(title_val).strip() else None
    if clean_title:
        payload["title"] = clean_title

    clean_prio = str(priority_val).strip().lower() if priority_val is not None and str(priority_val).strip() else None
    if clean_prio:
        if clean_prio in {"high", "urgent", "critical", "haute", "urgente", "critique"}:
            payload["data"] = {"ttl": 0, "priority": "high", "importance": "high"}
        elif clean_prio in {"low", "min", "basse", "faible"}:
            payload["data"] = {"priority": "low", "importance": "low"}
        elif clean_prio in {"normal", "default", "normale"}:
            payload["data"] = {"priority": "normal"}
        else:
            payload["data"] = {"priority": clean_prio}

    if resolved_img:
        data_dict = payload.setdefault("data", {})
        data_dict["image"] = resolved_img
        if svc_name.startswith("mobile_app_"):
            data_dict.setdefault("sticky", "true")
            if resolved_cam:
                data_dict.setdefault("clickAction", f"entityId:{resolved_cam}")

    res = _ha_request("POST", f"/api/services/notify/{svc_name}", payload)
    if not res.get("ok"):
        return {
            "ok": False,
            "target": f"notify.{svc_name}",
            "error": res.get("error", "Échec de l'envoi de la notification Home Assistant."),
        }
    out: dict[str, Any] = {
        "ok": True,
        "target": f"notify.{svc_name}",
        "title": clean_title,
        "message": msg,
        "priority": clean_prio,
    }
    if resolved_cam:
        out["camera"] = resolved_cam
    if resolved_img:
        out["image"] = resolved_img
    return out


_ha_notify = ha_notify


def ha_camera_snapshot(args: dict[str, Any]) -> dict[str, Any]:
    entity_id = str(args.get("entity_id", "")).strip()
    question = str(args.get("question", "Décris brièvement en français ce qui se passe sur cette caméra.")).strip()
    if not entity_id:
        return {"ok": False, "error": "Paramètre 'entity_id' requis (ex: camera.ajax_000030d529ca_camera_salon_main)."}

    # Permet aussi une description naturelle ("entrée", "salon") en résolvant vers camera.*
    if not entity_id.lower().startswith("camera."):
        search = ha_search_devices({"query": entity_id, "domain": "camera"})
        matches = search.get("matches", []) if search.get("ok") else []
        if matches:
            entity_id = str(matches[0]["entity_id"])

    entity_id = entity_id.strip().lower()
    if not _is_valid_entity_id(entity_id) or not entity_id.startswith("camera."):
        return {
            "ok": False,
            "error": f"Identifiant caméra invalide : {entity_id!r} (format attendu : camera.nom_camera).",
        }

    url, token = _ha_config()
    if not url or not token or token.startswith("PUT-YOUR-"):
        return {
            "ok": False,
            "error": "Home Assistant n'est pas encore configuré (JARVIS_HA_TOKEN ou E:\\JARVISPC\\config.json).",
        }

    req = urllib.request.Request(
        f"{url}/api/camera_proxy/{entity_id}",
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    out_dir = PROJECT_ROOT / "captures_screen"
    out_dir.mkdir(parents=True, exist_ok=True)
    img_path = out_dir / "ha_cam_latest.jpg"
    tmp_path: Path | None = None
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            img_bytes = resp.read()
        if not img_bytes:
            return {"ok": False, "error": f"Image vide reçue pour la caméra {entity_id}."}
        safe_prefix = f"ha_cam_{re.sub(r'[^a-z0-9_]+', '_', entity_id)}_"
        with tempfile.NamedTemporaryFile(dir=out_dir, prefix=safe_prefix, suffix=".jpg.tmp", delete=False) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(img_bytes)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
    except Exception as exc:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        return {
            "ok": False,
            "error": _redact_secrets(f"Impossible de capturer la caméra {entity_id} : {exc}", extra_secrets=(token,)),
        }

    try:
        cfg = _load_config_dict()
        vcfg = cfg.get("vision", {}) if isinstance(cfg.get("vision"), dict) else {}
        res = analyze_image_with_local_model(
            tmp_path,
            question,
            vcfg.get("base_url", "http://127.0.0.1:11434/v1"),
            vcfg.get("model", cfg.get("brains", {}).get("normal", {}).get("model", "qwen3.8:latest")),
            vcfg.get("api_key", "ollama"),
        )
        os.replace(tmp_path, img_path)
        tmp_path = None
        res["entity_id"] = entity_id
        res["snapshot"] = str(img_path)
        return res
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


_ha_camera_snapshot = ha_camera_snapshot


# ==============================================================================
# REGISTRE DES OUTILS JARVIS
# ==============================================================================
TOOLS = [
    {
        "name": "ha_control",
        "description": (
            "Pilote intelligemment un appareil ou script Home Assistant par entity_id exact ou nom français "
            "(ex: 'lancer france info sur reveil', 'PC Imprimante 3D', 'camera entree sur reveil', 'tv salon', 'lumiere salon', 'volet salon'). "
            "Inclut les raccourcis 'launch_app' (YouTube, Netflix, Prime Video, Disney+, Plex, Spotify, Molotov, Canal+, Twitch, France.tv sur la TV) "
            "et 'stream_to_tv' (affiche une caméra 'entrée' ou 'salon' sur la TV via camera.play_stream). "
            "Les actions critiques (alarme Ajax, serrures, sirènes, portail/garage, four NEFF, arrêt/redémarrage serveur ou PC) "
            "retournent un confirmation_code (valide 90s) et exigent confirm=true + confirmation_code après validation de Monsieur."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": "entity_id exact (ex: script.lancer_radio_reveil, remote.salon_televiseur_du_salon) ou nom naturel français (ex: 'france info sur reveil', 'tv salon', 'entrée', 'salon').",
                },
                "action": {
                    "type": "string",
                    "description": (
                        "Action souhaitée : auto (défaut), on, off, toggle, run, press, play, pause, stop, "
                        "media_next_track, media_previous_track, select_source, play_media, launch_app, stream_to_tv, "
                        "volume_up, volume_down, volume_mute, volume_set, send_command, open, close, set_cover_position, "
                        "set_percentage, set_temperature, set_hvac_mode, set_fan_mode, set_preset_mode, rgb_color, "
                        "color_temp_kelvin, brightness, arm_home, arm_away, disarm."
                    ),
                },
                "value": {
                    "description": "Valeur optionnelle (nom d'application pour launch_app : YouTube/Netflix/Prime Video/Disney+/Plex/Spotify/Molotov/Canal+/Twitch/France.tv, media_player.* pour stream_to_tv, luminosité/position/vitesse 0..100, rgb_color [R,G,B], color_temp_kelvin, température °C, hvac_mode, source TV, commande télécommande, code alarme).",
                },
                "rgb_color": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Couleur RGB optionnelle [R, G, B] (0..255) pour light.",
                },
                "color_temp_kelvin": {
                    "type": "integer",
                    "description": "Température de couleur optionnelle en Kelvin (ex: 2700, 4000) pour light.",
                },
                "transition": {
                    "type": "number",
                    "description": "Durée de transition optionnelle en secondes pour light.",
                },
                "confirm": {
                    "type": "boolean",
                    "description": "Mettre à true UNIQUEMENT après confirmation explicite de Monsieur pour une action critique bloquée.",
                },
                "confirmation_code": {
                    "type": "string",
                    "description": "Code court (TTL 90s) retourné par le 1er appel critique bloqué, obligatoire avec confirm=true.",
                },
            },
            "required": ["target"],
        },
        "execute": ha_control,
    },
    {
        "name": "ha_search_devices",
        "description": (
            "Recherche floue (sans accent, synonymes français) parmi TOUTES les entités Home Assistant "
            "(ex: 'france info', 'télé salon', 'four neff', 'caméra entrée', 'encre imprimante', 'alarme ajax')."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Mots-clés français ou techniques à rechercher.",
                },
                "domain": {
                    "type": "string",
                    "description": "Filtre optionnel par domaine HA (script, media_player, switch, camera, button, light, climate, cover, fan, sensor, etc.).",
                },
            },
            "required": ["query"],
        },
        "execute": ha_search_devices,
    },
    {
        "name": "ha_list_devices",
        "description": (
            "Liste les appareils et scripts Home Assistant en priorisant les entités contrôlables "
            "(scripts, TV/audio, caméras, prises/PC, lumières, clim, volets, ventilateurs, boutons, alarme) avec comptage par domaine."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "domain": {
                    "type": "string",
                    "description": "Filtre optionnel : script, media_player, switch, camera, button, remote, alarm_control_panel, light, climate, cover, fan, automation, sensor, weather.",
                },
            },
        },
        "execute": ha_list_devices,
    },
    {
        "name": "ha_get_state",
        "description": "Consulte l'état en direct d'une entité Home Assistant précise (ex: température du four, niveau d'encre, batterie, état TV).",
        "parameters": {
            "type": "object",
            "properties": {
                "entity_id": {
                    "type": "string",
                    "description": "Identifiant Home Assistant exact (ex: sensor.hp_officejet_5740_series_black_ink).",
                },
            },
            "required": ["entity_id"],
        },
        "execute": ha_get_state,
    },
    {
        "name": "ha_call_service",
        "description": (
            "Appel avancé direct d'un service Home Assistant (domain/service + service_data). "
            "Protégé par garde-fou de sécurité : confirm=true + confirmation_code (TTL 90s) requis après accord explicite de Monsieur pour les appels/entités critiques."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "domain": {
                    "type": "string",
                    "description": "Domaine HA (ex: script, switch, media_player, remote, light, climate, cover, fan).",
                },
                "service": {
                    "type": "string",
                    "description": "Service HA (ex: turn_on, turn_off, toggle, send_command, volume_set, set_cover_position).",
                },
                "entity_id": {
                    "type": "string",
                    "description": "Identifiant d'entité optionnel (injecté automatiquement dans service_data si absent).",
                },
                "service_data": {
                    "type": "object",
                    "description": "Paramètres JSON transmis au service (ex: {'entity_id': 'media_player.televiseur_du_salon_2'}).",
                },
                "confirm": {
                    "type": "boolean",
                    "description": "Mettre à true UNIQUEMENT après confirmation explicite de Monsieur pour une action critique.",
                },
                "confirmation_code": {
                    "type": "string",
                    "description": "Code court (TTL 90s) retourné par le 1er appel critique bloqué, obligatoire avec confirm=true.",
                },
            },
            "required": ["domain", "service"],
        },
        "execute": ha_call_service,
    },
    {
        "name": "ha_notify",
        "description": (
            "Envoie une notification push sur le téléphone ou une cible notify.* découverte via Home Assistant "
            "(priorise notify.mobile_app_*, rate-limit 10/min), avec possibilité de joindre un instantané caméra live ('camera' ou 'image')."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "Contenu du message à envoyer.",
                },
                "title": {
                    "type": "string",
                    "description": "Titre optionnel de la notification.",
                },
                "target": {
                    "type": "string",
                    "description": "Cible optionnelle (ex: notify.mobile_app_s26_ultra_francis ou 's26'). Par défaut, utilise default_notify_target ou le premier mobile_app_*.",
                },
                "priority": {
                    "type": "string",
                    "description": "Priorité optionnelle : normal, high, urgent, critical, low.",
                },
                "camera": {
                    "type": "string",
                    "description": "Privilégie CE paramètre pour joindre une photo live de caméra à la notification (ex: 'entrée', 'salon' ou camera.*).",
                },
                "image": {
                    "type": "string",
                    "description": "Chemin ou URL HA optionnel (ex: '/api/camera_proxy/camera.ajax_000030d53be0_camera_entree_main'). NE JAMAIS passer de chemin Windows local.",
                },
            },
            "required": ["message"],
        },
        "execute": ha_notify,
    },
    {
        "name": "ha_camera_snapshot",
        "description": "Capture une image en direct d'une caméra Home Assistant (salon ou entrée) et l'analyse avec le modèle vision local.",
        "parameters": {
            "type": "object",
            "properties": {
                "entity_id": {
                    "type": "string",
                    "description": "Identifiant de la caméra (ex: camera.ajax_000030d529ca_camera_salon_main ou 'salon' / 'entrée').",
                },
                "question": {
                    "type": "string",
                    "description": "Question sur la scène filmée (ex: 'Y a-t-il quelqu'un devant la porte ?').",
                },
            },
            "required": ["entity_id"],
        },
        "execute": ha_camera_snapshot,
    },
]
