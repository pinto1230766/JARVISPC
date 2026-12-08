#!/usr/bin/env python3
"""
Preflight Jarvis : vérifie de bout en bout l'architecture Open WebUI + Backend Jarvis (:4700),
les fichiers statiques (notes_index.json, config.json), la sécurité HTTP, la télémétrie AMD/GPU,
la synthèse vocale (/v1/audio/speech), les commandes slash, la mémoire multi-tour,
les appels d'outils réels (pc_info, dev_list_code) et /remember (puis nettoyage).
"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import build as graph_builder
import plugins as jarvis_plugins
import server as jarvis

BASE_URL = os.environ.get("JARVIS_URL", "http://127.0.0.1:4700").rstrip("/")
PROJECT_ROOT = Path(__file__).resolve().parent


def force_utf8_console() -> None:
    """Console Windows (cp1252) : force UTF-8 pour ne pas faire planter print() sur les glyphes
    absents du codepage (ex. « → » U+2192 dans le footer « Actions PC exécutées »)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


force_utf8_console()


def _auth_headers() -> dict[str, str]:
    tok = os.environ.get("JARVIS_API_TOKEN", "").strip()
    return {"Authorization": f"Bearer {tok}"} if tok else {}

passed = 0
failed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  [OK] {name}" + (f" ({detail})" if detail else ""))
    else:
        failed += 1
        print(f"  [KO] {name}" + (f" ({detail})" if detail else ""))


def http_get(path: str, timeout: int = 15) -> tuple[int, str]:
    req = urllib.request.Request(f"{BASE_URL}{path}", headers=_auth_headers())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def http_post_json(
    path: str,
    payload: dict[str, Any],
    timeout: int = 180,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", **_auth_headers()}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=raw,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", errors="replace")
            return r.status, json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(body) if body.strip() else {}
        except Exception:
            return e.code, {"error": body[:300]}


