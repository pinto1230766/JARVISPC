"""Plugin Jarvis : ouverture de pages navigateur, lecture YouTube sur le PC et recherche de vols."""

import urllib.parse
import webbrowser
from typing import Any

from plugins import web_search as _ws

ROUTING_KEYWORDS = [
    "navigateur",
    "ouvre le site",
    "ouvre l'url",
    "youtube sur le pc",
    "vidéo youtube",
    "video youtube",
    "vol ",
    "vols ",
    "billet d'avion",
    "billets d'avion",
    "avion",
    "flight",
    "google flights",
]


def _open_url_browser(args: dict[str, Any]) -> dict[str, Any]:
    url = str(args.get("url") or "").strip()
    if not url:
        return {"ok": False, "error": "Paramètre 'url' requis."}
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    ok_ssrf, err_ssrf = _ws._validate_url_ssrf(url)
    if not ok_ssrf:
        return {"ok": False, "error": err_ssrf}

    opened = webbrowser.open(url, new=2)
    return {"ok": bool(opened), "url": url, "message": f"URL ouverte dans le navigateur : {url}"}


def _play_youtube_pc(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query") or "").strip()
    if not query:
        return {"ok": False, "error": "Paramètre 'query' requis."}

    chosen_url = ""
    chosen_title = ""
    res = _ws._web_search({"query": f"site:youtube.com/watch {query}", "max_results": 5})
    if res.get("ok"):
        for item in res.get("results") or []:
            u = str(item.get("url") or "")
            if "youtube.com/watch" in u or "youtu.be/" in u:
                chosen_url = u
                chosen_title = str(item.get("title") or query)
                break

    if not chosen_url:
        chosen_url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
        chosen_title = f"Recherche YouTube : {query}"

    ok_ssrf, err_ssrf = _ws._validate_url_ssrf(chosen_url)
    if not ok_ssrf:
        return {"ok": False, "error": err_ssrf}

    opened = webbrowser.open(chosen_url, new=2)
    return {
        "ok": bool(opened),
        "title": chosen_title,
        "url": chosen_url,
        "direct_video": "youtube.com/watch" in chosen_url or "youtu.be/" in chosen_url,
    }


def _search_flights(args: dict[str, Any]) -> dict[str, Any]:
    origin = str(args.get("origin") or "").strip()
    destination = str(args.get("destination") or "").strip()
    date_depart = str(args.get("date_depart") or "").strip()
    date_return = str(args.get("date_return") or "").strip()
    open_browser = bool(args.get("open_browser", False))

    if not origin or not destination:
        return {"ok": False, "error": "Les paramètres 'origin' et 'destination' sont requis."}

    q_parts = [f"Flights from {origin} to {destination}"]
    if date_depart:
        q_parts.append(f"on {date_depart}")
    if date_return:
        q_parts.append(f"returning {date_return}")
    gf_query = " ".join(q_parts)
    gf_url = "https://www.google.com/travel/flights?q=" + urllib.parse.quote_plus(gf_query)

    web_q = f"vol {origin} {destination} {date_depart} prix".strip()
    web_res = _ws._web_search({"query": web_q, "max_results": 4})

    opened = False
    if open_browser:
        ok_ssrf, _ = _ws._validate_url_ssrf(gf_url)
        if ok_ssrf:
            opened = bool(webbrowser.open(gf_url, new=2))

    return {
        "ok": True,
        "origin": origin,
        "destination": destination,
        "date_depart": date_depart or None,
        "date_return": date_return or None,
        "google_flights_url": gf_url,
        "opened_in_browser": opened,
        "web_results": web_res.get("results", []) if web_res.get("ok") else [],
    }


TOOLS = [
    {
        "name": "open_url_browser",
        "description": "Ouvre une URL publique sécurisée (anti-SSRF) dans le navigateur web par défaut du PC.",
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL publique à ouvrir (https://...)."},
            },
            "required": ["url"],
        },
        "execute": _open_url_browser,
    },
    {
        "name": "play_youtube_pc",
        "description": "Recherche et ouvre directement une vidéo YouTube dans le navigateur du PC Windows.",
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Titre ou sujet de la vidéo YouTube à lancer sur le PC."},
            },
            "required": ["query"],
        },
        "execute": _play_youtube_pc,
    },
    {
        "name": "search_flights",
        "description": "Recherche des vols (lien direct Google Flights + résultats web de tarifs) entre une ville de départ et une destination.",
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "origin": {"type": "string", "description": "Ville ou aéroport de départ (ex: 'Paris', 'Lyon')."},
                "destination": {"type": "string", "description": "Ville ou aéroport d'arrivée (ex: 'Lisbonne', 'Tokyo')."},
                "date_depart": {"type": "string", "description": "Date de départ souhaitée (optionnel, ex: '2026-12-20')."},
                "date_return": {"type": "string", "description": "Date de retour souhaitée (optionnel)."},
                "open_browser": {"type": "boolean", "description": "Ouvrir directement Google Flights dans le navigateur (défaut false)."},
            },
            "required": ["origin", "destination"],
        },
        "execute": _search_flights,
    },
]
