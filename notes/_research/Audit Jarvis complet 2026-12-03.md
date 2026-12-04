# Audit complet du projet Jarvis — 2026-12-03

> **Statut** : Audit complet réalisé et **remédiation P0 / P1 / P2 appliquée et vérifiée** (voir [[Architecture Jarvis]]).

## Suivi de progression
- [x] Étape 1 — Backend `server.py` (sécurité, streaming SSE, STT, gaming mode, thread-safety, audit/logs)
- [x] Étape 2 — Daemon vocal `jarvis_voice.py` (mutex Win32, reconnexion micro, `log_transcripts=false`, VAD stats, Bearer auth)
- [x] Étape 3 — Plugins `plugins/` (confirmation 2 étapes, anti-SSRF, blocage secrets, RAG persistant, CoreAudio, AST calculatrice, `ha_notify`)
- [x] Étape 4 — Mémoire & documentation (`README.md`, `AGENTS.md`, `plugins/README.md`, `notes/jarvis/`, `tests/` pytest)
- [x] Étape 5 — Opérations / mise en prod (`.gitignore`, ACL NTFS `config.json`, Tailscale HTTPS `127.0.0.1:8080`, `install-autostart.ps1`, `sync-llm.ps1`, `preflight.py`)
- [x] Étape 6 — Synthèse : tableau de conformité et contrôles validés

---

## Synthèse des améliorations appliquées (P0 / P1 / P2)

| Domaine | État initial | Remédiation appliquée | Vérification |
| --- | --- | --- | --- |
| **Exécution outils (`server.py`, `plugins/__init__.py`)** | Filtrage uniquement au prompt sans re-vérification stricte avant `execute()` ; modules supprimés restant en cache | `_check_tool_execution_allowed()` avant chaque `execute()`, boucle d'outils détectée, `get_openai_tools_schema()` vérifie `enabled`, purge `sys.modules` + log collisions | `tests/test_server_security.py` |
| **Sécurité HTTP & Config (`server.py`, `.gitignore`)** | Pas de contrôle CSRF/Origin, pas de Bearer auth, pas de plafond `Content-Length`, `allow_uncensored_tools` ouvert, `config.json` hors `.gitignore` | Validation `Host` + `Origin` (`403`), `Content-Type` (`415`), plafond 20 Mo (`413`), Bearer auth configurable (`401`), `allow_uncensored_tools: false`, ACL NTFS restreintes (`icacls`), `.gitignore` complet | `tests/test_server_security.py`, `git status` |
| **Stabilité, Streaming & STT (`server.py`)** | Faux streaming, pas d'endpoint STT, `PiperTTSWorker.readline()` potentiellement bloquant, races sur `JarvisState` | Vrai streaming SSE (`call_brain_stream` + `_ThinkStreamFilter`), `POST /v1/audio/transcriptions` (`faster_whisper`), `PiperTTSWorker` avec thread lecteur + timeout 30s, locks `RLock`/`Lock`, mode gaming bloquant tout rechargement VRAM | `tests/test_server_security.py`, `preflight.py` |
| **Domotique Home Assistant (`home_assistant.py`, `setup-home-assistant.ps1`)** | Pas de validation regex URL/entity, contournement possible via `area_id`/`all`/sans code serveur, pas de `ha_notify`, `setup` sans `AsSecureString` | Regex strictes `^[a-z0-9_]+$`, blocage `area_id`/`device_id`/`all`/`lock.*`/`siren.*`/`hassio.*`/garage, `confirmation_code` serveur TTL 90s, `ha_notify` (rate-limit 10/min), domaines enrichis (`light`, `climate`, `cover`, `fan`, `media_player`), `setup-home-assistant.ps1` sécurisé | `tests/test_home_assistant.py` |
| **Plugins PC, Web & RAG (`pc_*`, `web_search.py`, `documents_rag.py`, `calculatrice.py`)** | `eval()` cassé dans `calculatrice`, pas d'anti-SSRF dans `fetch_url`, troncature 12K PDF dans RAG, secrets lisibles via `pc_files`/`self_dev`, `SendKeys` seul pour le volume | Évaluateur AST sécurisé, DNS anti-SSRF + parsing DDG par conteneur + CAPTCHA, RAG persistant `.rag_index.json` + `read_document` + PDF complet, blocage `config.json`/`.webui_secret_key`/`.ssh`, CoreAudio absolu 0..100 %, confirmations 2 étapes | `tests/test_pc_rag_web.py` |
| **Daemon vocal & Scripts (`jarvis_voice.py`, `*.bat`, `*.ps1`)** | Pas de mutex instance unique, transcripts dictés loggés en clair, `--host 0.0.0.0` dans Tailscale, `sync-llm.ps1` BOM ASCII | `SingleInstanceMutex`, auto-reconnexion micro backoff, `log_transcripts: false`, stats VAD (`max_rms`/`noise_floor`), verrou audio sortie, Tailscale HTTPS sur `127.0.0.1:8080`, `sync-llm.ps1` UTF-8 sans BOM + SHA-256 | `tests/test_voice_daemon.py`, `--self-test` |
| **Tests, Benchmarks & Graphe (`tests/`, `preflight.py`, `benchmark.py`, `compare.py`)** | Aucune suite `pytest`, `benchmark.py`/`compare.py` polluaient `traces/interactions.jsonl` | Suite `pytest` complète offline (mocks), `log_trace=False` + `eval_count`/`eval_duration` + gestion `questions.txt` absent, `preflight.py` étendu, `graphify update .` | `pytest E:\JARVISPC\tests -v` |
