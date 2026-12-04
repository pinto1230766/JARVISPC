# AGENTS.md — Cerveau IA Local (Jarvis)

Ce dossier (`E:\JARVISPC`) est votre **Cerveau IA personnel, 100 % local et indépendant du modèle**.
Il est utilisable directement dans **Jarvis** (`http://127.0.0.1:4700` + Open WebUI `:8080` + daemon vocal `jarvis_voice.py`) ainsi que dans n'importe quel autre agent IA (Claude Code, Cursor, Antigravity, Ollama, LM Studio, Strata).

## Les 3 briques
1. **Projets & Mémoire** : `notes/projets/`, `notes/_context/PROFIL.md`, `notes/captures/`, `notes/_research/`, `notes/_raw/`, plus la base documentaire RAG persistante dans `documents/` (`.rag_index.json`, PDF multi-pages complet, `.docx`, `.txt`, `.md`, `.csv`, `.json`).
2. **Connecteurs PC & Domotique** : `plugins/*.py` — fichiers (`pc_files.py`), système (`pc_system.py`), bureau/presse-papiers (`pc_control.py`), multimédia CoreAudio (`pc_media_power.py`), vision écran/webcam (`pc_vision.py`, `pc_webcam.py`), web anti-SSRF (`web_search.py`), RAG documents (`documents_rag.py`), calculatrice AST (`calculatrice.py`), télémétrie AMD/RAM (`hardware_telemetry.py`), modèles locaux (`llm_manager.py`), tâches de fond (`background_agent.py`), auto-dev (`self_dev.py`), graphe (`graphify_tool.py`), Home Assistant (`home_assistant.py` avec `ha_notify` et confirmation 2 étapes).
3. **Skills réutilisables (Markdown)** : `skills/<nom>/SKILL.md` — invocables directement dans Jarvis via `/<nom>` (`/setup-brain`, `/connect-tool`, `/skill-manager`, `/plan-projet`, `/email-pro`, `/graphify`).

## Commandes & Vérifications
- **Backend & WebUI** : `start-jarvis.bat` (local `127.0.0.1`) ou `start-jarvis-tailscale.bat` (Open WebUI sur `127.0.0.1:8080` + `tailscale serve --bg --https=443`).
- **Daemon vocal mains-libres** : `start-jarvis-voice.bat` (`Hey Jarvis` / `Alt+J`, Piper FR hors-ligne + `faster-whisper`).
- **Tests unitaires (offline)** : `python -m pytest E:\JARVISPC\tests -v`
- **Vérification E2E live** : `python E:\JARVISPC\preflight.py`

## Règles de travail
- Langue par défaut : **Français**.
- Ne jamais inventer le résultat d'une action : toujours vérifier avec un outil réel.
- Ne jamais lire, afficher ou commiter `config.json` ou `.webui_secret_key` (protégés par `.gitignore` et ACL NTFS).
- Lire `notes/_context/PROFIL.md` pour les préférences personnelles.
