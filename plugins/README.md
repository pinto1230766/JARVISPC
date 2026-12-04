# Système de Plugins Jarvis

Tout fichier `.py` placé dans `E:\JARVISPC\plugins\` (hors fichiers commençant par `_`) qui exporte une liste `TOOLS` est **chargé automatiquement** au démarrage de `server.py` et lors d'un rechargement à chaud (`/reload` ou `POST /api/plugins/reload`).

Lors de `/reload`, `plugins/__init__.py` purge les modules supprimés de `sys.modules`, enregistre les mots-clés de routage `ROUTING_KEYWORDS`, et journalise toute collision de nom d'outil (`LAST_LOAD_COLLISIONS`).

## Modèle minimal avec sécurité & routage (`mon_plugin.py`)

```python
from typing import Any

# Optionnel : active automatiquement ce plugin dans select_relevant_tools()
# dès qu'un de ces mots-clés apparaît dans la demande utilisateur.
ROUTING_KEYWORDS = ["bonjour", "salutation"]


def ma_fonction(args: dict[str, Any]) -> dict[str, Any]:
    nom = str(args.get("nom", "monde")).strip() or "monde"
    return {"ok": True, "message": f"Bonjour {nom} !"}


TOOLS = [
    {
        "name": "dire_bonjour",
        "description": "Dit bonjour à quelqu'un.",
        "requires_shell": False,   # True si exécute du shell/processus/code/système
        "requires_write": False,   # True si écrit/modifie des fichiers ou modèles
        "requires_web": False,     # True si effectue des requêtes réseau externes
        "parameters": {
            "type": "object",
            "properties": {
                "nom": {"type": "string", "description": "Prénom de la personne"}
            },
            "required": ["nom"],
        },
        "execute": ma_fonction,
    }
]
```

## Règles de sécurité obligatoires

1. **Flags de permissions (`pc_access`)** :
   - `requires_shell: True` → bloqué si `pc_access.allow_shell = false`
   - `requires_write: True` → bloqué si `pc_access.allow_file_write = false`
   - `requires_web: True` → bloqué si `pc_access.allow_web = false`
   - `pc_access.enabled = false` désactive **tous** les outils.
   - `pc_access.allow_uncensored_tools = false` bloque **tous** les outils sur `jarvis-uncensored`.
   - `server.py:run_chat_turn()` ré-applique cet enforcement **à l'exécution** avant chaque `execute(args)` et trace chaque appel dans `logs/audit.jsonl` (ou `audit.log`).
2. **Confirmation serveur en 2 étapes (`confirmation_code`)** :
   - Les actions critiques (commandes PowerShell destructrices, scripts hors alias, écrasement de fichier existant, mise en veille, appareils critiques Home Assistant) doivent retourner au 1er appel `{"ok": False, "needs_confirmation": True, "confirmation_code": "..."}` (TTL 90 s en mémoire, lié à l'action, usage unique) et exiger `confirm=True` + `confirmation_code` valide au 2e appel.
3. **Protection des secrets & anti-SSRF** :
   - Ne jamais lire ni exposer `config.json`, `.webui_secret_key`, `.env`, clés SSH (`id_rsa`, `id_ed25519`).
   - Toute URL distante doit être validée via DNS avant connexion contre le SSRF (loopback, RFC1918, link-local `169.254.0.0/16`).

## Plugins intégrés (`E:\JARVISPC\plugins\`)

| Plugin | Rôle |
| --- | --- |
| `home_assistant.py` | Domotique Home Assistant (`ha_control`, `ha_search_devices`, `ha_list_devices`, `ha_get_state`, `ha_call_service`, `ha_notify`, `ha_camera_snapshot`) |
| `pc_files.py` | Exploration, recherche bornée (profondeur 8, timeout 10s), lecture et écriture protégée |
| `pc_system.py` | Infos PC (CPU/RAM/disques), lancement d'apps par alias sûrs, PowerShell sécurisé |
| `pc_control.py` | Presse-papiers, focus fenêtre (jokers échappés), frappe clavier |
| `pc_media_power.py` | Volume CoreAudio absolu 0..100 % (`get_volume`, `adjust_volume`), `media_control`, `lock_pc`, `sleep_pc` |
| `pc_vision.py` / `pc_webcam.py` | Capture écran (multi-écrans optionnel) & webcam locale + analyse vision |
| `documents_rag.py` | Index RAG persistant `.rag_index.json` (PDF complet, DOCX, TXT/MD/CSV/JSON), `search_documents`, `read_document` |
| `web_search.py` | Recherche DuckDuckGo HTML par conteneur + détection CAPTCHA, `fetch_url` anti-SSRF (2 Mo max) |
| `calculatrice.py` | Évaluateur mathématique AST sécurisé (sans `eval()`) |
| `hardware_telemetry.py` | Télémétrie GPU AMD/NVIDIA + RAM (cache TTL 3s, fallback CIM indépendant de la langue) |
| `llm_manager.py` | Découverte Ollama / LM Studio / Strata / llama.cpp et synchronisation modèles |
| `background_agent.py` | Tâches asynchrones en arrière-plan (max 3 concurrentes, sans récursion) |
| `self_dev.py` | Mode IDE auto-développement (`jarvis-coder`) avec backups `.backups/` et rollback |
| `skill_builder.py` | Création de plugins (validation AST + backup) et rechargement à chaud (`/reload`) |
| `skills_md.py` | Lecture et création de skills Markdown (`skills/<nom>/SKILL.md`) |
| `graphify_tool.py` | Construction et requêtage du graphe `graphify-out/` |

Après ajout ou modification d'un plugin, tapez **`/reload`** dans Open WebUI (aucun redémarrage complet requis).