def http_post_bytes(path: str, payload: dict[str, Any], timeout: int = 60) -> tuple[int, str, bytes]:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", **_auth_headers()}
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=raw,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, str(r.headers.get("Content-Type") or ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, str(e.headers.get("Content-Type") or ""), e.read()


def http_post_multipart_empty(path: str, timeout: int = 15) -> tuple[int, dict[str, Any]]:
    boundary = "----JarvisPreflightBoundary7f9a"
    raw = (
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"model\"\r\n\r\n"
        f"whisper-1\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        **_auth_headers(),
    }
    req = urllib.request.Request(f"{BASE_URL}{path}", data=raw, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", errors="replace")
            return r.status, json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(body) if body.strip() else {}
        except Exception:
            return e.code, {"error": body[:300]}


def extract_completion_text(data: dict[str, Any]) -> str:
    choices = data.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return ""
    msg = choices[0].get("message") or {}
    return str(msg.get("content") or "").strip()


def test_routes_unit() -> None:
    must_switch = [
        "passe sur le cerveau non censuré",
        "Jarvis, mode non censuré",
        "switch to your uncensored brain",
        "go uncensored",
        "reviens sur le cerveau normal",
        "Jarvis, mode normal s'il te plaît",
        "switch back",
        "quel cerveau utilises-tu ?",
        "which brain are you on",
        "utilise le modèle qwen3.8",
        "active le mode gaming",
        "fin du mode gaming",
        "compare sur la meilleure stratégie",
    ]
    must_not_switch = [
        "Est-ce que je dois utiliser le cerveau non censuré pour ça ?",
        "Que veut dire mode non censuré ?",
        "Explique-moi la différence entre le cerveau normal et non censuré.",
        "Should I use the uncensored model for this?",
        "What does uncensored mode mean?",
        "Raconte-moi une blague sur un majordome.",
        "Quels fichiers sont sur mon disque E ?",
        "Ouvre le bloc-notes s'il te plaît.",
        "Peux-tu me parler de la synchronisation des modèles ?",
        "Combien de notes ai-je dans ma galaxie ?",
    ]
    ok_sw = all(jarvis.detect_route(s)[0] is not None for s in must_switch)
    ok_no = all(jarvis.detect_route(s)[0] is None for s in must_not_switch)
    check(f"Routes vocales ({len(must_switch)} phrases positives)", ok_sw)
    check(f"Routes vocales ({len(must_not_switch)} phrases négatives)", ok_no)

    dhb_yes = ["Que penses-tu de ça ? Ne te retiens pas.", "Lâche-toi sur ce projet.", "Don't hold back."]
    dhb_no = ["Attends une seconde.", "Ne retiens pas la sortie de vendredi.", "Je me suis retenu hier."]
    check("Déclencheur 'ne te retiens pas' (positifs)", all(jarvis.detect_dont_hold_back(s) for s in dhb_yes))
    check("Déclencheur 'ne te retiens pas' (négatifs)", all(not jarvis.detect_dont_hold_back(s) for s in dhb_no))


def test_static_files() -> None:
    # 1. notes_index.json : JSON pur valide
    idx_path = PROJECT_ROOT / "notes_index.json"
    try:
        idx_data = json.loads(idx_path.read_text(encoding="utf-8"))
        idx_ok = (
            isinstance(idx_data, dict)
            and isinstance(idx_data.get("nodes"), list)
            and len(idx_data["nodes"]) > 0
            and isinstance(idx_data.get("links"), list)
        )
        check(
            "notes_index.json est du JSON pur valide",
            idx_ok,
            f"{len(idx_data.get('nodes', []))} notes, {len(idx_data.get('links', []))} liens",
        )
    except Exception as exc:
        check("notes_index.json est du JSON pur valide", False, str(exc))

    # 2. config.json : UTF-8 strict sans BOM et sans mojibake (ne jamais afficher de secret)
    cfg_path = PROJECT_ROOT / "config.json"
    try:
        raw_bytes = cfg_path.read_bytes()
        no_bom = not raw_bytes.startswith(b"\xef\xbb\xbf")
        text = raw_bytes.decode("utf-8")
        cfg_obj = json.loads(text)
        bad_seqs = ("Ã©", "Ã\xa0", "Ã§", "Ã¨")
        no_mojibake = all(seq not in text for seq in bad_seqs)
        check(
            "config.json UTF-8 strict (sans BOM, sans mojibake)",
            no_bom and no_mojibake and isinstance(cfg_obj, dict),
            f"no_bom={no_bom}, no_mojibake={no_mojibake}",
        )
    except Exception as exc:
        check("config.json UTF-8 strict (sans BOM, sans mojibake)", False, str(exc))

    check("Contexte permanent Second Brain (PROFIL.md)", (PROJECT_ROOT / "notes" / "_context" / "PROFIL.md").exists())
    gi_path = PROJECT_ROOT / ".gitignore"
    gi_ok = gi_path.is_file() and "config.json" in gi_path.read_text(encoding="utf-8", errors="replace") and ".webui_secret_key" in gi_path.read_text(encoding="utf-8", errors="replace")
    check(".gitignore exclut config.json et .webui_secret_key", gi_ok)


def main() -> None:
    print("=== PREFLIGHT JARVIS (Open WebUI + Backend API :4700) ===")
    test_routes_unit()
    test_static_files()

    # 1. Serveur en ligne + statut
    try:
        code, body = http_get("/api/status")
        st = json.loads(body)
        check(
            "Serveur en ligne (/api/status)",
            code == 200 and st.get("ok") is True,
            f"brain={st.get('brain')}, model={st.get('model')}",
        )
        check("Graphe contient > 0 notes", st.get("notes_count", 0) > 0, f"{st.get('notes_count')} notes")
        check(
            "Plugins PC chargés (>= 30 outils)",
            st.get("tools_count", 0) >= 30,
            f"{st.get('tools_count')} outils, plugins={len(st.get('plugins', []))}",
        )
    except Exception as exc:
        check("Serveur en ligne (/api/status)", False, str(exc))
        print(f"\n{passed} pass, {failed} fail")
        sys.exit(1)

    # 2. Sécurité HTTP : config.json inaccessible + CSRF Origin externe bloqué + /v1/audio/transcriptions actif
    c1, _ = http_get("/config.json")
    c2, _ = http_get("/../config.json")
    check("config.json inaccessible en HTTP", c1 in (403, 404) and c2 in (403, 404), f"codes={c1},{c2}")

    csrf_code, _ = http_post_json("/api/tasks", {}, timeout=10, extra_headers={"Origin": "https://evil.example"})
    check("Protection CSRF POST (Origin externe -> 403)", csrf_code == 403, f"code={csrf_code}")

    stt_code, stt_data = http_post_multipart_empty("/v1/audio/transcriptions", timeout=15)
    check(
        "Route STT disponible (/v1/audio/transcriptions multipart -> 400 sans fichier)",
        stt_code == 400 and isinstance(stt_data, dict) and "error" in stt_data,
        f"code={stt_code}",
    )

    # 3. Endpoints API Jarvis & OpenAI-compatible
    pcode, pbody = http_get("/api/permissions")
    pdata = json.loads(pbody)
    check(
        "API Permissions & Routeur auto (/api/permissions)",
        pcode == 200 and pdata.get("ok") is True and "pc_access" in pdata and "auto_router" in pdata,
    )

    tcode, tbody = http_get("/api/tasks")
    tdata = json.loads(tbody)
    check("API Tâches de fond (/api/tasks)", tcode == 200 and tdata.get("ok") is True and isinstance(tdata.get("tasks"), list))

    rlc, rld = http_post_json("/api/plugins/reload", {}, timeout=30)
    check(
        "Rechargement plugins à chaud (/api/plugins/reload)",
        rlc == 200 and rld.get("ok") is True and rld.get("tools_count", 0) >= 30,
        f"{rld.get('tools_count')} outils",
    )

    hwc, hwb = http_get("/api/telemetry")
    hw = json.loads(hwb)
    gpu = hw.get("gpu")
    vram_total = (gpu.get("vram_total_gb") or 0) if isinstance(gpu, dict) else 0
    check(
        "Télémétrie matériel GPU >= 16 Go VRAM (/api/telemetry)",
        hwc == 200 and hw.get("ok") is True and isinstance(gpu, dict) and vram_total >= 16,
        f"gpu={gpu.get('name') if isinstance(gpu, dict) else None}, vram={vram_total} Go",
    )

    v1c, v1b = http_get("/v1/models")
    v1d = json.loads(v1b)
    model_ids = {m.get("id") for m in v1d.get("data", []) if isinstance(m, dict)}
    expected_models = {"jarvis", "jarvis-coder", "jarvis-uncensored"}
    check(
        "Modèles OpenAI Jarvis (/v1/models)",
        v1c == 200 and v1d.get("object") == "list" and expected_models.issubset(model_ids),
        f"ids={sorted(model_ids)}",
    )

    skc, skb = http_get("/api/skills")
    skd = json.loads(skb)
    check(
        "Skills Markdown (/api/skills >= 6)",
        skc == 200 and skd.get("ok") is True and skd.get("count", 0) >= 6,
        f"{skd.get('count')} skills",
    )

    try:
        gcode, gbody = http_get("/api/gaming")
        gdata = json.loads(gbody) if gbody.strip() else {}
        check(
            "API Mode Gaming (/api/gaming)",
            gcode == 200 and gdata.get("ok") is True and isinstance(gdata.get("gaming_mode"), bool),
            f"gaming_mode={gdata.get('gaming_mode')}",
        )
    except Exception as exc:
        check("API Mode Gaming (/api/gaming)", False, str(exc))

    try:
        ecode, ebody = http_get("/api/tts/engine")
        edata = json.loads(ebody) if ebody.strip() else {}
        check(
            "API Moteur TTS & Piper disponible (/api/tts/engine)",
            ecode == 200 and edata.get("ok") is True and edata.get("piper_available") is True,
            f"engine={edata.get('engine')}, piper_available={edata.get('piper_available')}",
        )
    except Exception as exc:
        check("API Moteur TTS & Piper disponible (/api/tts/engine)", False, str(exc))

    # 4. Synthèse vocale MP3 par défaut + Piper WAV hors-ligne (/v1/audio/speech)
    try:
        tts_code, tts_ctype, tts_bytes = http_post_bytes(
            "/v1/audio/speech",
            {
                "model": "tts-1",
                "input": "Bonjour Monsieur, tous les systèmes Jarvis sont opérationnels.",
                "voice": "fr-FR-HenriNeural",
            },
            timeout=60,
        )
        is_mp3 = tts_bytes.startswith(b"ID3") or (len(tts_bytes) >= 2 and tts_bytes[0] == 0xFF and (tts_bytes[1] & 0xE0) == 0xE0)
        check(
            "Synthèse vocale MP3 par défaut (/v1/audio/speech)",
            tts_code == 200 and len(tts_bytes) > 1000 and ("audio" in tts_ctype.lower() or is_mp3),
            f"code={tts_code}, bytes={len(tts_bytes)}, type={tts_ctype}",
        )
    except Exception as exc:
        check("Synthèse vocale MP3 par défaut (/v1/audio/speech)", False, str(exc))

    try:
        t0 = time.monotonic()
        wav_code, wav_ctype, wav_bytes = http_post_bytes(
            "/v1/audio/speech",
            {
                "model": "tts-1",
                "engine": "piper",
                "input": "Bonjour Monsieur, la voix locale hors-ligne est prête.",
                "response_format": "wav",
            },
            timeout=30,
        )
        wav_elapsed = time.monotonic() - t0
        is_wav = len(wav_bytes) >= 12 and wav_bytes[:4] == b"RIFF" and wav_bytes[8:12] == b"WAVE"
        check(
            "Synthèse vocale Piper WAV hors-ligne < 4s (/v1/audio/speech)",
            wav_code == 200 and len(wav_bytes) > 2000 and is_wav and wav_elapsed < 4.0 and "wav" in wav_ctype.lower(),
            f"code={wav_code}, bytes={len(wav_bytes)}, {wav_elapsed:.2f}s, type={wav_ctype}",
        )
    except Exception as exc:
        check("Synthèse vocale Piper WAV hors-ligne < 4s (/v1/audio/speech)", False, str(exc))

    # 5. Commandes slash Open WebUI (/v1/chat/completions)
    for cmd in ("/aide", "/status", "/skills", "/reload", "/taches", "/maison", "/voix"):
        try:
            sc_code, sc_data = http_post_json(
                "/v1/chat/completions",
                {"model": "jarvis", "stream": False, "messages": [{"role": "user", "content": cmd}]},
                timeout=30,
            )
            sc_txt = extract_completion_text(sc_data)
            check(
                f"Commande slash {cmd} (/v1/chat/completions)",
                sc_code == 200 and len(sc_txt) >= 10,
                f"{len(sc_txt)} chars",
            )
        except Exception as exc:
            check(f"Commande slash {cmd} (/v1/chat/completions)", False, str(exc))

    # 5b. Tests domotiques Home Assistant (strictement non destructifs)
    try:
        import plugins.home_assistant as ha_plugin

        ha_tools = {t["name"]: t["execute"] for t in getattr(ha_plugin, "TOOLS", [])}
        search_fn = ha_tools.get("ha_search_devices")
        control_fn = ha_tools.get("ha_control")

        if callable(search_fn):
            s_res = search_fn({"query": "france info"})
            s_dump = json.dumps(s_res, ensure_ascii=False)
            check(
                "HA recherche non destructive (france info -> script.lancer_radio_reveil)",
                isinstance(s_res, dict) and s_res.get("ok") is True and "script.lancer_radio_reveil" in s_dump,
                f"ok={s_res.get('ok') if isinstance(s_res, dict) else None}",
            )
        else:
            check(
                "HA recherche non destructive (france info -> script.lancer_radio_reveil)",
                False,
                "outil ha_search_devices introuvable",
            )

        if callable(control_fn):
            c_res = control_fn({"target": "four neff", "action": "on"})
            check(
                "HA sécurité action critique bloquée (four neff -> needs_confirmation)",
                isinstance(c_res, dict) and c_res.get("ok") is False and c_res.get("needs_confirmation") is True,
                str(c_res.get("reason") or c_res.get("error", ""))[:100] if isinstance(c_res, dict) else str(c_res),
            )
        else:
            check(
                "HA sécurité action critique bloquée (four neff -> needs_confirmation)",
                False,
                "outil ha_control introuvable",
            )
    except Exception as exc:
        check("Tests Home Assistant (non destructifs)", False, str(exc))

    # 5c. Vérification non destructive des nouveaux outils & protections
    try:
        reg, _loaded = jarvis_plugins.load_all_plugins()
        expected_new = ("ha_notify", "read_document", "get_volume", "media_control", "sleep_pc", "cancel_background_task", "calculatrice")
        missing_new = [name for name in expected_new if name not in reg or not callable(reg[name].get("execute"))]
        check("Nouveaux outils enregistrés (ha_notify, read_document, audio, calculatrice, cancel_task)", not missing_new, f"missing={missing_new}" if missing_new else f"{len(expected_new)}/{len(expected_new)} OK")

        calc_res = reg["calculatrice"]["execute"]({"expression": "(10 + 5) * 2"})
        check("Calculatrice AST sécurisée", isinstance(calc_res, dict) and calc_res.get("ok") is True and calc_res.get("result") == 30)

        ssrf_res = reg["fetch_url"]["execute"]({"url": "http://127.0.0.1:4700/api/status"})
        check("Protection SSRF web_search.fetch_url (127.0.0.1 bloqué)", isinstance(ssrf_res, dict) and ssrf_res.get("ok") is False)
    except Exception as exc:
        check("Vérification non destructive nouveaux outils", False, str(exc))

    # 6. Mémoire multi-tour (/v1/chat/completions)
    try:
        mt_code, mt_data = http_post_json(
            "/v1/chat/completions",
            {
                "model": "jarvis",
                "stream": False,
                "messages": [
                    {"role": "user", "content": "Mon code audit est OMEGA-99."},
                    {"role": "assistant", "content": "Bien noté."},
                    {"role": "user", "content": "Quel est mon code audit ?"},
                ],
            },
            timeout=120,
        )
        mt_txt = extract_completion_text(mt_data)
        check(
            "Mémoire multi-tour OMEGA-99 (/v1/chat/completions)",
            mt_code == 200 and "OMEGA-99" in mt_txt.upper(),
            mt_txt[:100].replace("\n", " "),
        )
    except Exception as exc:
        check("Mémoire multi-tour OMEGA-99 (/v1/chat/completions)", False, str(exc))

    # 7. Appels d'outils réels (jarvis -> pc_info, jarvis-coder -> dev_list_code)
    try:
        tc1_code, tc1_data = http_post_json(
            "/v1/chat/completions",
            {
                "model": "jarvis",
                "stream": False,
                "messages": [{"role": "user", "content": "Quel est l'espace disque libre sur mon PC ?"}],
            },
            timeout=120,
        )
        tc1_txt = extract_completion_text(tc1_data)
        check(
            "Tool call réel jarvis -> pc_info",
            tc1_code == 200 and "`pc_info`" in tc1_txt and "Actions PC exécutées" in tc1_txt,
            tc1_txt[-120:].replace("\n", " "),
        )
    except Exception as exc:
        check("Tool call réel jarvis -> pc_info", False, str(exc))

    try:
        tc2_code, tc2_data = http_post_json(
            "/v1/chat/completions",
            {
                "model": "jarvis-coder",
                "stream": False,
                "messages": [{"role": "user", "content": "Liste les fichiers de code du projet Jarvis avec dev_list_code."}],
            },
            timeout=180,
        )
        tc2_txt = extract_completion_text(tc2_data)
        check(
            "Tool call réel jarvis-coder -> dev_list_code",
            tc2_code == 200 and "`dev_list_code`" in tc2_txt and "Actions PC exécutées" in tc2_txt,
            tc2_txt[-120:].replace("\n", " "),
        )
    except Exception as exc:
        check("Tool call réel jarvis-coder -> dev_list_code", False, str(exc))

    # 8. /remember écrit une vraie note récupérable dans le chat, puis nettoyage propre
    marker = "preflight_test_900ms_unique"
    created_file: str | None = None
    try:
        rc, rdata = http_post_json(
            "/remember",
            {"text": f"souviens-toi que le délai {marker} vaut 900 millisecondes"},
            timeout=30,
        )
        created_file = rdata.get("file")
        check(
            "/remember crée une vraie note",
            rc == 200 and rdata.get("ok") is True and bool(created_file) and Path(created_file).exists(),
            str(created_file or rdata.get("error", "")),
        )

        cc, cdata = http_post_json(
            "/v1/chat/completions",
            {
                "model": "jarvis",
                "stream": False,
                "messages": [
                    {"role": "user", "content": f"Quelle est la valeur du délai {marker} dans mes notes ?"}
                ],
            },
            timeout=120,
        )
        ctext = extract_completion_text(cdata)
        check(
            "Note /remember récupérée via chat",
            cc == 200 and "900" in ctext,
            ctext[:100].replace("\n", " "),
        )
    except Exception as exc:
        check("/remember + récupération chat", False, str(exc))
    finally:
        if created_file and Path(created_file).exists():
            Path(created_file).unlink()
            graph_builder.build_graph()

    # 9. Daemon vocal mains-libres (jarvis_voice.py --self-test)
    try:
        voice_py = PROJECT_ROOT / "open-webui-venv" / "Scripts" / "python.exe"
        voice_script = PROJECT_ROOT / "jarvis_voice.py"
        proc = subprocess.run(
            [str(voice_py), str(voice_script), "--self-test"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        detail = f"exit={proc.returncode}"
        try:
            vdata = json.loads(proc.stdout)
            detail = (
                f"exit={proc.returncode}, wake={vdata.get('wakeword', {}).get('ok')}, "
                f"audio={vdata.get('audio', {}).get('ok')}, hotkey={vdata.get('hotkey', {}).get('ok')}"
            )
        except Exception:
            if proc.stderr.strip():
                detail += f", err={proc.stderr.strip()[:120]}"
        check(
            "Daemon vocal mains-libres (jarvis_voice.py --self-test)",
            proc.returncode == 0,
            detail,
        )
    except Exception as exc:
        check("Daemon vocal mains-libres (jarvis_voice.py --self-test)", False, str(exc))

    # 10. Galaxie 3D locale + Budget de latence (think + speak)
    try:
        g_code, g_body = http_get("/api/galaxy", timeout=10)
        g_data = json.loads(g_body) if g_code == 200 else {}
        check(
            "Galaxie 3D locale (/api/galaxy)",
            g_code == 200 and g_data.get("ok") is True and isinstance(g_data.get("nodes"), list),
            f"{len(g_data.get('nodes', []))} notes",
        )
        t_think0 = time.perf_counter()
        lb_code, _ = http_post_json(
            "/v1/chat/completions",
            {
                "model": "jarvis",
                "stream": False,
                "messages": [{"role": "user", "content": "Réponds par OK."}],
            },
            timeout=60,
        )
        think_s = time.perf_counter() - t_think0
        t_spk0 = time.perf_counter()
        sp_code, _, sp_bytes = http_post_bytes(
            "/v1/audio/speech",
            {"model": "tts-1", "voice": "tom", "input": "Système opérationnel.", "response_format": "wav"},
            timeout=30,
        )
        speak_s = time.perf_counter() - t_spk0
        check(
            "Budget de latence local (think + speak)",
            lb_code == 200 and sp_code == 200 and len(sp_bytes) > 44,
            f"réfléchir {think_s:.2f} s · parler {speak_s:.2f} s",
        )
    except Exception as exc:
        check("Galaxie 3D + Budget de latence", False, str(exc))

    print(f"\n{passed} pass, {failed} fail")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
