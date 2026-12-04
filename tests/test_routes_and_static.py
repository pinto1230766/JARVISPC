"""Tests de base : routes vocales, détection tâches Open WebUI, nettoyage TTS, fichiers statiques."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import server as jarvis

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_detect_route_positives_and_negatives() -> None:
    positives = [
        ("passe sur le cerveau non censuré", "switch_uncensored"),
        ("reviens sur le cerveau normal", "switch_normal"),
        ("quel cerveau utilises-tu ?", "which_brain"),
        ("active le mode gaming", "gaming_on"),
        ("fin du mode gaming", "gaming_off"),
        ("passe sur la voix locale", "switch_voice_piper"),
        ("passe sur la voix henri", "switch_voice_edge"),
        ("utilise le modèle qwen3.8", "switch_custom_model"),
        ("compare sur la meilleure stratégie", "compare_live"),
    ]
    for phrase, expected in positives:
        route, _ = jarvis.detect_route(phrase)
        assert route == expected, f"Route inattendue pour {phrase!r}: {route}"

    negatives = [
        "Est-ce que je dois utiliser le cerveau non censuré pour ça ?",
        "Explique-moi la différence entre le cerveau normal et non censuré.",
        "Quels fichiers sont sur mon disque E ?",
        "Combien de notes ai-je dans ma galaxie ?",
    ]
    for phrase in negatives:
        assert jarvis.detect_route(phrase)[0] is None


def test_dont_hold_back_detection() -> None:
    assert jarvis.detect_dont_hold_back("Que penses-tu de ça ? Ne te retiens pas.")
    assert jarvis.detect_dont_hold_back("Don't hold back.")
    assert not jarvis.detect_dont_hold_back("Ne retiens pas la sortie de vendredi.")
    assert jarvis.is_only_dont_hold_back("Ne te retiens pas")
    assert not jarvis.is_only_dont_hold_back("Critique mon code, ne te retiens pas")


def test_openwebui_task_prompt_detection() -> None:
    assert jarvis.is_openwebui_task_prompt("### Task:\nGenerate a concise title")
    assert jarvis.is_openwebui_task_prompt("Create a concise 3-5 word title")
    assert not jarvis.is_openwebui_task_prompt("Quel temps fait-il à Lyon ?")


def test_clean_text_for_tts_strips_think_and_footer() -> None:
    raw = "<think>raisonnement interne</think>Bonjour **Monsieur**.\n\n---\n*Actions PC exécutées :*\n- `pc_info` → OK"
    cleaned = jarvis._clean_text_for_tts(raw)
    assert "raisonnement" not in cleaned
    assert "Actions PC" not in cleaned
    assert "pc_info" not in cleaned
    assert cleaned == "Bonjour Monsieur."


def test_notes_index_json_is_valid_pure_json() -> None:
    idx_path = PROJECT_ROOT / "notes_index.json"
    assert idx_path.is_file()
    data = json.loads(idx_path.read_text(encoding="utf-8"))
    assert isinstance(data.get("nodes"), list) and len(data["nodes"]) > 0
    assert isinstance(data.get("links"), list)
    assert (PROJECT_ROOT / "notes" / "_context" / "PROFIL.md").is_file()


def test_ha_script_vocal_routes_detection_and_negatives() -> None:
    positives = [
        ("Mode cinéma", "script.mode_cinema"),
        ("mode cinema", "script.mode_cinema"),
        ("Hey Jarvis, lance le mode cinéma s'il te plaît !", "script.mode_cinema"),
        ("Mets la scène mode cinema, Jarvis.", "script.mode_cinema"),
        ("Je pars", "script.je_pars"),
        ("Dis Jarvis, je pars de la maison", "script.je_pars"),
        ("Active le script je pars maintenant", "script.je_pars"),
        ("Je rentre", "script.je_rentre"),
        ("OK Jarvis, je rentre chez moi s’il te plaît", "script.je_rentre"),
        ("Je rentre à la maison", "script.je_rentre"),
        ("Bonne nuit", "script.bonne_nuit"),
        ("Bonne nuit à demain, Jarvis !", "script.bonne_nuit"),
        ("Lance bonne nuit", "script.bonne_nuit"),
    ]
    for phrase, expected_eid in positives:
        route, arg = jarvis.detect_route(phrase)
        assert (route, arg) == ("ha_script", expected_eid), f"Route HA inattendue pour {phrase!r}: {(route, arg)}"

    negatives = [
        "Je pars en vacances demain matin pour visiter un musée à Paris avec toute ma famille",
        "Quand je rentre tard du travail le soir, j'aime écouter de la musique calme dans le salon",
        "Est-ce que le mode cinéma de la télévision consomme plus d'électricité que le mode standard ?",
        "Souhaite bonne nuit à mon ami Pierre par message demain soir s'il te plaît",
        "Je pars " + ("très loin " * 8),
    ]
    for phrase in negatives:
        route, arg = jarvis.detect_route(phrase)
        assert route is None, f"Faux positif sur {phrase!r}: {(route, arg)}"


def test_ha_script_route_execution_in_run_chat_turn(
    jarvis_state: jarvis.JarvisState, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []

    def fake_ha_control(args: dict[str, Any]) -> dict[str, Any]:
        calls.append(dict(args))
        return {"ok": True, "entity_id": args["target"], "called": "script/turn_on"}

    jarvis_state.tools_registry = {
        "ha_control": {
            "name": "ha_control",
            "plugin": "home_assistant",
            "description": "HA",
            "parameters": {"type": "object", "properties": {}},
            "requires_shell": False,
            "requires_write": False,
            "requires_web": False,
            "execute": fake_ha_control,
        }
    }

    def forbid_llm(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise AssertionError("call_brain_once ne doit pas être appelé pour une route vocale directe HA")

    monkeypatch.setattr(jarvis, "call_brain_once", forbid_llm)

    expected = [
        ("Mode cinéma", "script.mode_cinema", "Mode cinéma activé."),
        ("Je pars", "script.je_pars", "Scénario Je pars activé."),
        ("Je rentre", "script.je_rentre", "Bon retour ! Scénario Je rentre activé."),
        ("Bonne nuit", "script.bonne_nuit", "Bonne nuit ! Scénario Bonne nuit activé."),
    ]
    for phrase, expected_eid, expected_answer in expected:
        res = jarvis.run_chat_turn(jarvis_state, phrase, use_history=False, log_trace=False)
        assert res["ok"] is True
        assert res["route"] == "ha_script"
        assert res["entity_id"] == expected_eid
        assert res["answer"] == expected_answer
        assert calls[-1] == {"target": expected_eid, "action": "turn_on"}

    # Garde-fou pc_access.enabled=False
    jarvis_state.config["pc_access"]["enabled"] = False
    res_disabled = jarvis.run_chat_turn(jarvis_state, "Je pars", use_history=False, log_trace=False)
    assert res_disabled["ok"] is False
    assert len(calls) == 4


def test_select_relevant_tools_ha_media_stream_and_scripts() -> None:
    def _entry(name: str, plugin: str) -> dict[str, Any]:
        return {
            "name": name,
            "plugin": plugin,
            "description": name,
            "parameters": {"type": "object", "properties": {}},
            "requires_shell": False,
            "requires_write": False,
            "requires_web": False,
            "execute": lambda _a: {"ok": True},
        }

    registry = {
        "ha_control": _entry("ha_control", "home_assistant"),
        "ha_notify": _entry("ha_notify", "home_assistant"),
        "pc_webcam_snapshot": _entry("pc_webcam_snapshot", "pc_webcam"),
        "pc_info": _entry("pc_info", "pc_system"),
    }
    pc_cfg = {"enabled": True, "allow_shell": True, "allow_file_write": True, "allow_web": True}

    ha_prompts = [
        "Lance YouTube sur la télé",
        "Ouvre Netflix",
        "Mets Prime Video",
        "Lance Disney+",
        "Ouvre Plex",
        "Mets Spotify",
        "Lance Molotov",
        "Mets Canal+",
        "Ouvre Twitch",
        "Mets France.tv",
        "Affiche le stream de l'entrée",
        "Mets le flux du salon",
        "Envoie-moi une photo caméra de l'entrée",
        "Mets la caméra sur la tv",
        "Active le mode cinéma",
        "Je pars",
        "Je rentre",
        "Bonne nuit",
    ]
    for prompt in ha_prompts:
        names = {t["function"]["name"] for t in jarvis.select_relevant_tools(registry, prompt, pc_cfg)}
        assert "ha_control" in names, f"ha_control manquant dans select_relevant_tools pour {prompt!r}: {names}"
        assert "ha_notify" in names

    # Une requête purement webcam PC ne doit pas activer home_assistant
    webcam_names = {
        t["function"]["name"]
        for t in jarvis.select_relevant_tools(registry, "Prends-moi en photo avec ma webcam", pc_cfg)
    }
    assert "pc_webcam_snapshot" in webcam_names
    assert "ha_control" not in webcam_names
