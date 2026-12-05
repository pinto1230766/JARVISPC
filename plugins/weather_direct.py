"""Plugin Jarvis : météo directe en temps réel via Open-Meteo (gratuit, sans clé API, anti-SSRF)."""

import json
import urllib.parse
import urllib.request
from typing import Any

from plugins import web_search as _ws

ROUTING_KEYWORDS = [
    "météo",
    "meteo",
    "temps qu'il fait",
    "quel temps",
    "pluie",
    "température extérieure",
    "temperature exterieure",
    "prévisions",
    "previsions",
    "ensoleillé",
    "orage",
]

_WMO_FR: dict[int, str] = {
    0: "Ciel dégagé",
    1: "Principalement dégagé",
    2: "Partiellement nuageux",
    3: "Couvert",
    45: "Brouillard",
    48: "Brouillard givrant",
    51: "Bruine légère",
    53: "Bruine modérée",
    55: "Bruine dense",
    56: "Bruine verglaçante légère",
    57: "Bruine verglaçante dense",
    61: "Pluie faible",
    63: "Pluie modérée",
    65: "Pluie forte",
    66: "Pluie verglaçante faible",
    67: "Pluie verglaçante forte",
    71: "Chute de neige faible",
    73: "Chute de neige modérée",
    75: "Chute de neige forte",
    77: "Grains de neige",
    80: "Averses faibles",
    81: "Averses modérées",
    82: "Averses violentes",
    85: "Averses de neige faibles",
    86: "Averses de neige fortes",
    95: "Orage",
    96: "Orage avec grêle faible",
    99: "Orage avec grêle forte",
}


def _http_get_json(url: str, timeout: int = 10) -> dict[str, Any]:
    ok_ssrf, err_ssrf = _ws._validate_url_ssrf(url)
    if not ok_ssrf:
        raise ValueError(err_ssrf)
    opener = urllib.request.build_opener(_ws._SafeRedirectHandler())
    req = urllib.request.Request(url, headers={"User-Agent": _ws.USER_AGENT})
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read(512 * 1024).decode("utf-8", errors="replace"))


def _get_weather(args: dict[str, Any]) -> dict[str, Any]:
    city = str(args.get("city") or "Paris").strip()
    if not city:
        city = "Paris"
    try:
        days = max(1, min(int(args.get("days", 3)), 7))
    except (ValueError, TypeError):
        days = 3

    geo_url = (
        "https://geocoding-api.open-meteo.com/v1/search?"
        + urllib.parse.urlencode({"name": city, "count": 1, "language": "fr", "format": "json"})
    )
    try:
        geo = _http_get_json(geo_url)
    except Exception as exc:
        return {"ok": False, "city": city, "error": f"Géocodage météo impossible : {exc}"}

    results = geo.get("results") or []
    if not results:
        return {"ok": False, "city": city, "error": f"Ville '{city}' introuvable."}

    loc = results[0]
    lat = loc["latitude"]
    lon = loc["longitude"]
    resolved_name = loc.get("name", city)
    country = loc.get("country", "")
    admin1 = loc.get("admin1", "")

    wx_url = (
        "https://api.open-meteo.com/v1/forecast?"
        + urllib.parse.urlencode(
            {
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "forecast_days": days,
                "timezone": "auto",
            }
        )
    )
    try:
        wx = _http_get_json(wx_url)
    except Exception as exc:
        return {"ok": False, "city": resolved_name, "error": f"Récupération météo impossible : {exc}"}

    cur = wx.get("current") or {}
    cur_code = int(cur.get("weather_code", 0) or 0)
    daily = wx.get("daily") or {}
    dates = daily.get("time") or []
    tmax = daily.get("temperature_2m_max") or []
    tmin = daily.get("temperature_2m_min") or []
    pcodes = daily.get("weather_code") or []
    rain_prob = daily.get("precipitation_probability_max") or []

    forecast: list[dict[str, Any]] = []
    for i, d in enumerate(dates[:days]):
        code_i = int(pcodes[i]) if i < len(pcodes) and pcodes[i] is not None else 0
        forecast.append(
            {
                "date": d,
                "condition": _WMO_FR.get(code_i, f"Code {code_i}"),
                "temp_min_c": tmin[i] if i < len(tmin) else None,
                "temp_max_c": tmax[i] if i < len(tmax) else None,
                "rain_prob_pct": rain_prob[i] if i < len(rain_prob) else None,
            }
        )

    return {
        "ok": True,
        "location": ", ".join(p for p in (resolved_name, admin1, country) if p),
        "current": {
            "temperature_c": cur.get("temperature_2m"),
            "feels_like_c": cur.get("apparent_temperature"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "wind_kmh": cur.get("wind_speed_10m"),
            "condition": _WMO_FR.get(cur_code, f"Code {cur_code}"),
        },
        "forecast": forecast,
        "source": "Open-Meteo",
    }


TOOLS = [
    {
        "name": "get_weather",
        "description": (
            "Donne la météo en temps réel et les prévisions (1 à 7 jours) pour une ville via Open-Meteo "
            "(température, ressenti, vent, humidité, risque de pluie, sans clé API)."
        ),
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "Nom de la ville (ex: 'Paris', 'Lyon', 'Marseille')."},
                "days": {"type": "integer", "description": "Nombre de jours de prévisions (1 à 7, défaut 3)."},
            },
            "required": ["city"],
        },
        "execute": _get_weather,
    }
]
