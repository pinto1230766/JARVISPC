# Jarvis Local (FR) — Assistant Personnel, Voix, Domotique & Second Brain

**Jarvis** est un assistant IA **100 % local**, modulaire et sécurisé pour Windows (`E:\JARVISPC`), conçu pour fonctionner avec **Open WebUI** (`:8080`), un **backend Python stdlib compatible OpenAI** (`:4700`), un **daemon vocal mains-libres** (`Hey Jarvis` / `Alt+J`), **Ollama / LM Studio / Strata / llama.cpp** et **Home Assistant**.

---

## Architecture générale

| Composant | Rôle | Port / Fichier |
| --- | --- | --- |
| **Open WebUI** | Interface chat, upload multimodal, dictée/lecture | `http://127.0.0.1:8080` |
| **Backend Jarvis** | API OpenAI (`/v1/models`, `/v1/chat/completions` SSE, `/v1/audio/speech`, `/v1/audio/transcriptions`), outils PC, mémoire, logs | `http://127.0.0.1:4700` (`server.py`) |
| **Daemon vocal** | Mot d'éveil `Hey Jarvis` (openWakeWord ONNX), raccourci global `Alt+J`, VAD adaptatif, `faster-whisper`, TTS | `jarvis_voice.py` |
| **Moteurs LLM locaux** | Ollama natif (`/api/chat` avec `num_ctx`, `think: false`, `keep_alive`), LM Studio, Strata, llama.cpp | `11434` / `1234` |
| **Plugins PC & HA** | Système, fichiers, CoreAudio, vision, webcam, web anti-SSRF, RAG, calculatrice AST, domotique HA | `plugins/*.py` |
| **Second Brain & RAG** | Notes Markdown + graphe JSON (`notes_index.json`), index RAG persistant (`documents/.rag_index.json`), `PROFIL.md` | `notes/`, `documents/`, `skills/` |
| **Graphify** | Graphe de connaissances code + documentation (`graphify-out/`) | `graphify update .` |

---

## Démarrage rapide

- **Mode local (`127.0.0.1`)** : `start-jarvis.bat` (ajoutez `--no-pause` pour un lancement non interactif)
- **Accès distant sécurisé via Tailscale HTTPS** : `start-jarvis-tailscale.bat` (lie Open WebUI sur `127.0.0.1:8080` et expose HTTPS via `tailscale serve --bg --https=443 http://127.0.0.1:8080`)
- **Daemon vocal mains-libres** : `start-jarvis-voice.bat`
- **Installation démarrage automatique Windows** : `powershell -ExecutionPolicy Bypass -File E:\JARVISPC\install-autostart.ps1` (supporte `-EnableTailscale`)
- **Configuration Home Assistant** : `powershell -ExecutionPolicy Bypass -File E:\JARVISPC\setup-home-assistant.ps1` (saisie sécurisée `AsSecureString` + backup + ACL NTFS)

---

## Cerveaux & Routage multi-modèles

- `jarvis` — Cerveau principal conversationnel, vocal, domotique & PC (`auto_router` redirige le code vers `code_model`).
- `jarvis-coder` — Mode IDE auto-développement (`self_dev`, `graphify_tool`, `pc_system`, `pc_files`, `skills_md`, `skill_builder`).
- `jarvis-uncensored` — Mode sans filtre (outils PC bloqués par défaut via `pc_access.allow_uncensored_tools: false`).
- Tous les modèles locaux découverts sur Ollama / LM Studio / Strata / llama.cpp sont exposés dynamiquement via `GET /v1/models`.

---

## Commandes Slash (Open WebUI) & Commandes Vocales

| Commande | Action |
| --- | --- |
| `/aide` (`/help`) | Liste commandes, modèles et skills Markdown |
| `/status` | Cerveau actif, TTS, télémétrie GPU/RAM, plugins, notes, mode gaming, permissions |
| `/maison` | Tableau de bord Home Assistant (alarme, caméras, TV, volets, ventilateurs, imprimantes 2D/3D, cibles `notify.*`) |
| `/voix [local\|henri]` | Affiche ou bascule le moteur TTS (`Piper FR` hors-ligne vs `Edge-TTS`) |
| `/permissions [flag on\|off]` | Affiche ou bascule `enabled`, `allow_shell`, `allow_file_write`, `allow_web`, `allow_uncensored_tools`, `auto_router` |
| `/taches` (`/tasks`) | Liste les tâches autonomes d'arrière-plan (max 3 actives) |
| `/like` / `/dislike` | Note la dernière réponse dans `traces/interactions.jsonl` |
| `/apprendre` (`/learn`) | Extrait les préférences des retours notés vers `notes/_context/PROFIL.md` |
| `/compare <question>` | Compare `normal` vs `uncensored` côte à côte |
| `/remember <texte>` | Enregistre une note dans `notes/captures/` et régénère `notes_index.json` |
| `/reload` | Recharge les plugins à chaud (purge `sys.modules` + détection collisions) |
| `/skills` | Liste les skills Markdown (`skills/<nom>/SKILL.md`) |

