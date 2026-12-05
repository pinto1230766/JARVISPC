"""Tests unitaires offline pour les nouvelles fonctionnalités inspirées d'ULTRON."""

from pathlib import Path
from typing import Any

import pytest

import server
from plugins import browser_youtube, game_updater, messaging, reminders_routines, weather_direct


def test_weather_direct_open_meteo_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get_json(url: str, timeout: int = 10) -> dict[str, Any]:
        if "geocoding-api.open-meteo.com" in url:
            return {"results": [{"name": "Lyon", "admin1": "Auvergne-Rhône-Alpes", "country": "France", "latitude": 45.75, "longitude": 4.85}]}
        return {
            "current": {
                "temperature_2m": 12.5,
                "apparent_temperature": 11.0,
                "relative_humidity_2m": 65,
                "weather_code": 2,
                "wind_speed_10m": 14.2,
            },
            "daily": {
                "time": ["2026-12-05", "2026-12-06"],
                "temperature_2m_max": [14.0, 15.0],
                "temperature_2m_min": [6.0, 7.0],
                "weather_code": [2, 61],
                "precipitation_probability_max": [20, 70],
            },
        }

    monkeypatch.setattr(weather_direct, "_http_get_json", fake_get_json)
    res = weather_direct._get_weather({"city": "Lyon", "days": 2})
    assert res["ok"] is True
    assert "Lyon" in res["location"]
    assert res["current"]["temperature_c"] == 12.5
    assert res["current"]["condition"] == "Partiellement nuageux"
    assert len(res["forecast"]) == 2
    assert res["forecast"][1]["condition"] == "Pluie faible"


def test_reminders_set_list_cancel_and_fire(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reminders_routines, "DATA_FILE", tmp_path / "reminders.json")
    monkeypatch.setattr(reminders_routines, "_ensure_watcher", lambda: None)
    notified: list[tuple[str, str]] = []
    monkeypatch.setattr(reminders_routines, "_notify_user", lambda title, msg: (notified.append((title, msg)) or True))

    r1 = reminders_routines._set_reminder({"message": "Sortir le plat du four", "delay_minutes": 10})
    assert r1["ok"] is True
    rid = r1["reminder"]["id"]

    listed = reminders_routines._list_reminders({})
    assert listed["ok"] is True and listed["count"] == 1

    # Simule l'échéance dépassée
    fired = reminders_routines._check_due_reminders_once(now_ts=r1["reminder"]["due_ts"] + 5)
    assert fired == 1
    assert len(notified) == 1 and "four" in notified[0][1]

    # Annulation d'un second rappel
    r2 = reminders_routines._set_reminder({"message": "Appeler le garage", "delay_minutes": 30})
    c2 = reminders_routines._cancel_reminder({"reminder_id": r2["reminder"]["id"]})
    assert c2["ok"] is True
    assert reminders_routines._list_reminders({})["count"] == 0


def test_browser_youtube_and_flights(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(browser_youtube.webbrowser, "open", lambda u, new=2: (opened.append(u) or True))
    monkeypatch.setattr(browser_youtube._ws, "_validate_url_ssrf", lambda u: (not u.startswith("http://127."), "SSRF bloqué"))
    monkeypatch.setattr(
        browser_youtube._ws,
        "_web_search",
        lambda args: {
            "ok": True,
            "results": [{"title": "Iron Man Theme", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "snippet": "..."}],
        },
    )

    assert browser_youtube._open_url_browser({"url": "http://127.0.0.1:4700"})["ok"] is False
    assert browser_youtube._open_url_browser({"url": "https://example.org"})["ok"] is True
    yt = browser_youtube._play_youtube_pc({"query": "Iron Man"})
    assert yt["ok"] is True and yt["direct_video"] is True and "youtube.com/watch" in opened[-1]

    fl = browser_youtube._search_flights({"origin": "Paris", "destination": "Lisbonne", "date_depart": "2026-12-20"})
    assert fl["ok"] is True and "google.com/travel/flights" in fl["google_flights_url"]


def test_messaging_requires_two_step_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(messaging.webbrowser, "open", lambda u, new=2: (opened.append(u) or True))

    w1 = messaging._send_whatsapp_message({"phone": "0612345678", "message": "Salut !"})
    assert w1["ok"] is False and w1["needs_confirmation"] is True
    code = w1["confirmation_code"]
    assert len(opened) == 0

    w2 = messaging._send_whatsapp_message({"phone": "0612345678", "message": "Salut !", "confirm": True, "confirmation_code": code})
    assert w2["ok"] is True and "wa.me/33612345678" in opened[-1]

    m1 = messaging._send_email_draft({"to": "test@example.org", "subject": "Hello", "body": "Corps"})
    assert m1["ok"] is False and m1["needs_confirmation"] is True
    m2 = messaging._send_email_draft({"to": "test@example.org", "subject": "Hello", "body": "Corps", "confirm": True, "confirmation_code": m1["confirmation_code"]})
    assert m2["ok"] is True and opened[-1].startswith("mailto:test%40example.org")


def test_game_updater_scans_steam_acf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    steamapps = tmp_path / "steamapps"
    steamapps.mkdir()
    (steamapps / "appmanifest_1091500.acf").write_text('"AppState"\n{\n  "appid" "1091500"\n  "name" "Cyberpunk 2077"\n}\n', encoding="utf-8")
    monkeypatch.setattr(game_updater, "_discover_steam_libraries", lambda: [steamapps])
    monkeypatch.setattr(game_updater, "_EPIC_MANIFESTS_DIR", tmp_path / "no_epic")

    res = game_updater._list_installed_games({})
    assert res["ok"] is True and res["count"] == 1
    assert res["games"][0]["name"] == "Cyberpunk 2077"
    assert res["games"][0]["launch_uri"] == "steam://rungameid/1091500"


def test_pronunciation_dict_in_clean_text_for_tts() -> None:
    out = server._clean_text_for_tts("J.A.R.V.I.S surveille la VRAM et Tailscale via Home Assistant.")
    assert "Jarvis" in out
    assert "Vé-ram" in out
    assert "Tailskale" in out
    assert "Home Assistante" in out
