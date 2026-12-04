"""Tests unitaires offline pour plugins/home_assistant.py (mocks HA complets)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from plugins import home_assistant as ha


@pytest.fixture(autouse=True)
def _reset_ha_state(monkeypatch: pytest.MonkeyPatch):
    ha.invalidate_ha_cache()
    with ha._CONFIRM_LOCK:
        ha._PENDING_CONFIRMATIONS.clear()
    with ha._NOTIFY_RATE_LOCK:
        ha._NOTIFY_TIMESTAMPS.clear()
    monkeypatch.setenv("JARVIS_HA_TOKEN", "dummy-ha-test-token")
    monkeypatch.setenv("JARVIS_HA_URL", "https://ha.local:8123")
    yield
    ha.invalidate_ha_cache()
    with ha._CONFIRM_LOCK:
        ha._PENDING_CONFIRMATIONS.clear()
    with ha._NOTIFY_RATE_LOCK:
        ha._NOTIFY_TIMESTAMPS.clear()


SAMPLE_STATES: list[dict[str, Any]] = [
    {"entity_id": "switch.four_alimentation", "state": "off", "attributes": {"friendly_name": "Four NEFF"}},
    {"entity_id": "light.salon", "state": "off", "attributes": {"friendly_name": "Lumière Salon"}},
    {"entity_id": "climate.salon", "state": "heat", "attributes": {"friendly_name": "Clim Salon"}},
    {"entity_id": "cover.volet_salon", "state": "open", "attributes": {"friendly_name": "Volet Salon"}},
    {"entity_id": "cover.portail_entree", "state": "closed", "attributes": {"friendly_name": "Portail Entrée", "device_class": "gate"}},
    {"entity_id": "fan.chambre", "state": "off", "attributes": {"friendly_name": "Ventilateur Chambre"}},
    {"entity_id": "lock.porte_entree", "state": "locked", "attributes": {"friendly_name": "Serrure Entrée"}},
    {"entity_id": "media_player.tv_salon", "state": "off", "attributes": {"friendly_name": "Télé Salon"}},
    {"entity_id": "sensor.hp_officejet_black_ink", "state": "85", "attributes": {"friendly_name": "Encre Noire HP", "unit_of_measurement": "%"}},
    {"entity_id": "sensor.impri3d_nozzle_temp", "state": "210", "attributes": {"friendly_name": "Température Buse", "device_class": "temperature", "unit_of_measurement": "°C"}},
]


def test_regex_and_path_traversal_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []
    monkeypatch.setattr(ha, "_ha_request", lambda m, ep, p=None: called.append(ep) or {"ok": True, "data": {}})

    assert not ha._is_safe_ha_endpoint("/api/states/../../secret")
    assert not ha._is_safe_ha_endpoint("/api/states/light.salon?foo=1")
    assert not ha._is_valid_entity_id("../etc/passwd")
    assert not ha._is_valid_ha_part("light/../admin")

    res_state = ha.ha_get_state({"entity_id": "light.salon/../../config"})
    assert res_state["ok"] is False

    res_svc = ha.ha_call_service({"domain": "light/../admin", "service": "turn_on"})
    assert res_svc["ok"] is False

    res_eid = ha.ha_call_service({"domain": "light", "service": "turn_on", "entity_id": "light.salon?x=1"})
    assert res_eid["ok"] is False
    assert called == []


@pytest.mark.parametrize(
    "domain,service,service_data",
    [
        ("light", "turn_off", {"entity_id": "all"}),
        ("light", "turn_off", {"area_id": "salon"}),
        ("switch", "turn_off", {"device_id": "dev123"}),
        ("switch", "turn_off", {"floor_id": "rdc"}),
        ("switch", "turn_off", {"label_id": "exterieur"}),
        ("lock", "unlock", {"entity_id": "lock.porte_entree"}),
        ("siren", "turn_on", {"entity_id": "siren.alarme"}),
        ("hassio", "host_reboot", {}),
        ("shell_command", "run_backup", {}),
        ("rest_command", "ping", {}),
        ("recorder", "purge", {}),
        ("cover", "open_cover", {"entity_id": "cover.portail_entree"}),
    ],
)
def test_critical_scopes_and_domains_blocked_first_call(
    monkeypatch: pytest.MonkeyPatch,
    domain: str,
    service: str,
    service_data: dict[str, Any],
) -> None:
    monkeypatch.setattr(ha, "get_ha_entities_cached", lambda force_refresh=False: (True, SAMPLE_STATES, ""))
    called: list[str] = []
    monkeypatch.setattr(ha, "_ha_request", lambda m, ep, p=None: called.append(ep) or {"ok": True, "data": {}})

    res = ha.ha_call_service({"domain": domain, "service": service, "service_data": service_data})
    assert res["ok"] is False
    assert res["needs_confirmation"] is True
    assert isinstance(res.get("confirmation_code"), str) and len(res["confirmation_code"]) == 6
    assert called == []


def test_two_step_server_confirmation_with_code_and_single_use(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def fake_req(method: str, endpoint: str, payload: dict | None = None) -> dict[str, Any]:
        calls.append((method, endpoint, payload))
        if endpoint == "/api/states":
            return {"ok": True, "data": SAMPLE_STATES}
        if endpoint == "/api/states/switch.four_alimentation":
            return {"ok": True, "data": {"entity_id": "switch.four_alimentation", "state": "on"}}
        return {"ok": True, "data": {}}

    monkeypatch.setattr(ha, "_ha_request", fake_req)

    # Étape 1 : bloqué, délivre confirmation_code
    r1 = ha.ha_control({"target": "four neff", "action": "on"})
    assert r1["ok"] is False
    assert r1["needs_confirmation"] is True
    code = r1["confirmation_code"]

    # Tentative avec confirm=True mais mauvais code -> refusé
    r_bad = ha.ha_control({"target": "four neff", "action": "on", "confirm": True, "confirmation_code": "BAD000"})
    assert r_bad["ok"] is False
    assert r_bad["needs_confirmation"] is True

    # Étape 2 : confirm=True + bon code -> exécuté
    r2 = ha.ha_control({"target": "four neff", "action": "on", "confirm": True, "confirmation_code": code})
    assert r2["ok"] is True
    assert r2["called"] == "switch/turn_on"
    assert any(ep == "/api/services/switch/turn_on" for _, ep, _ in calls)

    # Réutilisation du même code -> refusée (usage unique)
    r3 = ha.ha_control({"target": "four neff", "action": "on", "confirm": True, "confirmation_code": code})
    assert r3["ok"] is False
    assert r3["needs_confirmation"] is True


def test_ha_call_service_injects_top_level_entity_id_and_redacts_pin(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict[str, Any]] = []

    def fake_req(method: str, endpoint: str, payload: dict | None = None) -> dict[str, Any]:
        captured.append({"method": method, "endpoint": endpoint, "payload": payload})
        if "alarm" in endpoint:
            return {"ok": False, "error": "Erreur code=1234 Bearer secret_tok"}
        return {"ok": True, "data": {}}

    monkeypatch.setattr(ha, "_ha_request", fake_req)

    r_light = ha.ha_call_service({"domain": "light", "service": "turn_on", "entity_id": "light.salon"})
    assert r_light["ok"] is True
    assert captured[0]["payload"]["entity_id"] == "light.salon"

    # Alarme : 1er appel bloqué, 2e avec code valide -> erreur masquée sans PIN ni Bearer
    r_alm1 = ha.ha_call_service({
        "domain": "alarm_control_panel",
        "service": "alarm_disarm",
        "entity_id": "alarm_control_panel.ajax",
        "service_data": {"code": "1234"},
    })
    assert r_alm1["needs_confirmation"] is True
    r_alm2 = ha.ha_call_service({
        "domain": "alarm_control_panel",
        "service": "alarm_disarm",
        "entity_id": "alarm_control_panel.ajax",
        "service_data": {"code": "1234"},
        "confirm": True,
        "confirmation_code": r_alm1["confirmation_code"],
    })
    assert "1234" not in json.dumps(r_alm2)
    assert "secret_tok" not in json.dumps(r_alm2)


def test_ha_notify_discovery_allowlist_and_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, dict[str, Any] | None]] = []

    def fake_req(method: str, endpoint: str, payload: dict | None = None) -> dict[str, Any]:
        if endpoint == "/api/services":
            return {
                "ok": True,
                "data": [
                    {
                        "domain": "notify",
                        "services": {
                            "mobile_app_iphone": {},
                            "mobile_app_pixel": {},
                            "persistent_notification": {},
                        },
                    }
                ],
            }
        sent.append((endpoint, payload))
        return {"ok": True, "data": {}}

    monkeypatch.setattr(ha, "_ha_request", fake_req)
    monkeypatch.setattr(ha, "_load_config_dict", lambda: {"home_assistant": {"notify_targets": ["notify.mobile_app_pixel"]}})

    # Cible non allowlistée refusée
    r_denied = ha.ha_notify({"message": "Test", "target": "iphone"})
    assert r_denied["ok"] is False

    # Cible par défaut -> prend la seule cible allowlistée (mobile_app_pixel)
    r_ok = ha.ha_notify({"message": "Alerte four", "title": "Jarvis", "priority": "high"})
    assert r_ok["ok"] is True
    assert r_ok["target"] == "notify.mobile_app_pixel"
    assert sent[0][0] == "/api/services/notify/mobile_app_pixel"
    assert sent[0][1]["data"]["priority"] == "high"

    # Rate-limit 10/min : 9 appels supplémentaires OK, le 11e bloqué
    for i in range(9):
        assert ha.ha_notify({"message": f"Msg {i}"})["ok"] is True
    r_rl = ha.ha_notify({"message": "Trop"})
    assert r_rl["ok"] is False
    assert r_rl["rate_limited"] is True


def test_enriched_domains_light_climate_cover_fan_media_and_printers(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, dict[str, Any] | None]] = []

    def fake_req(method: str, endpoint: str, payload: dict | None = None) -> dict[str, Any]:
        if endpoint == "/api/states":
            return {"ok": True, "data": SAMPLE_STATES}
        if endpoint == "/api/services":
            return {"ok": True, "data": []}
        if endpoint.startswith("/api/states/"):
            return {"ok": True, "data": {"state": "on"}}
        sent.append((endpoint, payload))
        return {"ok": True, "data": {}}

    monkeypatch.setattr(ha, "_ha_request", fake_req)

    # Light : rgb_color + color_temp_kelvin + transition
    rl = ha.ha_control({"target": "light.salon", "action": "rgb_color", "value": "#FF8800", "transition": 2.0})
    assert rl["ok"] is True
    assert sent[-1] == ("/api/services/light/turn_on", {"entity_id": "light.salon", "rgb_color": [255, 136, 0], "transition": 2.0})

    rk = ha.ha_control({"target": "light.salon", "action": "color_temp_kelvin", "value": 3000})
    assert rk["ok"] is True
    assert sent[-1][1]["color_temp_kelvin"] == 3000

    # Climate : set_hvac_mode, set_fan_mode, set_preset_mode
    rc1 = ha.ha_control({"target": "climate.salon", "action": "set_hvac_mode", "value": "chauffage"})
    assert rc1["ok"] is True and sent[-1] == ("/api/services/climate/set_hvac_mode", {"entity_id": "climate.salon", "hvac_mode": "heat"})
    rc2 = ha.ha_control({"target": "climate.salon", "action": "set_fan_mode", "value": "high"})
    assert rc2["ok"] is True and sent[-1] == ("/api/services/climate/set_fan_mode", {"entity_id": "climate.salon", "fan_mode": "high"})
    rc3 = ha.ha_control({"target": "climate.salon", "action": "set_preset_mode", "value": "eco"})
    assert rc3["ok"] is True and sent[-1] == ("/api/services/climate/set_preset_mode", {"entity_id": "climate.salon", "preset_mode": "eco"})

    # Cover : set_cover_position
    rcv = ha.ha_control({"target": "cover.volet_salon", "action": "set_cover_position", "value": 45})
    assert rcv["ok"] is True and sent[-1] == ("/api/services/cover/set_cover_position", {"entity_id": "cover.volet_salon", "position": 45})

    # Fan : set_percentage
    rf = ha.ha_control({"target": "fan.chambre", "action": "set_percentage", "value": 75})
    assert rf["ok"] is True and sent[-1] == ("/api/services/fan/set_percentage", {"entity_id": "fan.chambre", "percentage": 75})

    # Media player : select_source, play_media, next/previous
    rm1 = ha.ha_control({"target": "media_player.tv_salon", "action": "select_source", "value": "HDMI 1"})
    assert rm1["ok"] is True and sent[-1] == ("/api/services/media_player/select_source", {"entity_id": "media_player.tv_salon", "source": "HDMI 1"})
    rm2 = ha.ha_control({"target": "media_player.tv_salon", "action": "media_next_track"})
    assert rm2["ok"] is True and sent[-1][0] == "/api/services/media_player/media_next_track"

    # /maison regroupe imprimantes 2D/3D et inclut ventilateur
    maison_md = ha.format_maison_status()
    assert "Imprimantes 2D / 3D" in maison_md
    assert "Encre / Toner" in maison_md
    assert "Températures" in maison_md
    assert "fan.chambre" in maison_md

    catalog = ha.get_ha_compact_catalog()
    assert "[Ventilateurs]" in catalog
    assert "fan.chambre" in catalog


def test_ha_control_launch_app_and_aliases(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, dict[str, Any] | None]] = []
    tv_states: list[dict[str, Any]] = [
        {
            "entity_id": "remote.salon_televiseur_du_salon",
            "state": "off",
            "attributes": {"friendly_name": "Téléviseur du salon", "supported_features": 4},
        },
        {
            "entity_id": "media_player.televiseur_du_salon_2",
            "state": "off",
            "attributes": {"friendly_name": "Téléviseur du salon", "device_class": "tv", "supported_features": 153529},
        },
        {
            "entity_id": "media_player.tv_avec_sources",
            "state": "on",
            "attributes": {
                "friendly_name": "TV Avec Sources",
                "device_class": "tv",
                "source_list": ["YouTube", "HDMI 1"],
            },
        },
    ]

    def fake_req(method: str, endpoint: str, payload: dict | None = None) -> dict[str, Any]:
        if endpoint == "/api/states":
            return {"ok": True, "data": tv_states}
        if endpoint.startswith("/api/states/"):
            return {"ok": True, "data": {"state": "on"}}
        sent.append((endpoint, payload))
        return {"ok": True, "data": {}}

    monkeypatch.setattr(ha, "_ha_request", fake_req)

    expected_apps = [
        ("YouTube", "com.google.android.youtube.tv"),
        ("Netflix", "com.netflix.ninja"),
        ("Prime Video", "com.amazon.amazonvideo.livingroom"),
        ("Disney+", "com.disney.disneyplus"),
        ("Plex", "com.plexapp.android"),
        ("Spotify", "com.spotify.tv.android"),
        ("Molotov", "tv.molotov.app"),
        ("Canal+", "com.canal.android.canal"),
        ("Twitch", "tv.twitch.android.app"),
        ("France.tv", "fr.francetv.pluzz"),
    ]
    for app_name, expected_activity in expected_apps:
        res = ha.ha_control({"target": "tv salon", "action": "launch_app", "value": app_name})
        assert res["ok"] is True, f"Échec launch_app pour {app_name}: {res}"
        assert res["called"] == "remote/turn_on"
        assert sent[-1] == (
            "/api/services/remote/turn_on",
            {"entity_id": "remote.salon_televiseur_du_salon", "activity": expected_activity},
        )

    # Cible media_player sans source_list -> redirigée vers remote.salon_televiseur_du_salon
    res_mp = ha.ha_control({"target": "media_player.televiseur_du_salon_2", "action": "launch_app", "app": "Netflix"})
    assert res_mp["ok"] is True
    assert sent[-1] == (
        "/api/services/remote/turn_on",
        {"entity_id": "remote.salon_televiseur_du_salon", "activity": "com.netflix.ninja"},
    )

    # Cible media_player avec source_list contenant l'app -> select_source
    res_src = ha.ha_control({"target": "media_player.tv_avec_sources", "action": "launch_app", "value": "youtube"})
    assert res_src["ok"] is True
    assert sent[-1] == (
        "/api/services/media_player/select_source",
        {"entity_id": "media_player.tv_avec_sources", "source": "YouTube"},
    )

    # Package explicite sans remote compagnon -> fallback media_player/play_media
    tv_states_no_remote = [s for s in tv_states if not s["entity_id"].startswith("remote.")]
    monkeypatch.setattr(
        ha,
        "_ha_request",
        lambda m, ep, p=None: {"ok": True, "data": tv_states_no_remote}
        if ep == "/api/states"
        else ({"ok": True, "data": {"state": "on"}} if ep.startswith("/api/states/") else (sent.append((ep, p)) or {"ok": True, "data": {}})),
    )
    ha.invalidate_ha_cache()
    res_pkg = ha.ha_control({"target": "media_player.televiseur_du_salon_2", "action": "launch_app", "value": "org.videolan.vlc"})
    assert res_pkg["ok"] is True
    assert sent[-1] == (
        "/api/services/media_player/play_media",
        {"entity_id": "media_player.televiseur_du_salon_2", "media_content_id": "org.videolan.vlc", "media_content_type": "app"},
    )

    # Erreurs : value manquante ou app inconnue
    before = len(sent)
    assert ha.ha_control({"target": "media_player.televiseur_du_salon_2", "action": "launch_app"})["ok"] is False
    assert ha.ha_control({"target": "media_player.televiseur_du_salon_2", "action": "launch_app", "value": "AppliInconnueXYZ"})["ok"] is False
    assert len(sent) == before


def test_ha_control_stream_to_tv(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, dict[str, Any] | None]] = []
    cam_states: list[dict[str, Any]] = [
        {
            "entity_id": "camera.ajax_000030d53be0_camera_entree_main",
            "state": "idle",
            "attributes": {"friendly_name": "Caméra Entrée"},
        },
        {
            "entity_id": "camera.ajax_000030d529ca_camera_salon_main",
            "state": "idle",
            "attributes": {"friendly_name": "Caméra Salon"},
        },
        {
            "entity_id": "media_player.televiseur_du_salon_2",
            "state": "on",
            "attributes": {"friendly_name": "Téléviseur du salon"},
        },
    ]

    def fake_req(method: str, endpoint: str, payload: dict | None = None) -> dict[str, Any]:
        if endpoint == "/api/states":
            return {"ok": True, "data": cam_states}
        if endpoint.startswith("/api/states/"):
            return {"ok": True, "data": {"state": "streaming"}}
        sent.append((endpoint, payload))
        return {"ok": True, "data": {}}

    monkeypatch.setattr(ha, "_ha_request", fake_req)

    # Alias 'entrée' -> TV par défaut
    r_entree = ha.ha_control({"target": "entrée", "action": "stream_to_tv"})
    assert r_entree["ok"] is True
    assert r_entree["called"] == "camera/play_stream"
    assert r_entree["entity_id"] == "camera.ajax_000030d53be0_camera_entree_main"
    assert r_entree["media_player"] == "media_player.televiseur_du_salon_2"
    assert sent[-1] == (
        "/api/services/camera/play_stream",
        {
            "entity_id": "camera.ajax_000030d53be0_camera_entree_main",
            "media_player": "media_player.televiseur_du_salon_2",
        },
    )

    # Alias 'salon' avec media_player explicite
    r_salon = ha.ha_control({"target": "salon", "action": "stream_to_tv", "value": "media_player.tv_chambre"})
    assert r_salon["ok"] is True
    assert sent[-1] == (
        "/api/services/camera/play_stream",
        {
            "entity_id": "camera.ajax_000030d529ca_camera_salon_main",
            "media_player": "media_player.tv_chambre",
        },
    )

    # Target TV + value caméra
    r_inv = ha.ha_control({"target": "tv salon", "action": "stream_to_tv", "value": "entree"})
    assert r_inv["ok"] is True
    assert r_inv["entity_id"] == "camera.ajax_000030d53be0_camera_entree_main"

    # Rejets sécurisés
    before = len(sent)
    assert ha.ha_control({"target": "garage", "action": "stream_to_tv"})["ok"] is False
    assert ha.ha_control({"target": "camera.bad?x=1", "action": "stream_to_tv"})["ok"] is False
    assert ha.ha_control({"target": "salon", "action": "stream_to_tv", "value": "media_player.bad?x=1"})["ok"] is False
    assert len(sent) == before


def test_ha_notify_with_camera_and_image(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, dict[str, Any] | None]] = []
    cam_states: list[dict[str, Any]] = [
        {
            "entity_id": "camera.ajax_000030d53be0_camera_entree_main",
            "state": "idle",
            "attributes": {"friendly_name": "Caméra Entrée"},
        },
        {
            "entity_id": "camera.ajax_000030d529ca_camera_salon_main",
            "state": "idle",
            "attributes": {"friendly_name": "Caméra Salon"},
        },
    ]

    def fake_req(method: str, endpoint: str, payload: dict | None = None) -> dict[str, Any]:
        if endpoint == "/api/states":
            return {"ok": True, "data": cam_states}
        if endpoint == "/api/services":
            return {
                "ok": True,
                "data": [
                    {
                        "domain": "notify",
                        "services": {
                            "mobile_app_s26_ultra_francis": {},
                            "mobile_app_s10_ultra_francis": {},
                        },
                    }
                ],
            }
        sent.append((endpoint, payload))
        return {"ok": True, "data": {}}

    monkeypatch.setattr(ha, "_ha_request", fake_req)
    monkeypatch.setattr(
        ha,
        "_load_config_dict",
        lambda: {
            "home_assistant": {
                "notify_targets": [
                    "notify.mobile_app_s26_ultra_francis",
                    "notify.mobile_app_s10_ultra_francis",
                ]
            }
        },
    )

    # Alias caméra 'entrée' -> /api/camera_proxy/<eid>
    r1 = ha.ha_notify({"message": "Mouvement à l'entrée", "camera": "entrée", "target": "s26"})
    assert r1["ok"] is True
    assert r1["target"] == "notify.mobile_app_s26_ultra_francis"
    assert r1["camera"] == "camera.ajax_000030d53be0_camera_entree_main"
    assert r1["image"] == "/api/camera_proxy/camera.ajax_000030d53be0_camera_entree_main"
    assert sent[-1] == (
        "/api/services/notify/mobile_app_s26_ultra_francis",
        {
            "message": "Mouvement à l'entrée",
            "data": {
                "image": "/api/camera_proxy/camera.ajax_000030d53be0_camera_entree_main",
                "sticky": "true",
                "clickAction": "entityId:camera.ajax_000030d53be0_camera_entree_main",
            },
        },
    )

    # Paramètre image="camera.*" + priority="high" préserve ttl/priority et injecte image
    r2 = ha.ha_notify({
        "message": "Alerte salon",
        "image": "camera.ajax_000030d529ca_camera_salon_main",
        "priority": "high",
        "target": "s10",
    })
    assert r2["ok"] is True
    assert r2["target"] == "notify.mobile_app_s10_ultra_francis"
    assert sent[-1][1]["data"] == {
        "ttl": 0,
        "priority": "high",
        "importance": "high",
        "image": "/api/camera_proxy/camera.ajax_000030d529ca_camera_salon_main",
        "sticky": "true",
        "clickAction": "entityId:camera.ajax_000030d529ca_camera_salon_main",
    }

    # Chemins valides /api/camera_proxy/... et /local/...
    r3 = ha.ha_notify({"message": "Proxy", "image": "/api/camera_proxy/camera.ajax_000030d53be0_camera_entree_main"})
    assert r3["ok"] is True and r3["camera"] == "camera.ajax_000030d53be0_camera_entree_main"
    r4 = ha.ha_notify({"message": "Local", "image": "/local/snapshot.jpg"})
    assert r4["ok"] is True and r4["image"] == "/local/snapshot.jpg"

    # Traversées / schémas invalides bloqués avant envoi
    before = len(sent)
    assert ha.ha_notify({"message": "Bad", "image": "/api/camera_proxy/../../secret"})["ok"] is False
    assert ha.ha_notify({"message": "Bad", "image": "/api/camera_proxy/light.salon"})["ok"] is False
    assert ha.ha_notify({"message": "Bad", "image": "ftp://example.com/a.jpg"})["ok"] is False
    assert ha.ha_notify({"message": "Bad", "camera": "inexistante"})["ok"] is False
    assert len(sent) == before