**Commandes vocales naturelles** : *« passe sur le cerveau non censuré »*, *« reviens sur le cerveau normal »*, *« utilise le modèle `<nom>` »*, *« mode gaming »* / *« fin du mode gaming »* (libère et bloque tout rechargement VRAM), *« passe sur la voix locale »*, *« souviens-toi que ... »*, *« compare sur ... »*, *« ne te retiens pas »*.

---

## Sécurité & Confidentialité

- **Enforcement runtime** : `server.py:run_chat_turn()` revérifie avant chaque exécution d'outil qu'il figure dans le schéma autorisé du tour et respecte `pc_access` (`enabled`, `allow_shell`, `allow_file_write`, `allow_web`, `allow_uncensored_tools`).
- **Confirmation serveur 2 étapes (`confirmation_code`)** : toute action critique (alarme, serrure, sirène, portail/garage, four NEFF, `area_id`/`all`, PowerShell destructeur, scripts hors alias, écrasement de fichier, mise en veille) renvoie `needs_confirmation=True` avec un code éphémère (TTL 90 s, usage unique) à confirmer au tour suivant.
- **Protection HTTP** : validation stricte `Host` loopback, blocage CSRF `Origin` externe/null (`403`), exigence `Content-Type` (`415`), plafond corps `20 Mo` (`413`), authentification Bearer (`JARVIS_REQUIRE_AUTH=1` ou client/bind non-local).
- **Anti-SSRF & Protection des secrets** : `web_search.py:fetch_url` bloque les IP loopback, privées RFC1918, link-local (`169.254.0.0/16`) et redirections internes ; `pc_files.py` et `self_dev.py` bloquent `config.json`, `.webui_secret_key`, `.env` et `.ssh`.
- **Logs, Audit & Traces** : journaux rotatifs dans `logs/jarvis_server.log`, audit outils dans `logs/audit.jsonl`, rédaction automatique des JWT/Bearer/PIN et rotation (max 1000 lignes) sur `traces/interactions.jsonl`, et `voice_daemon.log_transcripts: false` par défaut.
- **Secrets hors Git & ACL NTFS** : `.gitignore` exclut `config.json`, `.webui_secret_key`, `logs/`, `traces/`, `documents/*.pdf`, `documents/.rag_index.json` ; ACL NTFS restreintes sur `config.json`.

---

## Tests, Benchmarks & Qualité

```powershell
# Suite de tests unitaires & sécurité offline (avec mocks, sans serveur ni HA live)
python -m pytest E:\JARVISPC\tests -v

# Vérification syntaxique complète
python -m py_compile E:\JARVISPC\server.py E:\JARVISPC\jarvis_voice.py E:\JARVISPC\preflight.py E:\JARVISPC\benchmark.py E:\JARVISPC\compare.py

# Vérification E2E live (serveur Jarvis démarré sur :4700)
python E:\JARVISPC\preflight.py

# Self-test du daemon vocal
E:\JARVISPC\open-webui-venv\Scripts\python.exe E:\JARVISPC\jarvis_voice.py --self-test

# Benchmark multi-modèles et comparaison (log_trace=False)
python E:\JARVISPC\benchmark.py
python E:\JARVISPC\compare.py

# Mise à jour du graphe de connaissances Graphify
graphify update .
```

## Sauvegarde & Diagnostic

Jarvis est destiné à un usage personnel et local. Pour sauvegarder les données, arrête d'abord Jarvis et copie vers un disque de sauvegarde : `config.json`, `.webui_secret_key`, `documents/`, `notes/`, `notes_index.json`, `traces/` si tu souhaites conserver l'historique, ainsi que les modèles et voix stockés hors du dépôt. Garde cette sauvegarde privée : elle contient des secrets et des données personnelles. Ne la place pas dans Git.

Pour restaurer, remets ces éléments dans `E:\JARVISPC`, vérifie les ACL de `config.json`, puis lance `start-jarvis.bat`. Vérifie ensuite `http://127.0.0.1:4700/api/status` et exécute `python E:\JARVISPC\preflight.py`. Pour l'accès mobile via Tailscale, lance `start-jarvis-tailscale.bat` et vérifie l'accès depuis un appareil connecté au même tailnet ; ne change pas les adresses d'écoute (`127.0.0.1`) pour résoudre un problème Tailscale.

En cas d'indisponibilité, vérifie dans cet ordre : processus Jarvis, `logs/jarvis_server.log`, statut Ollama/LM Studio, ports locaux 4700 et 8080, puis état `tailscale serve`. Les tests unitaires sont hors ligne ; le préflight et le contrôle mobile nécessitent les services réels démarrés.
