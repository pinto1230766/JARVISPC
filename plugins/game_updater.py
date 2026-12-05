"""Plugin Jarvis : détection, lancement et mises à jour de jeux installés (Steam & Epic Games)."""

import json
import os
import re
import webbrowser
from pathlib import Path
from typing import Any

ROUTING_KEYWORDS = [
    "mes jeux",
    "liste des jeux",
    "lance le jeu",
    "lancer le jeu",
    "steam",
    "epic games",
    "mise à jour jeu",
    "mises à jour jeux",
    "téléchargements steam",
]

_DEFAULT_STEAM_DIRS = [
    Path(r"C:\Program Files (x86)\Steam\steamapps"),
    Path(r"C:\SteamLibrary\steamapps"),
    Path(r"D:\SteamLibrary\steamapps"),
    Path(r"E:\SteamLibrary\steamapps"),
    Path(r"I:\SteamLibrary\steamapps"),
    Path(r"I:\Steam\steamapps"),
    Path(r"I:\JEUX\SteamLibrary\steamapps"),
]
_EPIC_MANIFESTS_DIR = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")


def _discover_steam_libraries() -> list[Path]:
    found: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        key = str(p).lower()
        if key not in seen and p.is_dir():
            seen.add(key)
            found.append(p)

    for base in _DEFAULT_STEAM_DIRS:
        _add(base)
        vdf = base / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                txt = vdf.read_text(encoding="utf-8", errors="ignore")
                for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                    lib = Path(m.group(1).replace("\\\\", "\\")) / "steamapps"
                    _add(lib)
            except Exception:
                pass
    return found


def _scan_installed_games() -> list[dict[str, str]]:
    games: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for lib in _discover_steam_libraries():
        for acf in sorted(lib.glob("appmanifest_*.acf")):
            try:
                txt = acf.read_text(encoding="utf-8", errors="ignore")
                m_id = re.search(r'"appid"\s+"(\d+)"', txt)
                m_name = re.search(r'"name"\s+"([^"]+)"', txt)
                if m_id and m_name:
                    appid = m_id.group(1)
                    key = f"steam:{appid}"
                    if key not in seen_ids:
                        seen_ids.add(key)
                        games.append(
                            {
                                "name": m_name.group(1).strip(),
                                "launcher": "steam",
                                "id": appid,
                                "launch_uri": f"steam://rungameid/{appid}",
                            }
                        )
            except Exception:
                continue

    if _EPIC_MANIFESTS_DIR.is_dir():
        for item in sorted(_EPIC_MANIFESTS_DIR.glob("*.item")):
            try:
                data = json.loads(item.read_text(encoding="utf-8", errors="ignore"))
                name = str(data.get("DisplayName") or "").strip()
                app_name = str(data.get("AppName") or "").strip()
                if name and app_name:
                    key = f"epic:{app_name}"
                    if key not in seen_ids:
                        seen_ids.add(key)
                        games.append(
                            {
                                "name": name,
                                "launcher": "epic",
                                "id": app_name,
                                "launch_uri": f"com.epicgames.launcher://apps/{app_name}?action=launch&silent=true",
                            }
                        )
            except Exception:
                continue

    games.sort(key=lambda g: g["name"].lower())
    return games


def _list_installed_games(args: dict[str, Any]) -> dict[str, Any]:
    filt = str(args.get("filter") or "").strip().lower()
    games = _scan_installed_games()
    if filt:
        games = [g for g in games if filt in g["name"].lower() or filt == g["launcher"]]
    return {"ok": True, "count": len(games), "games": games[:50]}


def _launch_game(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("game_name") or "").strip().lower()
    if not query:
        return {"ok": False, "error": "Paramètre 'game_name' requis."}

    games = _scan_installed_games()
    matches = [g for g in games if query == g["name"].lower()] or [g for g in games if query in g["name"].lower()]
    if not matches:
        return {"ok": False, "error": f"Aucun jeu installé correspondant à '{args.get('game_name')}'.", "available_count": len(games)}
    if len(matches) > 1:
        return {
            "ok": False,
            "ambiguous": True,
            "error": "Plusieurs jeux correspondent : précise le nom exact.",
            "matches": [g["name"] for g in matches[:10]],
        }

    game = matches[0]
    try:
        os.startfile(game["launch_uri"])  # type: ignore[attr-defined]
        launched = True
    except Exception:
        launched = bool(webbrowser.open(game["launch_uri"]))
    return {"ok": launched, "game": game["name"], "launcher": game["launcher"], "uri": game["launch_uri"]}


def _open_game_launcher_updates(args: dict[str, Any]) -> dict[str, Any]:
    launcher = str(args.get("launcher") or "steam").strip().lower()
    if launcher == "epic":
        uri = "com.epicgames.launcher://store/library"
    else:
        launcher = "steam"
        uri = "steam://open/downloads"
    try:
        os.startfile(uri)  # type: ignore[attr-defined]
        ok = True
    except Exception:
        ok = bool(webbrowser.open(uri))
    return {"ok": ok, "launcher": launcher, "uri": uri, "message": f"Fenêtre des mises à jour {launcher.capitalize()} ouverte."}


TOOLS = [
    {
        "name": "list_installed_games",
        "description": "Liste les jeux PC installés détectés dans Steam et Epic Games.",
        "parameters": {
            "type": "object",
            "properties": {
                "filter": {"type": "string", "description": "Filtre optionnel par nom de jeu ou launcher ('steam', 'epic')."},
            },
            "required": [],
        },
        "execute": _list_installed_games,
    },
    {
        "name": "launch_game",
        "description": "Lance un jeu installé (Steam ou Epic Games) par son nom.",
        "parameters": {
            "type": "object",
            "properties": {
                "game_name": {"type": "string", "description": "Nom du jeu à lancer."},
            },
            "required": ["game_name"],
        },
        "execute": _launch_game,
    },
    {
        "name": "open_game_launcher_updates",
        "description": "Ouvre la page des téléchargements / mises à jour de Steam ou Epic Games.",
        "parameters": {
            "type": "object",
            "properties": {
                "launcher": {"type": "string", "description": "'steam' (défaut) ou 'epic'."},
            },
            "required": [],
        },
        "execute": _open_game_launcher_updates,
    },
]
