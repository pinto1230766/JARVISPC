# Système de Plugins

Jarvis est conçu pour être extensible et sécurisé.
Tout fichier Python `.py` ajouté dans `E:\JARVISPC\plugins\` (hors `_*.py`) qui exporte une liste `TOOLS` est chargé automatiquement au démarrage du serveur et lors de `/reload` (avec purge des modules supprimés et détection des collisions de noms).

## Mécanismes de sécurité & routage
- **Flags par outil** : `requires_shell`, `requires_write`, `requires_web`, contrôlés à la génération du schéma ET **ré-appliqués à l'exécution** dans `server.py:run_chat_turn()` selon `pc_access` (`enabled`, `allow_shell`, `allow_file_write`, `allow_web`, `allow_uncensored_tools`).
- **Routage dynamique** : un module peut exporter `ROUTING_KEYWORDS` (ou `KEYWORDS`) pour être sélectionné automatiquement par `select_relevant_tools()` sans modifier `server.py`.
- **Confirmation serveur en 2 étapes** : `confirmation_code` éphémère (TTL 90 s, usage unique) pour les actions critiques (domotique critique, PowerShell destructeur, scripts hors alias, écrasement de fichier, mise en veille, écrasement de plugin).
- **Protection des secrets & anti-SSRF** : blocage strict de `config.json`, `.webui_secret_key`, `.env`, `.ssh`, et validation DNS anti-SSRF dans `web_search.py`.

## Plugins intégrés
- `home_assistant.py` : domotique Home Assistant (`ha_control`, `ha_search_devices`, `ha_list_devices`, `ha_get_state`, `ha_call_service`, `ha_notify`, `ha_camera_snapshot`).
- `pc_files.py` : explorer les dossiers du PC, chercher (profondeur max 8, timeout 10s), lire et écrire des fichiers.
- `pc_system.py` : consulter l'état du PC (CPU, RAM, disques), ouvrir des applications par alias sûrs ou exécuter PowerShell (avec confirmation 2 étapes sur commandes destructrices).
- `pc_control.py` : presse-papiers, focus fenêtre (jokers échappés) et frappes clavier.
- `pc_media_power.py` : contrôle volume CoreAudio absolu 0..100 % (`get_volume`, `adjust_volume`), `media_control`, verrouillage et mise en veille.
- `pc_vision.py` & `pc_webcam.py` : capture écran (multi-écrans optionnel) et webcam + analyse vision locale.
- `documents_rag.py` : RAG local persistant (`.rag_index.json`), PDF multi-pages complet sans troncature 12K, DOCX/TXT/MD/CSV/JSON, `search_documents` et `read_document`.
- `web_search.py` : recherche DuckDuckGo HTML par conteneur + détection CAPTCHA, `fetch_url` anti-SSRF (2 Mo max).
- `calculatrice.py` : évaluateur mathématique AST sécurisé (sans `eval()`).
- `hardware_telemetry.py` : télémétrie GPU AMD/NVIDIA + RAM (cache TTL 3s, fallback CIM).
- `llm_manager.py` : lister les modèles locaux [[Ollama]], [[LM Studio]], Strata, llama.cpp et lancer la [[Synchronisation Modèles]].
- `background_agent.py` : tâches asynchrones en arrière-plan (plafond 3 actives, sans récursion).
- `self_dev.py` & `skill_builder.py` & `skills_md.py` : auto-développement IDE (`jarvis-coder`), création sécurisée de plugins (AST + backup) et gestion des skills Markdown.
- `graphify_tool.py` : construction et requêtage du graphe `graphify-out/` ([[Architecture Jarvis]]).
